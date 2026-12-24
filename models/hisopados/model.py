# models/hisopados/model.py
"""Consultas SQL y esquema del modulo de hisopados de superficies."""
import psycopg2.extras

from models.base import get_db_connection

_ESQUEMA_VERIFICADO = False

_DDL = (
    """
    CREATE TABLE IF NOT EXISTS hisopados_reportes (
        id                 serial PRIMARY KEY,
        zona               varchar(20) NOT NULL
                           CHECK (zona IN ('galpones', 'anaconda', 'clasificadora')),
        sede               varchar(20)
                           CHECK (sede IS NULL OR sede IN ('LOURDES', 'VARGAS')),
        fecha              date NOT NULL,
        proceso            varchar(80) NOT NULL,
        creado_por         integer REFERENCES usuarios(id),
        creado_en          timestamptz NOT NULL DEFAULT now(),
        editado_por        integer REFERENCES usuarios(id),
        editado_en         timestamptz,
        eliminado_por      integer REFERENCES usuarios(id),
        eliminado_en       timestamptz,
        eliminado_motivo   text
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_fecha
        ON hisopados_reportes (fecha DESC, id DESC)
        WHERE eliminado_en IS NULL
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_zona
        ON hisopados_reportes (zona, sede)
        WHERE eliminado_en IS NULL
    """,
    """
    CREATE TABLE IF NOT EXISTS hisopados_muestras (
        id                        serial PRIMARY KEY,
        id_reporte                integer NOT NULL REFERENCES hisopados_reportes(id) ON DELETE CASCADE,
        orden                     smallint NOT NULL DEFAULT 1 CHECK (orden BETWEEN 1 AND 500),
        lugar                     varchar(160) NOT NULL,
        punto                     varchar(160),
        salmonella_deteccion      varchar(30),
        salmonella_recuento       integer CHECK (salmonella_recuento IS NULL OR salmonella_recuento >= 0),
        escherichia_deteccion     varchar(30),
        escherichia_recuento      integer CHECK (escherichia_recuento IS NULL OR escherichia_recuento >= 0),
        coliformes_deteccion      varchar(30),
        coliformes_recuento       integer CHECK (coliformes_recuento IS NULL OR coliformes_recuento >= 0),
        pseudomonas_deteccion     varchar(30),
        pseudomonas_cultivo       varchar(200),
        mohos_deteccion           varchar(30),
        mohos_recuento            integer CHECK (mohos_recuento IS NULL OR mohos_recuento >= 0),
        hongos                    varchar(300),
        observaciones             varchar(400),
        eliminado_por             integer REFERENCES usuarios(id),
        eliminado_en              timestamptz
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_reporte
        ON hisopados_muestras (id_reporte)
        WHERE eliminado_en IS NULL
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_lugar
        ON hisopados_muestras (lugar)
        WHERE eliminado_en IS NULL
    """,
    """
    CREATE TABLE IF NOT EXISTS hisopados_fotos (
        id                 serial PRIMARY KEY,
        id_muestra         integer NOT NULL REFERENCES hisopados_muestras(id) ON DELETE CASCADE,
        ruta               varchar(255) NOT NULL,
        nombre_original    varchar(255),
        mime               varchar(80) NOT NULL,
        tamano_bytes       integer NOT NULL CHECK (tamano_bytes > 0),
        subido_por         integer REFERENCES usuarios(id),
        subido_en          timestamptz NOT NULL DEFAULT now(),
        eliminado_por      integer REFERENCES usuarios(id),
        eliminado_en       timestamptz
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_fotos_muestra
        ON hisopados_fotos (id_muestra)
        WHERE eliminado_en IS NULL
    """,
)


def asegurar_esquema():
    """Crea las tablas del modulo de forma idempotente al arrancar la app."""
    global _ESQUEMA_VERIFICADO
    if _ESQUEMA_VERIFICADO:
        return
    try:
        conn = get_db_connection()
    except Exception as error:
        print(f'[HISOPADOS] No se pudo conectar para verificar el esquema: {error}')
        return

    cur = conn.cursor()
    try:
        cur.execute('SELECT pg_advisory_lock(918273647)')
        for sql in _DDL:
            cur.execute(sql)
        conn.commit()
        _ESQUEMA_VERIFICADO = True
    except Exception as error:
        conn.rollback()
        print(f'[HISOPADOS] No se pudo asegurar el esquema: {error}')
    finally:
        try:
            cur.execute('SELECT pg_advisory_unlock(918273647)')
            conn.commit()
        except Exception:
            pass
        cur.close()
        conn.close()


