# models/digestivo/model.py
"""Consultas SQL de la evaluacion de sistema digestivo."""
import contextvars
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import psycopg2
import psycopg2.extras

from models.base import get_db_connection
from models.catalogos_comunes import (
    mensaje_duplicado, mensaje_registro_en_uso, normalizar_detalle_catalogo,
    normalizar_nombre_catalogo, validar_nombre_disponible,
)

# Conexion de lectura compartida solo dentro del modulo digestivo.
_CONEXION_LECTURA = contextvars.ContextVar(
    'digestivo_conexion_lectura', default=None)


@contextmanager
def conexion_lectura_digestivo():
    """Una sola conexion del pool por bloque de lectura digestivo.

    Si el bloque ya esta activo (por ejemplo una vista que llama a un
    servicio), se reutiliza la conexion existente sin cerrarla. Las
    operaciones de escritura no usan esta conexion.
    """
    actual = _CONEXION_LECTURA.get()
    if actual is not None:
        yield actual
        return
    conn = get_db_connection()
    token = _CONEXION_LECTURA.set(conn)
    try:
        yield conn
    finally:
        _CONEXION_LECTURA.reset(token)
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


@contextmanager
def _cursor_lectura(real_dict=False):
    """Cursor de lectura; usa la conexion compartida si hay un bloque activo.

    Fuera de un bloque abre y cierra su propia conexion como antes.
    """
    conn_actual = _CONEXION_LECTURA.get()
    propia = conn_actual is None
    conn = get_db_connection() if propia else conn_actual
    try:
        if real_dict:
            cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        else:
            cur = conn.cursor()
    except Exception:
        if propia:
            try:
                conn.close()
            except Exception:
                pass
        raise
    try:
        yield cur
    finally:
        try:
            cur.close()
        except Exception:
            pass
        if propia:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass


def _estado(fila):
    """Estado del lote con la misma regla que la vista /lotes."""
    from models.lotes.clasificacion import clasificar_lote

    return clasificar_lote(
        fila.get('empresa'),
        fila.get('levante_externo'),
        fila.get('fecha_sem82'),
        fila.get('estado_manual'),
    )


