"""Expedientes de Vertimientos: archivos y metadata en master_ga.

Los documentos viven en la carpeta del proyecto
`CONTROL DE EXPEDIENTES (CORNARE)/VERTIMIENTOS/<año>/...` y los datos del
formulario (fecha, radicado, año, descripción) se guardan en la tabla
`ga_expedientes_vertimientos` de master_ga.
"""

import mimetypes
import os
import re
from datetime import date, datetime

from models import archivos
from models.base import get_ga_connection

RAIZ_VERTIMIENTOS = archivos.ruta_expedientes('VERTIMIENTOS')

EXTENSIONES_PERMITIDAS = ('.pdf', '.doc', '.docx', '.xls', '.xlsx')
TAMANO_MAXIMO = 200 * 1024 * 1024  # 200 MB por archivo

MIME_POR_EXT = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': ('application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.document'),
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': ('application/vnd.openxmlformats-officedocument.'
              'spreadsheetml.sheet'),
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.mp4': 'video/mp4',
    '.m4v': 'video/mp4',
    '.webm': 'video/webm',
    '.ogv': 'video/ogg',
    '.ogg': 'video/ogg',
    '.mov': 'video/quicktime',
}

TIPOS_ARCHIVO = {
    '.pdf': ('PDF', 'bxs-file-pdf', 'pdf', True),
    '.doc': ('Word', 'bxs-file-doc', 'word', False),
    '.docx': ('Word', 'bxs-file-doc', 'word', False),
    '.xls': ('Excel', 'bxs-spreadsheet', 'excel', False),
    '.xlsx': ('Excel', 'bxs-spreadsheet', 'excel', False),
    '.png': ('Imagen', 'bx-image', 'img', True),
    '.jpg': ('Imagen', 'bx-image', 'img', True),
    '.jpeg': ('Imagen', 'bx-image', 'img', True),
    '.gif': ('Imagen', 'bx-image', 'img', True),
    '.webp': ('Imagen', 'bx-image', 'img', True),
    '.zip': ('ZIP', 'bx-archive', 'archive', False),
    '.rar': ('RAR', 'bx-archive', 'archive', False),
    '.mp4': ('Video', 'bx-video', 'video', True),
    '.m4v': ('Video', 'bx-video', 'video', True),
    '.webm': ('Video', 'bx-video', 'video', True),
    '.ogv': ('Video', 'bx-video', 'video', True),
    '.ogg': ('Video', 'bx-video', 'video', True),
    '.mov': ('Video', 'bx-video', 'video', True),
    '.kmz': ('KMZ', 'bx-map', 'otro', False),
    '.lpk': ('LPK', 'bx-map', 'otro', False),
}

# Grupos para organizar los documentos por tipo dentro de cada carpeta.
CATEGORIAS_DOCUMENTO = (
    ('pdf', 'PDF', 'bxs-file-pdf', ('.pdf',)),
    ('word', 'Word', 'bxs-file-doc', ('.doc', '.docx')),
    ('excel', 'Excel', 'bxs-spreadsheet', ('.xls', '.xlsx')),
    ('imagenes', 'Imágenes', 'bx-image',
     ('.png', '.jpg', '.jpeg', '.gif', '.webp')),
    ('videos', 'Videos', 'bx-video',
     ('.mp4', '.m4v', '.webm', '.ogv', '.ogg', '.mov')),
    ('comprimidos', 'Archivos comprimidos', 'bx-archive', ('.zip', '.rar')),
    ('mapas', 'Mapas / GIS', 'bx-map', ('.kmz', '.lpk')),
    ('otros', 'Otros', 'bx-file', ()),
)
_ORDEN_CATEGORIAS = {
    clave: indice for indice, (clave, _n, _i, _e)
    in enumerate(CATEGORIAS_DOCUMENTO)
}

_TABLA_VERIFICADA = False


def _texto(valor):
    if valor is None:
        return ''
    return str(valor).strip()


def _fecha_iso(valor):
    if valor is None:
        return ''
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()[:10]
    return str(valor).strip()[:10]


def _tamano_txt(tamano):
    try:
        tamano = int(tamano or 0)
    except (TypeError, ValueError):
        tamano = 0
    if tamano < 1024:
        return '%d B' % tamano
    if tamano < 1024 * 1024:
        return '%.1f KB' % (tamano / 1024.0)
    return '%.1f MB' % (tamano / (1024.0 * 1024.0))


def _info_tipo(extension):
    return TIPOS_ARCHIVO.get(
        (extension or '').lower(),
        ('Archivo', 'bx-file', 'otro', False),
    )


