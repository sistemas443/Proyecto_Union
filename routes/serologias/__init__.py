# -*- coding: utf-8 -*-
"""Blueprint y control de permisos del módulo Serologías."""
from __future__ import annotations

from functools import wraps

from flask import Blueprint, flash, jsonify, redirect, request, session, url_for

from models.serologias.schemas import ROLES_ADMIN, ROLES_EDICION, ROLES_LECTURA

serologias_bp = Blueprint('serologias', __name__)


def _sin_sesion():
    return jsonify({
        'status': 'error',
        'msg': 'Sesión expirada. Inicie sesión nuevamente.',
    }), 401


def roles_requeridos(*roles, mensaje=None):
    """Restringe una ruta o API a los roles indicados."""
    def decorador(funcion):
        @wraps(funcion)
        def envuelta(*args, **kwargs):
            if 'user_id' not in session:
                return _sin_sesion()
            if session.get('user_rol') not in roles:
                return jsonify({
                    'status': 'error',
                    'msg': mensaje or 'No tienes permisos para realizar esta acción.',
                }), 403
            return funcion(*args, **kwargs)
        return envuelta
    return decorador


def puede_editar() -> bool:
    return session.get('user_rol') in ROLES_EDICION


def puede_administrar() -> bool:
    return session.get('user_rol') in ROLES_ADMIN


def puede_eliminar() -> bool:
    """Bandera explícita: solo Superadmin puede eliminar/anular mediciones, catálogos y adjuntos."""
    return session.get('user_rol') in ROLES_ADMIN


edicion_requerida = roles_requeridos(*ROLES_EDICION)
administracion_requerida = roles_requeridos(*ROLES_ADMIN)
eliminacion_requerida = roles_requeridos(
    *ROLES_ADMIN,
    mensaje='Solo el Superadmin puede eliminar registros de serología.',
)


@serologias_bp.before_request
def _restringir_rol():
    """Solo los roles con lectura pueden entrar al módulo."""
    if 'user_id' not in session:
        return None
    if session.get('user_rol') in ROLES_LECTURA:
        return None
    if request.path.startswith('/api/'):
        return jsonify({'status': 'error', 'msg': 'Acceso restringido.'}), 403
    flash('Acceso restringido. Este módulo es de Producción.', 'warning')
    return redirect(url_for('main.pantalla_principal'))