def _filtros_reporte_sql(filtros, where, params, alias_r='r', alias_m=None):
    if filtros.get('zona'):
        where.append(f"{alias_r}.zona = %s")
        params.append(filtros['zona'])
    if filtros.get('sede'):
        where.append(f"{alias_r}.sede = %s")
        params.append(filtros['sede'])
    if filtros.get('proceso'):
        where.append(f"{alias_r}.proceso = %s")
        params.append(filtros['proceso'])
    if filtros.get('lugar'):
        if alias_m:
            where.append(f"{alias_m}.lugar = %s")
        else:
            where.append(f"""EXISTS (
                SELECT 1 FROM hisopados_muestras ml
                WHERE ml.id_reporte = {alias_r}.id AND ml.eliminado_en IS NULL
                  AND ml.lugar = %s
            )""")
        params.append(filtros['lugar'])
    if filtros.get('q'):
        like = f"%{filtros['q']}%"
        if alias_m:
            where.append(f"""(
                {alias_r}.proceso ILIKE %s
                OR {alias_m}.lugar ILIKE %s
                OR COALESCE({alias_m}.punto, '') ILIKE %s
            )""")
        else:
            where.append(f"""(
                {alias_r}.proceso ILIKE %s OR EXISTS (
                    SELECT 1 FROM hisopados_muestras mq
                    WHERE mq.id_reporte = {alias_r}.id AND mq.eliminado_en IS NULL
                      AND (mq.lugar ILIKE %s OR COALESCE(mq.punto, '') ILIKE %s)
                )
            )""")
        params.extend([like, like, like])
    if filtros.get('desde'):
        where.append(f"{alias_r}.fecha >= %s")
        params.append(filtros['desde'])
    if filtros.get('hasta'):
        where.append(f"{alias_r}.fecha <= %s")
        params.append(filtros['hasta'])


