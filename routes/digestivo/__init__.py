# routes/digestivo/__init__.py
"""Blueprint y permisos del modulo de evaluacion de sistema digestivo."""
from functools import wraps

from flask import Blueprint, jsonify, session

from models.digestivo.schemas import ROLES_EDICION, ROLES_ELIMINACION

digestivo_bp = Blueprint('digestivo', __name__)


def _sin_sesion():
    return jsonify({'status': 'error', 'msg': 'Sesión expirada. Inicie sesión nuevamente.'}), 401


def roles_requeridos(*roles):
    """Restringe una API a los roles indicados."""
    def decorador(funcion):
        @wraps(funcion)
        def envuelta(*args, **kwargs):
            if 'user_id' not in session:
                return _sin_sesion()
            if session.get('user_rol') not in roles:
                return jsonify({
                    'status': 'error',
                    'msg': 'No tienes permisos para realizar esta acción.',
                }), 403
            return funcion(*args, **kwargs)
        return envuelta
    return decorador


def puede_editar():
    return session.get('user_rol') in ROLES_EDICION


def puede_eliminar():
    return session.get('user_rol') in ROLES_ELIMINACION


# Los permisos de escritura se declaran una sola vez para todas las rutas.
edicion_requerida = roles_requeridos(*ROLES_EDICION)
eliminacion_requerida = roles_requeridos(*ROLES_ELIMINACION)
