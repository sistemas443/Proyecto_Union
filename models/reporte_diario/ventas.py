# models/reporte_diario/ventas.py
"""Clientes y ventas de aves registradas en la columna "Otros" del Reporte Diario."""

from datetime import date

import psycopg2.extras

from models.base import get_db_connection

TABLA_CLIENTES = 'cliente_venta_aves'
TABLA_VENTAS = 'reporte_diario_ventas_aves'
MAX_AVES_LINEA = 10_000_000
MAX_LINEAS_DIA = 100


def _limpiar_nombre(nombre):
    texto = ' '.join(str(nombre if nombre is not None else '').split())
    if not texto:
        raise ValueError('Escribe el nombre del cliente')
    if len(texto) > 150:
        raise ValueError('El nombre del cliente no puede superar 150 caracteres')
    return texto


def _a_entero(valor):
    if valor is None or valor == '':
        return 0
    limpio = ''.join(c for c in str(valor) if c.isdigit())
    return int(limpio) if limpio else 0


def tablas_disponibles():
    """True si la migración de clientes y ventas ya se ejecutó."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT to_regclass('public.cliente_venta_aves'), "
            "to_regclass('public.reporte_diario_ventas_aves')"
        )
        fila = cur.fetchone()
        return bool(fila and fila[0] and fila[1])
    except Exception as e:
        print(f"[VENTAS AVES] No se pudo verificar las tablas: {e}")
        return False
    finally:
        cur.close()
        conn.close()


def listar_clientes(solo_activos=False):
    """Catalogo de clientes ordenado por nombre."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = "SELECT id, nombre, activo FROM cliente_venta_aves"
        if solo_activos:
            sql += " WHERE activo = true"
        sql += " ORDER BY lower(nombre) ASC, id ASC"
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]
    except Exception as e:
        print(f"[VENTAS AVES] No se pudo leer el catalogo de clientes: {e}")
        return []
    finally:
        cur.close()
        conn.close()