def _categoria_documento(extension):
    """Devuelve (clave, nombre, icono) del grupo al que pertenece el archivo."""
    ext = (extension or '').lower()
    for clave, nombre, icono, extensiones in CATEGORIAS_DOCUMENTO:
        if ext in extensiones:
            return clave, nombre, icono
    return 'otros', 'Otros', 'bx-file'


def _agrupar_documentos(docs):
    """Agrupa documentos por tipo conservando el orden de las categorías."""
    agrupados = {}
    for doc in docs:
        clave = doc.get('grupo') or 'otros'
        if clave not in agrupados:
            agrupados[clave] = {
                'clave': clave,
                'nombre': doc.get('grupo_nombre') or 'Otros',
                'icono': doc.get('grupo_icono') or 'bx-file',
                'docs': [],
                'total': 0,
            }
        agrupados[clave]['docs'].append(doc)
    salida = sorted(
        agrupados.values(),
        key=lambda g: _ORDEN_CATEGORIAS.get(g['clave'], 99),
    )
    for grupo in salida:
        grupo['total'] = len(grupo['docs'])
    return salida


def es_previsualizable(extension):
    return _info_tipo(extension)[3]


def mime_de(ruta):
    extension = os.path.splitext(ruta or '')[1].lower()
    if extension in MIME_POR_EXT:
        return MIME_POR_EXT[extension]
    return mimetypes.guess_type(ruta or '')[0] or 'application/octet-stream'


def _asegurar_tabla(conn):
    """Crea la tabla de metadata la primera vez que se usa."""
    global _TABLA_VERIFICADA
    if _TABLA_VERIFICADA:
        return
    cur = conn.cursor()
    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ga_expedientes_vertimientos (
                id BIGSERIAL PRIMARY KEY,
                fecha DATE NOT NULL,
                radicado VARCHAR(160) NOT NULL,
                anio INTEGER NOT NULL,
                descripcion TEXT NOT NULL,
                archivo_nombre VARCHAR(300) NOT NULL,
                archivo_ruta VARCHAR(1000) NOT NULL UNIQUE,
                archivo_mime VARCHAR(150),
                archivo_tamano BIGINT,
                creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
                creado_por INTEGER
            )
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ga_exp_vert_anio
            ON ga_expedientes_vertimientos (anio)
            """
        )
        conn.commit()
        _TABLA_VERIFICADA = True
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def listar_metadatos():
    """{ruta_relativa_en_minusculas: fila} de los registros del formulario."""
    conn = None
    cur = None
    try:
        conn = get_ga_connection()
        _asegurar_tabla(conn)
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, fecha, radicado, anio, descripcion,
                   archivo_nombre, archivo_ruta, archivo_mime,
                   archivo_tamano, creado_en
            FROM ga_expedientes_vertimientos
            ORDER BY id DESC
            """
        )
        filas = cur.fetchall()
        conn.rollback()
        salida = {}
        for fila in filas:
            clave = (fila[6] or '').replace('\\', '/').strip().lower()
            if not clave:
                continue
            salida[clave] = {
                'id': fila[0],
                'fecha': _fecha_iso(fila[1]),
                'radicado': _texto(fila[2]),
                'anio': fila[3],
                'descripcion': _texto(fila[4]),
                'archivo_nombre': _texto(fila[5]),
                'archivo_ruta': _texto(fila[6]).replace('\\', '/'),
                'archivo_mime': _texto(fila[7]),
                'archivo_tamano': fila[8],
                'creado_en': _fecha_iso(fila[9]),
            }
        return salida
    except Exception as e:
        print(f"[GA VERTIMIENTOS] No se pudieron leer los registros: {e}")
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return {}
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()