def listar_reportes(filtros=None):
    """Reportes activos con conteo de muestras y aislamientos."""
    filtros = filtros or {}
    where = ["r.eliminado_en IS NULL"]
    params = []
    _filtros_reporte_sql(filtros, where, params)

    sql = f"""
        WITH agg AS (
            SELECT m.id_reporte,
                   COUNT(*) AS total_muestras,
                   COUNT(*) FILTER (
                       WHERE m.salmonella_deteccion = 'Se aisló'
                          OR COALESCE(m.salmonella_recuento, 0) > 0
                   ) AS sal_pos,
                   COUNT(*) FILTER (
                       WHERE m.salmonella_deteccion = 'No se aisló'
                          OR (m.salmonella_deteccion IS NULL AND m.salmonella_recuento = 0)
                   ) AS sal_neg,
                   COUNT(*) FILTER (
                       WHERE m.escherichia_deteccion = 'Se aisló'
                          OR COALESCE(m.escherichia_recuento, 0) > 0
                   ) AS esc_pos,
                   COUNT(*) FILTER (
                       WHERE m.escherichia_deteccion = 'No se aisló'
                          OR (m.escherichia_deteccion IS NULL AND m.escherichia_recuento = 0)
                   ) AS esc_neg,
                   COUNT(*) FILTER (
                       WHERE m.coliformes_deteccion = 'Se aisló'
                          OR COALESCE(m.coliformes_recuento, 0) > 0
                   ) AS col_pos,
                   COUNT(*) FILTER (
                       WHERE m.coliformes_deteccion = 'No se aisló'
                          OR (m.coliformes_deteccion IS NULL AND m.coliformes_recuento = 0)
                   ) AS col_neg,
                   COUNT(*) FILTER (
                       WHERE m.pseudomonas_deteccion = 'Se aisló'
                          OR (NULLIF(TRIM(COALESCE(m.pseudomonas_cultivo, '')), '') IS NOT NULL
                              AND LOWER(TRIM(m.pseudomonas_cultivo)) NOT LIKE 'no se aisl%%'
                              AND LOWER(TRIM(m.pseudomonas_cultivo)) <> 'negativo')
                   ) AS pse_pos,
                   COUNT(*) FILTER (
                       WHERE m.pseudomonas_deteccion = 'No se aisló'
                          OR LOWER(TRIM(COALESCE(m.pseudomonas_cultivo, ''))) LIKE 'no se aisl%%'
                   ) AS pse_neg,
                   COUNT(*) FILTER (
                       WHERE m.mohos_deteccion = 'Se aisló'
                          OR COALESCE(m.mohos_recuento, 0) > 0
                   ) AS moh_pos,
                   COUNT(*) FILTER (
                       WHERE m.mohos_deteccion = 'No se aisló'
                          OR (m.mohos_deteccion IS NULL AND m.mohos_recuento = 0)
                   ) AS moh_neg,
                   COUNT(*) FILTER (
                       WHERE NULLIF(TRIM(COALESCE(m.hongos, '')), '') IS NOT NULL
                         AND LOWER(TRIM(m.hongos)) NOT LIKE 'no se aisl%%'
                   ) AS hon_pos,
                   COUNT(*) FILTER (
                       WHERE LOWER(TRIM(COALESCE(m.hongos, ''))) LIKE 'no se aisl%%'
                   ) AS hon_neg,
                   STRING_AGG(DISTINCT NULLIF(TRIM(m.lugar), ''), ', '
                              ORDER BY NULLIF(TRIM(m.lugar), '')) AS lugares
            FROM hisopados_muestras m
            WHERE m.eliminado_en IS NULL
            GROUP BY m.id_reporte
        ),
        fotos AS (
            SELECT m.id_reporte, COUNT(f.id) AS total_fotos
            FROM hisopados_muestras m
            JOIN hisopados_fotos f
              ON f.id_muestra = m.id AND f.eliminado_en IS NULL
            WHERE m.eliminado_en IS NULL
            GROUP BY m.id_reporte
        )
        SELECT r.*, u.nombre_completo AS creado_por_nombre,
               COALESCE(a.total_muestras, 0)::int AS total_muestras,
               COALESCE(a.sal_pos, 0)::int AS sal_pos,
               COALESCE(a.sal_neg, 0)::int AS sal_neg,
               COALESCE(a.esc_pos, 0)::int AS esc_pos,
               COALESCE(a.esc_neg, 0)::int AS esc_neg,
               COALESCE(a.col_pos, 0)::int AS col_pos,
               COALESCE(a.col_neg, 0)::int AS col_neg,
               COALESCE(a.pse_pos, 0)::int AS pse_pos,
               COALESCE(a.pse_neg, 0)::int AS pse_neg,
               COALESCE(a.moh_pos, 0)::int AS moh_pos,
               COALESCE(a.moh_neg, 0)::int AS moh_neg,
               COALESCE(a.hon_pos, 0)::int AS hon_pos,
               COALESCE(a.hon_neg, 0)::int AS hon_neg,
               COALESCE(a.lugares, '') AS lugares,
               COALESCE(fo.total_fotos, 0)::int AS total_fotos
        FROM hisopados_reportes r
        LEFT JOIN agg a ON a.id_reporte = r.id
        LEFT JOIN fotos fo ON fo.id_reporte = r.id
        LEFT JOIN usuarios u ON u.id = r.creado_por
        WHERE {' AND '.join(where)}
        ORDER BY r.fecha DESC, r.id DESC
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(sql, params)
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def obtener_reporte(id_reporte):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT r.*,
                   uc.nombre_completo AS creado_por_nombre,
                   ue.nombre_completo AS editado_por_nombre
            FROM hisopados_reportes r
            LEFT JOIN usuarios uc ON uc.id = r.creado_por
            LEFT JOIN usuarios ue ON ue.id = r.editado_por
            WHERE r.id = %s AND r.eliminado_en IS NULL
        """, (id_reporte,))
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def listar_muestras(id_reporte):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT id, id_reporte, orden, lugar, punto,
                   salmonella_deteccion, salmonella_recuento,
                   escherichia_deteccion, escherichia_recuento,
                   coliformes_deteccion, coliformes_recuento,
                   pseudomonas_deteccion, pseudomonas_cultivo,
                   mohos_deteccion, mohos_recuento, hongos, observaciones
            FROM hisopados_muestras
            WHERE id_reporte = %s AND eliminado_en IS NULL
            ORDER BY orden, id
        """, (id_reporte,))
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def fotos_de_reporte(id_reporte):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT f.id, f.id_muestra, f.ruta, f.nombre_original, f.mime,
                   f.tamano_bytes, f.subido_en, f.subido_por
            FROM hisopados_fotos f
            JOIN hisopados_muestras m ON m.id = f.id_muestra
            WHERE m.id_reporte = %s
              AND m.eliminado_en IS NULL
              AND f.eliminado_en IS NULL
            ORDER BY f.id
        """, (id_reporte,))
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def insertar_reporte(cur, datos):
    cur.execute("""
        INSERT INTO hisopados_reportes
            (zona, sede, fecha, proceso, creado_por)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
    """, (
        datos['zona'], datos['sede'], datos['fecha'], datos['proceso'],
        datos['usuario_id'],
    ))
    return cur.fetchone()[0]


