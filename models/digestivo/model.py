# models/digestivo/model.py
"""Consultas SQL de la evaluacion de sistema digestivo."""
from datetime import date
from pathlib import Path

import psycopg2.extras

from models.base import get_db_connection


def _estado(fila):
    """Estado del lote con la misma regla que la vista /lotes."""
    from models.lotes.clasificacion import clasificar_lote

    return clasificar_lote(
        fila.get('empresa'),
        fila.get('levante_externo'),
        fila.get('fecha_sem82'),
        fila.get('estado_manual'),
    )


def listar_lotes(semana):
    """Todos los lotes con el mismo origen/estado que la vista /lotes."""
    from models.lotes.services import get_todos_los_lotes
    from models.lotes.clasificacion import fetch_clasificacion_lotes

    lotes = get_todos_los_lotes()
    info = fetch_clasificacion_lotes([l['lote'] for l in lotes])

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id_lote, id FROM digestivo_evaluaciones
            WHERE semana = %s AND eliminado_en IS NULL
        """, (semana,))
        evaluaciones = {int(id_lote): id_eval for id_lote, id_eval in cur.fetchall()}
        cur.execute("""
            SELECT DISTINCT id_lote FROM digestivo_evaluaciones
            WHERE semana = %s AND eliminado_en IS NOT NULL
        """, (semana,))
        anuladas = {int(id_lote) for (id_lote,) in cur.fetchall()}
    finally:
        cur.close()
        conn.close()

    salida = []
    for lote in lotes:
        datos = info.get(lote['lote'], {})
        fila = {
            'id': lote.get('id'),
            'lote': lote.get('lote'),
            'variedad': lote.get('variedad'),
            'estado_manual': lote.get('estado_manual'),
            'fecha_recepcion': lote.get('fecha_recepcion'),
            'fecha_encasetamiento': lote.get('fecha_encasetamiento'),
            'empresa_id': lote.get('empresa_id'),
            'levante_externo': lote.get('levante_externo'),
            'marca_galpon': lote.get('marca_galpon'),
            'no_aves_encasetadas': lote.get('no_aves_encasetadas'),
            'no_pollitas_recibidas': lote.get('no_pollitas_recibidas'),
            'estado': datos.get('estado') or 'ACTIVO',
            'tiene_sem82': bool(datos.get('fecha_sem82')),
            'empresa_nombre': datos.get('empresa'),
            'id_evaluacion': evaluaciones.get(int(lote['id'])),
            'tiene_evaluacion_anulada': int(lote['id']) in anuladas,
        }
        salida.append(fila)
    return salida


def obtener_lote(id_lote):
    """Datos basicos de un lote."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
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
    finally:
        cur.close()
        conn.close()


def obtener_peso(id_lote, semana):
    """Peso de referencia: peso_real si es valido, con respaldo en peso_tab."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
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
    finally:
        cur.close()
        conn.close()


def buscar_evaluacion_activa(id_lote, semana, excluir_id=None):
    """Id de la evaluacion activa del lote en la semana, si existe."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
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
    finally:
        cur.close()
        conn.close()


def tiene_evaluacion_anulada(id_lote, semana):
    """Indica si el lote tiene al menos una evaluacion anulada en la semana."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT 1 FROM digestivo_evaluaciones
            WHERE id_lote = %s AND semana = %s AND eliminado_en IS NOT NULL
            LIMIT 1
        """, (id_lote, semana))
        return cur.fetchone() is not None
    finally:
        cur.close()
        conn.close()


def obtener_evaluacion_por_cliente(id_cliente):
    """Id de una evaluacion creada desde la misma tablet (idempotencia)."""
    if not id_cliente:
        return None
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT id FROM digestivo_evaluaciones WHERE id_cliente = %s",
            (id_cliente,),
        )
        fila = cur.fetchone()
        return fila[0] if fila else None
    finally:
        cur.close()
        conn.close()