def listar_lotes(semana, incluir_peso=False):
    """Todos los lotes con la misma informacion que la vista /lotes.

    Se resuelven cabecera, empresa, semana 82, evaluacion activa/anulada y
    peso opcional en una sola consulta CTE equivalente.
    """
    from models.lotes.clasificacion import clasificar_lote

    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            WITH sem82 AS (
                SELECT DISTINCT ON (id_lote) id_lote, fecha_fin_sem
                FROM bd_vargas
                WHERE sem_prod = 82
                ORDER BY id_lote, id_sem_prod DESC
            ),
            eval_activa AS (
                SELECT id_lote, id AS id_evaluacion
                FROM digestivo_evaluaciones
                WHERE semana = %s AND eliminado_en IS NULL
            ),
            eval_anulada AS (
                SELECT DISTINCT id_lote
                FROM digestivo_evaluaciones
                WHERE semana = %s AND eliminado_en IS NOT NULL
            ),
            pesos AS (
                SELECT DISTINCT ON (id_lote)
                       id_lote,
                       COALESCE(NULLIF(peso_real, 0), peso_tab) AS peso,
                       CASE WHEN NULLIF(peso_real, 0) IS NOT NULL
                            THEN 'real' ELSE 'tabla' END AS origen,
                       fecha_fin_sem AS peso_fecha
                FROM semanal_levante
                WHERE sem = %s
                ORDER BY id_lote, id DESC
            )
            SELECT c.id, c.lote, c.variedad, c.estado_manual,
                   c.fecha_recepcion, c.fecha_encasetamiento,
                   c.empresa_id, c.levante_externo, c.marca_galpon,
                   c.no_aves_encasetadas, c.no_pollitas_recibidas,
                   ent.nombre AS empresa_nombre,
                   sem.fecha_fin_sem AS fecha_sem82,
                   ea.id_evaluacion,
                   (an.id_lote IS NOT NULL) AS tiene_evaluacion_anulada,
                   (p.id_lote IS NOT NULL) AS tiene_fila_peso,
                   p.peso, p.origen AS peso_origen, p.peso_fecha
            FROM cabecera_lotes c
            LEFT JOIN empresas ent ON ent.id = c.empresa_id
            LEFT JOIN sem82 sem ON sem.id_lote = c.id
            LEFT JOIN eval_activa ea ON ea.id_lote = c.id
            LEFT JOIN eval_anulada an ON an.id_lote = c.id
            LEFT JOIN pesos p ON p.id_lote = c.id
            ORDER BY c.id DESC
        """, (semana, semana, semana))
        filas = [dict(fila) for fila in cur.fetchall()]

    salida = []
    for datos in filas:
        estado = clasificar_lote(
            datos.get('empresa_nombre'),
            datos.get('levante_externo'),
            datos.get('fecha_sem82'),
            datos.get('estado_manual'),
        )
        fila = {
            'id': datos.get('id'),
            'lote': datos.get('lote'),
            'variedad': datos.get('variedad'),
            'estado_manual': datos.get('estado_manual'),
            'fecha_recepcion': datos.get('fecha_recepcion'),
            'fecha_encasetamiento': datos.get('fecha_encasetamiento'),
            'empresa_id': datos.get('empresa_id'),
            'levante_externo': datos.get('levante_externo'),
            'marca_galpon': datos.get('marca_galpon'),
            'no_aves_encasetadas': datos.get('no_aves_encasetadas'),
            'no_pollitas_recibidas': datos.get('no_pollitas_recibidas'),
            'estado': estado or 'ACTIVO',
            'tiene_sem82': bool(datos.get('fecha_sem82')),
            'empresa_nombre': datos.get('empresa_nombre'),
            'id_evaluacion': datos.get('id_evaluacion'),
            'tiene_evaluacion_anulada': bool(datos.get('tiene_evaluacion_anulada')),
        }
        if incluir_peso:
            if datos.get('tiene_fila_peso'):
                valor = datos.get('peso')
                fila['peso'] = float(valor) if valor is not None else None
                fila['peso_origen'] = datos.get('peso_origen')
                fila['peso_fecha'] = str(datos.get('peso_fecha') or '')
            else:
                fila['peso'] = None
                fila['peso_origen'] = None
                fila['peso_fecha'] = None
        salida.append(fila)
    return salida


def obtener_lote(id_lote):
    """Datos basicos de un lote."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT c.id, c.lote, c.variedad, c.estado_manual,
                   c.fecha_recepcion, c.fecha_encasetamiento, c.levante_externo,
                   ent.nombre AS empresa,
                   (
                       SELECT b.fecha_fin_sem
                         FROM bd_vargas b
                        WHERE b.id_lote = c.id AND b.sem_prod = 82
                        ORDER BY b.id_sem_prod DESC
                        LIMIT 1
                   ) AS fecha_sem82
            FROM cabecera_lotes c
            LEFT JOIN empresas ent ON ent.id = c.empresa_id
            WHERE c.id = %s
        """, (id_lote,))
        fila = cur.fetchone()
    if not fila:
        return None
    fila = dict(fila)
    fila['estado'] = _estado(fila)
    return fila


def obtener_peso(id_lote, semana):
    """Peso de referencia: peso_real si es valido, con respaldo en peso_tab."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT COALESCE(NULLIF(peso_real, 0), peso_tab) AS peso,
                   CASE WHEN NULLIF(peso_real, 0) IS NOT NULL THEN 'real' ELSE 'tabla' END AS origen,
                   fecha_fin_sem
            FROM semanal_levante
            WHERE id_lote = %s AND sem = %s
            ORDER BY id DESC
            LIMIT 1
        """, (id_lote, semana))
        fila = cur.fetchone()
    return dict(fila) if fila else None


def buscar_evaluacion_activa(id_lote, semana, excluir_id=None):
    """Id de la evaluacion activa del lote en la semana, si existe."""
    with _cursor_lectura() as cur:
        sql = """
            SELECT id FROM digestivo_evaluaciones
            WHERE id_lote = %s AND semana = %s AND eliminado_en IS NULL
        """
        params = [id_lote, semana]
        if excluir_id is not None:
            sql += " AND id <> %s"
            params.append(excluir_id)
        sql += " LIMIT 1"
        cur.execute(sql, params)
        fila = cur.fetchone()
    return fila[0] if fila else None


def tiene_evaluacion_anulada(id_lote, semana):
    """Indica si el lote tiene al menos una evaluacion anulada en la semana."""
    with _cursor_lectura() as cur:
        cur.execute("""
            SELECT 1 FROM digestivo_evaluaciones
            WHERE id_lote = %s AND semana = %s AND eliminado_en IS NOT NULL
            LIMIT 1
        """, (id_lote, semana))
        return cur.fetchone() is not None


def obtener_evaluacion_por_cliente(id_cliente):
    """Id de una evaluacion creada desde la misma tablet (idempotencia)."""
    if not id_cliente:
        return None
    with _cursor_lectura() as cur:
        cur.execute(
            "SELECT id FROM digestivo_evaluaciones WHERE id_cliente = %s",
            (id_cliente,),
        )
        fila = cur.fetchone()
    return fila[0] if fila else None


def pesos_por_lote(semana):
    """Peso de referencia por lote para cachear el formulario offline."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT DISTINCT ON (id_lote)
                   id_lote,
                   COALESCE(NULLIF(peso_real, 0), peso_tab) AS peso,
                   CASE WHEN NULLIF(peso_real, 0) IS NOT NULL
                        THEN 'real' ELSE 'tabla' END AS origen,
                   fecha_fin_sem
            FROM semanal_levante
            WHERE sem = %s
            ORDER BY id_lote, id DESC
        """, (semana,))
        filas = cur.fetchall()
    return {
        fila['id_lote']: {
            'peso': fila['peso'],
            'origen': fila['origen'],
            'fecha': str(fila['fecha_fin_sem'] or ''),
        }
        for fila in filas
    }


def foto_por_orden(id_ave, item, orden):
    """Foto activa de un ave/ítem/orden (idempotencia de sincronización)."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT id, id_ave, item, orden, nombre_original
            FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND orden = %s
              AND eliminado_en IS NULL
        """, (id_ave, item, orden))
        fila = cur.fetchone()
    return dict(fila) if fila else None


def catalogo_cuidadores(incluir_inactivos=False):
    """Catalogo de cuidadores de aves para el formulario digestivo."""
    filtro = '' if incluir_inactivos else 'WHERE activo'
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute(f"""
            SELECT id, nombre, galpon, activo
            FROM cuidador_aves
            {filtro}
            ORDER BY activo DESC, nombre
        """)
        return [dict(f) for f in cur.fetchall()]


def catalogo_responsables(incluir_inactivos=False):
    """Catalogo de responsables de evaluacion (tabla compartida)."""
    filtro = '' if incluir_inactivos else 'WHERE activo'
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute(f"""
            SELECT id, nombre, cargo, activo
            FROM catalogo_responsables
            {filtro}
            ORDER BY activo DESC, nombre
        """)
        return [dict(f) for f in cur.fetchall()]


def catalogo_quien_diligencia(incluir_inactivos=False):
    """Catalogo reutilizable de quienes diligencian la evaluacion."""
    filtro = '' if incluir_inactivos else 'WHERE activo'
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute(f"""
            SELECT id, nombre, activo
            FROM catalogo_quien_diligencia
            {filtro}
            ORDER BY activo DESC, nombre
        """)
        return [dict(f) for f in cur.fetchall()]


def catalogos_compartidos(incluir_inactivos=False):
    """Devuelve los 3 catalogos compartidos en una sola conexion y consulta."""
    filtro = '' if incluir_inactivos else 'WHERE activo'
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute(f"""
            SELECT
                COALESCE((
                    SELECT json_agg(json_build_object(
                        'id', id, 'nombre', nombre,
                        'galpon', galpon, 'activo', activo
                    ) ORDER BY activo DESC, nombre)
                    FROM cuidador_aves
                    {filtro}
                ), '[]'::json) AS cuidadores,
                COALESCE((
                    SELECT json_agg(json_build_object(
                        'id', id, 'nombre', nombre,
                        'cargo', cargo, 'activo', activo
                    ) ORDER BY activo DESC, nombre)
                    FROM catalogo_responsables
                    {filtro}
                ), '[]'::json) AS responsables,
                COALESCE((
                    SELECT json_agg(json_build_object(
                        'id', id, 'nombre', nombre,
                        'activo', activo
                    ) ORDER BY activo DESC, nombre)
                    FROM catalogo_quien_diligencia
                    {filtro}
                ), '[]'::json) AS quienes_diligencia
        """)
        fila = cur.fetchone() or {}
    return {
        'cuidadores': fila.get('cuidadores') or [],
        'responsables': fila.get('responsables') or [],
        'quienes_diligencia': fila.get('quienes_diligencia') or [],
    }


def obtener_nombres_catalogos(id_cuidador, id_responsable, id_quien_diligencia):
    """Resuelve los nombres de los tres catalogos para auditoria/validacion."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT
                (SELECT nombre FROM cuidador_aves WHERE id = %s) AS cuidador,
                (SELECT nombre FROM catalogo_responsables WHERE id = %s) AS responsable,
                (SELECT nombre FROM catalogo_quien_diligencia WHERE id = %s) AS quien_diligencia
        """, (id_cuidador, id_responsable, id_quien_diligencia))
        fila = cur.fetchone()
    return dict(fila) if fila else {}


def crear_cuidador(nombre, galpon=None):
    """Crea un cuidador de aves en el catalogo compartido."""
    nombre = normalizar_nombre_catalogo(nombre)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        validar_nombre_disponible(cur, 'cuidador', nombre)
        cur.execute("""
            INSERT INTO cuidador_aves (nombre, galpon)
            VALUES (%s, %s)
            RETURNING id, nombre, codigo, galpon
        """, (nombre, galpon))
        fila = cur.fetchone()
        conn.commit()
        return {
            'id': fila[0], 'nombre': fila[1],
            'codigo': fila[2], 'galpon': fila[3],
        }
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('cuidador'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def crear_responsable(nombre, cargo=None):
    """Crea un responsable en el catalogo compartido."""
    nombre = normalizar_nombre_catalogo(nombre)
    cargo = normalizar_detalle_catalogo(cargo, 120, 'cargo')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        validar_nombre_disponible(cur, 'responsable', nombre)
        cur.execute("""
            INSERT INTO catalogo_responsables (nombre, cargo)
            VALUES (%s, %s)
            RETURNING id, nombre, cargo
        """, (nombre, cargo))
        fila = cur.fetchone()
        conn.commit()
        return {'id': fila[0], 'nombre': fila[1], 'cargo': fila[2]}
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('responsable'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def crear_quien_diligencia(nombre):
    """Crea una opcion en el catalogo de quien diligencia."""
    nombre = normalizar_nombre_catalogo(nombre)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        validar_nombre_disponible(cur, 'quien_diligencia', nombre)
        cur.execute("""
            INSERT INTO catalogo_quien_diligencia (nombre)
            VALUES (%s)
            RETURNING id, nombre
        """, (nombre,))
        fila = cur.fetchone()
        conn.commit()
        return {'id': fila[0], 'nombre': fila[1]}
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('quien_diligencia'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_cuidador(id_cuidador, nombre, galpon=None):
    """Actualiza nombre y galpon del cuidador seleccionado."""
    nombre = normalizar_nombre_catalogo(nombre)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id FROM cuidador_aves WHERE id = %s FOR UPDATE
        """, (id_cuidador,))
        if not cur.fetchone():
            raise ValueError('El cuidador no existe.')
        validar_nombre_disponible(cur, 'cuidador', nombre, excluir_id=id_cuidador)
        cur.execute("""
            UPDATE cuidador_aves
               SET nombre = %s, galpon = %s
             WHERE id = %s
            RETURNING id, nombre, galpon
        """, (nombre, galpon, id_cuidador))
        fila = cur.fetchone()
        conn.commit()
        return {
            'id': fila[0], 'nombre': fila[1], 'galpon': fila[2],
        }
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('cuidador'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_responsable(id_responsable, nombre, cargo=None):
    """Actualiza nombre y cargo. Propaga el nombre a cabecera_lotes."""
    nombre = normalizar_nombre_catalogo(nombre)
    cargo = normalizar_detalle_catalogo(cargo, 120, 'cargo')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT nombre FROM catalogo_responsables WHERE id = %s FOR UPDATE
        """, (id_responsable,))
        fila_actual = cur.fetchone()
        if not fila_actual:
            raise ValueError('El responsable no existe.')
        anterior = (fila_actual[0] or '').strip()
        validar_nombre_disponible(
            cur, 'responsable', nombre, excluir_id=id_responsable)
        cur.execute("""
            UPDATE catalogo_responsables
               SET nombre = %s, cargo = %s
             WHERE id = %s
            RETURNING id, nombre, cargo
        """, (nombre, cargo, id_responsable))
        fila = cur.fetchone()
        lotes_actualizados = 0
        if anterior and anterior.upper() != nombre.strip().upper():
            cur.execute("""
                UPDATE cabecera_lotes
                   SET responsable_tecnico = %s
                 WHERE UPPER(TRIM(responsable_tecnico)) = UPPER(%s)
            """, (nombre, anterior))
            lotes_actualizados = cur.rowcount
        conn.commit()
        return {
            'id': fila[0], 'nombre': fila[1], 'cargo': fila[2],
            'lotes_actualizados': lotes_actualizados,
        }
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('responsable'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_quien_diligencia(id_registro, nombre):
    """Actualiza el nombre de una opcion de quien diligencia."""
    nombre = normalizar_nombre_catalogo(nombre)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id FROM catalogo_quien_diligencia
            WHERE id = %s FOR UPDATE
        """, (id_registro,))
        if not cur.fetchone():
            raise ValueError('El registro de quién diligencia no existe.')
        validar_nombre_disponible(
            cur, 'quien_diligencia', nombre, excluir_id=id_registro)
        cur.execute("""
            UPDATE catalogo_quien_diligencia
               SET nombre = %s
             WHERE id = %s
            RETURNING id, nombre
        """, (nombre, id_registro))
        fila = cur.fetchone()
        conn.commit()
        return {'id': fila[0], 'nombre': fila[1]}
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError(mensaje_duplicado('quien_diligencia'))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def cambiar_estado_catalogo(tipo, id_registro, activo):
    """Activa o inactiva un registro de los catalogos del modulo."""
    tablas = {
        'cuidador': 'cuidador_aves',
        'responsable': 'catalogo_responsables',
        'quien_diligencia': 'catalogo_quien_diligencia',
    }
    tabla = tablas.get(tipo)
    if not tabla:
        raise ValueError('Tipo de catálogo no válido.')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f'UPDATE {tabla} SET activo = %s WHERE id = %s RETURNING id',
            (bool(activo), id_registro),
        )
        if not cur.fetchone():
            raise ValueError('El registro del catálogo no existe.')
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_catalogo(tipo, id_registro):
    """Elimina un registro de catalogo y cuenta sus usos vigentes."""
    tablas = {
        'cuidador': ('cuidador_aves', 'id_cuidador', 'El cuidador no existe.'),
        'responsable': (
            'catalogo_responsables', 'id_responsable', 'El responsable no existe.'
        ),
        'quien_diligencia': (
            'catalogo_quien_diligencia', 'id_quien_diligencia',
            'El registro de quién diligencia no existe.'
        ),
    }
    datos = tablas.get(tipo)
    if not datos:
        raise ValueError('Tipo de catálogo no válido.')
    tabla, campo, mensaje = datos
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(f'SELECT nombre FROM {tabla} WHERE id = %s', (id_registro,))
        fila = cur.fetchone()
        if not fila:
            raise ValueError(mensaje)
        nombre = fila[0]
        if tipo == 'cuidador':
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM digestivo_evaluaciones
                      WHERE id_cuidador = %s)
                  + (SELECT COUNT(*) FROM necropsia
                      WHERE id_cuidador = %s)
            """, (id_registro, id_registro))
        elif tipo == 'responsable':
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM digestivo_evaluaciones
                      WHERE id_responsable = %s)
                  + (SELECT COUNT(*) FROM necropsia
                      WHERE id_responsable = %s)
            """, (id_registro, id_registro))
        else:
            cur.execute("""
                SELECT COUNT(*) FROM digestivo_evaluaciones
                 WHERE id_quien_diligencia = %s
            """, (id_registro,))
        usos = cur.fetchone()[0]
        if usos > 0:
            raise ValueError(mensaje_registro_en_uso(tipo, usos))
        cur.execute(f'DELETE FROM {tabla} WHERE id = %s', (id_registro,))
        conn.commit()
        return {'nombre': nombre, 'usos': 0}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def insertar_evaluacion(cursor, datos):
    """Inserta la cabecera y devuelve el id generado."""
    cursor.execute("""
        INSERT INTO digestivo_evaluaciones (
            id_lote, lote, semana, fecha, peso_prom_g, peso_prom_origen,
            peso_prom_fecha, n_aves, observaciones, creado_por, es_historico,
            id_cliente, origen, id_cuidador, id_responsable, id_quien_diligencia
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        datos['id_lote'], datos['lote'], datos['semana'], datos['fecha'],
        datos['peso_prom_g'], datos['peso_prom_origen'], datos['peso_prom_fecha'],
        datos['n_aves'], datos['observaciones'], datos['usuario_id'],
        bool(datos.get('es_historico', False)),
        datos.get('id_cliente'),
        datos.get('origen') or 'online',
        datos.get('id_cuidador'),
        datos.get('id_responsable'),
        datos.get('id_quien_diligencia'),
    ))
    return cursor.fetchone()[0]


def insertar_ave(cursor, id_evaluacion, ave):
    """Inserta una medicion de ave y devuelve su id."""
    cursor.execute("""
        INSERT INTO digestivo_aves (
            id_evaluacion, numero_ave, peso_ave_g, longitud_ave_cm,
            longitud_patas_cm, peso_bolsa_g, tamano_bolsa, peso_bazo_g,
            longitud_intestino_cm, peso_molleja_g, indice_bursal,
            porc_molleja, ratio_intestino, observacion, id_cliente
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        id_evaluacion, ave['numero_ave'], ave['peso_ave_g'], ave['longitud_ave_cm'],
        ave['longitud_patas_cm'], ave['peso_bolsa_g'], ave['tamano_bolsa'],
        ave['peso_bazo_g'], ave['longitud_intestino_cm'], ave['peso_molleja_g'],
        ave['indice_bursal'], ave['porc_molleja'], ave['ratio_intestino'],
        ave['observacion'], ave.get('id_cliente'),
    ))
    return cursor.fetchone()[0]