def crear_cliente(nombre):
    """Crea un cliente. Si existe inactivo, lo reactiva con el nombre nuevo."""
    texto = _limpiar_nombre(nombre)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT id, nombre, activo FROM cliente_venta_aves WHERE lower(nombre) = lower(%s) LIMIT 1",
            (texto,),
        )
        existente = cur.fetchone()
        if existente:
            if existente['activo']:
                raise ValueError('Ya existe un cliente con ese nombre')
            cur.execute(
                """
                UPDATE cliente_venta_aves
                   SET nombre = %s, activo = true, actualizado_en = now()
                 WHERE id = %s
             RETURNING id, nombre, activo
                """,
                (texto, existente['id']),
            )
            fila = cur.fetchone()
            conn.commit()
            return dict(fila)

        cur.execute(
            """
            INSERT INTO cliente_venta_aves (nombre)
            VALUES (%s)
         RETURNING id, nombre, activo
            """,
            (texto,),
        )
        fila = cur.fetchone()
        conn.commit()
        return dict(fila)
    except ValueError:
        conn.rollback()
        raise
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError('Ya existe un cliente con ese nombre')
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_cliente(id_cliente, nombre=None, activo=None):
    """Renombra o activa/desactiva un cliente."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            "SELECT id, nombre, activo FROM cliente_venta_aves WHERE id = %s LIMIT 1",
            (id_cliente,),
        )
        actual = cur.fetchone()
        if not actual:
            raise ValueError('Cliente no encontrado')

        nuevo_nombre = actual['nombre']
        if nombre is not None:
            nuevo_nombre = _limpiar_nombre(nombre)
            cur.execute(
                "SELECT id FROM cliente_venta_aves "
                "WHERE lower(nombre) = lower(%s) AND id <> %s LIMIT 1",
                (nuevo_nombre, id_cliente),
            )
            if cur.fetchone():
                raise ValueError('Ya existe otro cliente con ese nombre')

        nuevo_activo = actual['activo'] if activo is None else bool(activo)

        cur.execute(
            """
            UPDATE cliente_venta_aves
               SET nombre = %s, activo = %s, actualizado_en = now()
             WHERE id = %s
         RETURNING id, nombre, activo
            """,
            (nuevo_nombre, nuevo_activo, id_cliente),
        )
        fila = cur.fetchone()
        conn.commit()
        return dict(fila)
    except ValueError:
        conn.rollback()
        raise
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise ValueError('Ya existe otro cliente con ese nombre')
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_cliente(id_cliente):
    """Elimina un cliente solo si no tiene ventas registradas."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM cliente_venta_aves WHERE id = %s", (id_cliente,))
        if not cur.fetchone():
            raise ValueError('Cliente no encontrado')
        cur.execute(
            "SELECT COUNT(*) FROM reporte_diario_ventas_aves WHERE id_cliente = %s",
            (id_cliente,),
        )
        if cur.fetchone()[0]:
            raise ValueError('El cliente tiene ventas registradas; desactívalo en lugar de eliminarlo')
        cur.execute("DELETE FROM cliente_venta_aves WHERE id = %s", (id_cliente,))
        conn.commit()
        return True
    except ValueError:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def otras_del_dia(id_lote, fecha):
    """Valor actual de la columna otras para el lote y la fecha."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT otras FROM reporte_diario WHERE id_lote = %s AND fecha = %s LIMIT 1",
            (id_lote, fecha),
        )
        fila = cur.fetchone()
        return int(fila[0]) if fila and fila[0] is not None else 0
    except Exception as e:
        print(f"[VENTAS AVES] No se pudo leer otras del día: {e}")
        return 0
    finally:
        cur.close()
        conn.close()


def listar_ventas_dia(id_lote, fecha):
    """Ventas registradas de un lote en una fecha."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT v.id, v.id_cliente, c.nombre AS cliente, c.activo AS cliente_activo,
                   v.aves, COALESCE(v.remision, '') AS remision
              FROM reporte_diario_ventas_aves v
              JOIN cliente_venta_aves c ON c.id = v.id_cliente
             WHERE v.id_lote = %s AND v.fecha = %s
             ORDER BY v.id ASC
            """,
            (id_lote, fecha),
        )
        salida = []
        for r in cur.fetchall():
            salida.append({
                'id': r['id'],
                'id_cliente': r['id_cliente'],
                'cliente': r['cliente'],
                'cliente_activo': bool(r['cliente_activo']),
                'aves': int(r['aves'] or 0),
                'remision': r['remision'] or '',
            })
        return salida
    except Exception as e:
        print(f"[VENTAS AVES] No se pudieron leer las ventas del día: {e}")
        return []
    finally:
        cur.close()
        conn.close()


def guardar_ventas_dia(id_lote, lote, fecha, ventas, usuario=None):
    """
    Reemplaza las ventas de un lote y fecha por la lista recibida.

    Cada linea: {'id_cliente', 'aves', 'remision'}. Acepta lista vacía para
    borrar todas las ventas del día.
    """
    if not isinstance(ventas, list):
        raise ValueError('La lista de ventas no es válida')
    if len(ventas) > MAX_LINEAS_DIA:
        raise ValueError(f'Máximo {MAX_LINEAS_DIA} ventas por día')

    limpias = []
    for item in ventas:
        if not isinstance(item, dict):
            raise ValueError('Hay una línea de venta con datos inválidos')
        try:
            id_cliente = int(item.get('id_cliente'))
        except (TypeError, ValueError):
            raise ValueError('Selecciona el cliente de cada venta')
        aves = _a_entero(item.get('aves'))
        if aves <= 0:
            raise ValueError('El número de aves de cada venta debe ser mayor que 0')
        if aves > MAX_AVES_LINEA:
            raise ValueError('El número de aves de la venta es demasiado grande')
        remision = str(item.get('remision') if item.get('remision') is not None else '').strip()
        if len(remision) > 60:
            raise ValueError('El número de remisión no puede superar 60 caracteres')
        limpias.append({
            'id_cliente': id_cliente,
            'aves': aves,
            'remision': remision or None,
        })

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        if limpias:
            ids = sorted({v['id_cliente'] for v in limpias})
            cur.execute(
                "SELECT id FROM cliente_venta_aves WHERE id = ANY(%s)",
                (ids,),
            )
            existentes = {r['id'] for r in cur.fetchall()}
            if any(i not in existentes for i in ids):
                raise ValueError('Hay una venta con un cliente que no existe')

        # Asegura la fila del día para guardar "otras" en el mismo reporte.
        cur.execute(
            """
            INSERT INTO reporte_diario (id_lote, lote, fecha)
            VALUES (%s, %s, %s)
            ON CONFLICT (id_lote, fecha) DO NOTHING
            """,
            (id_lote, lote, fecha),
        )

        cur.execute(
            "DELETE FROM reporte_diario_ventas_aves WHERE id_lote = %s AND fecha = %s",
            (id_lote, fecha),
        )
        for v in limpias:
            cur.execute(
                """
                INSERT INTO reporte_diario_ventas_aves
                    (id_lote, lote, fecha, id_cliente, aves, remision, registrado_por)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (id_lote, lote, fecha, v['id_cliente'], v['aves'], v['remision'], usuario),
            )
        conn.commit()
    except ValueError:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return listar_ventas_dia(id_lote, fecha)


