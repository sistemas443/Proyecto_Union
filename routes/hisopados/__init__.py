# routes/hisopados/__init__.py
"""Blueprint del modulo de hisopados de arrastre (Procedimientos Lotes)."""
from flask import Blueprint, flash, redirect, request, session, url_for

from models.hisopados.schemas import (
    ROLES_EDICION, ROLES_ELIMINACION, ROLES_LECTURA,
)
from models.permisos_roles import es_veterinario

hisopados_bp = Blueprint('hisopados', __name__)


@hisopados_bp.before_request
def _restringir_rol():
    if 'user_id' not in session:
        return None
    if session.get('user_rol') in ROLES_LECTURA or es_veterinario():
        return None
    if request.path.startswith('/api/'):
        return {'status': 'error', 'msg': 'Acceso restringido.'}, 403
    flash('Acceso restringido. Este módulo es de Producción.', 'warning')
    return redirect(url_for('main.pantalla_principal'))


def puede_editar():
    return session.get('user_rol') in ROLES_EDICION


def puede_eliminar():
    return session.get('user_rol') in ROLES_ELIMINACION