def actualizar_ave(cursor, id_ave, ave):
    """Actualiza una medicion existente."""
    cursor.execute("""
        UPDATE digestivo_aves SET
            peso_ave_g = %s, longitud_ave_cm = %s, longitud_patas_cm = %s,
            peso_bolsa_g = %s, tamano_bolsa = %s, peso_bazo_g = %s,
            longitud_intestino_cm = %s, peso_molleja_g = %s, indice_bursal = %s,
            porc_molleja = %s, ratio_intestino = %s, observacion = %s
        WHERE id = %s
    """, (
        ave['peso_ave_g'], ave['longitud_ave_cm'], ave['longitud_patas_cm'],
        ave['peso_bolsa_g'], ave['tamano_bolsa'], ave['peso_bazo_g'],
        ave['longitud_intestino_cm'], ave['peso_molleja_g'], ave['indice_bursal'],
        ave['porc_molleja'], ave['ratio_intestino'], ave['observacion'], id_ave,
    ))


def anular_aves_sobrantes(cursor, id_evaluacion, numeros_conservados):
    """Marca como eliminadas las aves que ya no forman parte de la evaluacion."""
    if numeros_conservados:
        cursor.execute("""
            UPDATE digestivo_aves SET eliminado_en = now()
            WHERE id_evaluacion = %s AND eliminado_en IS NULL
              AND numero_ave <> ALL(%s)
        """, (id_evaluacion, list(numeros_conservados)))
    else:
        cursor.execute("""
            UPDATE digestivo_aves SET eliminado_en = now()
            WHERE id_evaluacion = %s AND eliminado_en IS NULL
        """, (id_evaluacion,))


