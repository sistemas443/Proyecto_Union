"""Iconos personalizados de los encabezados de Produccion.

Las miniaturas se guardan en la base y se incrustan en el HTML (data URI) para
que el encabezado pinte el icono de inmediato, sin peticiones de imagen.
"""

import base64
import time

import psycopg2
import psycopg2.extras

from models.base import get_db_connection

# Cache corta por proceso: evita consultar la base en cada plantilla.
_CACHE = {'datos': None, 'expira': 0.0}
_TTL = 5.0
_LIMITE_INLINE = 16 * 1024


def invalidar_cache():
    """Fuerza a releer los iconos en la siguiente peticion."""
    _CACHE['datos'] = None
    _CACHE['expira'] = 0.0


def _data_uri(data, mime):
    if not data or not mime:
        return ''
    return 'data:{};base64,{}'.format(
        mime, base64.b64encode(bytes(data)).decode('ascii')
    )


def listar_iconos():
    """Filas con miniatura/original: {clave: {...}}."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT clave, icono_thumb, icono_thumb_mime,
                   icono_data, icono_mime, actualizado_en
            FROM produccion_iconos
            WHERE icono_thumb IS NOT NULL OR icono_data IS NOT NULL
            """
        )
        return {fila['clave']: dict(fila) for fila in cur.fetchall()}
    except Exception as e:
        print(f"[PRODUCCION ICONOS] No se pudieron leer los iconos: {e}")
        return {}
    finally:
        cur.close()
        conn.close()


def obtener_icono(clave):
    """Devuelve la fila con bytea/mime/nombre/actualizado_en o None."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            SELECT icono_data, icono_mime, icono_nombre,
                   icono_thumb, icono_thumb_mime, actualizado_en
            FROM produccion_iconos
            WHERE clave = %s
            """,
            (clave,),
        )
        fila = cur.fetchone()
        return dict(fila) if fila else None
    except Exception as e:
        print(f"[PRODUCCION ICONOS] No se pudo leer el icono: {e}")
        return None
    finally:
        cur.close()
        conn.close()


def guardar_icono(clave, icono_data, icono_mime, icono_nombre=None,
                  icono_thumb=None, icono_thumb_mime=None, usuario_id=None):
    """Inserta o reemplaza el icono de un encabezado."""
    binario = psycopg2.Binary(icono_data) if icono_data else None
    thumb = psycopg2.Binary(icono_thumb) if icono_thumb else None

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            """
            INSERT INTO produccion_iconos
                (clave, icono_data, icono_mime, icono_nombre,
                 icono_thumb, icono_thumb_mime, actualizado_en, actualizado_por)
            VALUES (%s, %s, %s, %s, %s, %s, now(), %s)
            ON CONFLICT (clave) DO UPDATE SET
                icono_data = EXCLUDED.icono_data,
                icono_mime = EXCLUDED.icono_mime,
                icono_nombre = EXCLUDED.icono_nombre,
                icono_thumb = EXCLUDED.icono_thumb,
                icono_thumb_mime = EXCLUDED.icono_thumb_mime,
                actualizado_en = now(),
                actualizado_por = EXCLUDED.actualizado_por
            RETURNING clave, actualizado_en
            """,
            (clave, binario, icono_mime, icono_nombre,
             thumb, icono_thumb_mime, usuario_id),
        )
        fila = dict(cur.fetchone())
        conn.commit()
        invalidar_cache()
        return fila
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def quitar_icono(clave):
    """Elimina el icono personalizado y deja el icono del codigo."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM produccion_iconos WHERE clave = %s", (clave,))
        conn.commit()
        invalidar_cache()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def iconos_inline():
    """{clave: src} con las miniaturas ya incrustadas en el HTML."""
    ahora = time.time()
    if _CACHE['datos'] is not None and ahora < _CACHE['expira']:
        return _CACHE['datos']

    iconos = {}
    for clave, fila in listar_iconos().items():
        data = fila.get('icono_thumb') or fila.get('icono_data')
        mime = fila.get('icono_thumb_mime') or fila.get('icono_mime')
        if not data or not mime:
            continue

        data = bytes(data)
        if len(data) <= _LIMITE_INLINE:
            iconos[clave] = _data_uri(data, mime)
            continue

        # Imagenes grandes (por ejemplo SVG): se sirven por URL con cache.
        from flask import url_for

        actualizado = fila.get('actualizado_en')
        version = int(actualizado.timestamp()) if actualizado else 0
        iconos[clave] = url_for(
            'produccion_iconos.icono_ver', clave=clave, v=version
        )

    _CACHE['datos'] = iconos
    _CACHE['expira'] = ahora + _TTL
    return iconos
