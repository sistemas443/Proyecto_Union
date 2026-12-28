"""Entrega autenticada de archivos almacenados en la carpeta central."""

from flask import Blueprint, abort, send_file

from models import archivos
from routes.routes import login_requerido

archivos_bp = Blueprint('archivos', __name__)


@archivos_bp.route('/archivos/<path:ruta>')
@login_requerido
def ver(ruta):
    """Sirve un archivo de uploads (fotos, firmas, documentos, etc.)."""
    canonica = archivos.ruta_publica_desde_bd(ruta)
    if not canonica.startswith('uploads/'):
        abort(404)
    ruta_abs = archivos.resolver_relativa(canonica)
    if not ruta_abs:
        abort(404)
    respuesta = send_file(ruta_abs, conditional=True, max_age=3600)
    respuesta.headers['Cache-Control'] = 'private, max-age=3600'
    return respuesta