def actualizar_reporte(cur, id_reporte, datos):
    cur.execute("""
        UPDATE hisopados_reportes
        SET zona = %s, sede = %s, fecha = %s, proceso = %s,
            editado_por = %s, editado_en = now()
        WHERE id = %s AND eliminado_en IS NULL
        RETURNING id
    """, (
        datos['zona'], datos['sede'], datos['fecha'], datos['proceso'],
        datos['usuario_id'], id_reporte,
    ))
    fila = cur.fetchone()
    if not fila:
        raise ValueError('El reporte no existe o fue eliminado.')


def eliminar_reporte(cur, id_reporte, usuario_id, motivo=None):
    cur.execute("""
        UPDATE hisopados_reportes
        SET eliminado_por = %s, eliminado_en = now(), eliminado_motivo = %s
        WHERE id = %s AND eliminado_en IS NULL
        RETURNING id
    """, (usuario_id, motivo, id_reporte))
    fila = cur.fetchone()
    if not fila:
        return False
    cur.execute("""
        UPDATE hisopados_fotos f
        SET eliminado_por = %s, eliminado_en = now()
        FROM hisopados_muestras m
        WHERE f.id_muestra = m.id AND m.id_reporte = %s
          AND f.eliminado_en IS NULL
    """, (usuario_id, id_reporte))
    cur.execute("""
        UPDATE hisopados_muestras
        SET eliminado_por = %s, eliminado_en = now()
        WHERE id_reporte = %s AND eliminado_en IS NULL
    """, (usuario_id, id_reporte))
    return True


_CAMPOS_MUESTRA = (
    'lugar', 'punto',
    'salmonella_deteccion', 'salmonella_recuento',
    'escherichia_deteccion', 'escherichia_recuento',
    'coliformes_deteccion', 'coliformes_recuento',
    'pseudomonas_deteccion', 'pseudomonas_cultivo',
    'mohos_deteccion', 'mohos_recuento', 'hongos', 'observaciones',
)


def insertar_muestra(cur, id_reporte, datos, orden):
    columnas = ', '.join(_CAMPOS_MUESTRA)
    placeholders = ', '.join(['%s'] * len(_CAMPOS_MUESTRA))
    valores = [datos.get(c) for c in _CAMPOS_MUESTRA]
    cur.execute(
        f"INSERT INTO hisopados_muestras (id_reporte, orden, {columnas}) "
        f"VALUES (%s, %s, {placeholders}) RETURNING id",
        [id_reporte, orden] + valores,
    )
    return cur.fetchone()[0]


def actualizar_muestra(cur, id_muestra, id_reporte, datos, orden):
    asignaciones = ', '.join(f"{c} = %s" for c in _CAMPOS_MUESTRA)
    valores = [datos.get(c) for c in _CAMPOS_MUESTRA]
    cur.execute(
        f"UPDATE hisopados_muestras SET orden = %s, {asignaciones} "
        "WHERE id = %s AND id_reporte = %s AND eliminado_en IS NULL RETURNING id",
        [orden] + valores + [id_muestra, id_reporte],
    )
    fila = cur.fetchone()
    if not fila:
        raise ValueError('La muestra no pertenece al reporte o fue eliminada.')