def pesos_por_lote(semana):
    """Peso de referencia por lote para cachear el formulario offline."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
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
        return {
            fila['id_lote']: {
                'peso': fila['peso'],
                'origen': fila['origen'],
                'fecha': str(fila['fecha_fin_sem'] or ''),
            }
            for fila in cur.fetchall()
        }
    finally:
        cur.close()
        conn.close()


def foto_por_orden(id_ave, item, orden):
    """Foto activa de un ave/ítem/orden (idempotencia de sincronización)."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT id, id_ave, item, orden, nombre_original
            FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND orden = %s
              AND eliminado_en IS NULL
        """, (id_ave, item, orden))
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def insertar_evaluacion(cursor, datos):
    """Inserta la cabecera y devuelve el id generado."""
    cursor.execute("""
        INSERT INTO digestivo_evaluaciones (
            id_lote, lote, semana, fecha, peso_prom_g, peso_prom_origen,
            peso_prom_fecha, n_aves, observaciones, creado_por, es_historico,
            id_cliente, origen
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        datos['id_lote'], datos['lote'], datos['semana'], datos['fecha'],
        datos['peso_prom_g'], datos['peso_prom_origen'], datos['peso_prom_fecha'],
        datos['n_aves'], datos['observaciones'], datos['usuario_id'],
        bool(datos.get('es_historico', False)),
        datos.get('id_cliente'),
        datos.get('origen') or 'online',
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
            editado_por = %s, editado_en = now()
        WHERE id = %s
    """, (
        datos['id_lote'], datos['lote'], datos['semana'], datos['fecha'],
        datos['peso_prom_g'], datos['peso_prom_origen'], datos['peso_prom_fecha'],
        datos['n_aves'], datos['observaciones'], datos['usuario_id'], id_evaluacion,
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
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT e.*, c.variedad, c.estado_manual, c.levante_externo,
                   c.fecha_recepcion, ent.nombre AS empresa,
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
            WHERE e.id = %s
        """, (id_evaluacion,))
        fila = cur.fetchone()
        if not fila:
            return None
        fila = dict(fila)
        fila['estado_lote'] = _estado(fila)
        return fila
    finally:
        cur.close()
        conn.close()


def aves_de_evaluacion(id_evaluacion):
    """Aves activas de una evaluacion, con sus fotos."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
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
    finally:
        cur.close()
        conn.close()


def aves_de_evaluaciones(ids):
    """Aves activas agrupadas por evaluacion (para listados e historico)."""
    if not ids:
        return {}
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT * FROM digestivo_aves
            WHERE id_evaluacion = ANY(%s) AND eliminado_en IS NULL
            ORDER BY id_evaluacion, numero_ave
        """, (list(ids),))
        agrupadas = {}
        for ave in cur.fetchall():
            agrupadas.setdefault(ave['id_evaluacion'], []).append(dict(ave))
        return agrupadas
    finally:
        cur.close()
        conn.close()


def listar_evaluaciones(semana):
    """Evaluaciones activas de una semana, con datos del lote."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT e.id, e.id_lote, e.lote, e.semana, e.fecha, e.n_aves,
                   e.peso_prom_g, e.peso_prom_origen, e.observaciones,
                   e.es_historico, e.creado_en, c.variedad, c.estado_manual,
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
            WHERE e.semana = %s AND e.eliminado_en IS NULL
            ORDER BY e.fecha DESC, e.lote
        """, (semana,))
        filas = [dict(f) for f in cur.fetchall()]
        for fila in filas:
            fila['estado_lote'] = _estado(fila)
        return filas
    finally:
        cur.close()
        conn.close()


def fechas_semanales(semana):
    """Fecha de fin de semana del lote segun semanal_levante.

    Devuelve {(id_lote, semana): date} usando el ultimo registro de cada par.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id_lote, fecha_fin_sem
            FROM semanal_levante
            WHERE sem = %s AND id_lote IS NOT NULL AND fecha_fin_sem IS NOT NULL
            ORDER BY id DESC
        """, (semana,))
        salida = {}
        for id_lote, texto in cur.fetchall():
            clave = (int(id_lote), int(semana))
            if clave in salida:
                continue
            try:
                salida[clave] = date.fromisoformat(str(texto)[:10])
            except (TypeError, ValueError):
                continue
        return salida
    finally:
        cur.close()
        conn.close()


def contar_fotos(id_ave, item):
    """Fotos activas de un ave en un item."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT count(*) FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND eliminado_en IS NULL
        """, (id_ave, item))
        return cur.fetchone()[0]
    finally:
        cur.close()
        conn.close()


def siguiente_orden_foto(id_ave, item):
    """Primer orden libre (1 a 3) para una foto nueva."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT orden FROM digestivo_fotos
            WHERE id_ave = %s AND item = %s AND eliminado_en IS NULL
        """, (id_ave, item))
        usados = {f[0] for f in cur.fetchall()}
        for orden in range(1, 4):
            if orden not in usados:
                return orden
        return None
    finally:
        cur.close()
        conn.close()


def obtener_ave(id_ave):
    """Ave activa con su evaluacion."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT a.*, e.id_lote, e.lote, e.semana, e.eliminado_en AS eval_eliminada
            FROM digestivo_aves a
            JOIN digestivo_evaluaciones e ON e.id = a.id_evaluacion
            WHERE a.id = %s AND a.eliminado_en IS NULL
        """, (id_ave,))
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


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
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT f.*, a.id_evaluacion, e.lote, e.semana
            FROM digestivo_fotos f
            JOIN digestivo_aves a ON a.id = f.id_ave
            JOIN digestivo_evaluaciones e ON e.id = a.id_evaluacion
            WHERE f.id = %s AND f.eliminado_en IS NULL
        """, (id_foto,))
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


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