def _doc_desde_ruta(anio, ruta_abs, carpeta_anio, metadatos):
    nombre = os.path.basename(ruta_abs)
    minuscula = nombre.lower()
    if (minuscula == 'desktop.ini' or minuscula.startswith('~$')
            or minuscula.endswith(('.ini', '.db'))):
        return None
    try:
        estado = os.stat(ruta_abs)
    except OSError:
        return None
    extension = os.path.splitext(nombre)[1].lower()
    rel = os.path.relpath(ruta_abs, RAIZ_VERTIMIENTOS).replace('\\', '/')
    subruta = os.path.relpath(
        os.path.dirname(ruta_abs), carpeta_anio).replace('\\', '/')
    if subruta == '.':
        subruta = ''
    meta = metadatos.get(rel.lower())
    tipo, icono, tipo_clave, previsualizable = _info_tipo(extension)
    grupo, grupo_nombre, grupo_icono = _categoria_documento(extension)
    if meta:
        titulo = meta['descripcion'] or nombre
        descripcion = meta['descripcion']
        radicado = meta['radicado']
        fecha = meta['fecha']
        subido = True
        creado_en = meta['creado_en'] or ''
    else:
        titulo = nombre
        descripcion = ''
        radicado = ''
        fecha = ''
        subido = False
        creado_en = ''
    return {
        'id': meta['id'] if meta else None,
        'anio': anio,
        'nombre': nombre,
        'titulo': titulo,
        'descripcion': descripcion,
        'radicado': radicado,
        'fecha': fecha,
        'subruta': subruta,
        'ruta': rel,
        'extension': extension.lstrip('.'),
        'tipo': tipo,
        'tipo_clave': tipo_clave,
        'icono': icono,
        'grupo': grupo,
        'grupo_nombre': grupo_nombre,
        'grupo_icono': grupo_icono,
        'previsualizable': previsualizable,
        'tamano': estado.st_size,
        'tamano_txt': _tamano_txt(estado.st_size),
        'subido': subido,
        'creado_en': creado_en,
    }


def _leer_carpeta(ruta_abs, anio, carpeta_anio, metadatos):
    """Devuelve (documentos, subcarpetas, total) de una carpeta."""
    docs = []
    carpetas = []
    try:
        nombres = sorted(os.listdir(ruta_abs), key=lambda n: n.lower())
    except OSError:
        nombres = []
    for nombre in nombres:
        ruta = os.path.join(ruta_abs, nombre)
        if os.path.isdir(ruta):
            if nombre.startswith('.'):
                continue
            sub_docs, sub_docs_grupos, sub_carpetas, sub_total = (
                _leer_carpeta(ruta, anio, carpeta_anio, metadatos))
            rel_carpeta = os.path.relpath(
                ruta, RAIZ_VERTIMIENTOS).replace('\\', '/')
            carpetas.append({
                'nombre': nombre,
                'ruta': rel_carpeta,
                'docs': sub_docs,
                'docs_grupos': sub_docs_grupos,
                'carpetas': sub_carpetas,
                'total': sub_total,
            })
        elif os.path.isfile(ruta):
            doc = _doc_desde_ruta(
                anio, ruta, carpeta_anio, metadatos)
            if doc:
                docs.append(doc)

    docs.sort(key=lambda d: (
        0 if d['subido'] else 1,
        d['nombre'].lower(),
    ))
    docs_grupos = _agrupar_documentos(docs)
    carpetas.sort(key=lambda c: c['nombre'].lower())
    total = len(docs) + sum(c['total'] for c in carpetas)
    return docs, docs_grupos, carpetas, total


def listar_documentos():
    """Árbol por año y carpetas: archivos existentes + metadata."""
    if not os.path.isdir(RAIZ_VERTIMIENTOS):
        return []
    metadatos = listar_metadatos()
    grupos = []

    anios = []
    try:
        for entrada in os.listdir(RAIZ_VERTIMIENTOS):
            ruta = os.path.join(RAIZ_VERTIMIENTOS, entrada)
            if os.path.isdir(ruta) and re.fullmatch(r'\d{4}', entrada):
                anios.append((int(entrada), entrada, ruta))
    except OSError as e:
        print(f"[GA VERTIMIENTOS] No se pudo leer la carpeta: {e}")
        return []
    anios.sort(key=lambda x: x[0], reverse=True)

    for anio, _nombre_anio, carpeta_anio in anios:
        docs, docs_grupos, carpetas, total = _leer_carpeta(
            carpeta_anio, anio, carpeta_anio, metadatos)
        if total or carpetas:
            grupos.append({
                'anio': anio,
                'docs': docs,
                'docs_grupos': docs_grupos,
                'carpetas': carpetas,
                'total': total,
            })
    return grupos


def _normalizar_carpeta(carpeta):
    rel = (carpeta or '').replace('\\', '/').strip().strip('/')
    if not rel:
        return ''
    partes = [p for p in rel.split('/') if p not in ('', '.')]
    if not partes or any(p == '..' for p in partes):
        return None
    return '/'.join(partes)


def resolver_carpeta(carpeta):
    """Devuelve (ruta_absoluta, ruta_relativa) si la carpeta existe y es segura."""
    rel = _normalizar_carpeta(carpeta)
    if rel is None or not rel:
        return None, rel or ''
    partes = rel.split('/')
    if not re.fullmatch(r'\d{4}', partes[0]):
        return None, rel
    base = os.path.realpath(RAIZ_VERTIMIENTOS)
    candidato = os.path.realpath(os.path.join(base, *partes))
    base_norm = os.path.normcase(base)
    cand_norm = os.path.normcase(candidato)
    try:
        if os.path.commonpath([base_norm, cand_norm]) != base_norm:
            return None, rel
    except ValueError:
        return None, rel
    if not os.path.isdir(candidato):
        return None, rel
    return candidato, rel


