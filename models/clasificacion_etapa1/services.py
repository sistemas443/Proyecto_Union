"""Etapa 1 · Registro de clasificación de huevo.

Tablas nuevas (independientes del módulo semanal `clasificacion_produccion`):
- clasificacion_registro        (Registro principal)
- clasificacion_pre             (Pre producción)
- clasificacion_post            (Post producción)
- clasificacion_maquina         (Reporte máquina / Total producción)
- clasificacion_fisico          (Total huevo físico)
- clasificacion_auditoria       (Auditoría de cambios y contingencias)

Reglas de negocio implementadas:
- Roles: Supervisor, Líder de Clasificación y 4 roles de operador por puesto.
  Superadmin (rol existente) puede ver todo y editar módulos ya guardados.
- El Registro principal lo crean Supervisor, Líder o Superadmin. Al crearlo queda ACTIVO y
  es el único registro que ven los operadores.
- No se puede crear un nuevo Registro principal hasta que los 4 puestos estén
  completos. Solo el Supervisor o el Superadmin pueden forzar la
  contingencia: el registro anterior queda INCOMPLETO con la lista de
  módulos faltantes.
- Un operador solo puede guardar su módulo una vez. Si el módulo ya está
  guardado, solo Superadmin puede editarlo (con auditoría).
- Líder de Clasificación puede anular y eliminar registros; Supervisor no.
- Supervisor y Líder pueden desbloquear el responsable mientras el registro
  esté en proceso.
"""

import json
from datetime import datetime

import psycopg2
import psycopg2.errors
import psycopg2.extras

from models.base import get_db_connection
from models.lotes.clasificacion import fetch_clasificacion_lotes, clasificar_lote, SAN_MARTIN


# ---------------------------------------------------------------------------
# Roles y módulos
# ---------------------------------------------------------------------------

ROL_SUPERADMIN = 'Superadmin'
ROL_SUPERVISOR = 'Supervisor Clasificación'
ROL_LIDER = 'Líder de Clasificación'

ROL_COMBINADO = 'Operador Reporte máquina y físico'

ROLES_NUEVOS = (
    (ROL_SUPERVISOR, 'Clasificación: crea y diligencia el Registro principal, '
                     'supervisa los puestos y usa contingencias.'),
    (ROL_LIDER, 'Clasificación: supervisa los puestos, edita mientras está en '
                'proceso, desbloquea responsable, anula y elimina registros.'),
    ('Operador Pre producción', 'Clasificación: operador del puesto Pre producción.'),
    ('Operador Post producción', 'Clasificación: operador del puesto Post producción.'),
    (ROL_COMBINADO, 'Clasificación: operador de Reporte máquina y Total huevo físico.'),
)

CATEGORIAS = ('jumbo', 'extra', 'aa', 'a', 'b', 'c')
CATEGORIA_LABEL = {
    'jumbo': 'Jumbo', 'extra': 'Extra', 'aa': 'AA',
    'a': 'A', 'b': 'B', 'c': 'C',
}

# Factores exactos revisados en AppSheet (HUEVO_REAL_FISICO)
FIS_FACTORES = {
    'jumbo': {'carro': 3360, 'pila': 7 * 15, 'cubeta': 15},
    'extra': {'carro': 6720, 'pila': 7 * 30, 'cubeta': 30},
    'aa': {'carro': 6720, 'pila': 7 * 30, 'cubeta': 30},
    'a': {'carro': 6720, 'pila': 7 * 30, 'cubeta': 30},
    'b': {'carro': 6720, 'pila': 7 * 30, 'cubeta': 30},
    'c': {'carro': 6720, 'pila': 7 * 30, 'cubeta': 30},
}

MODULOS = {
    'pre': {
        'label': 'Pre producción',
        'tabla': 'clasificacion_pre',
        'rol': 'Operador Pre producción',
        'orden': 1,
        'icono': 'bx-filter',
    },
    'post': {
        'label': 'Post producción',
        'tabla': 'clasificacion_post',
        'rol': 'Operador Post producción',
        'orden': 2,
        'icono': 'bx-check-shield',
    },
    'maquina': {
        'label': 'Reporte máquina',
        'tabla': 'clasificacion_maquina',
        'rol': ROL_COMBINADO,
        'orden': 3,
        'icono': 'bx-chip',
    },
    'fisico': {
        'label': 'Total huevo físico',
        'tabla': 'clasificacion_fisico',
        'rol': ROL_COMBINADO,
        'orden': 4,
        'icono': 'bx-package',
    },
}
# Un rol de operador puede tener uno o varios módulos asignados.
MODULOS_POR_ROL = {}
for _clave, _info in sorted(MODULOS.items(), key=lambda kv: kv[1]['orden']):
    MODULOS_POR_ROL.setdefault(_info['rol'], []).append(_clave)

ROLES_TOTALES = (ROL_SUPERADMIN, ROL_SUPERVISOR, ROL_LIDER)
ROLES_CLASIFICACION = set(ROLES_TOTALES) | set(MODULOS_POR_ROL)
ROLES_OPERADORES = set(MODULOS_POR_ROL)


class ClasificacionError(Exception):
    """Error de negocio mostrable al usuario."""


class ValidacionError(ClasificacionError):
    pass


class PermisoError(ClasificacionError):
    pass


