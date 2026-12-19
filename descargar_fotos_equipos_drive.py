# -*- coding: utf-8 -*-
"""Descarga fotos de equipos desde una carpeta publica de Google Drive.

Uso:
    python descargar_fotos_equipos_drive.py "URL_O_ID_DE_LA_CARPETA" [--forzar]

Descarga las imagenes cuyo nombre coincide con la referencia guardada en
`general_hoja_vida_equipos.imagen`, las guarda en
`static/uploads/ga/equipos/` y actualiza la ruta en la base de datos.
"""
import html
import os
import re
import sys
import unicodedata
import urllib.request

from models.base import get_ga_connection

BASE = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(BASE, 'static', 'uploads', 'ga', 'equipos')
EXTENSIONES = ('.jpg', '.jpeg', '.png', '.webp')
MAX_BYTES = 15 * 1024 * 1024
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'


def extraer_id_carpeta(texto):
    url = (texto or '').strip()
    m = re.search(r'/folders/([A-Za-z0-9_-]{10,})', url)
    if m:
        return m.group(1)
    m = re.search(r'[?&]id=([A-Za-z0-9_-]{10,})', url)
    if m:
        return m.group(1)
    if re.fullmatch(r'[A-Za-z0-9_-]{10,}', url):
        return url
    return None


def listar_carpeta(folder_id):
    url = 'https://drive.google.com/embeddedfolderview?id=%s#list' % folder_id
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read().decode('utf-8', 'replace')
    entradas = []
    patron = re.compile(
        r'id="entry-([A-Za-z0-9_-]{20,})".*?flip-entry-title">([^<]+)</div>',
        re.S,
    )
    for m in patron.finditer(data):
        entradas.append((m.group(1), html.unescape(m.group(2)).strip()))
    if not entradas:
        ids = re.findall(r'id="entry-([A-Za-z0-9_-]{20,})"', data)
        nombres = re.findall(r'flip-entry-title">([^<]+)</div>', data)
        entradas = [
            (fid, html.unescape(nombre).strip())
            for fid, nombre in zip(ids, nombres)
        ]
    return entradas


def limpiar_nombre(nombre):
    nombre = unicodedata.normalize('NFC', html.unescape(nombre))
    nombre = nombre.replace('\\', '/').split('/')[-1]
    nombre = re.sub(r'[<>:"/\\|?*]+', '_', nombre).strip()
    return nombre


def descargar_archivo(file_id):
    url = 'https://drive.google.com/uc?export=download&id=%s' % file_id
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=90) as resp:
        datos = resp.read(MAX_BYTES + 1)
    if not datos or len(datos) > MAX_BYTES:
        raise ValueError('archivo vacio o demasiado grande')
    es_imagen = (
        datos.startswith(b'\xff\xd8\xff')
        or datos.startswith(b'\x89PNG\r\n\x1a\n')
        or (len(datos) >= 12 and datos.startswith(b'RIFF') and datos[8:12] == b'WEBP')
    )
    if not es_imagen:
        raise ValueError('la respuesta no es una imagen')
    return datos


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    forzar = '--forzar' in sys.argv[1:]
    if not args:
        print('Uso: python descargar_fotos_equipos_drive.py "URL_O_ID_CARPETA" [--forzar]')
        return 1
    folder_id = extraer_id_carpeta(args[0])
    if not folder_id:
        print('No se pudo reconocer el ID de la carpeta de Drive:', args[0])
        return 1

    entradas = listar_carpeta(folder_id)
    print('Carpeta Drive:', folder_id, '| archivos listados:', len(entradas))

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, nombre_equipo, codigo_identificacion, imagen
            FROM general_hoja_vida_equipos
            """
        )
        filas = cur.fetchall()
        os.makedirs(DESTINO, exist_ok=True)

        descargados = actualizados = sin_equipo = fallidos = 0
        for file_id, nombre_original in entradas:
            nombre = limpiar_nombre(nombre_original)
            extension = os.path.splitext(nombre)[1].lower()
            if extension not in EXTENSIONES:
                print('  omitido (no es imagen):', nombre)
                continue
            refs = [
                fila for fila in filas
                if os.path.basename((fila[3] or '').replace('\\', '/')).lower()
                == nombre.lower()
            ]
            if not refs:
                print('  sin equipo que coincida:', nombre)
                sin_equipo += 1
                continue

            destino = os.path.join(DESTINO, nombre)
            if not os.path.isfile(destino) or forzar:
                try:
                    datos = descargar_archivo(file_id)
                except Exception as error:
                    print('  error descargando', nombre, '->', error)
                    fallidos += 1
                    continue
                with open(destino, 'wb') as salida:
                    salida.write(datos)
                descargados += 1
            ruta_bd = 'uploads/ga/equipos/' + nombre
            for id_equipo, nombre_eq, codigo, _imagen in refs:
                cur.execute(
                    """
                    UPDATE general_hoja_vida_equipos
                    SET imagen = %s, actualizado_en = CURRENT_TIMESTAMP
                    WHERE id = %s
                    """,
                    (ruta_bd, id_equipo),
                )
                actualizados += 1
                print('  OK:', (codigo or id_equipo), '-', nombre_eq, '->', nombre)
        conn.commit()
        print('Resumen: descargadas=%d | equipos actualizados=%d | sin equipo=%d | fallidas=%d'
              % (descargados, actualizados, sin_equipo, fallidos))
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