def crear_carpeta(carpeta_padre, nombre):
    """Crea una subcarpeta dentro de VERTIMIENTOS y devuelve su ruta relativa."""
    padre_abs, padre_rel = resolver_carpeta(carpeta_padre)
    if not padre_abs:
        raise ValueError('Selecciona una ubicación válida para la nueva carpeta.')
    nombre_original = str(nombre or '').strip()
    if not nombre_original:
        raise ValueError('Ingresa el nombre de la carpeta.')
    if re.search(r'[<>:"/\\|?*\x00-\x1f]', nombre_original):
        raise ValueError(
            'El nombre de la carpeta contiene caracteres no permitidos.')
    nombre_limpio = nombre_original.strip(' .')
    if not nombre_limpio or nombre_limpio in ('.', '..'):
        raise ValueError('Ingresa un nombre de carpeta válido.')
    if len(nombre_limpio) > 100:
        raise ValueError(
            'El nombre de la carpeta no puede superar 100 caracteres.')
    reservados = {'CON', 'PRN', 'AUX', 'NUL'}
    reservados |= {'COM%d' % i for i in range(1, 10)}
    reservados |= {'LPT%d' % i for i in range(1, 10)}
    if nombre_limpio.split('.')[0].upper() in reservados:
        raise ValueError('Ese nombre de carpeta está reservado por el sistema.')
    try:
        existentes = os.listdir(padre_abs)
    except OSError:
        existentes = []
    if any(nombre.lower() == nombre_limpio.lower() for nombre in existentes):
        raise ValueError('Ya existe una carpeta con ese nombre en esa ubicación.')
    nueva_abs = os.path.join(padre_abs, nombre_limpio)
    try:
        os.makedirs(nueva_abs, exist_ok=False)
    except FileExistsError:
        raise ValueError('Ya existe una carpeta con ese nombre en esa ubicación.')
    except OSError:
        raise ValueError('No se pudo crear la carpeta en el almacenamiento.')
    return '%s/%s' % (padre_rel, nombre_limpio)


def _preparar_destino(carpeta_texto, anio_texto):
    """Resuelve (año, carpeta_absoluta, carpeta_relativa) para guardar."""
    if (carpeta_texto or '').strip():
        carpeta_abs, carpeta_rel = resolver_carpeta(carpeta_texto)
        if not carpeta_abs:
            raise ValueError('Selecciona una carpeta destino válida.')
        try:
            anio = int(carpeta_rel.split('/')[0])
        except (TypeError, ValueError):
            raise ValueError('Selecciona una carpeta destino válida.')
        if not 2000 <= anio <= 2100:
            raise ValueError('El año debe estar entre 2000 y 2100.')
        return anio, carpeta_abs, carpeta_rel

    try:
        anio = int(str(anio_texto or '').strip())
    except (TypeError, ValueError):
        raise ValueError('Ingresa un año válido.')
    if not 2000 <= anio <= 2100:
        raise ValueError('El año debe estar entre 2000 y 2100.')
    carpeta_abs = os.path.join(RAIZ_VERTIMIENTOS, str(anio))
    os.makedirs(carpeta_abs, exist_ok=True)
    return anio, carpeta_abs, str(anio)


def resolver_archivo(ruta):
    """Devuelve la ruta absoluta segura dentro de VERTIMIENTOS o None."""
    ruta = (ruta or '').replace('\\', '/').strip()
    if not ruta or ruta.startswith('/') or '\x00' in ruta:
        return None
    base = os.path.realpath(RAIZ_VERTIMIENTOS)
    if not ruta:
        return None
    candidato = os.path.realpath(os.path.join(
        base, *[parte for parte in ruta.split('/') if parte]))
    base_norm = os.path.normcase(base)
    cand_norm = os.path.normcase(candidato)
    try:
        if os.path.commonpath([base_norm, cand_norm]) != base_norm:
            return None
    except ValueError:
        return None
    if not os.path.isfile(candidato):
        return None
    return candidato


def _sanitizar_nombre(nombre):
    nombre = os.path.basename((nombre or '').replace('\\', '/')).strip()
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', nombre)
    nombre = nombre.strip(' .')
    if not nombre:
        nombre = 'documento'
    base, extension = os.path.splitext(nombre)
    extension = extension.lower()
    if len(base) > 140:
        base = base[:140].rstrip(' .')
    return (base or 'documento') + extension