def actualizar_cabecera(cursor, id_evaluacion, datos):
    """Actualiza los datos editables de la cabecera."""
    cursor.execute("""
        UPDATE digestivo_evaluaciones SET
            id_lote = %s, lote = %s, semana = %s, fecha = %s,
            peso_prom_g = %s, peso_prom_origen = %s, peso_prom_fecha = %s,
            n_aves = %s, observaciones = %s,
            id_cuidador = %s, id_responsable = %s, id_quien_diligencia = %s,
            editado_por = %s, editado_en = now()
        WHERE id = %s
    """, (
        datos['id_lote'], datos['lote'], datos['semana'], datos['fecha'],
        datos['peso_prom_g'], datos['peso_prom_origen'], datos['peso_prom_fecha'],
        datos['n_aves'], datos['observaciones'],
        datos.get('id_cuidador'), datos.get('id_responsable'),
        datos.get('id_quien_diligencia'),
        datos['usuario_id'], id_evaluacion,
    ))


def anular_evaluacion(cursor, id_evaluacion, usuario_id, motivo):
    """Anulacion logica: libera el par lote/semana."""
    cursor.execute("""
        UPDATE digestivo_evaluaciones SET
            eliminado_en = now(), eliminado_por = %s, eliminado_motivo = %s
        WHERE id = %s AND eliminado_en IS NULL
    """, (usuario_id, motivo, id_evaluacion))
    return cursor.rowcount > 0


