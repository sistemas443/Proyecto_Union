# models/digestivo/fotos.py
"""Almacenamiento de las fotos del sistema digestivo."""
import io
import os
import uuid
from pathlib import Path

from PIL import Image, ImageOps
from werkzeug.utils import secure_filename

from models import archivos
from models.digestivo.schemas import (
    MAX_FOTO_BYTES, MIMES_PERMITIDOS, ErrorValidacion,
)

CARPETA_SUBIDAS = Path(archivos.ruta_uploads())
CARPETA_DIGESTIVO = CARPETA_SUBIDAS / 'digestivo'
LADO_MAXIMO = 1600
CALIDAD_JPEG = 85
MAX_PIXELES_ENTRADA = 25_000_000
MAX_LADO_ENTRADA = 10000


def _extension(mime):
    return {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}.get(mime, '.jpg')


def guardar_foto(archivo, id_evaluacion):
    """Valida, comprime y guarda una foto. Devuelve sus metadatos."""
    if archivo is None or not getattr(archivo, 'filename', ''):
        raise ErrorValidacion('No se recibió ninguna imagen.')

    mime = (archivo.mimetype or '').lower()
    if mime not in MIMES_PERMITIDOS:
        raise ErrorValidacion('Solo se permiten imágenes JPG, PNG, WebP, GIF o BMP.')

    contenido = archivo.read(MAX_FOTO_BYTES + 1)
    if not contenido:
        raise ErrorValidacion('La imagen está vacía.')
    if len(contenido) > MAX_FOTO_BYTES:
        raise ErrorValidacion('La imagen supera el máximo de 5 MB.')

    try:
        imagen = Image.open(io.BytesIO(contenido))
        ancho, alto = imagen.size
        if ancho <= 0 or alto <= 0:
            raise ErrorValidacion('La imagen no tiene dimensiones válidas.')
        if ancho * alto > MAX_PIXELES_ENTRADA or max(ancho, alto) > MAX_LADO_ENTRADA:
            raise ErrorValidacion(
                'La imagen tiene una resolución demasiado alta. Usa una foto más liviana.')
        imagen.load()
    except ErrorValidacion:
        raise
    except Image.DecompressionBombError:
        raise ErrorValidacion('La imagen tiene una resolución demasiado alta.')
    except Exception:
        raise ErrorValidacion('El archivo no es una imagen válida.')

    try:
        imagen = ImageOps.exif_transpose(imagen)
    except Exception:
        pass

    if imagen.mode not in ('RGB', 'L'):
        imagen = imagen.convert('RGB')
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)

    carpeta = CARPETA_DIGESTIVO / str(id_evaluacion)
    carpeta.mkdir(parents=True, exist_ok=True)

    nombre_archivo = f'{uuid.uuid4().hex}.jpg'
    destino = carpeta / nombre_archivo
    imagen.save(destino, 'JPEG', quality=CALIDAD_JPEG, optimize=True)

    ruta_relativa = f'digestivo/{id_evaluacion}/{nombre_archivo}'
    return {
        'ruta': ruta_relativa,
        'nombre_original': secure_filename(archivo.filename)[:255],
        'mime': 'image/jpeg',
        'tamano_bytes': destino.stat().st_size,
    }


def ruta_fisica(ruta_relativa):
    """Convierte la ruta guardada en base de datos a ruta absoluta."""
    return Path(archivos.ruta_desde_bd(ruta_relativa))


def eliminar_archivo(ruta_relativa):
    """Borra el archivo del disco si existe."""
    if not ruta_relativa:
        return
    ruta = ruta_fisica(ruta_relativa)
    try:
        base = Path(archivos.ruta_uploads()).resolve()
        if ruta.is_file() and base in ruta.resolve().parents:
            os.remove(ruta)
    except OSError as error:
        print(f'[DIGESTIVO FOTOS] No se pudo borrar {ruta}: {error}')
