# -*- coding: utf-8 -*-
"""Almacenamiento local y seguro de los PDF de respaldo de Serologías."""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Any

from models.serologias.schemas import ErrorValidacion, PDF_MAX_BYTES, PDF_MIME


def base_dir() -> Path:
    """Carpeta raíz de adjuntos: respaldos/serologias/pdf (fuera de static)."""
    override = os.environ.get('SEROLOGIAS_ARCHIVOS')
    if override and override.strip():
        return Path(override).expanduser().resolve()
    return (Path(__file__).resolve().parents[2] / 'respaldos' / 'serologias' / 'pdf').resolve()


def _dentro_de_raiz(ruta: Path, raiz: Path) -> bool:
    """Comprueba que la ruta resuelta permanezca dentro de la carpeta raíz."""
    try:
        return os.path.commonpath([str(ruta), str(raiz)]) == str(raiz)
    except (TypeError, ValueError, OSError):
        return False


def _nombre_original_limpio(filename: str) -> str:
    """Nombre visible saneado sin rutas ni caracteres de control."""
    crudo = str(filename or '').replace('\\', '/')
    nombre = os.path.basename(crudo)
    nombre = re.sub(r'[\x00-\x1f\x7f]+', '', nombre).strip().strip('.')
    if not nombre:
        nombre = 'documento.pdf'
    if len(nombre) > 255:
        base, ext = os.path.splitext(nombre)
        nombre = base[:255 - len(ext)] + ext
    return nombre


def procesar_pdf(file_storage) -> dict[str, Any] | None:
    """Valida y guarda un PDF opcional. Devuelve metadatos o None si no se envió."""
    if file_storage is None or not getattr(file_storage, 'filename', ''):
        return None

    nombre_crudo = str(file_storage.filename or '')
    if not nombre_crudo.lower().strip().endswith('.pdf'):
        raise ErrorValidacion(
            'El adjunto debe ser un archivo con extensión .pdf.',
            {'pdf': 'Extensión no válida; seleccione un archivo .pdf.'},
        )

    nombre_original = _nombre_original_limpio(nombre_crudo)

    mime = (getattr(file_storage, 'mimetype', '') or '').lower().strip()
    if mime != PDF_MIME:
        raise ErrorValidacion(
            'El adjunto debe tener MIME application/pdf.',
            {'pdf': 'Tipo MIME no válido; seleccione un PDF real.'},
        )

    file_storage.stream.seek(0)
    datos = file_storage.stream.read(PDF_MAX_BYTES + 1)
    file_storage.stream.seek(0)
    tamano = len(datos)
    if tamano <= 0:
        raise ErrorValidacion('El PDF está vacío.', {'pdf': 'Archivo vacío.'})
    if tamano > PDF_MAX_BYTES:
        raise ErrorValidacion(
            f'El PDF supera el límite de {PDF_MAX_BYTES // (1024 * 1024)} MB.',
            {'pdf': 'El PDF supera los 10 MB permitidos.'},
        )
    if not datos.startswith(b'%PDF-'):
        raise ErrorValidacion(
            'El archivo no tiene cabecera PDF válida (%PDF-).',
            {'pdf': 'El archivo no parece un PDF válido.'},
        )

    nombre_archivo = f'{uuid.uuid4().hex}.pdf'
    carpeta = base_dir()
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_abs = (carpeta / nombre_archivo).resolve()
    if not _dentro_de_raiz(ruta_abs.parent, carpeta) or ruta_abs.parent != carpeta:
        raise ErrorValidacion(
            'No se pudo resolver una ruta segura para el adjunto.',
            {'pdf': 'Ruta no válida.'},
        )

    try:
        with open(ruta_abs, 'xb') as archivo:
            archivo.write(datos)
    except Exception:
        try:
            ruta_abs.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return {
        'nombre_original': nombre_original,
        'nombre_archivo': nombre_archivo,
        'ruta_relativa': nombre_archivo,
        'mime': PDF_MIME,
        'tamano_bytes': tamano,
        'hash_sha256': hashlib.sha256(datos).hexdigest(),
    }


def eliminar_pdf(ruta_relativa: str | None) -> None:
    """Elimina un PDF solo si resuelve dentro de la carpeta base."""
    if not ruta_relativa:
        return
    try:
        raiz = base_dir()
        ruta = (raiz / Path(ruta_relativa).name).resolve()
        if _dentro_de_raiz(ruta, raiz) and ruta.parent == raiz and ruta.is_file():
            ruta.unlink()
    except OSError:
        pass


def resolver_pdf(ruta_relativa: str | None) -> Path | None:
    """Devuelve la ruta absoluta del PDF si existe dentro de la carpeta base."""
    if not ruta_relativa:
        return None
    try:
        raiz = base_dir()
        ruta = (raiz / Path(ruta_relativa).name).resolve()
        if _dentro_de_raiz(ruta, raiz) and ruta.parent == raiz and ruta.is_file():
            return ruta
    except OSError:
        pass
    return None