def obtener_evaluacion(id_evaluacion):
    """Cabecera con datos del lote."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT e.*, c.variedad, c.estado_manual, c.levante_externo,
                   c.fecha_recepcion, ent.nombre AS empresa,
                   cu.nombre AS cuidador, cu.galpon AS cuidador_galpon,
                   resp.nombre AS responsable, resp.cargo AS responsable_cargo,
                   qd.nombre AS quien_diligencia,
                   (
                       SELECT b.fecha_fin_sem
                         FROM bd_vargas b
                        WHERE b.id_lote = c.id AND b.sem_prod = 82
                        ORDER BY b.id_sem_prod DESC
                        LIMIT 1
                   ) AS fecha_sem82
            FROM digestivo_evaluaciones e
            JOIN cabecera_lotes c ON c.id = e.id_lote
            LEFT JOIN empresas ent ON ent.id = c.empresa_id
            LEFT JOIN cuidador_aves cu ON cu.id = e.id_cuidador
            LEFT JOIN catalogo_responsables resp ON resp.id = e.id_responsable
            LEFT JOIN catalogo_quien_diligencia qd ON qd.id = e.id_quien_diligencia
            WHERE e.id = %s
        """, (id_evaluacion,))
        fila = cur.fetchone()
    if not fila:
        return None
    fila = dict(fila)
    fila['estado_lote'] = _estado(fila)
    return fila