def eliminar_muestra(cur, id_muestra, id_reporte, usuario_id):
    cur.execute("""
        UPDATE hisopados_fotos f
        SET eliminado_por = %s, eliminado_en = now()
        FROM hisopados_muestras m
        WHERE f.id_muestra = m.id AND m.id = %s AND m.id_reporte = %s
          AND f.eliminado_en IS NULL
    """, (usuario_id, id_muestra, id_reporte))
    cur.execute("""
        UPDATE hisopados_muestras
        SET eliminado_por = %s, eliminado_en = now()
        WHERE id = %s AND id_reporte = %s AND eliminado_en IS NULL
    """, (usuario_id, id_muestra, id_reporte))


def eliminar_fotos_por_ids(cur, id_reporte, ids_fotos, usuario_id):
    if not ids_fotos:
        return
    cur.execute("""
        UPDATE hisopados_fotos f
        SET eliminado_por = %s, eliminado_en = now()
        FROM hisopados_muestras m
        WHERE f.id_muestra = m.id
          AND m.id_reporte = %s
          AND f.id = ANY(%s)
          AND f.eliminado_en IS NULL
    """, (usuario_id, id_reporte, list(ids_fotos)))


def contar_fotos_activas(cur, id_muestra):
    cur.execute("""
        SELECT COUNT(*) FROM hisopados_fotos
        WHERE id_muestra = %s AND eliminado_en IS NULL
    """, (id_muestra,))
    return int(cur.fetchone()[0])


def insertar_foto(cur, id_muestra, meta, usuario_id):
    cur.execute("""
        INSERT INTO hisopados_fotos
            (id_muestra, ruta, nombre_original, mime, tamano_bytes, subido_por)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        id_muestra, meta['ruta'], meta['nombre_original'], meta['mime'],
        meta['tamano_bytes'], usuario_id,
    ))
    return cur.fetchone()[0]


def obtener_foto_activa(id_foto):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT f.id, f.ruta, f.nombre_original, f.mime
            FROM hisopados_fotos f
            JOIN hisopados_muestras m ON m.id = f.id_muestra
            JOIN hisopados_reportes r ON r.id = m.id_reporte
            WHERE f.id = %s
              AND f.eliminado_en IS NULL
              AND m.eliminado_en IS NULL
              AND r.eliminado_en IS NULL
        """, (id_foto,))
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def lugares_distintos():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT DISTINCT m.lugar
            FROM hisopados_muestras m
            JOIN hisopados_reportes r ON r.id = m.id_reporte
            WHERE m.eliminado_en IS NULL AND r.eliminado_en IS NULL
              AND NULLIF(TRIM(m.lugar), '') IS NOT NULL
            ORDER BY m.lugar
        """)
        return [fila[0] for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def procesos_distintos():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT DISTINCT proceso
            FROM hisopados_reportes
            WHERE eliminado_en IS NULL AND NULLIF(TRIM(proceso), '') IS NOT NULL
            ORDER BY proceso
        """)
        return [fila[0] for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def listar_mediciones_consolidado(filtros=None):
    """Todas las muestras activas con su cabecera para el consolidado."""
    filtros = filtros or {}
    where = ["r.eliminado_en IS NULL", "m.eliminado_en IS NULL"]
    params = []
    _filtros_reporte_sql(filtros, where, params, alias_r='r', alias_m='m')
    sql = f"""
        SELECT r.id AS id_reporte, r.zona, r.sede, r.fecha, r.proceso,
               m.id, m.orden, m.lugar, m.punto,
               m.salmonella_deteccion, m.salmonella_recuento,
               m.escherichia_deteccion, m.escherichia_recuento,
               m.coliformes_deteccion, m.coliformes_recuento,
               m.pseudomonas_deteccion, m.pseudomonas_cultivo,
               m.mohos_deteccion, m.mohos_recuento, m.hongos, m.observaciones,
               (SELECT COUNT(*) FROM hisopados_fotos f
                 WHERE f.id_muestra = m.id AND f.eliminado_en IS NULL)::int AS total_fotos
        FROM hisopados_reportes r
        JOIN hisopados_muestras m
          ON m.id_reporte = r.id AND m.eliminado_en IS NULL
        WHERE {' AND '.join(where)}
        ORDER BY r.fecha ASC, r.id ASC, m.orden ASC, m.id ASC
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(sql, params)
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()