class ConflictoOffline(ClasificacionError):
    """La captura offline no pudo aplicarse porque el registro cambio."""
    pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _auditar_con(cur, registro_id, tabla, accion, detalle, usuario):
    cur.execute(
        """
        INSERT INTO clasificacion_auditoria
            (registro_id, tabla, accion, detalle, usuario_id, usuario_nombre, usuario_rol)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            registro_id, tabla, accion, detalle,
            usuario.get('id'), usuario.get('nombre'), usuario.get('rol'),
        ),
    )


def _parse_fecha(valor, obligatoria=False):
    texto = (valor or '').strip()
    if not texto:
        if obligatoria:
            raise ValidacionError('La fecha es obligatoria.')
        return None
    try:
        return datetime.fromisoformat(texto.replace('Z', '')[:19])
    except ValueError:
        raise ValidacionError('La fecha y hora no tiene un formato válido.')


def _parse_entero(valor, nombre):
    texto = '' if valor is None else str(valor).strip()
    if texto == '':
        return 0
    try:
        numero = int(texto)
    except ValueError:
        raise ValidacionError(f'El campo "{nombre}" debe ser un número entero.')
    if numero < 0:
        raise ValidacionError(f'El campo "{nombre}" no puede ser negativo.')
    if numero > 1_000_000_000:
        raise ValidacionError(f'El campo "{nombre}" es demasiado grande.')
    return numero


def _faltantes_con(cur, registro_id):
    faltan = []
    for key, info in MODULOS.items():
        cur.execute(
            f"SELECT 1 FROM {info['tabla']} WHERE registro_id = %s",
            (registro_id,),
        )
        if cur.fetchone() is None:
            faltan.append(info['label'])
    return faltan


USUARIO_SISTEMA = {'id': None, 'nombre': 'Sistema', 'rol': 'Automático'}


def _aplicar_cambio_estado_con(cur, registro_id, estado_anterior,
                               faltantes_anteriores, faltan, usuario=None):
    """Actualiza estado/faltantes si cambiaron y deja auditoría."""
    if not faltan:
        nuevo_estado = 'COMPLETO'
        nuevos_faltantes = None
    else:
        nuevo_estado = 'INCOMPLETO'
        nuevos_faltantes = json.dumps(faltan, ensure_ascii=False)
    faltantes_anteriores = faltantes_anteriores or None
    if nuevo_estado == estado_anterior and nuevos_faltantes == faltantes_anteriores:
        return None
    cur.execute(
        "UPDATE clasificacion_registro SET estado = %s, faltantes = %s WHERE id = %s",
        (nuevo_estado, nuevos_faltantes, registro_id),
    )
    if nuevo_estado == 'COMPLETO' and estado_anterior != 'COMPLETO':
        detalle = (
            f'Estado actualizado automáticamente de {estado_anterior} a COMPLETO: '
            'los 4 módulos están registrados.'
        )
    elif nuevo_estado == 'INCOMPLETO' and estado_anterior != 'INCOMPLETO':
        detalle = (
            f'Estado actualizado automáticamente de {estado_anterior} a INCOMPLETO. '
            'Módulos faltantes: ' + (', '.join(faltan) if faltan else '-')
        )
    elif nuevo_estado == 'COMPLETO':
        detalle = 'Se limpió la lista de faltantes: los 4 módulos están registrados.'
    else:
        detalle = (
            'Faltantes actualizados automáticamente: '
            + (', '.join(faltan) if faltan else '-')
        )
    _auditar_con(
        cur, registro_id, 'clasificacion_registro', 'RECALCULAR_ESTADO',
        detalle, usuario or USUARIO_SISTEMA,
    )
    return {'anterior': estado_anterior, 'nuevo': nuevo_estado,
            'faltantes': faltan, 'detalle': detalle}


def _recalcular_estado_con(cur, registro_id, usuario=None):
    """Sincroniza estado y faltantes de un registro cerrado con sus módulos reales.

    Los registros ACTIVO se dejan igual (siguen en proceso hasta crear el
    siguiente) y los ANULADO no se tocan.
    """
    cur.execute(
        "SELECT estado, faltantes FROM clasificacion_registro WHERE id = %s FOR UPDATE",
        (registro_id,),
    )
    reg = cur.fetchone()
    if not reg or reg['estado'] not in ('INCOMPLETO', 'COMPLETO'):
        return None
    faltan = _faltantes_con(cur, registro_id)
    return _aplicar_cambio_estado_con(
        cur, registro_id, reg['estado'], reg.get('faltantes'), faltan, usuario,
    )


def reconciliar_estados():
    """Valida todos los registros cerrados y corrige su estado/faltantes.

    - Si un registro INCOMPLETO ya tiene los 4 módulos, pasa a COMPLETO.
    - Si un registro cerrado perdió módulos, pasa a INCOMPLETO con faltantes reales.
    - No modifica ACTIVO (sigue en proceso hasta crear el siguiente) ni ANULADO.
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cambios = []
    try:
        cur.execute(
            """
            SELECT r.id, r.estado, r.faltantes,
                   EXISTS (SELECT 1 FROM clasificacion_pre p WHERE p.registro_id = r.id) AS has_pre,
                   EXISTS (SELECT 1 FROM clasificacion_post po WHERE po.registro_id = r.id) AS has_post,
                   EXISTS (SELECT 1 FROM clasificacion_maquina m WHERE m.registro_id = r.id) AS has_maquina,
                   EXISTS (SELECT 1 FROM clasificacion_fisico f WHERE f.registro_id = r.id) AS has_fisico
            FROM clasificacion_registro r
            WHERE r.estado IN ('INCOMPLETO', 'COMPLETO')
            ORDER BY r.id
            FOR UPDATE
            """
        )
        filas = cur.fetchall()
        for row in filas:
            faltan = [
                MODULOS[k]['label'] for k in ('pre', 'post', 'maquina', 'fisico')
                if not row['has_' + k]
            ]
            cambio = _aplicar_cambio_estado_con(
                cur, row['id'], row['estado'], row.get('faltantes'), faltan,
                USUARIO_SISTEMA,
            )
            if cambio:
                cambios.append({'registro_id': row['id'], **cambio})
        if cambios:
            conn.commit()
        else:
            conn.rollback()
        return cambios
    except Exception as error:
        conn.rollback()
        print(f'[CLASIFICACION] No se pudo reconciliar estados: {error}')
        return []
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Esquema
# ---------------------------------------------------------------------------

DDL = (
    """
    CREATE TABLE IF NOT EXISTS clasificacion_registro (
        id SERIAL PRIMARY KEY,
        fecha TIMESTAMP NOT NULL DEFAULT NOW(),
        fecha_dia DATE NOT NULL,
        id_lote INTEGER NOT NULL REFERENCES cabecera_lotes(id),
        lote VARCHAR(60) NOT NULL,
        observaciones TEXT,
        responsable_nombre VARCHAR(150),
        responsable_firma TEXT,
        responsable_bloqueado BOOLEAN NOT NULL DEFAULT TRUE,
        estado VARCHAR(20) NOT NULL DEFAULT 'ACTIVO'
            CHECK (estado IN ('ACTIVO', 'COMPLETO', 'INCOMPLETO', 'ANULADO')),
        faltantes TEXT,
        motivo_anulacion TEXT,
        creado_por_id INTEGER,
        creado_por_nombre VARCHAR(150),
        creado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        actualizado_por_id INTEGER,
        actualizado_por_nombre VARCHAR(150),
        actualizado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        cerrado_por_id INTEGER,
        cerrado_por_nombre VARCHAR(150),
        cerrado_en TIMESTAMP,
        anulado_por_id INTEGER,
        anulado_por_nombre VARCHAR(150),
        anulado_en TIMESTAMP
    )
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS ux_clasificacion_registro_activo
        ON clasificacion_registro ((estado)) WHERE estado = 'ACTIVO'
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS ux_clasificacion_registro_lote_dia
        ON clasificacion_registro (id_lote, fecha_dia) WHERE estado <> 'ANULADO'
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_pre (
        id SERIAL PRIMARY KEY,
        registro_id INTEGER NOT NULL UNIQUE
            REFERENCES clasificacion_registro(id) ON DELETE CASCADE,
        fecha_hora TIMESTAMP NOT NULL DEFAULT NOW(),
        sucio INTEGER NOT NULL DEFAULT 0 CHECK (sucio >= 0),
        totiado INTEGER NOT NULL DEFAULT 0 CHECK (totiado >= 0),
        yema INTEGER NOT NULL DEFAULT 0 CHECK (yema >= 0),
        cascara INTEGER NOT NULL DEFAULT 0 CHECK (cascara >= 0),
        total INTEGER GENERATED ALWAYS AS (sucio + totiado + yema + cascara) STORED,
        observaciones TEXT,
        guardado_por_id INTEGER,
        guardado_por_nombre VARCHAR(150),
        guardado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        actualizado_por_id INTEGER,
        actualizado_por_nombre VARCHAR(150),
        actualizado_en TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_post (
        id SERIAL PRIMARY KEY,
        registro_id INTEGER NOT NULL UNIQUE
            REFERENCES clasificacion_registro(id) ON DELETE CASCADE,
        fecha_hora TIMESTAMP NOT NULL DEFAULT NOW(),
        sucio INTEGER NOT NULL DEFAULT 0 CHECK (sucio >= 0),
        totiado INTEGER NOT NULL DEFAULT 0 CHECK (totiado >= 0),
        yema INTEGER NOT NULL DEFAULT 0 CHECK (yema >= 0),
        cascara INTEGER NOT NULL DEFAULT 0 CHECK (cascara >= 0),
        total INTEGER GENERATED ALWAYS AS (sucio + totiado + yema + cascara) STORED,
        observaciones TEXT,
        guardado_por_id INTEGER,
        guardado_por_nombre VARCHAR(150),
        guardado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        actualizado_por_id INTEGER,
        actualizado_por_nombre VARCHAR(150),
        actualizado_en TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_maquina (
        id SERIAL PRIMARY KEY,
        registro_id INTEGER NOT NULL UNIQUE
            REFERENCES clasificacion_registro(id) ON DELETE CASCADE,
        fecha_hora TIMESTAMP NOT NULL DEFAULT NOW(),
        jumbo INTEGER NOT NULL DEFAULT 0 CHECK (jumbo >= 0),
        extra INTEGER NOT NULL DEFAULT 0 CHECK (extra >= 0),
        aa INTEGER NOT NULL DEFAULT 0 CHECK (aa >= 0),
        a INTEGER NOT NULL DEFAULT 0 CHECK (a >= 0),
        b INTEGER NOT NULL DEFAULT 0 CHECK (b >= 0),
        c INTEGER NOT NULL DEFAULT 0 CHECK (c >= 0),
        total_producido BIGINT GENERATED ALWAYS AS
            (jumbo::bigint + extra + aa + a + b + c) STORED,
        foto_panel TEXT,
        observaciones TEXT,
        guardado_por_id INTEGER,
        guardado_por_nombre VARCHAR(150),
        guardado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        actualizado_por_id INTEGER,
        actualizado_por_nombre VARCHAR(150),
        actualizado_en TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_fisico (
        id SERIAL PRIMARY KEY,
        registro_id INTEGER NOT NULL UNIQUE
            REFERENCES clasificacion_registro(id) ON DELETE CASCADE,
        fecha_hora TIMESTAMP NOT NULL DEFAULT NOW(),
        jumbo_carros INTEGER NOT NULL DEFAULT 0 CHECK (jumbo_carros >= 0),
        jumbo_pilas INTEGER NOT NULL DEFAULT 0 CHECK (jumbo_pilas >= 0),
        jumbo_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (jumbo_cubetas >= 0),
        jumbo_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (jumbo_sobrante >= 0),
        extra_carros INTEGER NOT NULL DEFAULT 0 CHECK (extra_carros >= 0),
        extra_pilas INTEGER NOT NULL DEFAULT 0 CHECK (extra_pilas >= 0),
        extra_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (extra_cubetas >= 0),
        extra_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (extra_sobrante >= 0),
        aa_carros INTEGER NOT NULL DEFAULT 0 CHECK (aa_carros >= 0),
        aa_pilas INTEGER NOT NULL DEFAULT 0 CHECK (aa_pilas >= 0),
        aa_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (aa_cubetas >= 0),
        aa_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (aa_sobrante >= 0),
        a_carros INTEGER NOT NULL DEFAULT 0 CHECK (a_carros >= 0),
        a_pilas INTEGER NOT NULL DEFAULT 0 CHECK (a_pilas >= 0),
        a_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (a_cubetas >= 0),
        a_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (a_sobrante >= 0),
        b_carros INTEGER NOT NULL DEFAULT 0 CHECK (b_carros >= 0),
        b_pilas INTEGER NOT NULL DEFAULT 0 CHECK (b_pilas >= 0),
        b_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (b_cubetas >= 0),
        b_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (b_sobrante >= 0),
        c_carros INTEGER NOT NULL DEFAULT 0 CHECK (c_carros >= 0),
        c_pilas INTEGER NOT NULL DEFAULT 0 CHECK (c_pilas >= 0),
        c_cubetas INTEGER NOT NULL DEFAULT 0 CHECK (c_cubetas >= 0),
        c_sobrante INTEGER NOT NULL DEFAULT 0 CHECK (c_sobrante >= 0),
        guardado_por_id INTEGER,
        guardado_por_nombre VARCHAR(150),
        guardado_en TIMESTAMP NOT NULL DEFAULT NOW(),
        actualizado_por_id INTEGER,
        actualizado_por_nombre VARCHAR(150),
        actualizado_en TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_auditoria (
        id SERIAL PRIMARY KEY,
        registro_id INTEGER,
        tabla VARCHAR(60) NOT NULL,
        accion VARCHAR(40) NOT NULL,
        detalle TEXT,
        usuario_id INTEGER,
        usuario_nombre VARCHAR(150),
        usuario_rol VARCHAR(60),
        creado_en TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_clasificacion_auditoria_registro
        ON clasificacion_auditoria (registro_id, creado_en)
    """,
    """
    CREATE TABLE IF NOT EXISTS clasificacion_offline_sync (
        id_cliente VARCHAR(80) PRIMARY KEY,
        registro_id INTEGER,
        modulo VARCHAR(20),
        usuario_id INTEGER,
        usuario_nombre VARCHAR(150),
        recibido_en TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
)


def asegurar_esquema():
    """Crea tablas, índices y roles de forma idempotente."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        for sentencia in DDL:
            cur.execute(sentencia)
        for nombre, descripcion in ROLES_NUEVOS:
            cur.execute("SELECT id FROM roles WHERE nombre = %s", (nombre,))
            fila_rol = cur.fetchone()
            if fila_rol is None:
                cur.execute(
                    "INSERT INTO roles (nombre, descripcion) VALUES (%s, %s)",
                    (nombre, descripcion),
                )
            else:
                cur.execute(
                    "UPDATE roles SET descripcion = %s WHERE id = %s",
                    (descripcion, fila_rol[0]),
                )
        # Migración: el rol "Supervisor" se renombró a "Supervisor Clasificación"
        # para distinguirlo de supervisores de otras áreas.
        cur.execute("SELECT id FROM roles WHERE nombre = %s", (ROL_SUPERVISOR,))
        fila_sup = cur.fetchone()
        if fila_sup:
            cur.execute("SELECT id FROM roles WHERE nombre = 'Supervisor'")
            fila_vieja_sup = cur.fetchone()
            if fila_vieja_sup:
                cur.execute(
                    "UPDATE usuarios SET rol_id = %s WHERE rol_id = %s",
                    (fila_sup[0], fila_vieja_sup[0]),
                )
                cur.execute("DELETE FROM roles WHERE id = %s", (fila_vieja_sup[0],))
        # Migración: los roles separados de Reporte máquina y Total huevo físico
        # se unificaron en un solo rol. Si existían usuarios con esos roles o
        # quedaron los roles huérfanos, se reasignan y se eliminan.
        cur.execute(
            "SELECT id FROM roles WHERE nombre = %s", (ROL_COMBINADO,)
        )
        fila_combinado = cur.fetchone()
        if fila_combinado:
            id_combinado = fila_combinado[0]
            for viejo in ('Operador Reporte máquina', 'Operador Total huevo físico'):
                cur.execute("SELECT id FROM roles WHERE nombre = %s", (viejo,))
                fila_vieja = cur.fetchone()
                if fila_vieja:
                    cur.execute(
                        "UPDATE usuarios SET rol_id = %s WHERE rol_id = %s",
                        (id_combinado, fila_vieja[0]),
                    )
                    cur.execute("DELETE FROM roles WHERE id = %s", (fila_vieja[0],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Helpers de lectura / cálculo
# ---------------------------------------------------------------------------

def rol_pertenece(rol):
    return rol in ROLES_CLASIFICACION


def es_operador(rol):
    return rol in ROLES_OPERADORES


def modulo_de_rol(rol):
    modulos = MODULOS_POR_ROL.get(rol) or []
    return modulos[0] if modulos else None


def modulos_de_rol(rol):
    """Lista ordenada de módulos que puede diligenciar el rol."""
    return list(MODULOS_POR_ROL.get(rol) or [])


def listar_lotes():
    """Lotes ACTIVOS de la empresa SAN MARTIN, con el mismo criterio de producción/lotes.

    Solo se ofrecen lotes en estado ACTIVO y de SAN MARTIN para iniciar un
    registro de clasificación; los concluidos y los de otras empresas no
    aparecen en el desplegable.
    """
    info = fetch_clasificacion_lotes()
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT id, lote FROM cabecera_lotes
            WHERE lote IS NOT NULL AND TRIM(lote) <> ''
            ORDER BY lote
            """
        )
        resultado = []
        for r in cur.fetchall():
            datos = info.get(r['lote']) or {}
            empresa = (datos.get('empresa') or '').strip().upper()
            if datos.get('estado') == 'ACTIVO' and empresa == SAN_MARTIN:
                resultado.append(dict(r))
        return resultado
    finally:
        cur.close()
        conn.close()


def obtener_activo_id():
    """ID del Registro principal activo (consulta liviana para el sondeo)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM clasificacion_registro WHERE estado = 'ACTIVO' LIMIT 1")
        fila = cur.fetchone()
        return int(fila[0]) if fila else 0
    finally:
        cur.close()
        conn.close()


def calcular_fisico(datos):
    """Calcula subtotales y total_real con las fórmulas corregidas de AppSheet."""
    datos = dict(datos or {})
    por_tipo = {}
    total_real = 0
    for cat in CATEGORIAS:
        fac = FIS_FACTORES[cat]
        carros = int(datos.get(f'{cat}_carros') or 0)
        pilas = int(datos.get(f'{cat}_pilas') or 0)
        cubetas = int(datos.get(f'{cat}_cubetas') or 0)
        sobrante = int(datos.get(f'{cat}_sobrante') or 0)
        val_carros = carros * fac['carro']
        val_pilas = pilas * fac['pila']
        val_cubetas = cubetas * fac['cubeta']
        total = val_carros + val_pilas + val_cubetas + sobrante
        datos[f'{cat}_val_carros'] = val_carros
        datos[f'{cat}_val_pilas'] = val_pilas
        datos[f'{cat}_val_cubetas'] = val_cubetas
        datos[f'{cat}_total'] = total
        por_tipo[cat] = total
        total_real += total
    datos['por_tipo'] = por_tipo
    datos['total_real'] = total_real
    return datos


def _leer_registro_con(cur, registro_id):
    cur.execute("SELECT * FROM clasificacion_registro WHERE id = %s", (registro_id,))
    reg = cur.fetchone()
    if not reg:
        return None
    reg = dict(reg)
    modulos_data = {}
    for key, info in MODULOS.items():
        cur.execute(f"SELECT * FROM {info['tabla']} WHERE registro_id = %s", (registro_id,))
        fila = cur.fetchone()
        if fila:
            fila = dict(fila)
            if key == 'fisico':
                fila = calcular_fisico(fila)
            modulos_data[key] = fila
    reg['modulos_data'] = modulos_data

    pre = modulos_data.get('pre')
    post = modulos_data.get('post')
    maquina = modulos_data.get('maquina')
    fisico = modulos_data.get('fisico')

    pre_total = pre['total'] if pre else 0
    post_total = post['total'] if post else 0
    maquina_total = int(maquina['total_producido']) if maquina else 0
    fisico_total = int(fisico['total_real']) if fisico else 0

    reg['pre_total'] = pre_total
    reg['post_total'] = post_total
    reg['maquina_total'] = maquina_total
    reg['fisico_total'] = fisico_total
    # Fórmulas del Registro principal (AppSheet):
    reg['total_producido'] = pre_total + maquina_total
    reg['total_huevo_fisico'] = fisico_total
    reg['diferenciavsreal'] = reg['total_producido'] - reg['total_huevo_fisico']

    faltantes = [MODULOS[k]['label'] for k in ('pre', 'post', 'maquina', 'fisico')
                 if k not in modulos_data]
    reg['faltantes_actuales'] = faltantes
    if reg.get('faltantes'):
        try:
            reg['faltantes_lista'] = json.loads(reg['faltantes'])
        except Exception:
            reg['faltantes_lista'] = [reg['faltantes']]
    else:
        reg['faltantes_lista'] = faltantes if reg['estado'] == 'INCOMPLETO' else []
    reg['modulos_guardados'] = len(modulos_data)
    reg['completo'] = len(faltantes) == 0
    return reg


def get_registro(registro_id):
    reconciliar_estados()
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        return _leer_registro_con(cur, registro_id)
    finally:
        cur.close()
        conn.close()


def get_registro_activo():
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("SELECT id FROM clasificacion_registro WHERE estado = 'ACTIVO' LIMIT 1")
        fila = cur.fetchone()
        if not fila:
            return None
        return _leer_registro_con(cur, fila['id'])
    finally:
        cur.close()
        conn.close()


def listar_registros(limite=100):
    reconciliar_estados()
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT id FROM clasificacion_registro ORDER BY fecha DESC, id DESC LIMIT %s",
            (limite,),
        )
        ids = [r['id'] for r in cur.fetchall()]
        return [_leer_registro_con(cur, rid) for rid in ids]
    finally:
        cur.close()
        conn.close()


def contar_registros():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM clasificacion_registro")
        return int(cur.fetchone()[0])
    finally:
        cur.close()
        conn.close()


def listar_historial_resumen(limite=100):
    """Filas ligeras del historial para render/polling sin leer 4 tablas por registro."""
    reconciliar_estados()
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT r.id, r.fecha, r.lote, r.estado, r.faltantes,
                   r.motivo_anulacion, r.responsable_nombre,
                   COALESCE(p.total, 0) AS pre_total,
                   COALESCE(m.total_producido, 0) AS maquina_total,
                   row_to_json(f) AS fisico_row,
                   (p.id IS NOT NULL) AS has_pre,
                   (po.id IS NOT NULL) AS has_post,
                   (m.id IS NOT NULL) AS has_maquina,
                   (f.id IS NOT NULL) AS has_fisico
            FROM clasificacion_registro r
            LEFT JOIN clasificacion_pre p ON p.registro_id = r.id
            LEFT JOIN clasificacion_post po ON po.registro_id = r.id
            LEFT JOIN clasificacion_maquina m ON m.registro_id = r.id
            LEFT JOIN clasificacion_fisico f ON f.registro_id = r.id
            ORDER BY r.fecha DESC, r.id DESC
            LIMIT %s
            """,
            (limite,),
        )
        filas = []
        for row in cur.fetchall():
            fisico = row.get('fisico_row') or None
            fisico_total = int(calcular_fisico(fisico)['total_real']) if fisico else 0
            pre_total = int(row['pre_total'] or 0)
            maquina_total = int(row['maquina_total'] or 0)
            total_producido = pre_total + maquina_total
            faltantes_lista = []
            if row['estado'] == 'INCOMPLETO':
                if row.get('faltantes'):
                    try:
                        faltantes_lista = json.loads(row['faltantes'])
                    except Exception:
                        faltantes_lista = [row['faltantes']]
                else:
                    faltantes_lista = [
                        MODULOS[k]['label'] for k in ('pre', 'post', 'maquina', 'fisico')
                        if not row['has_' + k]
                    ]
            filas.append({
                'id': row['id'],
                'fecha': row['fecha'],
                'lote': row['lote'],
                'estado': row['estado'],
                'modulos_guardados': sum(
                    1 for k in ('pre', 'post', 'maquina', 'fisico')
                    if row['has_' + k]
                ),
                'total_producido': total_producido,
                'total_huevo_fisico': fisico_total,
                'diferenciavsreal': total_producido - fisico_total,
                'faltantes_lista': faltantes_lista,
                'motivo_anulacion': row['motivo_anulacion'],
                'responsable_nombre': row['responsable_nombre'],
            })
        return filas
    finally:
        cur.close()
        conn.close()


def _json_clean(valor):
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {k: _json_clean(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_json_clean(v) for v in valor]
    return valor


def snapshot_activo(rol):
    """Copia del Registro principal activo y sus modulos para respaldo offline."""
    activo = get_registro_activo()
    if not activo:
        return {'activo_id': 0, 'registro': None, 'modulos': {}}
    modulos_rol = modulos_de_rol(rol) if rol in ROLES_OPERADORES else list(MODULOS.keys())
    salida_mods = {}
    for mod in modulos_rol:
        md = activo['modulos_data'].get(mod)
        if not md:
            continue
        limpio = {k: v for k, v in md.items() if k != 'foto_panel'}
        salida_mods[mod] = {
            'guardado': True,
            'guardado_por': md.get('guardado_por_nombre') or '',
            'guardado_en': _json_clean(md.get('guardado_en')),
            'datos': _json_clean(limpio),
        }
    fecha = activo.get('fecha')
    return {
        'activo_id': activo['id'],
        'registro': {
            'id': activo['id'],
            'lote': activo['lote'],
            'fecha': _json_clean(fecha),
            'fecha_texto': fecha.strftime('%d/%m/%Y %I:%M %p') if fecha else '',
            'estado': activo['estado'],
        },
        'modulos': salida_mods,
        'sincronizado_en': datetime.now().isoformat(timespec='seconds'),
    }


def guardar_modulo_offline(usuario, modulo, registro_id, datos, id_cliente,
                           foto_panel=None):
    """Sincroniza una captura realizada sin conexion.

    Reglas:
    - Solo operarios; el modulo debe pertenecer a su rol.
    - Idempotente por id_cliente (no duplica si se reintenta).
    - Solo se acepta si el Registro principal sigue ACTIVO y el modulo no ha
      sido guardado. Si cambio algo, lanza ConflictoOffline para revision.
    """
    rol = usuario.get('rol')
    if rol not in ROLES_OPERADORES:
        raise PermisoError('Solo los operarios pueden sincronizar capturas offline.')
    if modulo not in MODULOS_POR_ROL.get(rol, []):
        raise PermisoError('El modulo no corresponde al rol del operario.')
    id_cliente = (id_cliente or '').strip()
    if not id_cliente:
        raise ValidacionError('Falta el identificador de la captura offline.')
    try:
        rid = int(registro_id)
    except (TypeError, ValueError):
        raise ValidacionError('Registro principal no valido en la captura offline.')
    limpio = _validar_datos_modulo(modulo, datos or {})
    foto_panel = (foto_panel or '').strip() or None

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT registro_id, modulo FROM clasificacion_offline_sync WHERE id_cliente = %s",
            (id_cliente,),
        )
        previo = cur.fetchone()
        if previo:
            return {'registro_id': previo['registro_id'], 'modulo': previo['modulo'],
                    'duplicado': True}

        cur.execute("SELECT * FROM clasificacion_registro WHERE id = %s FOR UPDATE", (rid,))
        reg = cur.fetchone()
        # Otra peticion con el mismo id_cliente pudo haber terminado mientras
        # esta esperaba el bloqueo: se responde como duplicado, no como conflicto.
        cur.execute(
            "SELECT registro_id, modulo FROM clasificacion_offline_sync WHERE id_cliente = %s",
            (id_cliente,),
        )
        previo = cur.fetchone()
        if previo:
            conn.rollback()
            return {'registro_id': previo['registro_id'], 'modulo': previo['modulo'],
                    'duplicado': True}
        if not reg:
            raise ConflictoOffline('El Registro principal ya no existe en el servidor.')
        if reg['estado'] == 'ANULADO':
            raise ConflictoOffline('El Registro principal fue anulado mientras el dispositivo estaba sin conexión.')
        if reg['estado'] != 'ACTIVO':
            raise ConflictoOffline(
                'El Registro principal ya fue cerrado (estado ' + str(reg['estado'])
                + ') mientras el dispositivo estaba sin conexión.'
            )
        tabla = MODULOS[modulo]['tabla']
        cur.execute(f"SELECT 1 FROM {tabla} WHERE registro_id = %s FOR UPDATE", (rid,))
        if cur.fetchone():
            raise ConflictoOffline(
                'El módulo ' + MODULOS[modulo]['label'] + ' ya fue guardado por otro dispositivo o usuario.'
            )

        _insert_modulo_con(cur, modulo, rid, limpio, usuario, foto_panel)
        cur.execute(
            """
            INSERT INTO clasificacion_offline_sync
                (id_cliente, registro_id, modulo, usuario_id, usuario_nombre)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (id_cliente, rid, modulo, usuario.get('id'), usuario.get('nombre')),
        )
        _auditar_con(
            cur, rid, tabla, 'GUARDAR_MODULO_OFFLINE',
            'Captura sincronizada desde modo sin conexión. id_cliente=' + id_cliente,
            usuario,
        )
        conn.commit()
        return {'registro_id': rid, 'modulo': modulo, 'duplicado': False}
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        cur.execute(
            "SELECT registro_id, modulo FROM clasificacion_offline_sync WHERE id_cliente = %s",
            (id_cliente,),
        )
        previo = cur.fetchone()
        if previo:
            return {'registro_id': previo['registro_id'], 'modulo': previo['modulo'],
                    'duplicado': True}
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def listar_auditoria(registro_id, limite=50):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT * FROM clasificacion_auditoria
            WHERE registro_id = %s ORDER BY creado_en DESC, id DESC LIMIT %s
            """,
            (registro_id, limite),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Registro principal
# ---------------------------------------------------------------------------

def _comprobar_rol_creador(usuario):
    if usuario.get('rol') not in (ROL_SUPERVISOR, ROL_LIDER, ROL_SUPERADMIN):
        raise PermisoError(
            'Solo el Supervisor, el Líder de Clasificación o el Superadmin '
            'pueden crear el Registro principal.'
        )


def crear_registro_principal(usuario, id_lote, fecha_txt, observaciones, firma,
                             contingencia=False):
    _comprobar_rol_creador(usuario)
    texto_lote = (id_lote or '').strip()
    if not texto_lote:
        raise ValidacionError('Seleccione el lote.')
    try:
        id_lote_int = int(texto_lote)
    except ValueError:
        raise ValidacionError('El lote seleccionado no es válido.')

    fecha = _parse_fecha(fecha_txt) or datetime.now().replace(microsecond=0)
    fecha_dia = fecha.date()
    observaciones = (observaciones or '').strip() or None
    firma = (firma or '').strip() or None
    if firma and not firma.startswith('data:image/'):
        raise ValidacionError('La firma del responsable no es válida.')

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT c.id, c.lote, e.nombre AS empresa, c.levante_externo, c.estado_manual,
                   (SELECT b.fecha_fin_sem
                      FROM bd_vargas b
                     WHERE b.id_lote = c.id AND b.sem_prod = 82
                     ORDER BY b.id_sem_prod DESC
                     LIMIT 1) AS fecha_sem82
              FROM cabecera_lotes c
              LEFT JOIN empresas e ON e.id = c.empresa_id
             WHERE c.id = %s
            """,
            (id_lote_int,),
        )
        fila_lote = cur.fetchone()
        if not fila_lote:
            raise ValidacionError('El lote seleccionado no existe en gestión de lotes.')
        lote_nombre = fila_lote['lote']
        estado_lote = clasificar_lote(
            fila_lote['empresa'], fila_lote['levante_externo'],
            fila_lote['fecha_sem82'], fila_lote['estado_manual'],
        )
        empresa_lote = (fila_lote['empresa'] or '').strip().upper()
        if estado_lote != 'ACTIVO' or empresa_lote != SAN_MARTIN:
            raise ValidacionError(
                f'El lote {lote_nombre} no está disponible: solo se pueden iniciar '
                'registros de clasificación con lotes activos de la empresa SAN MARTIN.'
            )

        cur.execute("SELECT * FROM clasificacion_registro WHERE estado = 'ACTIVO' FOR UPDATE")
        activo = cur.fetchone()
        if activo:
            faltan = _faltantes_con(cur, activo['id'])
            if faltan:
                if not contingencia:
                    raise ValidacionError(
                        'No se puede crear un nuevo Registro principal: faltan datos en '
                        + ', '.join(faltan)
                        + '. Debe terminar los 4 puestos o usar la contingencia del Supervisor o Superadmin.'
                    )
                if usuario.get('rol') not in (ROL_SUPERVISOR, ROL_SUPERADMIN):
                    raise PermisoError(
                        'Solo el Supervisor o el Superadmin pueden usar la contingencia.'
                    )
                cur.execute(
                    """
                    UPDATE clasificacion_registro
                    SET estado = 'INCOMPLETO', faltantes = %s,
                        cerrado_en = NOW(), cerrado_por_id = %s, cerrado_por_nombre = %s
                    WHERE id = %s
                    """,
                    (
                        json.dumps(faltan, ensure_ascii=False),
                        usuario.get('id'), usuario.get('nombre'), activo['id'],
                    ),
                )
                _auditar_con(
                    cur, activo['id'], 'clasificacion_registro', 'CONTINGENCIA',
                    'Cerrado como INCOMPLETO. Módulos faltantes: ' + ', '.join(faltan),
                    usuario,
                )
            else:
                cur.execute(
                    """
                    UPDATE clasificacion_registro
                    SET estado = 'COMPLETO',
                        cerrado_en = NOW(), cerrado_por_id = %s, cerrado_por_nombre = %s
                    WHERE id = %s
                    """,
                    (usuario.get('id'), usuario.get('nombre'), activo['id']),
                )
                _auditar_con(
                    cur, activo['id'], 'clasificacion_registro', 'CIERRE',
                    'Los 4 puestos están completos. Se crea un nuevo Registro principal.',
                    usuario,
                )

        cur.execute(
            """
            INSERT INTO clasificacion_registro
                (fecha, fecha_dia, id_lote, lote, observaciones,
                 responsable_nombre, responsable_firma, responsable_bloqueado,
                 estado, creado_por_id, creado_por_nombre,
                 actualizado_por_id, actualizado_por_nombre)
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, 'ACTIVO', %s, %s, %s, %s)
            RETURNING id
            """,
            (
                fecha, fecha_dia, id_lote_int, lote_nombre, observaciones,
                usuario.get('nombre'), firma,
                usuario.get('id'), usuario.get('nombre'),
                usuario.get('id'), usuario.get('nombre'),
            ),
        )
        nuevo_id = cur.fetchone()['id']
        _auditar_con(
            cur, nuevo_id, 'clasificacion_registro', 'CREAR',
            f'Registro principal creado. Lote {lote_nombre} · fecha {fecha:%Y-%m-%d %H:%M}.',
            usuario,
        )
        conn.commit()
        return nuevo_id
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValidacionError(
            'Ya existe un Registro principal para ese lote en esa fecha. '
            'Revise el registro existente o elija otro lote/fecha.'
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def puede_editar_principal(usuario, registro):
    rol = usuario.get('rol')
    if registro['estado'] == 'ANULADO':
        return False
    if rol == ROL_SUPERADMIN:
        return True
    if rol in (ROL_SUPERVISOR, ROL_LIDER):
        return registro['estado'] == 'ACTIVO'
    return False


def _puede_editar_principal(usuario, registro):
    return puede_editar_principal(usuario, registro)


def actualizar_principal(usuario, registro_id, fecha_txt, observaciones, firma):
    registro = get_registro(registro_id)
    if not registro:
        raise ValidacionError('El Registro principal no existe.')
    if not _puede_editar_principal(usuario, registro):
        raise PermisoError(
            'No puedes editar este Registro principal: ya fue cerrado/anulado o tu rol no lo permite.'
        )
    fecha = _parse_fecha(fecha_txt, obligatoria=True)
    fecha_dia = fecha.date()
    observaciones = (observaciones or '').strip() or None
    firma = (firma or '').strip() or None
    if firma and not firma.startswith('data:image/'):
        raise ValidacionError('La firma del responsable no es válida.')

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sets = [
            'fecha = %s', 'fecha_dia = %s', 'observaciones = %s',
            'responsable_bloqueado = TRUE',
            'actualizado_por_id = %s', 'actualizado_por_nombre = %s',
            'actualizado_en = NOW()',
        ]
        params = [fecha, fecha_dia, observaciones, usuario.get('id'), usuario.get('nombre')]
        if firma:
            sets += ['responsable_firma = %s', 'responsable_nombre = %s']
            params += [firma, usuario.get('nombre')]
        params.append(registro_id)
        cur.execute(
            "UPDATE clasificacion_registro SET " + ', '.join(sets) + " WHERE id = %s",
            params,
        )
        _auditar_con(
            cur, registro_id, 'clasificacion_registro', 'EDITAR_PRINCIPAL',
            'Se editó el Registro principal (fecha/observaciones'
            + ('/firma' if firma else '') + ').',
            usuario,
        )
        conn.commit()
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValidacionError(
            'Ya existe otro Registro principal para ese lote en esa fecha.'
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def desbloquear_responsable(usuario, registro_id):
    if usuario.get('rol') not in (ROL_SUPERVISOR, ROL_LIDER, ROL_SUPERADMIN):
        raise PermisoError('Solo Supervisor o Líder de Clasificación pueden desbloquear el responsable.')
    registro = get_registro(registro_id)
    if not registro:
        raise ValidacionError('El Registro principal no existe.')
    if registro['estado'] == 'ANULADO':
        raise ValidacionError('No se puede desbloquear el responsable de un registro anulado.')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            UPDATE clasificacion_registro
            SET responsable_bloqueado = FALSE,
                actualizado_por_id = %s, actualizado_por_nombre = %s,
                actualizado_en = NOW()
            WHERE id = %s
            """,
            (usuario.get('id'), usuario.get('nombre'), registro_id),
        )
        _auditar_con(
            cur, registro_id, 'clasificacion_registro', 'DESBLOQUEAR_RESPONSABLE',
            'Se desbloqueó el campo Responsable para edición.', usuario,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Módulos (Pre, Post, Reporte máquina, Total huevo físico)
# ---------------------------------------------------------------------------

def _validar_datos_modulo(modulo, datos):
    datos = datos or {}
    limpio = {}
    if modulo in ('pre', 'post'):
        for campo, etiqueta in (
            ('sucio', 'Sucio'), ('totiado', 'Totiado'),
            ('yema', 'Yema'), ('cascara', 'Cáscara'),
        ):
            limpio[campo] = _parse_entero(datos.get(campo), etiqueta)
        limpio['observaciones'] = (datos.get('observaciones') or '').strip() or None
    elif modulo == 'maquina':
        for campo, etiqueta in (
            ('jumbo', 'Jumbo'), ('extra', 'Extra'), ('aa', 'AA'),
            ('a', 'A'), ('b', 'B'), ('c', 'C'),
        ):
            limpio[campo] = _parse_entero(datos.get(campo), etiqueta)
        limpio['observaciones'] = (datos.get('observaciones') or '').strip() or None
    elif modulo == 'fisico':
        for cat in CATEGORIAS:
            for campo, etiqueta in (
                ('carros', 'carros'), ('pilas', 'pilas'),
                ('cubetas', 'cubetas'), ('sobrante', 'sobrante'),
            ):
                limpio[f'{cat}_{campo}'] = _parse_entero(
                    datos.get(f'{cat}_{campo}'),
                    f'{etiqueta} {CATEGORIA_LABEL[cat]}',
                )
    else:
        raise ValidacionError('Módulo de clasificación no válido.')
    return limpio


def _insert_modulo_con(cur, modulo, registro_id, limpio, usuario, foto_panel=None):
    info = MODULOS[modulo]
    tabla = info['tabla']
    if modulo in ('pre', 'post'):
        cur.execute(
            f"""
            INSERT INTO {tabla}
                (registro_id, sucio, totiado, yema, cascara, observaciones,
                 guardado_por_id, guardado_por_nombre)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                registro_id, limpio['sucio'], limpio['totiado'], limpio['yema'],
                limpio['cascara'], limpio['observaciones'],
                usuario.get('id'), usuario.get('nombre'),
            ),
        )
    elif modulo == 'maquina':
        cur.execute(
            """
            INSERT INTO clasificacion_maquina
                (registro_id, jumbo, extra, aa, a, b, c, foto_panel, observaciones,
                 guardado_por_id, guardado_por_nombre)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                registro_id, limpio['jumbo'], limpio['extra'], limpio['aa'],
                limpio['a'], limpio['b'], limpio['c'], foto_panel,
                limpio['observaciones'], usuario.get('id'), usuario.get('nombre'),
            ),
        )
    elif modulo == 'fisico':
        cols = ['registro_id'] + [f'{c}_{k}' for c in CATEGORIAS
                                 for k in ('carros', 'pilas', 'cubetas', 'sobrante')] + \
               ['guardado_por_id', 'guardado_por_nombre']
        vals = [registro_id] + [limpio[c] for c in cols[1:-2]] + \
               [usuario.get('id'), usuario.get('nombre')]
        marks = ', '.join(['%s'] * len(cols))
        cur.execute(
            f"INSERT INTO {tabla} ({', '.join(cols)}) VALUES ({marks}) RETURNING id",
            vals,
        )
    return cur.fetchone()['id']


def _update_modulo_con(cur, modulo, fila_id, limpio, usuario, foto_panel=None):
    info = MODULOS[modulo]
    tabla = info['tabla']
    sets = []
    params = []
    if modulo in ('pre', 'post'):
        sets += ['sucio = %s', 'totiado = %s', 'yema = %s', 'cascara = %s',
                 'observaciones = %s']
        params += [limpio['sucio'], limpio['totiado'], limpio['yema'],
                   limpio['cascara'], limpio['observaciones']]
    elif modulo == 'maquina':
        sets += ['jumbo = %s', 'extra = %s', 'aa = %s', 'a = %s', 'b = %s', 'c = %s',
                 'observaciones = %s']
        params += [limpio['jumbo'], limpio['extra'], limpio['aa'], limpio['a'],
                   limpio['b'], limpio['c'], limpio['observaciones']]
        if foto_panel:
            sets.append('foto_panel = %s')
            params.append(foto_panel)
    elif modulo == 'fisico':
        for cat in CATEGORIAS:
            for campo in ('carros', 'pilas', 'cubetas', 'sobrante'):
                sets.append(f'{cat}_{campo} = %s')
                params.append(limpio[f'{cat}_{campo}'])
    sets += [
        'actualizado_por_id = %s', 'actualizado_por_nombre = %s',
        'actualizado_en = NOW()',
    ]
    params += [usuario.get('id'), usuario.get('nombre'), fila_id]
    cur.execute(
        f"UPDATE {tabla} SET " + ', '.join(sets) + " WHERE id = %s",
        params,
    )


def guardar_modulo(usuario, modulo, registro_id, datos, foto_panel=None):
    """Guarda o edita un módulo según las reglas de rol."""
    if modulo not in MODULOS:
        raise ValidacionError('Módulo de clasificación no válido.')
    rol = usuario.get('rol')
    if not rol_pertenece(rol):
        raise PermisoError('No tienes permisos para este módulo.')

    limpio = _validar_datos_modulo(modulo, datos)
    foto_panel = (foto_panel or '').strip() or None

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        if rol in ROLES_OPERADORES:
            if modulo not in MODULOS_POR_ROL.get(rol, []):
                raise PermisoError('Tu usuario solo puede diligenciar los módulos asignados a su rol.')
            cur.execute(
                "SELECT * FROM clasificacion_registro WHERE estado = 'ACTIVO' LIMIT 1 FOR UPDATE"
            )
            reg = cur.fetchone()
            if not reg:
                raise ValidacionError(
                    'No hay ningún lote activo. Espere a que el Supervisor o el Líder cree el Registro principal.'
                )
            registro_id = reg['id']
            registro_estado = reg['estado']
        else:
            try:
                rid = int(registro_id)
            except (TypeError, ValueError):
                raise ValidacionError('No se indicó el Registro principal.')
            cur.execute(
                "SELECT * FROM clasificacion_registro WHERE id = %s FOR UPDATE", (rid,)
            )
            reg = cur.fetchone()
            if not reg:
                raise ValidacionError('El Registro principal no existe.')
            if reg['estado'] == 'ANULADO':
                raise ValidacionError('No se puede editar un registro anulado.')
            if rol != ROL_SUPERADMIN and reg['estado'] != 'ACTIVO':
                raise PermisoError(
                    'El registro ya fue cerrado. Solo el Superadmin puede editarlo.'
                )
            registro_id = reg['id']
            registro_estado = reg['estado']

        tabla = MODULOS[modulo]['tabla']
        cur.execute(f"SELECT * FROM {tabla} WHERE registro_id = %s FOR UPDATE", (registro_id,))
        existente = cur.fetchone()

        if existente:
            if rol != ROL_SUPERADMIN:
                raise PermisoError(
                    'Este módulo ya fue guardado. Solo el Superadmin puede editarlo.'
                )
            _update_modulo_con(cur, modulo, existente['id'], limpio, usuario, foto_panel)
            _auditar_con(
                cur, registro_id, tabla, 'EDITAR_MODULO',
                f'Superadmin editó el módulo {MODULOS[modulo]["label"]} ya guardado. '
                f'Valores nuevos: {json.dumps(limpio, ensure_ascii=False)}',
                usuario,
            )
            accion = 'editado'
        else:
            _insert_modulo_con(cur, modulo, registro_id, limpio, usuario, foto_panel)
            _auditar_con(
                cur, registro_id, tabla, 'GUARDAR_MODULO',
                f'Se guardó el módulo {MODULOS[modulo]["label"]}.',
                usuario,
            )
            accion = 'guardado'

        # Si el registro está activo y este era el último módulo faltante,
        # se mantiene ACTIVO hasta que se cree el siguiente registro; el
        # carácter de "completo" se calcula en lectura.
        # Si es un registro cerrado (Superadmin agregó un módulo faltante),
        # se actualiza su estado/faltantes en la misma transacción.
        cambio_estado = _recalcular_estado_con(cur, registro_id, usuario)
        if cambio_estado and cambio_estado.get('nuevo'):
            registro_estado = cambio_estado['nuevo']
        conn.commit()
        return {'registro_id': registro_id, 'modulo': modulo, 'accion': accion,
                'estado_registro': registro_estado}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Anular / eliminar (Líder de Clasificación)
# ---------------------------------------------------------------------------

def anular_registro(usuario, registro_id, motivo):
    if usuario.get('rol') != ROL_LIDER:
        raise PermisoError('Solo el Líder de Clasificación puede anular registros.')
    motivo = (motivo or '').strip()
    if not motivo:
        raise ValidacionError('Debes indicar el motivo de la anulación.')
    registro = get_registro(registro_id)
    if not registro:
        raise ValidacionError('El Registro principal no existe.')
    if registro['estado'] == 'ANULADO':
        raise ValidacionError('El registro ya está anulado.')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            UPDATE clasificacion_registro
            SET estado = 'ANULADO', motivo_anulacion = %s,
                anulado_por_id = %s, anulado_por_nombre = %s, anulado_en = NOW(),
                actualizado_por_id = %s, actualizado_por_nombre = %s,
                actualizado_en = NOW()
            WHERE id = %s
            """,
            (
                motivo, usuario.get('id'), usuario.get('nombre'),
                usuario.get('id'), usuario.get('nombre'), registro_id,
            ),
        )
        _auditar_con(
            cur, registro_id, 'clasificacion_registro', 'ANULAR',
            f'Registro anulado. Motivo: {motivo}', usuario,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_registro(usuario, registro_id):
    if usuario.get('rol') not in (ROL_LIDER, ROL_SUPERADMIN):
        raise PermisoError(
            'Solo el Líder de Clasificación o el Superadmin pueden eliminar registros.'
        )
    registro = get_registro(registro_id)
    if not registro:
        raise ValidacionError('El Registro principal no existe.')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM clasificacion_registro WHERE id = %s", (registro_id,))
        _auditar_con(
            cur, registro_id, 'clasificacion_registro', 'ELIMINAR',
            f'Registro eliminado definitivamente. Lote {registro["lote"]} · '
            f'fecha {registro["fecha"]:%Y-%m-%d %H:%M} · estado {registro["estado"]}.',
            usuario,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