def aves_de_evaluacion(id_evaluacion):
    """Aves activas de una evaluacion, con sus fotos."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT * FROM digestivo_aves
            WHERE id_evaluacion = %s AND eliminado_en IS NULL
            ORDER BY numero_ave
        """, (id_evaluacion,))
        aves = [dict(a) for a in cur.fetchall()]
        if not aves:
            return []

        cur.execute("""
            SELECT f.id, f.id_ave, f.item, f.orden, f.nombre_original, f.subido_en
            FROM digestivo_fotos f
            JOIN digestivo_aves a ON a.id = f.id_ave
            WHERE a.id_evaluacion = %s AND f.eliminado_en IS NULL
              AND a.eliminado_en IS NULL
            ORDER BY f.id_ave, f.item, f.orden
        """, (id_evaluacion,))
        fotos = {}
        for foto in cur.fetchall():
            fotos.setdefault(foto['id_ave'], []).append(dict(foto))
    for ave in aves:
        ave['fotos'] = fotos.get(ave['id'], [])
    return aves


def aves_de_evaluaciones(ids):
    """Aves activas agrupadas por evaluacion (para listados e historico)."""
    if not ids:
        return {}
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT * FROM digestivo_aves
            WHERE id_evaluacion = ANY(%s) AND eliminado_en IS NULL
            ORDER BY id_evaluacion, numero_ave
        """, (list(ids),))
        agrupadas = {}
        for ave in cur.fetchall():
            agrupadas.setdefault(ave['id_evaluacion'], []).append(dict(ave))
    return agrupadas


def listar_evaluaciones(semana):
    """Evaluaciones activas de una semana, con datos del lote."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT e.id, e.id_lote, e.lote, e.semana, e.fecha, e.n_aves,
                   e.peso_prom_g, e.peso_prom_origen, e.observaciones,
                   e.es_historico, e.creado_en,
                   e.id_cuidador, e.id_responsable, e.id_quien_diligencia,
                   cu.nombre AS cuidador, resp.nombre AS responsable,
                   qd.nombre AS quien_diligencia,
                   c.variedad, c.estado_manual,
                   c.levante_externo, c.fecha_recepcion, ent.nombre AS empresa,
                   (
                       SELECT b.fecha_fin_sem
                         FROM bd_vargas b
                        WHERE b.id_lote = c.id AND b.sem_prod = 82
                        ORDER BY b.id_sem_prod DESC
                        LIMIT 1
                   ) AS fecha_sem82
            FROM digestivo_evaluaciones e
            JOIN cabecera_lotes c ON c.id = e.id_lote
            LEFT JOIN empresas ent ON ent.id = c.empresa_id
            LEFT JOIN cuidador_aves cu ON cu.id = e.id_cuidador
            LEFT JOIN catalogo_responsables resp ON resp.id = e.id_responsable
            LEFT JOIN catalogo_quien_diligencia qd ON qd.id = e.id_quien_diligencia
            WHERE e.semana = %s AND e.eliminado_en IS NULL
            ORDER BY e.fecha DESC, e.lote
        """, (semana,))
        filas = [dict(f) for f in cur.fetchall()]
    for fila in filas:
        fila['estado_lote'] = _estado(fila)
    return filas


def fechas_semanales(semana):
    """Fecha de fin de semana del lote segun semanal_levante.

    Devuelve {(id_lote, semana): date} usando el ultimo registro de cada par.
    """
    with _cursor_lectura() as cur:
        cur.execute("""
            SELECT id_lote, fecha_fin_sem
            FROM semanal_levante
            WHERE sem = %s AND id_lote IS NOT NULL AND fecha_fin_sem IS NOT NULL
            ORDER BY id DESC
        """, (semana,))
        filas = cur.fetchall()
    salida = {}
    for id_lote, texto in filas:
        clave = (int(id_lote), int(semana))
        if clave in salida:
            continue
        try:
            salida[clave] = date.fromisoformat(str(texto)[:10])
        except (TypeError, ValueError):
            continue
    return salida


def contar_fotos(id_ave, item):
    """Fotos activas de un ave en un item."""
    with _cursor_lectura() as cur:
        cur.execute("""
            SELECT count(*) FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND eliminado_en IS NULL
        """, (id_ave, item))
        return cur.fetchone()[0]


def siguiente_orden_foto(id_ave, item):
    """Primer orden libre (1 a 3) para una foto nueva."""
    with _cursor_lectura() as cur:
        cur.execute("""
            SELECT orden FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND eliminado_en IS NULL
        """, (id_ave, item))
        usados = {f[0] for f in cur.fetchall()}
    for orden in range(1, 4):
        if orden not in usados:
            return orden
    return None


def obtener_ave(id_ave):
    """Ave activa con su evaluacion."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT a.*, e.id_lote, e.lote, e.semana, e.eliminado_en AS eval_eliminada
            FROM digestivo_aves a
            JOIN digestivo_evaluaciones e ON e.id = a.id_evaluacion
            WHERE a.id = %s AND a.eliminado_en IS NULL
        """, (id_ave,))
        fila = cur.fetchone()
    return dict(fila) if fila else None


def insertar_foto(cursor, datos):
    """Inserta el metadato de una foto."""
    cursor.execute("""
        INSERT INTO digestivo_fotos (
            id_ave, item, orden, ruta, nombre_original, mime, tamano_bytes, subido_por
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        datos['id_ave'], datos['item'], datos['orden'], datos['ruta'],
        datos['nombre_original'], datos['mime'], datos['tamano_bytes'],
        datos['usuario_id'],
    ))
    return cursor.fetchone()[0]


