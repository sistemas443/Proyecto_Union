"""Expedientes ambientales: archivos y metadata en master_ga.

Los documentos viven en la carpeta central de archivos
(`AVICOLA_ARCHIVOS_DIR/expedientes/CONTROL DE EXPEDIENTES (CORNARE)/...`) y los
datos del formulario se guardan en la tabla `ga_expedientes_documentos` de
master_ga, separados por `categoria` (Vertimientos, Uso de suelos, etc.).
"""

import mimetypes
import os
import re
from datetime import date, datetime

from models import archivos
from models.base import get_ga_connection

CATEGORIA_POR_DEFECTO = 'vertimientos'
CATEGORIAS_EXPEDIENTES = {
    'vertimientos': {
        'nombre': 'Vertimientos',
        'carpeta': 'VERTIMIENTOS',
    },
    'uso-suelos': {
        'nombre': 'Uso de suelos',
        'carpeta': 'USOS DE SUELO (PLANEACIÓN)',
    },
    'olor': {
        'nombre': 'Olor',
        'carpeta': 'OLOR',
    },
    'otros': {
        'nombre': 'Otros',
        'carpeta': 'OTROS',
    },
}
TABLA_DOCUMENTOS = 'ga_expedientes_documentos'
LINEA_POR_DEFECTO = 'produccion'


def _linea_valida(linea):
    linea = (linea or LINEA_POR_DEFECTO).strip().lower()
    return linea if linea in ('produccion', 'levante') else LINEA_POR_DEFECTO


def _categoria_bd(categoria, linea=LINEA_POR_DEFECTO):
    """Clave de metadata por linea; Produccion conserva la clave original."""
    linea = _linea_valida(linea)
    if linea == 'produccion':
        return categoria
    return '%s:%s' % (linea, categoria)


def es_categoria(clave):
    return (clave or '').strip().lower() in CATEGORIAS_EXPEDIENTES


def categoria_info(categoria):
    return CATEGORIAS_EXPEDIENTES.get(
        (categoria or '').strip().lower() or CATEGORIA_POR_DEFECTO)


def nombre_categoria(categoria):
    info = categoria_info(categoria) or {}
    return info.get('nombre') or 'Expedientes'


