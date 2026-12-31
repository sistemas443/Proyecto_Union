# -*- coding: utf-8 -*-
"""Almacenamiento local y seguro de los PDF de respaldo de Serologías."""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Any

from models import archivos
from models.serologias.schemas import ErrorValidacion, PDF_MAX_BYTES, PDF_MIME

_RAIZ_LEGADA = (
    Path(__file__).resolve().parents[2] / 'respaldos' / 'serologias' / 'pdf'
)


def base_dir() -> Path:
    """Carpeta central de PDFs de serologías dentro de AVICOLA_ARCHIVOS."""
    return Path(archivos.ruta_uploads('serologias', 'pdf'))


def _dentro_de_raiz(ruta: Path, raiz: Path) -> bool:
    """Comprueba que la ruta resuelta permanezca dentro de la carpeta raíz."""
    try:
        return os.path.commonpath([str(ruta), str(raiz)]) == str(raiz)
    except (TypeError, ValueError, OSError):
        return False


def _texto_relativo_seguro(ruta_relativa) -> str:
    """Normaliza una ruta de BD rechazando vacíos, .., rutas absolutas y NUL."""
    texto = str(ruta_relativa or '').strip().replace('\\', '/')
    if not texto or '\x00' in texto:
        return ''
    if texto.startswith('/') or re.match(r'^[A-Za-z]:', texto):
        return ''
    partes = [parte for parte in texto.split('/') if parte not in ('', '.')]
    if not partes or any(parte == '..' for parte in partes):
        return ''
    return '/'.join(partes)


def _validar_pdf_en_raiz(ruta: Path, raiz: Path) -> Path | None:
    """Valida PDF regular, realpath contenido y padre directo dentro de raíz."""
    try:
        raiz_real = raiz.resolve()
        ruta_real = ruta.resolve()
    except OSError:
        return None
    if ruta_real.parent != raiz_real:
        return None
    if ruta_real.suffix.lower() != '.pdf':
        return None
    if not _dentro_de_raiz(ruta_real, raiz_real):
        return None
    if not ruta_real.is_file():
        return None
    return ruta_real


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
    carpeta = Path(archivos.asegurar(str(base_dir()))).resolve()
    ruta_abs = (carpeta / nombre_archivo).resolve()
    if not _dentro_de_raiz(ruta_abs, carpeta) or ruta_abs.parent != carpeta:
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
        'ruta_relativa': f'uploads/serologias/pdf/{nombre_archivo}',
        'mime': PDF_MIME,
        'tamano_bytes': tamano,
        'hash_sha256': hashlib.sha256(datos).hexdigest(),
    }


def eliminar_pdf(ruta_relativa: str | None) -> None:
    """Elimina un PDF válido dentro de la raíz central o legada autorizada."""
    ruta = resolver_pdf(ruta_relativa)
    if not ruta:
        return
    try:
        ruta.unlink()
    except OSError:
        pass


def resolver_pdf(ruta_relativa: str | None) -> Path | None:
    """Resuelve un PDF canónico o legado con validación estricta de raíz."""
    texto = _texto_relativo_seguro(ruta_relativa)
    if not texto:
        return None
    nombre = Path(texto).name
    if not nombre.lower().endswith('.pdf'):
        return None

    if texto.startswith('uploads/'):
        resuelto = archivos.resolver_upload(texto)
        if resuelto:
            valido = _validar_pdf_en_raiz(Path(resuelto), base_dir())
            if valido:
                return valido
        absoluto = archivos.ruta_desde_bd(texto)
        if absoluto:
            valido = _validar_pdf_en_raiz(Path(absoluto), base_dir())
            if valido:
                return valido
        # Compatibilidad: un registro canónico cuyo archivo aún esté en la
        # carpeta legada puede seguir resolviéndose por el nombre del archivo.
        for raiz in (base_dir(), _RAIZ_LEGADA):
            valido = _validar_pdf_en_raiz(raiz / nombre, raiz)
            if valido:
                return valido
        return None

    # Registros locales antiguos: ruta_relativa contiene solo <nombre>.pdf.
    if '/' in texto:
        return None
    for raiz in (base_dir(), _RAIZ_LEGADA):
        valido = _validar_pdf_en_raiz(raiz / nombre, raiz)
        if valido:
            return valido
    return None
