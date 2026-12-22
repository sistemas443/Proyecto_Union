# models/necropsias/consultas.py
"""
Consultas del módulo Necropsias y mortalidad.

Lee de las tablas y vistas creadas en data_vargas. No escribe fuera de las
funciones de creación.
"""
import os
from datetime import date, datetime
from decimal import Decimal

import psycopg2
import psycopg2.extras

from models.base import get_db_connection
from models.catalogos_comunes import (
    mensaje_duplicado, mensaje_registro_en_uso, normalizar_detalle_catalogo,
    normalizar_nombre_catalogo, validar_nombre_disponible,
)

PROYECTO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAIZ_ARCHIVOS = os.environ.get(
    'NECROPSIAS_ARCHIVOS',
    os.path.join(PROYECTO, 'respaldos', 'appsheet_necropsias', 'fotos'),
)


def _fecha(valor):
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()[:10]
    return valor


def _num(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def _peso(valor):
    """Convierte el peso guardado como texto ("1875", "1.875,5") a número."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    limpio = str(valor).strip().replace(' ', '')
    if not limpio:
        return None
    if ',' in limpio:
        limpio = limpio.replace('.', '').replace(',', '.')
    try:
        return float(limpio)
    except ValueError:
        return None


def _pct_texto(valor):
    """Porcentaje guardado como texto ("0.13", "0,13", "0.13 %") a número."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    limpio = str(valor).strip().replace('%', '').replace(' ', '')
    if not limpio:
        return None
    if ',' in limpio:
        limpio = limpio.replace('.', '').replace(',', '.')
    try:
        return float(limpio)
    except ValueError:
        return None


class Necropsias:
    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    @staticmethod
    def lotes(desde=None, hasta=None):
        """Lotes con al menos una necropsia, activos primero."""
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT l.id, l.lote, le.estado, l.variedad,
                       coalesce(l.fecha_recepcion, l.fecha_encasetamiento) AS fecha,
                       count(n.id) AS necropsias,
                       coalesce(sum(x.aves), 0) AS aves,
                       max(n.fecha) AS ultima
                FROM cabecera_lotes l
                JOIN vw_lote_estado le ON le.id = l.id
                JOIN necropsia n ON n.id_lote = l.id AND n.eliminado_en IS NULL
                LEFT JOIN LATERAL (
                    SELECT count(*) AS aves
                    FROM necropsia_ave a WHERE a.id_necropsia = n.id
                ) x ON true
                WHERE (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                GROUP BY l.id, l.lote, le.estado, l.variedad, l.fecha_recepcion, l.fecha_encasetamiento
                ORDER BY (le.estado = 'ACTIVO') DESC, max(n.fecha) DESC
            """, {'desde': desde, 'hasta': hasta})
            filas = cur.fetchall()
            return [{
                'id': f['id'], 'lote': f['lote'], 'estado': f['estado'],
                'variedad': f['variedad'], 'fecha': _fecha(f['fecha']),
                'necropsias': f['necropsias'], 'aves': int(_num(f['aves']) or 0),
                'ultima': _fecha(f['ultima']),
            } for f in filas]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def lotes_sidebar(desde=None, hasta=None):
        """Lotes con necropsias ordenados del más antiguo al más nuevo."""
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT l.id, l.lote, le.estado, l.variedad,
                       coalesce(l.fecha_recepcion, l.fecha_encasetamiento) AS fecha,
                       count(n.id) AS necropsias,
                       coalesce(sum(x.aves), 0) AS aves,
                       max(n.fecha) AS ultima
                FROM cabecera_lotes l
                JOIN vw_lote_estado le ON le.id = l.id
                JOIN necropsia n ON n.id_lote = l.id AND n.eliminado_en IS NULL
                LEFT JOIN LATERAL (
                    SELECT count(*) AS aves
                    FROM necropsia_ave a WHERE a.id_necropsia = n.id
                ) x ON true
                WHERE (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                GROUP BY l.id, l.lote, le.estado, l.variedad, l.fecha_recepcion, l.fecha_encasetamiento
                ORDER BY coalesce(l.fecha_recepcion, l.fecha_encasetamiento) DESC NULLS LAST, l.lote
            """, {'desde': desde, 'hasta': hasta})
            filas = cur.fetchall()
            return [{
                'id': f['id'], 'lote': f['lote'], 'estado': f['estado'],
                'variedad': f['variedad'],
                'necropsias': f['necropsias'], 'aves': int(_num(f['aves']) or 0),
                'ultima': _fecha(f['ultima']),
                'fecha': _fecha(f['fecha']),
            } for f in filas]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def listar(filtros=None, pagina=1, por_pagina=25, agrupar=False):
        filtros = filtros or {}
        lote = filtros.get('lote') or None
        desde = filtros.get('desde') or None
        hasta = filtros.get('hasta') or None
        responsable = filtros.get('responsable') or None
        causa = filtros.get('causa') or None
        q = filtros.get('q') or None

        params = {
            'lote': lote, 'desde': desde, 'hasta': hasta,
            'responsable': ('%' + responsable + '%') if responsable else None,
            'causa': causa, 'q': ('%' + q + '%') if q else None,
        }
        donde = """
            WHERE n.eliminado_en IS NULL
              AND (%(lote)s IS NULL OR n.lote = %(lote)s)
              AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
              AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
              AND (%(responsable)s IS NULL OR n.responsable ILIKE %(responsable)s)
              AND (%(q)s IS NULL OR n.lote ILIKE %(q)s
                   OR coalesce(n.anamnesis,'') ILIKE %(q)s
                   OR coalesce(n.observaciones,'') ILIKE %(q)s
                   OR EXISTS (
                        SELECT 1 FROM necropsia_ave a
                        JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                        WHERE a.id_necropsia = n.id AND c.nombre ILIKE %(q)s)
                   OR EXISTS (
                        SELECT 1 FROM necropsia_hallazgo nh
                        JOIN necropsia_ave a ON a.id = nh.id_ave
                        JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
                        WHERE a.id_necropsia = n.id AND h.nombre ILIKE %(q)s))
              AND (%(causa)s IS NULL OR EXISTS (
                    SELECT 1 FROM necropsia_ave a
                    JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                    WHERE a.id_necropsia = n.id AND c.nombre = %(causa)s))
        """

        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute(f"SELECT count(*) AS total FROM vw_necropsia n {donde}", params)
            total = cur.fetchone()['total']

            por_pagina = max(1, min(500, int(por_pagina)))
            pagina = max(1, int(pagina))
            params['limite'] = por_pagina
            params['offset'] = (pagina - 1) * por_pagina

            orden = ("ORDER BY (n.estado_lote = 'ACTIVO') DESC, n.lote, n.fecha DESC, n.id DESC"
                     if agrupar else "ORDER BY n.fecha DESC, n.id DESC")

            cur.execute(f"""
                SELECT n.id, n.fecha, n.lote, n.semana, n.dia, n.numero_aves,
                       n.cuidador, n.responsable, n.estado_lote,
                       cl.variedad,
                       coalesce(h.total, 0) AS hallazgos,
                       p.peso_promedio,
                       av.aves AS aves_detalle,
                       n.descripcion AS descripcion_general,
                       c.causa AS causa_principal
                FROM vw_necropsia n
                JOIN cabecera_lotes cl ON cl.id = n.id_lote
                LEFT JOIN LATERAL (
                    SELECT count(*) AS total
                    FROM necropsia_hallazgo nh
                    JOIN necropsia_ave a ON a.id = nh.id_ave
                    WHERE a.id_necropsia = n.id AND a.duplicado_de IS NULL
                ) h ON true
                LEFT JOIN LATERAL (
                    SELECT round(avg(a.peso), 0) AS peso_promedio
                    FROM necropsia_ave a
                    WHERE a.id_necropsia = n.id
                      AND a.duplicado_de IS NULL
                      AND a.peso IS NOT NULL
                ) p ON true
                LEFT JOIN LATERAL (
                    SELECT json_agg(json_build_object(
                               'numero_ave', a.numero_ave,
                               'peso', a.peso,
                               'condicion', a.condicion,
                               'calificacion_calcio', a.calificacion_calcio,
                               'causa', cm.nombre,
                               'descripcion', a.descripcion,
                               'consolidado', (
                                   SELECT string_agg(h.nombre, ' · ' ORDER BY s.orden, h.nombre)
                                   FROM necropsia_hallazgo nh
                                   JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
                                   JOIN necropsia_sistema s ON s.id = h.id_sistema
                                   WHERE nh.id_ave = a.id
                               ),
                               'fotos', EXISTS (
                                   SELECT 1 FROM necropsia_imagen ni WHERE ni.id_ave = a.id
                               )
                           ) ORDER BY a.numero_ave) AS aves
                    FROM necropsia_ave a
                    LEFT JOIN necropsia_causa_muerte cm ON cm.id = a.id_causa
                    WHERE a.id_necropsia = n.id AND a.duplicado_de IS NULL
                ) av ON true
                LEFT JOIN LATERAL (
                    SELECT c2.nombre AS causa
                    FROM necropsia_ave a2
                    JOIN necropsia_causa_muerte c2 ON c2.id = a2.id_causa
                    WHERE a2.id_necropsia = n.id
                    GROUP BY c2.nombre
                    ORDER BY count(*) DESC, c2.nombre
                    LIMIT 1
                ) c ON true
                {donde}
                {orden}
                LIMIT %(limite)s OFFSET %(offset)s
            """, params)
            filas = cur.fetchall()

            return {
                'total': total,
                'pagina': pagina,
                'por_pagina': por_pagina,
                'items': [{
                    'id': f['id'], 'fecha': _fecha(f['fecha']), 'lote': f['lote'],
                    'semana': f['semana'], 'dia': f['dia'], 'aves': f['numero_aves'],
                    'cuidador': f['cuidador'], 'responsable': f['responsable'],
                    'estado_lote': f['estado_lote'], 'hallazgos': f['hallazgos'],
                    'variedad': f['variedad'],
                    'peso_promedio': int(f['peso_promedio']) if f['peso_promedio'] is not None else None,
                    'aves_detalle': [
                        {**a,
                         'descripcion_general': f['descripcion_general'],
                         'fecha_registro': _fecha(f['fecha'])}
                        for a in (f['aves_detalle'] or [])
                    ],
                    'causa_principal': f['causa_principal'],
                } for f in filas],
            }
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def resumen(desde=None, hasta=None):
        """KPIs del período para la cabecera del listado."""
        params = {'desde': desde, 'hasta': hasta}
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT count(*) AS necropsias, coalesce(sum(numero_aves), 0) AS aves
                FROM vw_necropsia
                WHERE eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR fecha <= %(hasta)s)
            """, params)
            base = cur.fetchone()

            cur.execute("""
                SELECT count(DISTINCT id_lote) AS lotes
                FROM vw_necropsia
                WHERE eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR fecha <= %(hasta)s)
            """, params)
            lotes = cur.fetchone()['lotes']

            cur.execute("""
                SELECT h.nombre, count(*) AS n
                FROM necropsia_hallazgo nh
                JOIN necropsia_ave a ON a.id = nh.id_ave
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                GROUP BY h.nombre
                ORDER BY count(*) DESC, h.nombre
                LIMIT 1
            """, params)
            hallazgo = cur.fetchone()

            cur.execute("""
                SELECT c.nombre, count(*) AS n
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                GROUP BY c.nombre
                ORDER BY count(*) DESC, c.nombre
                LIMIT 1
            """, params)
            causa = cur.fetchone()

            return {
                'necropsias': base['necropsias'],
                'aves': int(_num(base['aves']) or 0),
                'lotes': lotes,
                'hallazgo': hallazgo['nombre'] if hallazgo else None,
                'hallazgo_total': hallazgo['n'] if hallazgo else 0,
                'causa': causa['nombre'] if causa else None,
                'causa_total': causa['n'] if causa else 0,
            }
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def detalle(id_necropsia):
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT id, id_origen, fecha, id_lote, lote, estado_lote,
                       id_cuidador, id_responsable,
                       fecha_recepcion, semana, dia, numero_aves,
                       cuidador, cuidador_codigo, responsable, responsable_cargo,
                       toma_muestras, anamnesis, descripcion, observaciones
                FROM vw_necropsia WHERE id = %s AND eliminado_en IS NULL
            """, (id_necropsia,))
            nec = cur.fetchone()
            if not nec:
                return None

            cur.execute("""
                SELECT a.id, a.numero_ave, a.peso, a.condicion, a.condicion_nivel,
                       a.calificacion_calcio, a.calcio_nivel, a.condicion_ave,
                       a.descripcion, a.duplicado_de, c.nombre AS causa
                FROM necropsia_ave a
                LEFT JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE a.id_necropsia = %s
                ORDER BY a.numero_ave, a.id
            """, (id_necropsia,))
            aves = cur.fetchall()

            pesos = [a['peso'] for a in aves
                     if a['peso'] is not None and a['duplicado_de'] is None]
            peso_promedio = round(sum(pesos) / len(pesos)) if pesos else None

            cur.execute("""
                SELECT nh.id, nh.id_hallazgo, a.id AS id_ave, a.numero_ave,
                       s.nombre AS sistema, h.nombre AS hallazgo,
                       nh.nivel, nh.observacion
                FROM necropsia_hallazgo nh
                JOIN necropsia_ave a ON a.id = nh.id_ave
                JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
                JOIN necropsia_sistema s ON s.id = h.id_sistema
                WHERE a.id_necropsia = %s
                ORDER BY s.orden, h.nombre, a.numero_ave
            """, (id_necropsia,))
            hallazgos = cur.fetchall()

            cur.execute("""
                SELECT ni.id, a.id AS id_ave, a.numero_ave, s.nombre AS sistema, ni.orden,
                       ar.uuid, ar.mime, ar.ruta_orig
                FROM necropsia_imagen ni
                JOIN necropsia_ave a ON a.id = ni.id_ave
                LEFT JOIN necropsia_sistema s ON s.id = ni.id_sistema
                JOIN archivo ar ON ar.id = ni.id_archivo
                WHERE a.id_necropsia = %s
                ORDER BY a.numero_ave, ni.orden
            """, (id_necropsia,))
            imagenes = cur.fetchall()

            return {
                'necropsia': {**{k: _fecha(v) for k, v in nec.items()},
                              'peso_promedio': peso_promedio},
                'aves': [{
                    'id': a['id'], 'numero_ave': a['numero_ave'],
                    'peso': _num(a['peso']), 'condicion': a['condicion'],
                    'condicion_nivel': a['condicion_nivel'],
                    'calificacion_calcio': a['calificacion_calcio'],
                    'calcio_nivel': a['calcio_nivel'],
                    'condicion_ave': a['condicion_ave'],
                    'descripcion': a['descripcion'], 'causa': a['causa'],
                } for a in aves],
                'hallazgos': [{
                    'id': h['id'], 'id_hallazgo': h['id_hallazgo'],
                    'id_ave': h['id_ave'], 'numero_ave': h['numero_ave'],
                    'sistema': h['sistema'], 'hallazgo': h['hallazgo'],
                    'nivel': h['nivel'], 'observacion': h['observacion'],
                } for h in hallazgos],
                'imagenes': [{
                    'id': i['id'], 'id_ave': i['id_ave'], 'numero_ave': i['numero_ave'],
                    'sistema': i['sistema'], 'orden': i['orden'],
                    'uuid': str(i['uuid']), 'mime': i['mime'],
                    'url': f"/archivos/{i['uuid']}",
                } for i in imagenes],
            }
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def catalogos():
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT s.id, s.codigo, s.nombre, s.orden,
                       coalesce(json_agg(json_build_object(
                           'id', h.id, 'codigo', h.codigo,
                           'nombre', h.nombre, 'orden', h.orden)
                           ORDER BY h.orden, h.nombre)
                           FILTER (WHERE h.id IS NOT NULL), '[]') AS hallazgos
                FROM necropsia_sistema s
                LEFT JOIN necropsia_hallazgo_catalogo h ON h.id_sistema = s.id AND h.activo
                GROUP BY s.id, s.codigo, s.nombre, s.orden
                ORDER BY s.orden
            """)
            sistemas = cur.fetchall()

            cur.execute("SELECT id, codigo_origen, nombre FROM necropsia_causa_muerte WHERE activo ORDER BY nombre")
            causas = cur.fetchall()

            cur.execute("""SELECT id, nombre, galpon,
                                  CASE WHEN galpon IS NOT NULL
                                       THEN 'galpón ' || galpon END AS detalle
                           FROM cuidador_aves WHERE activo ORDER BY nombre""")
            cuidadores = cur.fetchall()

            cur.execute("""SELECT id, nombre, cargo,
                                  NULLIF(TRIM(COALESCE(cargo, '')), '') AS detalle
                           FROM catalogo_responsables WHERE activo ORDER BY nombre""")
            responsables = cur.fetchall()

            return {
                'sistemas': sistemas,
                'causas': causas,
                'cuidadores': cuidadores,
                'responsables': responsables,
            }
        finally:
            cur.close()
            conn.close()

    # ------------------------------------------------------------------
    # Catálogos: cuidadores de aves y responsables de necropsia
    # ------------------------------------------------------------------
    @staticmethod
    def catalogo_causas(incluir_inactivas=False):
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            filtro = '' if incluir_inactivas else 'WHERE activo'
            cur.execute(f"""
                SELECT id, nombre, activo
                FROM necropsia_causa_muerte
                {filtro}
                ORDER BY activo DESC, nombre
            """)
            return [dict(f) for f in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def crear_causa(nombre):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO necropsia_causa_muerte (nombre)
                VALUES (%s)
                RETURNING id, nombre
            """, (nombre,))
            fila = cur.fetchone()
            conn.commit()
            return {'id': fila[0], 'nombre': fila[1]}
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError('Ya existe una causa con ese nombre.')
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def actualizar_causa(id_causa, nombre):
        """Renombra la causa. El nombre se lee por join, así que cambia en todos lados."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE necropsia_causa_muerte SET nombre = %s
                 WHERE id = %s RETURNING id
            """, (nombre, id_causa))
            if not cur.fetchone():
                raise ValueError('La causa no existe.')
            conn.commit()
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError('Ya existe una causa con ese nombre.')
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def estado_causa(id_causa, activo):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE necropsia_causa_muerte SET activo = %s
                 WHERE id = %s RETURNING id
            """, (bool(activo), id_causa))
            if not cur.fetchone():
                raise ValueError('La causa no existe.')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def eliminar_cuidador(id_cuidador):
        """Elimina el cuidador solo si no está referenciado."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT nombre FROM cuidador_aves WHERE id = %s", (id_cuidador,))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El cuidador no existe.')
            nombre = fila[0]
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM necropsia WHERE id_cuidador = %s)
                  + (SELECT COUNT(*) FROM digestivo_evaluaciones
                      WHERE id_cuidador = %s)
            """, (id_cuidador, id_cuidador))
            usos = cur.fetchone()[0]
            if usos > 0:
                raise ValueError(mensaje_registro_en_uso('cuidador', usos))
            cur.execute("DELETE FROM cuidador_aves WHERE id = %s", (id_cuidador,))
            conn.commit()
            return {'nombre': nombre, 'usos': 0}
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def eliminar_responsable(id_responsable):
        """Elimina el responsable solo si no está referenciado."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT nombre FROM catalogo_responsables WHERE id = %s", (id_responsable,))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El responsable no existe.')
            nombre = fila[0]
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM necropsia WHERE id_responsable = %s)
                  + (SELECT COUNT(*) FROM digestivo_evaluaciones
                      WHERE id_responsable = %s)
            """, (id_responsable, id_responsable))
            usos = cur.fetchone()[0]
            if usos > 0:
                raise ValueError(mensaje_registro_en_uso('responsable', usos))
            cur.execute("DELETE FROM catalogo_responsables WHERE id = %s", (id_responsable,))
            conn.commit()
            return {'nombre': nombre, 'usos': 0}
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def eliminar_causa(id_causa):
        """Borra la causa. Las aves quedan sin causa (FK SET NULL)."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT nombre FROM necropsia_causa_muerte WHERE id = %s", (id_causa,))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('La causa no existe.')
            nombre = fila[0]
            cur.execute("SELECT count(*) FROM necropsia_ave WHERE id_causa = %s", (id_causa,))
            usos = cur.fetchone()[0]
            cur.execute("DELETE FROM necropsia_causa_muerte WHERE id = %s", (id_causa,))
            conn.commit()
            return {'nombre': nombre, 'usos': usos}
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def catalogo_quien_diligencia(incluir_inactivos=False):
        """Catalogo compartido de quienes diligencian evaluaciones."""
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            filtro = '' if incluir_inactivos else 'WHERE activo'
            cur.execute(f"""
                SELECT id, nombre, activo
                FROM catalogo_quien_diligencia
                {filtro}
                ORDER BY activo DESC, nombre
            """)
            return [dict(f) for f in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def crear_quien_diligencia(nombre):
        nombre = normalizar_nombre_catalogo(nombre, 150)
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

    @staticmethod
    def actualizar_quien_diligencia(id_registro, nombre):
        """Renombra la opcion y devuelve cuantas evaluaciones digestivas la usan."""
        nombre = normalizar_nombre_catalogo(nombre, 150)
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
                RETURNING id
            """, (nombre, id_registro))
            cur.fetchone()
            cur.execute("""
                SELECT COUNT(*) FROM digestivo_evaluaciones
                 WHERE id_quien_diligencia = %s AND eliminado_en IS NULL
            """, (id_registro,))
            vinculadas = cur.fetchone()[0]
            conn.commit()
            return vinculadas
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError(mensaje_duplicado('quien_diligencia'))
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def estado_quien_diligencia(id_registro, activo):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE catalogo_quien_diligencia
                   SET activo = %s
                 WHERE id = %s
                RETURNING id
            """, (bool(activo), id_registro))
            if not cur.fetchone():
                raise ValueError('El registro de quién diligencia no existe.')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def eliminar_quien_diligencia(id_registro):
        """Borra la opcion solo si no está referenciada."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT nombre FROM catalogo_quien_diligencia WHERE id = %s
            """, (id_registro,))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El registro de quién diligencia no existe.')
            nombre = fila[0]
            cur.execute("""
                SELECT COUNT(*) FROM digestivo_evaluaciones
                 WHERE id_quien_diligencia = %s
            """, (id_registro,))
            usos = cur.fetchone()[0]
            if usos > 0:
                raise ValueError(mensaje_registro_en_uso('quien_diligencia', usos))
            cur.execute("""
                DELETE FROM catalogo_quien_diligencia WHERE id = %s
            """, (id_registro,))
            conn.commit()
            return {'nombre': nombre, 'usos': 0}
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def catalogos_gestion(incluir_inactivos=True, incluir_causas=True):
        """Carga los catalogos de gestion en una sola conexion y consulta."""
        filtro = '' if incluir_inactivos else 'WHERE activo'
        causas_sql = ", '[]'::json AS causas"
        if incluir_causas:
            causas_sql = f""",
                COALESCE((
                    SELECT json_agg(json_build_object(
                        'id', id, 'nombre', nombre, 'activo', activo
                    ) ORDER BY activo DESC, nombre)
                    FROM necropsia_causa_muerte
                    {filtro}
                ), '[]'::json) AS causas
            """
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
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
                            'id', id, 'nombre', nombre, 'activo', activo
                        ) ORDER BY activo DESC, nombre)
                        FROM catalogo_quien_diligencia
                        {filtro}
                    ), '[]'::json) AS quienes_diligencia
                    {causas_sql}
            """)
            fila = cur.fetchone() or {}
            return {
                'cuidadores': fila.get('cuidadores') or [],
                'responsables': fila.get('responsables') or [],
                'quienes_diligencia': fila.get('quienes_diligencia') or [],
                'causas': fila.get('causas') or [],
            }
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def catalogo_cuidadores(incluir_inactivos=False):
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            filtro = '' if incluir_inactivos else 'WHERE activo'
            cur.execute(f"""
                SELECT id, nombre, galpon, activo
                FROM cuidador_aves
                {filtro}
                ORDER BY activo DESC, nombre
            """)
            return [dict(f) for f in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def catalogo_responsables(incluir_inactivos=False):
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            filtro = '' if incluir_inactivos else 'WHERE activo'
            cur.execute(f"""
                SELECT id, nombre, cargo, activo
                FROM catalogo_responsables
                {filtro}
                ORDER BY activo DESC, nombre
            """)
            return [dict(f) for f in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def crear_cuidador(nombre, galpon=None):
        nombre = normalizar_nombre_catalogo(nombre, 150)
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
            return {'id': fila[0], 'nombre': fila[1],
                    'codigo': fila[2], 'galpon': fila[3]}
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError(mensaje_duplicado('cuidador'))
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def actualizar_cuidador(id_cuidador, nombre, galpon=None):
        """Actualiza nombre y galpón. El código migrado no se toca.

        Las necropsias guardan el id, así que el nombre nuevo se refleja
        automáticamente en todas; se devuelve cuántas quedan vinculadas.
        """
        nombre = normalizar_nombre_catalogo(nombre, 150)
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT id FROM cuidador_aves WHERE id = %s FOR UPDATE
            """, (id_cuidador,))
            if not cur.fetchone():
                raise ValueError('El cuidador no existe.')
            validar_nombre_disponible(
                cur, 'cuidador', nombre, excluir_id=id_cuidador)
            cur.execute("""
                UPDATE cuidador_aves
                   SET nombre = %s, galpon = %s
                 WHERE id = %s
                RETURNING id
            """, (nombre, galpon, id_cuidador))
            cur.fetchone()
            cur.execute("""
                SELECT COUNT(*) FROM necropsia
                 WHERE id_cuidador = %s AND eliminado_en IS NULL
            """, (id_cuidador,))
            vinculadas = cur.fetchone()[0]
            conn.commit()
            return vinculadas
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError(mensaje_duplicado('cuidador'))
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def estado_cuidador(id_cuidador, activo):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE cuidador_aves SET activo = %s WHERE id = %s RETURNING id
            """, (bool(activo), id_cuidador))
            if not cur.fetchone():
                raise ValueError('El cuidador no existe.')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def crear_responsable(nombre, cargo=None):
        nombre = normalizar_nombre_catalogo(nombre, 150)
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

    @staticmethod
    def actualizar_responsable(id_responsable, nombre, cargo=None):
        """Actualiza el responsable y propaga el nombre a los lotes.

        `cabecera_lotes.responsable_tecnico` guarda el nombre como texto, así
        que se reescribe en todos los lotes que usaban el nombre anterior.
        Devuelve cuántos lotes se actualizaron.
        """
        nombre = normalizar_nombre_catalogo(nombre, 150)
        cargo = normalizar_detalle_catalogo(cargo, 120, 'cargo')
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT nombre FROM catalogo_responsables WHERE id = %s FOR UPDATE
            """, (id_responsable,))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El responsable no existe.')
            anterior = (fila[0] or '').strip()
            validar_nombre_disponible(
                cur, 'responsable', nombre, excluir_id=id_responsable)

            cur.execute("""
                UPDATE catalogo_responsables
                   SET nombre = %s, cargo = %s
                 WHERE id = %s
            """, (nombre, cargo, id_responsable))

            actualizados = 0
            if anterior and anterior.upper() != nombre.strip().upper():
                cur.execute("""
                    UPDATE cabecera_lotes
                       SET responsable_tecnico = %s
                     WHERE UPPER(TRIM(responsable_tecnico)) = UPPER(%s)
                """, (nombre, anterior))
                actualizados = cur.rowcount
            conn.commit()
            return actualizados
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError(mensaje_duplicado('responsable'))
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def estado_responsable(id_responsable, activo):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE catalogo_responsables SET activo = %s WHERE id = %s RETURNING id
            """, (bool(activo), id_responsable))
            if not cur.fetchone():
                raise ValueError('El responsable no existe.')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    # ------------------------------------------------------------------
    # Resumen de necropsias por fecha (reporte imprimible)
    # ------------------------------------------------------------------
    @staticmethod
    def resumen_fecha(fecha):
        """Datos por lote de todas las necropsias de un día."""
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT
                    l.id AS id_lote,
                    l.lote,
                    MAX(v.semana) AS semana,
                    COUNT(a.id) AS aves,
                    MIN(a.peso) AS peso_min,
                    MAX(a.peso) AS peso_max,
                    ROUND(AVG(a.peso), 1) AS peso_promedio,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 3) AS ca3,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 2) AS ca2,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 1) AS ca1,
                    (SELECT SUM(r.muertas)
                       FROM reporte_diario r
                      WHERE r.id_lote = l.id
                        AND r.fecha BETWEEN %s::date - 6 AND %s::date) AS muertas_sem,
                    (SELECT SUM(r.muertas)
                       FROM reporte_diario r
                      WHERE r.id_lote = l.id AND r.fecha <= %s::date) AS muertas_acu,
                    COALESCE(l.no_aves_encasetadas, l.no_pollitas_recibidas) AS aves_iniciales
                FROM necropsia n
                JOIN cabecera_lotes l ON l.id = n.id_lote
                LEFT JOIN necropsia_ave a ON a.id_necropsia = n.id
                LEFT JOIN vw_necropsia v ON v.id = n.id
                WHERE n.fecha = %s AND n.eliminado_en IS NULL
                GROUP BY l.id, l.lote, l.no_aves_encasetadas, l.no_pollitas_recibidas
                ORDER BY l.lote
            """, (fecha, fecha, fecha, fecha))
            filas = [dict(f) for f in cur.fetchall()]

            # Peso y mortalidad de la semana de producción (bd_vargas).
            ids = [f['id_lote'] for f in filas]
            semana_prod = {}
            if ids:
                cur.execute("""
                    SELECT id_lote, sem_prod,
                           CASE WHEN fecha_fin_sem ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
                                THEN fecha_fin_sem::date END AS fecha_fin,
                           peso_ave_real, percent_mort_sem, percent_mort_acum,
                           porcentaje_mort_acum_graf
                    FROM bd_vargas
                    WHERE id_lote = ANY(%s)
                    ORDER BY id_lote, sem_prod
                """, (ids,))
                for registro in cur.fetchall():
                    if not registro['fecha_fin']:
                        continue
                    semana_prod.setdefault(registro['id_lote'], []).append(dict(registro))

            cur.execute("""
                SELECT n.id_lote, c.nombre, COUNT(*) AS veces
                FROM necropsia n
                JOIN necropsia_ave a ON a.id_necropsia = n.id
                JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE n.fecha = %s AND n.eliminado_en IS NULL
                GROUP BY n.id_lote, c.nombre
                ORDER BY n.id_lote, COUNT(*) DESC, c.nombre
            """, (fecha,))
            lesiones = {}
            for fila in cur.fetchall():
                lesiones.setdefault(fila['id_lote'], []).append(
                    {'nombre': fila['nombre'], 'veces': fila['veces']}
                )

            cur.execute("""
                SELECT n.id_lote, COALESCE(s.nombre, 'Sin sistema') AS sistema,
                       ar.uuid, a.numero_ave, s.orden AS orden_sistema
                FROM necropsia_imagen i
                JOIN necropsia_ave a ON a.id = i.id_ave
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN archivo ar ON ar.id = i.id_archivo
                LEFT JOIN necropsia_sistema s ON s.id = i.id_sistema
                WHERE n.fecha = %s AND n.eliminado_en IS NULL
                ORDER BY n.id_lote, orden_sistema NULLS LAST, a.numero_ave, i.orden
            """, (fecha,))
            fotos = {}
            for fila in cur.fetchall():
                fotos.setdefault(fila['id_lote'], []).append({
                    'sistema': fila['sistema'],
                    'uuid': str(fila['uuid']),
                    'numero_ave': fila['numero_ave'],
                })

            cur.execute("""
                SELECT n.id_lote, COALESCE(s.nombre, 'Sin sistema') AS sistema,
                       hc.nombre AS hallazgo, count(*) AS veces, s.orden AS orden_sistema
                FROM necropsia_hallazgo h
                JOIN necropsia_ave a ON a.id = h.id_ave
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN necropsia_hallazgo_catalogo hc ON hc.id = h.id_hallazgo
                LEFT JOIN necropsia_sistema s ON s.id = hc.id_sistema
                WHERE n.fecha = %s AND n.eliminado_en IS NULL
                GROUP BY n.id_lote, s.nombre, hc.nombre, s.orden
                ORDER BY n.id_lote, orden_sistema NULLS LAST, hc.nombre
            """, (fecha,))
            hallazgos = {}
            for fila in cur.fetchall():
                hallazgos.setdefault(fila['id_lote'], []).append({
                    'sistema': fila['sistema'],
                    'hallazgo': fila['hallazgo'],
                    'veces': fila['veces'],
                })
        finally:
            cur.close()
            conn.close()

        for f in filas:
            f['lesiones'] = lesiones.get(f['id_lote'], [])

            # Fotos agrupadas por sistema para el consolidado.
            grupos_fotos = []
            for foto in fotos.get(f['id_lote'], []):
                grupo = next((g for g in grupos_fotos if g['sistema'] == foto['sistema']), None)
                if grupo is None:
                    grupo = {'sistema': foto['sistema'], 'fotos': []}
                    grupos_fotos.append(grupo)
                grupo['fotos'].append(foto)
            f['fotos_sistema'] = grupos_fotos
            f['total_fotos'] = sum(len(g['fotos']) for g in grupos_fotos)

            # Lesiones (hallazgos) agrupadas por sistema.
            grupos_hall = []
            for item in hallazgos.get(f['id_lote'], []):
                grupo = next((g for g in grupos_hall if g['sistema'] == item['sistema']), None)
                if grupo is None:
                    grupo = {'sistema': item['sistema'], 'items': []}
                    grupos_hall.append(grupo)
                grupo['items'].append({'hallazgo': item['hallazgo'], 'veces': item['veces']})
            f['hallazgos_sistema'] = grupos_hall

            base = f.get('aves_iniciales') or 0

            # Semana de edad de la necropsia: manda sobre la fecha.
            registros = semana_prod.get(f['id_lote'], [])
            objetivo = f.get('semana')
            de_la_semana = next(
                (r for r in registros if objetivo is not None and r.get('sem_prod') == objetivo),
                None
            )

            # Peso: el de esa misma semana; si no tiene, la semana anterior con peso.
            con_peso = [r for r in registros
                        if r.get('peso_ave_real') and str(r['peso_ave_real']).strip()]
            if de_la_semana and de_la_semana.get('peso_ave_real') \
                    and str(de_la_semana['peso_ave_real']).strip():
                f['peso_lote'] = _peso(de_la_semana['peso_ave_real'])
            else:
                if objetivo is not None:
                    previos = [r for r in con_peso if r.get('sem_prod') is not None
                               and r['sem_prod'] < objetivo]
                else:
                    previos = [r for r in con_peso
                               if r.get('fecha_fin') and r['fecha_fin'] <= fecha]
                if previos:
                    f['peso_lote'] = _peso(max(previos, key=lambda r: r['sem_prod'])['peso_ave_real'])
                elif con_peso:
                    f['peso_lote'] = _peso(min(con_peso, key=lambda r: r['sem_prod'])['peso_ave_real'])
                else:
                    f['peso_lote'] = None

            # Mortalidad: de la semana de edad; si no existe, la última anterior.
            fuente = de_la_semana
            if not fuente:
                if objetivo is not None:
                    previos = [r for r in registros if r.get('sem_prod') is not None
                               and r['sem_prod'] < objetivo]
                else:
                    previos = [r for r in registros
                               if r.get('fecha_fin') and r['fecha_fin'] <= fecha]
                fuente = max(previos, key=lambda r: r['sem_prod']) if previos else None

            if fuente:
                f['mortalidad_sem'] = _pct_texto(fuente.get('percent_mort_sem'))
                acum = fuente.get('porcentaje_mort_acum_graf')
                if acum is None:
                    acum = fuente.get('percent_mort_acum')
                f['mortalidad_acu'] = _pct_texto(acum)
            else:
                f['mortalidad_sem'] = None
                f['mortalidad_acu'] = None

            # Respaldo: si la semana no tiene datos, se calcula con reporte_diario.
            for clave, muertas in (('mortalidad_sem', f.get('muertas_sem')),
                                   ('mortalidad_acu', f.get('muertas_acu'))):
                if f.get(clave) is not None:
                    continue
                if base and muertas is not None:
                    f[clave] = round(float(muertas) * 100 / float(base), 2)
                else:
                    f[clave] = None

            for clave in ('peso_min', 'peso_max', 'peso_promedio'):
                f[clave] = _num(f.get(clave))
        return filas

    @staticmethod
    def guardar_imagen(id_ave, datos, mime, id_sistema=None, orden=1, nombre=None):
        """Guarda una foto de un ave: archivo en disco + registro en base."""
        import hashlib
        import uuid as uuidlib

        extensiones = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp'}
        ext = extensiones.get(mime, 'jpg')

        # Deduplicación por contenido.
        sha = hashlib.sha256(datos).hexdigest()

        conn = get_db_connection()
        cur = conn.cursor()
        ruta_nueva = None
        try:
            cur.execute("SELECT id, ruta_orig FROM archivo WHERE sha256 = %s", (sha,))
            existente = cur.fetchone()

            if existente:
                id_archivo = existente[0]
            else:
                identificador = str(uuidlib.uuid4())
                relativa = 'necropsias/%s.%s' % (identificador, ext)
                absoluta = os.path.join(RAIZ_ARCHIVOS, 'necropsias',
                                        '%s.%s' % (identificador, ext))
                os.makedirs(os.path.dirname(absoluta), exist_ok=True)
                with open(absoluta, 'wb') as f:
                    f.write(datos)
                ruta_nueva = absoluta

                cur.execute("""
                    INSERT INTO archivo (uuid, sha256, mime, bytes, ruta_orig)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                """, (identificador, sha, mime, len(datos), relativa))
                id_archivo = cur.fetchone()[0]

            # Un registro por (ave, sistema, orden): reemplaza si ya existía.
            # Con id_sistema NULL el índice único no detecta duplicados, así que
            # se busca explícitamente para que un reintento offline no duplique fotos.
            id_existente = None
            if id_sistema is None:
                cur.execute("""
                    SELECT id FROM necropsia_imagen
                     WHERE id_ave = %s AND id_sistema IS NULL AND orden = %s
                     LIMIT 1
                """, (id_ave, orden))
                fila_img = cur.fetchone()
                id_existente = fila_img[0] if fila_img else None
            if id_existente is not None:
                cur.execute("""
                    UPDATE necropsia_imagen
                       SET id_archivo = %s, descripcion = %s
                     WHERE id = %s
                    RETURNING id
                """, (id_archivo, nombre, id_existente))
                id_imagen = cur.fetchone()[0]
            else:
                cur.execute("""
                    INSERT INTO necropsia_imagen (id_ave, id_sistema, orden, id_archivo, descripcion)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (id_ave, id_sistema, orden)
                    DO UPDATE SET id_archivo = EXCLUDED.id_archivo,
                                  descripcion = EXCLUDED.descripcion
                    RETURNING id
                """, (id_ave, id_sistema, orden, id_archivo, nombre))
                id_imagen = cur.fetchone()[0]
            conn.commit()
        except Exception:
            conn.rollback()
            if ruta_nueva and os.path.isfile(ruta_nueva):
                try:
                    os.remove(ruta_nueva)
                except OSError:
                    pass
            raise
        finally:
            cur.close()
            conn.close()

        return id_imagen

    @staticmethod
    def eliminar(id_necropsia):
        """Borra la necropsia con aves, hallazgos, imágenes y archivos."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT id FROM necropsia WHERE id = %s", (id_necropsia,))
            if not cur.fetchone():
                raise ValueError('La necropsia no existe o ya fue eliminada.')

            cur.execute("SELECT count(*) FROM necropsia_ave WHERE id_necropsia = %s",
                        (id_necropsia,))
            aves = cur.fetchone()[0]

            cur.execute("""
                SELECT count(*) FROM necropsia_hallazgo h
                  JOIN necropsia_ave a ON a.id = h.id_ave
                 WHERE a.id_necropsia = %s
            """, (id_necropsia,))
            hallazgos = cur.fetchone()[0]

            cur.execute("""
                SELECT DISTINCT ar.id, ar.ruta_orig
                  FROM necropsia_imagen i
                  JOIN necropsia_ave a ON a.id = i.id_ave
                  JOIN archivo ar ON ar.id = i.id_archivo
                 WHERE a.id_necropsia = %s
            """, (id_necropsia,))
            archivos = cur.fetchall()

            # Borra la necropsia: aves, hallazgos e imágenes caen en cascada.
            cur.execute("DELETE FROM necropsia WHERE id = %s", (id_necropsia,))
            if archivos:
                ids = [f[0] for f in archivos]
                cur.execute("DELETE FROM archivo WHERE id = ANY(%s)", (ids,))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

        # Archivos físicos: se borran después de confirmar la transacción.
        borrados = 0
        raiz = os.path.realpath(RAIZ_ARCHIVOS)
        for _, ruta_rel in archivos:
            if not ruta_rel:
                continue
            ruta = os.path.realpath(os.path.join(raiz, str(ruta_rel).replace('/', os.sep)))
            if not ruta.startswith(raiz + os.sep):
                continue
            try:
                if os.path.isfile(ruta):
                    os.remove(ruta)
                    borrados += 1
            except OSError:
                pass

        return {
            'aves': aves,
            'hallazgos': hallazgos,
            'imagenes': len(archivos),
            'archivos': borrados,
        }

    # ------------------------------------------------------------------
    # Indicadores de condiciones del ave
    # ------------------------------------------------------------------
    @staticmethod
    def indicadores_condiciones(desde=None, hasta=None, lotes=None):
        """Condición corporal y calcio por necropsia, con conteos y pesos.

        ``lotes`` puede ser None (todos) o una lista de nombres de lote.
        """
        if isinstance(lotes, str):
            lotes = [lotes]
        if lotes:
            lotes = [str(x).strip() for x in lotes if str(x).strip()] or None
        else:
            lotes = None

        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT
                    n.id,
                    n.fecha,
                    l.lote,
                    l.variedad,
                    l.marca_galpon,
                    COUNT(a.id) AS aves,
                    ROUND(AVG(a.peso), 1) AS peso_prom,
                    MAX(a.peso) AS peso_max,
                    MIN(a.peso) AS peso_min,
                    COUNT(*) FILTER (WHERE a.condicion_nivel = 3) AS cond_alto,
                    COUNT(*) FILTER (WHERE a.condicion_nivel = 2) AS cond_regular,
                    COUNT(*) FILTER (WHERE a.condicion_nivel = 1) AS cond_bajo,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 3) AS calcio_alto,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 2) AS calcio_regular,
                    COUNT(*) FILTER (WHERE a.calcio_nivel = 1) AS calcio_bajo
                FROM necropsia n
                JOIN cabecera_lotes l ON l.id = n.id_lote
                LEFT JOIN necropsia_ave a ON a.id_necropsia = n.id
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY n.id, n.fecha, l.lote, l.variedad, l.marca_galpon
                ORDER BY n.fecha, l.lote
            """, {'desde': desde, 'hasta': hasta, 'lotes': lotes})
            filas = [dict(f) for f in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

        for f in filas:
            f['fecha'] = _fecha(f['fecha'])
            f['variedad'] = (f.get('variedad') or '').strip()
            f['marca_galpon'] = (f.get('marca_galpon') or '').strip()
            aves = f.get('aves') or 0
            for campo in ('peso_prom', 'peso_max', 'peso_min'):
                f[campo] = _num(f.get(campo))
            for grupo in ('cond', 'calcio'):
                alto = f.get(grupo + '_alto') or 0
                regular = f.get(grupo + '_regular') or 0
                bajo = f.get(grupo + '_bajo') or 0
                f[grupo + '_pct_alto'] = round(alto * 100 / aves, 1) if aves else 0
                f[grupo + '_pct_regular'] = round(regular * 100 / aves, 1) if aves else 0
                f[grupo + '_pct_bajo'] = round(bajo * 100 / aves, 1) if aves else 0
        return filas

    @staticmethod
    def indicadores_lesiones(desde=None, hasta=None, lotes=None):
        """Consolidado de lesiones encontradas por sistema y necropsia.

        Devuelve las necropsias del período (columnas) y, por sistema, las
        lesiones del catálogo con la cantidad de aves afectadas en cada una.
        """
        if isinstance(lotes, str):
            lotes = [lotes]
        if lotes:
            lotes = [str(x).strip() for x in lotes if str(x).strip()] or None
        else:
            lotes = None

        params = {'desde': desde, 'hasta': hasta, 'lotes': lotes}
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT n.id, n.fecha, l.lote, l.variedad, l.marca_galpon,
                       (SELECT count(*) FROM necropsia_ave a
                         WHERE a.id_necropsia = n.id) AS aves
                FROM necropsia n
                JOIN cabecera_lotes l ON l.id = n.id_lote
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                ORDER BY n.fecha DESC, l.lote
            """, params)
            necropsias = [{
                'id': f['id'],
                'fecha': _fecha(f['fecha']),
                'lote': f['lote'],
                'aves': int(_num(f['aves']) or 0),
                'variedad': (f['variedad'] or '').strip(),
                'marca_galpon': (f['marca_galpon'] or '').strip(),
            } for f in cur.fetchall()]

            cur.execute("""
                SELECT s.id AS id_sistema, s.nombre AS sistema,
                       s.orden AS orden_sistema,
                       h.id AS id_lesion, h.nombre AS lesion,
                       h.orden AS orden_lesion
                FROM necropsia_sistema s
                JOIN necropsia_hallazgo_catalogo h ON h.id_sistema = s.id
                ORDER BY s.orden, h.orden, h.nombre
            """)
            catalogo = cur.fetchall()

            cur.execute("""
                SELECT s.id AS id_sistema, h.id AS id_lesion,
                       n.id AS id_necropsia, COUNT(DISTINCT a.id) AS aves
                FROM necropsia_hallazgo nh
                JOIN necropsia_ave a ON a.id = nh.id_ave
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
                JOIN necropsia_sistema s ON s.id = h.id_sistema
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY s.id, h.id, n.id
            """, params)
            hallazgos = cur.fetchall()
        finally:
            cur.close()
            conn.close()

        sistemas = {}
        for fila in catalogo:
            sis = sistemas.setdefault(fila['id_sistema'], {
                'id': fila['id_sistema'],
                'nombre': fila['sistema'],
                'orden': fila['orden_sistema'],
                'lesiones': {},
            })
            sis['lesiones'].setdefault(fila['id_lesion'], {
                'id': fila['id_lesion'],
                'nombre': fila['lesion'],
                'orden': fila['orden_lesion'],
                'valores': {},
                'total': 0,
            })

        for fila in hallazgos:
            sis = sistemas.get(fila['id_sistema'])
            if not sis:
                continue
            lesion = sis['lesiones'].setdefault(fila['id_lesion'], {
                'id': fila['id_lesion'],
                'nombre': 'Lesión %s' % fila['id_lesion'],
                'orden': 999,
                'valores': {},
                'total': 0,
            })
            cantidad = int(_num(fila['aves']) or 0)
            if not cantidad:
                continue
            lesion['valores'][fila['id_necropsia']] = cantidad
            lesion['total'] += cantidad

        resultado = []
        for sis in sorted(sistemas.values(), key=lambda s: (s['orden'], s['nombre'])):
            lesiones = sorted(sis['lesiones'].values(),
                              key=lambda l: (l['orden'], l['nombre']))
            resultado.append({
                'id': sis['id'],
                'nombre': sis['nombre'],
                'orden': sis['orden'],
                'lesiones': lesiones,
                'con_datos': any(l['total'] for l in lesiones),
            })

        return {'necropsias': necropsias, 'sistemas': resultado}

    @staticmethod
    def indicadores_causas(desde=None, hasta=None, lotes=None):
        """Causa de muerte por necropsia: columnas de necropsias y filas de causas."""
        if isinstance(lotes, str):
            lotes = [lotes]
        if lotes:
            lotes = [str(x).strip() for x in lotes if str(x).strip()] or None
        else:
            lotes = None

        params = {'desde': desde, 'hasta': hasta, 'lotes': lotes}
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT n.id, n.fecha, l.lote, l.variedad, l.marca_galpon,
                       (SELECT count(*) FROM necropsia_ave a
                         WHERE a.id_necropsia = n.id) AS aves
                FROM necropsia n
                JOIN cabecera_lotes l ON l.id = n.id_lote
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                ORDER BY n.fecha DESC, l.lote
            """, params)
            necropsias = [{
                'id': f['id'],
                'fecha': _fecha(f['fecha']),
                'lote': f['lote'],
                'aves': int(_num(f['aves']) or 0),
                'variedad': (f['variedad'] or '').strip(),
                'marca_galpon': (f['marca_galpon'] or '').strip(),
            } for f in cur.fetchall()]

            cur.execute("SELECT id, nombre FROM necropsia_causa_muerte ORDER BY nombre")
            causas = {
                f['id']: {'id': f['id'], 'nombre': f['nombre'],
                          'valores': {}, 'total': 0}
                for f in cur.fetchall()
            }

            cur.execute("""
                SELECT c.id AS id_causa, n.id AS id_necropsia,
                       COUNT(a.id) AS aves
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY c.id, n.id
            """, params)
            for fila in cur.fetchall():
                causa = causas.get(fila['id_causa'])
                if not causa:
                    continue
                cantidad = int(_num(fila['aves']) or 0)
                if not cantidad:
                    continue
                causa['valores'][fila['id_necropsia']] = cantidad
                causa['total'] += cantidad

            # Aves sin causa asignada.
            cur.execute("""
                SELECT n.id AS id_necropsia, COUNT(a.id) AS aves
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                WHERE n.eliminado_en IS NULL AND a.id_causa IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY n.id
            """, params)
            sin_causa = {'id': 0, 'nombre': 'SIN CAUSA ASIGNADA',
                         'valores': {}, 'total': 0}
            for fila in cur.fetchall():
                cantidad = int(_num(fila['aves']) or 0)
                if cantidad:
                    sin_causa['valores'][fila['id_necropsia']] = cantidad
                    sin_causa['total'] += cantidad
        finally:
            cur.close()
            conn.close()

        lista = list(causas.values())
        if sin_causa['total']:
            lista.append(sin_causa)

        return {'necropsias': necropsias, 'causas': lista}

    @staticmethod
    def indicadores_causas_por_lote(desde=None, hasta=None, lotes=None):
        """Causas más frecuentes de muerte en cada lote para el período."""
        if isinstance(lotes, str):
            lotes = [lotes]
        if lotes:
            lotes = [str(x).strip() for x in lotes if str(x).strip()] or None
        else:
            lotes = None

        params = {'desde': desde, 'hasta': hasta, 'lotes': lotes}
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT l.lote, c.nombre AS causa, COUNT(a.id) AS aves
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY l.lote, c.nombre
                ORDER BY l.lote, count(a.id) DESC, c.nombre
            """, params)
            filas = cur.fetchall()

            cur.execute("""
                SELECT l.lote, MAX(l.variedad) AS variedad,
                       MAX(l.marca_galpon) AS marca_galpon,
                       COUNT(a.id) AS total
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                WHERE n.eliminado_en IS NULL
                  AND (%(desde)s IS NULL OR n.fecha >= %(desde)s)
                  AND (%(hasta)s IS NULL OR n.fecha <= %(hasta)s)
                  AND (%(lotes)s IS NULL OR l.lote = ANY(%(lotes)s))
                GROUP BY l.lote
            """, params)
            totales = cur.fetchall()
        finally:
            cur.close()
            conn.close()

        por_lote = {}
        for fila in filas:
            reg = por_lote.setdefault(fila['lote'], {
                'lote': fila['lote'], 'total': 0, 'causas': [],
                'variedad': '', 'marca_galpon': '',
            })
            aves = int(_num(fila['aves']) or 0)
            if aves:
                reg['causas'].append({'nombre': fila['causa'], 'aves': aves})

        for fila in totales:
            reg = por_lote.setdefault(fila['lote'], {
                'lote': fila['lote'], 'total': 0, 'causas': [],
                'variedad': '', 'marca_galpon': '',
            })
            reg['total'] = int(_num(fila['total']) or 0)
            reg['variedad'] = (fila['variedad'] or '').strip()
            reg['marca_galpon'] = (fila['marca_galpon'] or '').strip()

        def clave_lote(nombre):
            partes = str(nombre).split('-')
            pref = int(partes[0]) if partes[0].isdigit() else 0
            cons = 0
            if len(partes) > 1 and partes[1].isdigit():
                cons = int(partes[1])
            return (-pref, -cons, str(nombre))

        resultado = []
        for nombre in sorted(por_lote, key=clave_lote):
            reg = por_lote[nombre]
            reg['causas'].sort(key=lambda c: (-c['aves'], c['nombre']))
            reg['causas'] = reg['causas'][:3]
            for causa in reg['causas']:
                causa['pct'] = (round(causa['aves'] * 100 / reg['total'], 1)
                                if reg['total'] else 0)
            resultado.append(reg)
        return resultado

    @staticmethod
    def ruta_archivo(uuid):
        """Devuelve (ruta_absoluta, mime) si el archivo existe dentro de la raíz."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT ruta_orig, mime FROM archivo WHERE uuid = %s", (uuid,))
            fila = cur.fetchone()
            if not fila:
                return None, None
            ruta_rel, mime = fila
        finally:
            cur.close()
            conn.close()

        raiz = os.path.realpath(RAIZ_ARCHIVOS)
        ruta = os.path.realpath(os.path.join(raiz, ruta_rel.replace('/', os.sep)))
        if not ruta.startswith(raiz + os.sep) or not os.path.isfile(ruta):
            return None, None
        return ruta, mime

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    @staticmethod
    def crear(datos, usuario_id=None):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (datos['lote'],))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El lote no existe en gestión de lotes.')
            id_lote = fila[0]

            cur.execute("""
                INSERT INTO necropsia
                    (id_origen, id_lote, id_cuidador, id_responsable, fecha, anamnesis,
                     toma_muestras, descripcion, observaciones, creado_por, id_cliente, origen)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                datos.get('id_origen'), id_lote, datos.get('id_cuidador'),
                datos.get('id_responsable'), datos['fecha'], datos.get('anamnesis'),
                bool(datos.get('toma_muestras')), datos.get('descripcion'),
                datos.get('observaciones'), usuario_id, datos.get('id_cliente'),
                'offline' if datos.get('origen') == 'offline' else 'online',
            ))
            nuevo = cur.fetchone()[0]
            conn.commit()
            return nuevo
        except psycopg2.errors.UniqueViolation:
            # Reintento de una captura offline: devuelve la que ya existe.
            conn.rollback()
            cliente = datos.get('id_cliente')
            if cliente:
                cur.execute("SELECT id FROM necropsia WHERE id_cliente = %s", (cliente,))
                fila = cur.fetchone()
                if fila:
                    return fila[0]
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def actualizar(id_necropsia, datos):
        """Actualiza los datos generales de una necropsia."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (datos['lote'],))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El lote no existe en gestión de lotes.')
            id_lote = fila[0]

            cur.execute("""
                UPDATE necropsia
                   SET id_lote = %s,
                       id_cuidador = %s,
                       id_responsable = %s,
                       fecha = %s,
                       anamnesis = %s,
                       toma_muestras = %s,
                       descripcion = %s,
                       observaciones = %s,
                       actualizado_en = now()
                 WHERE id = %s AND eliminado_en IS NULL
                 RETURNING id
            """, (
                id_lote, datos.get('id_cuidador'), datos.get('id_responsable'),
                datos['fecha'], datos.get('anamnesis'), bool(datos.get('toma_muestras')),
                datos.get('descripcion'), datos.get('observaciones'), id_necropsia,
            ))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('La necropsia no existe o fue eliminada.')
            conn.commit()
            return fila[0]
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def detalle_ave(id_ave):
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute("""
                SELECT a.id, a.id_necropsia, a.numero_ave, a.peso, a.condicion,
                       a.condicion_nivel, a.calificacion_calcio, a.calcio_nivel,
                       a.condicion_ave, a.id_causa, a.descripcion, a.duplicado_de,
                       c.nombre AS causa, l.lote, n.fecha
                FROM necropsia_ave a
                JOIN necropsia n ON n.id = a.id_necropsia
                JOIN cabecera_lotes l ON l.id = n.id_lote
                LEFT JOIN necropsia_causa_muerte c ON c.id = a.id_causa
                WHERE a.id = %s
            """, (id_ave,))
            fila = cur.fetchone()
            if not fila:
                return None
            d = dict(fila)
            d['fecha'] = _fecha(d['fecha'])
            d['peso'] = _num(d['peso'])
            return d
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def actualizar_ave(id_ave, datos):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE necropsia_ave
                   SET numero_ave = %s, peso = %s, condicion = %s, condicion_nivel = %s,
                       calificacion_calcio = %s, calcio_nivel = %s, condicion_ave = %s,
                       id_causa = %s, descripcion = %s
                 WHERE id = %s
                 RETURNING id_necropsia
            """, (
                datos['numero_ave'], datos.get('peso'), datos.get('condicion'),
                datos.get('condicion_nivel'), datos.get('calificacion_calcio'),
                datos.get('calcio_nivel'), datos.get('condicion_ave'),
                datos.get('id_causa'), datos.get('descripcion'), id_ave,
            ))
            fila = cur.fetchone()
            if not fila:
                raise ValueError('El ave no existe.')
            conn.commit()
            return fila[0]
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            raise ValueError('Ya existe otra ave con ese número en la necropsia.')
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def agregar_ave(id_necropsia, datos):
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            numero = datos.get('numero_ave')
            if not numero:
                cur.execute("SELECT coalesce(max(numero_ave), 0) + 1 FROM necropsia_ave WHERE id_necropsia = %s", (id_necropsia,))
                numero = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO necropsia_ave
                    (id_necropsia, numero_ave, peso, condicion, condicion_nivel,
                     calificacion_calcio, calcio_nivel, condicion_ave, id_causa,
                     descripcion, id_cliente)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                id_necropsia, numero, datos.get('peso'), datos.get('condicion'),
                datos.get('condicion_nivel'), datos.get('calificacion_calcio'),
                datos.get('calcio_nivel'), datos.get('condicion_ave'),
                datos.get('id_causa'), datos.get('descripcion'), datos.get('id_cliente'),
            ))
            nuevo = cur.fetchone()[0]
            conn.commit()
            return nuevo
        except psycopg2.errors.UniqueViolation:
            # Reintento de una cola offline: si el ave ya se creó en un intento
            # anterior, devolver su id en lugar de fallar y dejar el registro atascado.
            conn.rollback()
            cliente = datos.get('id_cliente')
            if cliente:
                cur.execute("""
                    SELECT id FROM necropsia_ave
                     WHERE id_cliente = %s AND id_necropsia = %s
                """, (cliente, id_necropsia))
                fila = cur.fetchone()
                if fila:
                    return fila[0]
            numero = datos.get('numero_ave')
            if numero:
                cur.execute("""
                    SELECT id, id_cliente FROM necropsia_ave
                     WHERE id_necropsia = %s AND numero_ave = %s AND duplicado_de IS NULL
                     LIMIT 1
                """, (id_necropsia, numero))
                fila = cur.fetchone()
                if fila and fila[1] is None:
                    # Cola antigua que aún no enviaba id_cliente: adoptar el ave existente.
                    if cliente:
                        cur.execute("UPDATE necropsia_ave SET id_cliente = %s WHERE id = %s",
                                    (cliente, fila[0]))
                        conn.commit()
                    return fila[0]
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def guardar_hallazgos(id_ave, hallazgos, reemplazar=False):
        """Upsert de hallazgos de un ave. Lista de {id_hallazgo, nivel, observacion}."""
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            if reemplazar:
                ids = [h['id_hallazgo'] for h in hallazgos]
                if ids:
                    cur.execute("""DELETE FROM necropsia_hallazgo
                                   WHERE id_ave = %s AND NOT (id_hallazgo = ANY(%s))""",
                                (id_ave, ids))
                else:
                    cur.execute("DELETE FROM necropsia_hallazgo WHERE id_ave = %s", (id_ave,))

            for h in hallazgos:
                cur.execute("""
                    INSERT INTO necropsia_hallazgo (id_ave, id_hallazgo, nivel, observacion, id_cliente)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (id_ave, id_hallazgo) DO UPDATE
                    SET nivel = EXCLUDED.nivel,
                        observacion = EXCLUDED.observacion
                """, (id_ave, h['id_hallazgo'], int(h.get('nivel', 0)),
                      h.get('observacion'), h.get('id_cliente')))
            conn.commit()
            return len(hallazgos)
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()