def resumen_ventas_mes(id_lote, anio, mes):
    """{fecha: {'lineas': n, 'aves': total}} de un lote en el mes indicado."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT fecha, COUNT(*)::int AS lineas, COALESCE(SUM(aves), 0)::int AS aves
              FROM reporte_diario_ventas_aves
             WHERE id_lote = %s
               AND EXTRACT(YEAR  FROM fecha) = %s
               AND EXTRACT(MONTH FROM fecha) = %s
             GROUP BY fecha
            """,
            (id_lote, anio, mes),
        )
        return {
            fila[0]: {'lineas': int(fila[1] or 0), 'aves': int(fila[2] or 0)}
            for fila in cur.fetchall()
        }
    except Exception as e:
        print(f"[VENTAS AVES] No se pudo leer el resumen del mes: {e}")
        return {}
    finally:
        cur.close()
        conn.close()


def consolidado_mes(anio, mes, id_lote=None):
    """Ventas agrupadas por día para el consolidado (todas las sedes o un lote)."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = (
            "SELECT v.fecha, v.lote, c.nombre AS cliente, v.aves, "
            "       COALESCE(v.remision, '') AS remision "
            "  FROM reporte_diario_ventas_aves v "
            "  JOIN cliente_venta_aves c ON c.id = v.id_cliente "
            " WHERE EXTRACT(YEAR  FROM v.fecha) = %s "
            "   AND EXTRACT(MONTH FROM v.fecha) = %s "
        )
        params = [anio, mes]
        if id_lote is not None:
            sql += " AND v.id_lote = %s "
            params.append(id_lote)
        sql += " ORDER BY v.fecha ASC, v.id ASC"
        cur.execute(sql, tuple(params))
        filas = cur.fetchall()
    except Exception as e:
        print(f"[VENTAS AVES] No se pudo leer el consolidado: {e}")
        filas = []
    finally:
        cur.close()
        conn.close()

    dias = []
    por_dia = {}
    por_cliente = {}
    total_aves = 0
    for r in filas:
        fecha = r['fecha']
        clave = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        dia = por_dia.get(clave)
        if dia is None:
            dia = {
                'fecha': clave,
                'fecha_txt': fecha.strftime('%d/%m/%Y') if isinstance(fecha, date) else clave,
                'ventas': [],
                'total_aves': 0,
            }
            por_dia[clave] = dia
            dias.append(dia)
        aves = int(r['aves'] or 0)
        dia['ventas'].append({
            'cliente': r['cliente'],
            'aves': aves,
            'remision': r['remision'] or '',
            'lote': r['lote'],
        })
        dia['total_aves'] += aves
        total_aves += aves
        info = por_cliente.setdefault(r['cliente'], {'cliente': r['cliente'], 'aves': 0, 'lineas': 0})
        info['aves'] += aves
        info['lineas'] += 1

    clientes = sorted(por_cliente.values(), key=lambda x: (-x['aves'], x['cliente'].lower()))
    return {
        'dias': dias,
        'totales': {
            'aves': total_aves,
            'lineas': len(filas),
            'clientes': len(por_cliente),
        },
        'por_cliente': clientes,
    }
