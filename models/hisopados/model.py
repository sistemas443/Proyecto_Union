# models/hisopados/model.py
"""Consultas SQL y esquema del modulo de hisopados de arrastre."""
import psycopg2.extras

from models.base import get_db_connection

_ESQUEMA_VERIFICADO = False

_DDL = (
    """
    CREATE TABLE IF NOT EXISTS hisopados_reportes (
        id                 serial PRIMARY KEY,
        id_lote            integer NOT NULL REFERENCES cabecera_lotes(id) ON DELETE RESTRICT,
        lote               varchar(30) NOT NULL,
        fecha              date NOT NULL,
        galpon             varchar(120),
        laboratorio        varchar(150),
        observaciones      text,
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
    CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_lote
        ON hisopados_reportes (id_lote)
        WHERE eliminado_en IS NULL
    """,
    """
    CREATE TABLE IF NOT EXISTS hisopados_muestras (
        id                 serial PRIMARY KEY,
        id_reporte         integer NOT NULL REFERENCES hisopados_reportes(id) ON DELETE CASCADE,
        orden              smallint NOT NULL DEFAULT 1 CHECK (orden BETWEEN 1 AND 500),
        tipo_muestra       varchar(120) NOT NULL DEFAULT 'Hisopado de arrastre',
        sitio              varchar(200) NOT NULL,
        resultado          varchar(12) NOT NULL DEFAULT 'pendiente'
                           CHECK (resultado IN ('positivo', 'negativo', 'pendiente')),
        serotipo           varchar(150),
        observaciones      text,
        eliminado_por      integer REFERENCES usuarios(id),
        eliminado_en       timestamptz
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_reporte
        ON hisopados_muestras (id_reporte)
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


def listar_lotes():
    """Lotes disponibles para asociar a un reporte."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT id, lote, variedad, fecha_recepcion
            FROM cabecera_lotes
            WHERE lote IS NOT NULL AND TRIM(lote) <> ''
            ORDER BY lote
        """)
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def obtener_lote(id_lote):
    """Datos basicos de un lote."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT id, lote, variedad FROM cabecera_lotes WHERE id = %s",
            (id_lote,),
        )
        fila = cur.fetchone()
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def listar_reportes(filtros=None):
    """Reportes activos con conteo de muestras y fotos."""
    filtros = filtros or {}
    where = ["r.eliminado_en IS NULL"]
    params = []
    if filtros.get('id_lote'):
        where.append("r.id_lote = %s")
        params.append(filtros['id_lote'])
    if filtros.get('q'):
        like = f"%{filtros['q']}%"
        where.append(
            "(r.lote ILIKE %s OR COALESCE(r.galpon, '') ILIKE %s "
            "OR COALESCE(r.laboratorio, '') ILIKE %s)"
        )
        params.extend([like, like, like])
    if filtros.get('desde'):
        where.append("r.fecha >= %s")
        params.append(filtros['desde'])
    if filtros.get('hasta'):
        where.append("r.fecha <= %s")
        params.append(filtros['hasta'])

    sql = f"""
        WITH agg AS (
            SELECT m.id_reporte,
                   COUNT(*) AS total_muestras,
                   COUNT(*) FILTER (WHERE m.resultado = 'positivo') AS positivas,
                   COUNT(*) FILTER (WHERE m.resultado = 'negativo') AS negativas,
                   COUNT(*) FILTER (WHERE m.resultado = 'pendiente') AS pendientes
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
               COALESCE(a.positivas, 0)::int AS positivas,
               COALESCE(a.negativas, 0)::int AS negativas,
               COALESCE(a.pendientes, 0)::int AS pendientes,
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
    """Cabecera activa de un reporte con datos de usuario."""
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
    """Muestras activas de un reporte."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT id, id_reporte, orden, tipo_muestra, sitio, resultado,
                   serotipo, observaciones
            FROM hisopados_muestras
            WHERE id_reporte = %s AND eliminado_en IS NULL
            ORDER BY orden, id
        """, (id_reporte,))
        return [dict(fila) for fila in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def fotos_de_reporte(id_reporte):
    """Fotos activas de todas las muestras de un reporte."""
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
            (id_lote, lote, fecha, galpon, laboratorio, observaciones, creado_por)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        datos['id_lote'], datos['lote'], datos['fecha'], datos['galpon'],
        datos['laboratorio'], datos['observaciones'], datos['usuario_id'],
    ))
    return cur.fetchone()[0]


def actualizar_reporte(cur, id_reporte, datos):
    cur.execute("""
        UPDATE hisopados_reportes
        SET id_lote = %s, lote = %s, fecha = %s, galpon = %s,
            laboratorio = %s, observaciones = %s,
            editado_por = %s, editado_en = now()
        WHERE id = %s AND eliminado_en IS NULL
        RETURNING id
    """, (
        datos['id_lote'], datos['lote'], datos['fecha'], datos['galpon'],
        datos['laboratorio'], datos['observaciones'], datos['usuario_id'],
        id_reporte,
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


def insertar_muestra(cur, id_reporte, datos, orden):
    cur.execute("""
        INSERT INTO hisopados_muestras
            (id_reporte, orden, tipo_muestra, sitio, resultado, serotipo, observaciones)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        id_reporte, orden, datos['tipo_muestra'], datos['sitio'],
        datos['resultado'], datos['serotipo'], datos['observaciones'],
    ))
    return cur.fetchone()[0]


def actualizar_muestra(cur, id_muestra, id_reporte, datos, orden):
    cur.execute("""
        UPDATE hisopados_muestras
        SET orden = %s, tipo_muestra = %s, sitio = %s, resultado = %s,
            serotipo = %s, observaciones = %s
        WHERE id = %s AND id_reporte = %s AND eliminado_en IS NULL
        RETURNING id
    """, (
        orden, datos['tipo_muestra'], datos['sitio'], datos['resultado'],
        datos['serotipo'], datos['observaciones'], id_muestra, id_reporte,
    ))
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