def _ruta_unica(carpeta, nombre):
    candidato = os.path.join(carpeta, nombre)
    if not os.path.exists(candidato):
        return candidato
    base, extension = os.path.splitext(nombre)
    contador = 2
    while True:
        candidato = os.path.join(carpeta, '%s (%d)%s' % (
            base, contador, extension))
        if not os.path.exists(candidato):
            return candidato
        contador += 1


def _validar_datos(fecha_texto, radicado_texto, anio_texto,
                   descripcion_texto, archivos):
    fecha_txt = _texto(fecha_texto)
    try:
        fecha = datetime.strptime(fecha_txt, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        raise ValueError('Ingresa una fecha válida.')

    radicado = re.sub(r'\s+', ' ', _texto(radicado_texto))
    if not radicado:
        raise ValueError('Ingresa el N° de radicado.')
    if len(radicado) > 160:
        raise ValueError('El N° de radicado no puede superar 160 caracteres.')

    try:
        anio = int(str(anio_texto or '').strip())
    except (TypeError, ValueError):
        raise ValueError('Ingresa un año válido.')
    if not 2000 <= anio <= 2100:
        raise ValueError('El año debe estar entre 2000 y 2100.')

    descripcion = _texto(descripcion_texto)
    if not descripcion:
        raise ValueError('Ingresa la descripción.')
    if len(descripcion) > 2000:
        raise ValueError('La descripción no puede superar 2000 caracteres.')

    validos = []
    for archivo in archivos or []:
        if not archivo or not (archivo.filename or '').strip():
            continue
        nombre = _sanitizar_nombre(archivo.filename)
        extension = os.path.splitext(nombre)[1].lower()
        if extension not in EXTENSIONES_PERMITIDAS:
            raise ValueError(
                'Formato no permitido: %s. Usa PDF, Word o Excel.' %
                os.path.basename(archivo.filename))
        validos.append((archivo, nombre, extension))
    if not validos:
        raise ValueError('Selecciona al menos un archivo.')
    return fecha, radicado, anio, descripcion, validos


def guardar_registros(fecha_texto, radicado_texto, anio_texto,
                      descripcion_texto, archivos, usuario_id=None,
                      carpeta_texto=None):
    """Guarda archivos nuevos en la carpeta destino y su metadata."""
    anio_destino, carpeta_anio, carpeta_rel = _preparar_destino(
        carpeta_texto, anio_texto)
    fecha, radicado, anio, descripcion, validos = _validar_datos(
        fecha_texto, radicado_texto, str(anio_destino), descripcion_texto, archivos)

    os.makedirs(carpeta_anio, exist_ok=True)

    conn = None
    cur = None
    rutas_guardadas = []
    registros = []
    try:
        conn = get_ga_connection()
        _asegurar_tabla(conn)
        cur = conn.cursor()
        for archivo, nombre, extension in validos:
            destino = _ruta_unica(carpeta_anio, nombre)
            archivo.save(destino)
            rutas_guardadas.append(destino)
            tamano = os.path.getsize(destino)
            if tamano <= 0:
                raise ValueError(
                    'El archivo %s está vacío.' % nombre)
            if tamano > TAMANO_MAXIMO:
                raise ValueError(
                    'El archivo %s supera el límite de 200 MB.' % nombre)
            rel = '%s/%s' % (carpeta_rel, os.path.basename(destino))
            mime = MIME_POR_EXT.get(extension) or mime_de(nombre)
            cur.execute(
                """
                INSERT INTO ga_expedientes_vertimientos
                    (fecha, radicado, anio, descripcion, archivo_nombre,
                     archivo_ruta, archivo_mime, archivo_tamano, creado_por)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (fecha, radicado, anio_destino, descripcion,
                 os.path.basename(destino), rel, mime, tamano, usuario_id),
            )
            nuevo_id = cur.fetchone()[0]
            registros.append({
                'id': nuevo_id,
                'fecha': fecha.isoformat(),
                'radicado': radicado,
                'anio': anio_destino,
                'carpeta': carpeta_rel,
                'descripcion': descripcion,
                'archivo_nombre': os.path.basename(destino),
                'archivo_ruta': rel,
                'archivo_mime': mime,
                'archivo_tamano': tamano,
            })
        conn.commit()
        return registros
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        for ruta in rutas_guardadas:
            try:
                if os.path.isfile(ruta):
                    os.remove(ruta)
            except OSError:
                pass
        raise
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()