def raiz_categoria(categoria, linea=LINEA_POR_DEFECTO):
    info = categoria_info(categoria)
    if not info:
        raise ValueError('Categoría de expediente no válida.')
    linea = _linea_valida(linea)
    if linea == 'levante':
        return archivos.ruta_expedientes('LEVANTE', info['carpeta'])
    return archivos.ruta_expedientes(info['carpeta'])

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
            CREATE TABLE IF NOT EXISTS ga_expedientes_documentos (
                id BIGSERIAL PRIMARY KEY,
                categoria VARCHAR(80) NOT NULL DEFAULT 'vertimientos',
                fecha DATE NOT NULL,
                radicado VARCHAR(160) NOT NULL,
                anio INTEGER NOT NULL,
                descripcion TEXT NOT NULL,
                archivo_nombre VARCHAR(300) NOT NULL,
                archivo_ruta VARCHAR(1000) NOT NULL,
                archivo_mime VARCHAR(150),
                archivo_tamano BIGINT,
                creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
                creado_por INTEGER,
                UNIQUE (categoria, archivo_ruta)
            )
            """
        )
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ga_exp_doc_cat_anio
            ON ga_expedientes_documentos (categoria, anio)
            """
        )
        # Conserva registros de la tabla anterior de Vertimientos si existían.
        cur.execute(
            """
            DO $$
            BEGIN
                IF to_regclass('public.ga_expedientes_vertimientos') IS NOT NULL THEN
                    INSERT INTO ga_expedientes_documentos
                        (categoria, fecha, radicado, anio, descripcion,
                         archivo_nombre, archivo_ruta, archivo_mime,
                         archivo_tamano, creado_en, creado_por)
                    SELECT 'vertimientos', fecha, radicado, anio, descripcion,
                           archivo_nombre, archivo_ruta, archivo_mime,
                           archivo_tamano, creado_en, creado_por
                    FROM ga_expedientes_vertimientos
                    ON CONFLICT (categoria, archivo_ruta) DO NOTHING;
                END IF;
            END $$
            """
        )
        conn.commit()
        _TABLA_VERIFICADA = True
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def listar_metadatos(categoria=CATEGORIA_POR_DEFECTO,
                     linea=LINEA_POR_DEFECTO):
    """{ruta_relativa_en_minusculas: fila} de los registros de la categoría."""
    clave_bd = _categoria_bd(categoria, linea)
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
            FROM ga_expedientes_documentos
            WHERE categoria = %s
            ORDER BY id DESC
            """,
            (clave_bd,),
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


def _doc_desde_ruta(anio, ruta_abs, carpeta_anio, metadatos,
                    raiz_categoria):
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
    rel = os.path.relpath(ruta_abs, raiz_categoria).replace('\\', '/')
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
        'anio': (meta['anio'] if meta and meta.get('anio') else anio),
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


def _leer_carpeta(ruta_abs, anio, carpeta_anio, metadatos,
                  raiz_categoria):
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
                _leer_carpeta(
                    ruta, anio, carpeta_anio, metadatos, raiz_categoria))
            rel_carpeta = os.path.relpath(
                ruta, raiz_categoria).replace('\\', '/')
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
                anio, ruta, carpeta_anio, metadatos, raiz_categoria)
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


def listar_documentos(categoria=CATEGORIA_POR_DEFECTO,
                      linea=LINEA_POR_DEFECTO):
    """Árbol por años/carpetas: archivos existentes + metadata."""
    linea = _linea_valida(linea)
    raiz = raiz_categoria(categoria, linea)
    if not os.path.isdir(raiz):
        return []
    metadatos = listar_metadatos(categoria, linea)
    anios = []
    otras = []
    docs_raiz = []
    try:
        entradas = os.listdir(raiz)
    except OSError as e:
        print(f"[GA EXPEDIENTES] No se pudo leer la carpeta: {e}")
        return []

    for entrada in entradas:
        if entrada.startswith('.'):
            continue
        ruta = os.path.join(raiz, entrada)
        if os.path.isdir(ruta):
            if re.fullmatch(r'\d{4}', entrada):
                anio = int(entrada)
                docs, docs_grupos, carpetas, total = _leer_carpeta(
                    ruta, anio, ruta, metadatos, raiz)
                anios.append({
                    'anio': anio,
                    'id': entrada,
                    'nombre': entrada,
                    'tipo': 'anio',
                    'docs': docs,
                    'docs_grupos': docs_grupos,
                    'carpetas': carpetas,
                    'total': total,
                })
            else:
                docs, docs_grupos, carpetas, total = _leer_carpeta(
                    ruta, None, ruta, metadatos, raiz)
                otras.append({
                    'anio': None,
                    'id': entrada,
                    'nombre': entrada,
                    'tipo': 'carpeta',
                    'docs': docs,
                    'docs_grupos': docs_grupos,
                    'carpetas': carpetas,
                    'total': total,
                })
        elif os.path.isfile(ruta):
            doc = _doc_desde_ruta(
                None, ruta, raiz, metadatos, raiz)
            if doc:
                docs_raiz.append(doc)

    anios.sort(key=lambda g: g['anio'], reverse=True)
    otras.sort(key=lambda g: g['nombre'].lower())
    grupos = anios + otras
    if docs_raiz:
        docs_raiz.sort(key=lambda d: (
            0 if d['subido'] else 1,
            d['nombre'].lower(),
        ))
        grupos.append({
            'anio': None,
            'id': '_general',
            'nombre': 'Documentos generales',
            'tipo': 'general',
            'docs': docs_raiz,
            'docs_grupos': _agrupar_documentos(docs_raiz),
            'carpetas': [],
            'total': len(docs_raiz),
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


def resolver_carpeta(carpeta, categoria=CATEGORIA_POR_DEFECTO,
                     linea=LINEA_POR_DEFECTO):
    """Devuelve (ruta_absoluta, ruta_relativa) si la carpeta existe y es segura.

    La carpeta vacía representa la raíz de la categoría.
    """
    linea = _linea_valida(linea)
    rel = _normalizar_carpeta(carpeta)
    if rel is None:
        return None, ''
    base = os.path.realpath(raiz_categoria(categoria, linea))
    if not rel:
        try:
            archivos.asegurar(base)
        except OSError:
            return None, ''
        return base, ''
    partes = rel.split('/')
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


def crear_carpeta(carpeta_padre, nombre, categoria=CATEGORIA_POR_DEFECTO,
                  linea=LINEA_POR_DEFECTO):
    """Crea una subcarpeta dentro de la categoría y devuelve su ruta relativa."""
    linea = _linea_valida(linea)
    padre_abs, padre_rel = resolver_carpeta(
        carpeta_padre, categoria, linea)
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
    return ('%s/%s' % (padre_rel, nombre_limpio)
            if padre_rel else nombre_limpio)


def _preparar_destino(carpeta_texto, anio_texto,
                      categoria=CATEGORIA_POR_DEFECTO,
                      linea=LINEA_POR_DEFECTO):
    """Resuelve (año, carpeta_absoluta, carpeta_relativa) para guardar."""
    linea = _linea_valida(linea)
    if (carpeta_texto or '').strip():
        carpeta_abs, carpeta_rel = resolver_carpeta(
            carpeta_texto, categoria, linea)
        if not carpeta_abs:
            raise ValueError('Selecciona una carpeta destino válida.')
        primera = carpeta_rel.split('/')[0]
        if re.fullmatch(r'\d{4}', primera):
            anio = int(primera)
            if not 2000 <= anio <= 2100:
                raise ValueError('El año debe estar entre 2000 y 2100.')
            return anio, carpeta_abs, carpeta_rel
        # Carpetas generales sin año (por ejemplo Mapas de zonificación):
        # el año del registro se deriva de la fecha.
        return None, carpeta_abs, carpeta_rel

    try:
        anio = int(str(anio_texto or '').strip())
    except (TypeError, ValueError):
        raise ValueError('Ingresa un año válido.')
    if not 2000 <= anio <= 2100:
        raise ValueError('El año debe estar entre 2000 y 2100.')
    carpeta_abs = os.path.join(raiz_categoria(categoria, linea), str(anio))
    os.makedirs(carpeta_abs, exist_ok=True)
    return anio, carpeta_abs, str(anio)


def resolver_archivo(ruta, categoria=CATEGORIA_POR_DEFECTO,
                     linea=LINEA_POR_DEFECTO):
    """Devuelve la ruta absoluta segura dentro de la categoría o None."""
    ruta = (ruta or '').replace('\\', '/').strip()
    if not ruta or ruta.startswith('/') or '\x00' in ruta:
        return None
    base = os.path.realpath(raiz_categoria(categoria, linea))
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

    anio_txt = str(anio_texto or '').strip()
    if not anio_txt:
        anio = fecha.year
    else:
        try:
            anio = int(anio_txt)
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
                      carpeta_texto=None, categoria=CATEGORIA_POR_DEFECTO,
                      linea=LINEA_POR_DEFECTO):
    """Guarda archivos nuevos en la carpeta destino y su metadata."""
    linea = _linea_valida(linea)
    categoria_bd = _categoria_bd(categoria, linea)
    anio_destino, carpeta_anio, carpeta_rel = _preparar_destino(
        carpeta_texto, anio_texto, categoria, linea)
    fecha, radicado, anio, descripcion, validos = _validar_datos(
        fecha_texto, radicado_texto,
        '' if anio_destino is None else str(anio_destino),
        descripcion_texto, archivos)
    anio_final = anio_destino if anio_destino is not None else anio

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
                INSERT INTO ga_expedientes_documentos
                    (categoria, fecha, radicado, anio, descripcion,
                     archivo_nombre, archivo_ruta, archivo_mime,
                     archivo_tamano, creado_por)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (categoria_bd, fecha, radicado, anio_final, descripcion,
                 os.path.basename(destino), rel, mime, tamano, usuario_id),
            )
            nuevo_id = cur.fetchone()[0]
            registros.append({
                'id': nuevo_id,
                'fecha': fecha.isoformat(),
                'radicado': radicado,
                'anio': anio_final,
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