def obtener_foto(id_foto):
    """Foto activa con datos del lote."""
    with _cursor_lectura(real_dict=True) as cur:
        cur.execute("""
            SELECT f.*, a.id_evaluacion, e.lote, e.semana
            FROM digestivo_fotos f
            JOIN digestivo_aves a ON a.id = f.id_ave
            JOIN digestivo_evaluaciones e ON e.id = a.id_evaluacion
            WHERE f.id = %s AND f.eliminado_en IS NULL
        """, (id_foto,))
        fila = cur.fetchone()
    return dict(fila) if fila else None


def anular_foto(cursor, id_foto, usuario_id):
    """Anulacion logica de una foto."""
    cursor.execute("""
        UPDATE digestivo_fotos
        SET eliminado_en = now(), eliminado_por = %s
        WHERE id = %s AND eliminado_en IS NULL
    """, (usuario_id, id_foto))
    return cursor.rowcount > 0

# ---------------------------------------------------------------------------
# Esquema del modulo
# ---------------------------------------------------------------------------

_RUTA_MIGRACION = (
    Path(__file__).resolve().parents[2]
    / 'migraciones'
    / '2026_12_01_digestivo_semana6.sql'
)
_RUTA_MIGRACION_HISTORICOS = (
    Path(__file__).resolve().parents[2]
    / 'migraciones'
    / '2026_12_04_digestivo_historicos.sql'
)
_RUTA_MIGRACION_RESPONSABLES = (
    Path(__file__).resolve().parents[2]
    / 'migraciones'
    / '2026_12_15_digestivo_responsables.sql'
)
_ESQUEMA_VERIFICADO = False


