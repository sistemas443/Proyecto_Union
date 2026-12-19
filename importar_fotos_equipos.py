# -*- coding: utf-8 -*-
"""Importa las fotos de los equipos desde una carpeta local o de Drive.

Uso:
    python importar_fotos_equipos.py "RUTA_DE_LA_CARPETA"

Busca recursivamente los archivos cuyo nombre o ruta relativa coincidan con
las referencias de imagen guardadas desde AppSheet en
`general_hoja_vida_equipos.imagen`, los copia a
`static/uploads/ga/equipos/` y actualiza la ruta en la base de datos.

Las fotos ya cargadas desde el modulo se conservan salvo que se pase
`--forzar`.
"""
import os
import shutil
import sys

from models.base import get_ga_connection

BASE = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(BASE, 'static', 'uploads', 'ga', 'equipos')
EXTENSIONES = ('.jpg', '.jpeg', '.png', '.webp')


def construir_indice(origen):
    indice = {}
    for raiz, _carpetas, archivos in os.walk(origen):
        for archivo in archivos:
            if os.path.splitext(archivo)[1].lower() not in EXTENSIONES:
                continue
            ruta = os.path.join(raiz, archivo)
            relativa = os.path.relpath(ruta, origen).replace('\\', '/')
            for clave in (relativa.lower(), archivo.lower()):
                indice.setdefault(clave, ruta)
    return indice


def normalizar_ref(ref):
    return str(ref or '').strip().replace('\\', '/').lstrip('./')


def main():
    args = [a for a in sys.argv[1:] if a != '--forzar']
    forzar = '--forzar' in sys.argv[1:]
    if not args:
        print('Uso: python importar_fotos_equipos.py "RUTA_DE_LA_CARPETA" [--forzar]')
        return 1
    origen = os.path.abspath(args[0])
    if not os.path.isdir(origen):
        print('La carpeta no existe:', origen)
        return 1

    indice = construir_indice(origen)
    print('Archivos de imagen indexados en origen:', len(indice))

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, nombre_equipo, codigo_identificacion, imagen
            FROM general_hoja_vida_equipos
            ORDER BY id
            """
        )
        equipos = cur.fetchall()
        os.makedirs(DESTINO, exist_ok=True)
        copiadas = omitidas = sin_foto = 0
        destinos_usados = {}
        for id_equipo, nombre, codigo, imagen in equipos:
            ref = normalizar_ref(imagen)
            if not ref:
                sin_foto += 1
                continue
            if ref.startswith('uploads/ga/equipos/') and not forzar:
                omitidas += 1
                continue
            fuente = None
            for clave in (ref.lower(), os.path.basename(ref).lower()):
                if clave in indice:
                    fuente = indice[clave]
                    break
            if not fuente:
                sin_foto += 1
                continue
            nombre_archivo = os.path.basename(ref) or os.path.basename(fuente)
            destino = os.path.join(DESTINO, nombre_archivo)
            ruta_anterior = destinos_usados.get(nombre_archivo)
            if ruta_anterior and ruta_anterior != id_equipo:
                print('  aviso: nombre repetido, se sobrescribe', nombre_archivo,
                      'para', id_equipo, '(antes', ruta_anterior + ')')
            shutil.copy2(fuente, destino)
            ruta_bd = 'uploads/ga/equipos/' + nombre_archivo
            cur.execute(
                """
                UPDATE general_hoja_vida_equipos
                SET imagen = %s, actualizado_en = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (ruta_bd, id_equipo),
            )
            destinos_usados[nombre_archivo] = id_equipo
            copiadas += 1
            print('  OK:', (codigo or id_equipo), '-', nombre, '->', nombre_archivo)
        conn.commit()
        print('Fotos importadas:', copiadas, '| ya locales:', omitidas,
              '| sin archivo de origen:', sin_foto)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
