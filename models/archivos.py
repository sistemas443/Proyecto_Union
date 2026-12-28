"""Almacenamiento centralizado de archivos de la aplicación.

Todos los archivos que suben o generan los usuarios viven fuera del código,
en una carpeta persistente configurable con la variable de entorno
``AVICOLA_ARCHIVOS_DIR``. Si no se define, se usa una carpeta hermana del
proyecto llamada ``avicola_archivos``:

    /home/sistemas/avicola_archivos/        (producción)
      uploads/        archivos antes en static/uploads
      expedientes/    CONTROL DE EXPEDIENTES (CORNARE)/...
      necropsias/     fotos de necropsias
      respaldos/      respaldos de ajustes y cargas masivas

Esta separación evita que los archivos se pierdan al actualizar el código
(`git reset --hard`), al formatear un equipo local o al desplegar otra versión.
"""

import os
from urllib.parse import quote

BASE_PROYECTO = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))
CARPETA_POR_DEFECTO = 'avicola_archivos'


def raiz():
    """Carpeta raíz absoluta del almacenamiento de archivos."""
    configurada = (os.environ.get('AVICOLA_ARCHIVOS_DIR') or '').strip()
    if configurada:
        return os.path.abspath(os.path.expanduser(configurada))
    return os.path.abspath(os.path.join(
        os.path.dirname(BASE_PROYECTO), CARPETA_POR_DEFECTO))


def ruta(*partes):
    return os.path.join(raiz(), *partes)


def ruta_uploads(*partes):
    """Carpeta de archivos servidos por la ruta /archivos/."""
    return os.path.join(raiz(), 'uploads', *partes)


def ruta_expedientes(*partes):
    """Carpeta de expedientes ambientales (CORNARE)."""
    return os.path.join(
        raiz(), 'expedientes', 'CONTROL DE EXPEDIENTES (CORNARE)', *partes)


def ruta_necropsias(*partes):
    return os.path.join(raiz(), 'necropsias', *partes)


def ruta_respaldos(*partes):
    return os.path.join(raiz(), 'respaldos', *partes)


def asegurar(carpeta):
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def normalizar_relativa(ruta_relativa):
    return (ruta_relativa or '').replace('\\', '/').strip().lstrip('/')


def ruta_publica_desde_bd(ruta_bd):
    """Convierte una ruta de la BD a ruta relativa dentro de la raíz.

    - ``uploads/...`` se conserva igual.
    - ``digestivo/...`` e ``hisopados/...`` (que antes estaban dentro de
      static/uploads) se convierten en ``uploads/digestivo/...``.
    """
    rel = normalizar_relativa(ruta_bd)
    if not rel:
        return ''
    if rel.startswith('uploads/'):
        return rel
    if rel.startswith(('digestivo/', 'hisopados/')):
        return 'uploads/' + rel
    return rel.lstrip('/')


def _resolver_dentro(base, ruta_relativa):
    rel = normalizar_relativa(ruta_relativa)
    if not rel or '\x00' in rel:
        return None
    base_real = os.path.realpath(base)
    candidato = os.path.realpath(os.path.join(
        base_real, *[parte for parte in rel.split('/') if parte]))
    base_norm = os.path.normcase(base_real)
    cand_norm = os.path.normcase(candidato)
    try:
        if os.path.commonpath([base_norm, cand_norm]) != base_norm:
            return None
    except ValueError:
        return None
    return candidato


def resolver_relativa(ruta_relativa):
    """Ruta absoluta segura dentro de la raíz, solo si el archivo existe."""
    base = os.path.realpath(raiz())
    candidato = _resolver_dentro(base, ruta_relativa)
    if not candidato or not os.path.isfile(candidato):
        return None
    return candidato


def resolver_upload(ruta_relativa):
    """Ruta absoluta segura dentro de uploads/ (relativa a uploads/)."""
    base = os.path.realpath(ruta_uploads())
    rel = normalizar_relativa(ruta_relativa)
    if rel.startswith('uploads/'):
        rel = rel[len('uploads/'):]
    candidato = _resolver_dentro(base, rel)
    if not candidato or not os.path.isfile(candidato):
        return None
    return candidato


def ruta_desde_bd(ruta_bd):
    """Ruta absoluta segura de un archivo guardado en la base de datos."""
    canonica = ruta_publica_desde_bd(ruta_bd)
    if not canonica:
        return ''
    candidato = _resolver_dentro(raiz(), canonica)
    return candidato or ''


def existe_bd(ruta_bd):
    ruta_abs = ruta_desde_bd(ruta_bd)
    return bool(ruta_abs and os.path.isfile(ruta_abs))


def url_publica(ruta_bd):
    """URL relativa para servir un archivo de uploads desde /archivos/."""
    canonica = ruta_publica_desde_bd(ruta_bd)
    if not canonica:
        return ''
    return '/archivos/' + quote(canonica, safe='/')