def _ejecutar_migracion(cursor, conexion, ruta, etiqueta):
    """Ejecuta un archivo de migracion y confirma la transaccion."""
    if not ruta.is_file():
        print(f'[DIGESTIVO] No se encontro la migracion {ruta.name}.')
        return False
    cursor.execute(ruta.read_text(encoding='utf-8'))
    conexion.commit()
    print(f'[DIGESTIVO] {etiqueta}')
    return True


def asegurar_esquema():
    """Crea o actualiza las tablas del modulo (migraciones idempotentes).

    El despliegue no ejecuta migraciones; esta comprobacion evita que el
    modulo falle en produccion tras el primer arranque. Usa un lock de
    asesoria para que varios workers no creen las tablas a la vez.
    """
    global _ESQUEMA_VERIFICADO
    if _ESQUEMA_VERIFICADO:
        return
    try:
        conn = get_db_connection()
    except Exception as error:
        print(f'[DIGESTIVO] No se pudo conectar para verificar el esquema: {error}')
        return

    cur = conn.cursor()
    try:
        cur.execute('SELECT pg_advisory_lock(918273646)')
        cur.execute("SELECT to_regclass('public.digestivo_evaluaciones')")
        if cur.fetchone()[0] is None:
            if not _ejecutar_migracion(
                cur, conn, _RUTA_MIGRACION, 'Esquema creado desde la migracion.'
            ):
                return
        cur.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'digestivo_evaluaciones'
              AND column_name = 'es_historico'
        """)
        if cur.fetchone() is None:
            if not _ejecutar_migracion(
                cur, conn, _RUTA_MIGRACION_HISTORICOS,
                'Esquema actualizado para registros historicos.',
            ):
                return
        cur.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'digestivo_evaluaciones'
              AND column_name = 'id_quien_diligencia'
        """)
        if cur.fetchone() is None:
            if not _ejecutar_migracion(
                cur, conn, _RUTA_MIGRACION_RESPONSABLES,
                'Esquema actualizado para cuidador, responsable y quien diligencia.',
            ):
                return
        _ESQUEMA_VERIFICADO = True
    except Exception as error:
        conn.rollback()
        print(f'[DIGESTIVO] No se pudo asegurar el esquema: {error}')
    finally:
        try:
            cur.execute('SELECT pg_advisory_unlock(918273646)')
            conn.commit()
        except Exception:
            pass
        cur.close()
        conn.close()
