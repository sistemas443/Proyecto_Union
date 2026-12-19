# -*- coding: utf-8 -*-
"""API JSON del módulo Serologías (captura, edición y anulación)."""
from __future__ import annotations

from functools import wraps
from traceback import format_exc
from uuid import uuid4

from flask import jsonify, request, session

from models.auditoria.services import registrar_error
from models.serologias import services
from models.serologias.schemas import (
    DuplicadoError, ErrorValidacion, PDF_MAX_BYTES,
)
from routes.routes import login_requerido
from routes.serologias import (
    administracion_requerida, edicion_requerida, serologias_bp,
)

LIMITE_SOLICITUD = PDF_MAX_BYTES + 2 * 1024 * 1024


def manejar_errores(funcion):
    """Traduce excepciones de negocio a respuestas JSON claras."""
    @wraps(funcion)
    def envuelta(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except DuplicadoError as error:
            return jsonify({
                'status': 'error',
                'msg': error.mensaje,
                'errores': error.errores,
                'existente': error.existente,
            }), 409
        except ErrorValidacion as error:
            return jsonify({
                'status': 'error',
                'msg': error.mensaje,
                'errores': error.errores,
            }), error.codigo or 400
        except Exception as exc:
            ref = uuid4().hex[:8]
            print(f'[SEROLOGIAS API] ref={ref}\n{format_exc()}')
            try:
                registrar_error(
                    tabla='serologia_medicion',
                    contexto=f'API Serologías · {request.method} {request.path}',
                    mensaje=f'{type(exc).__name__}: {exc}',
                    usuario_id=session.get('user_id'),
                    usuario_nombre=session.get('user_nombre') or 'Sistema',
                )
            except Exception:
                pass
            return jsonify({
                'status': 'error',
                'msg': f'Error interno al procesar la solicitud (ref: {ref})',
            }), 500
    return envuelta


def _usuario():
    return session.get('user_id'), session.get('user_nombre') or 'Usuario'


def _datos():
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form


def _archivo_pdf():
    archivo = request.files.get('pdf')
    if archivo is None or not getattr(archivo, 'filename', ''):
        return None
    return archivo


def _solicitud_demasiado_grande():
    largo = request.content_length
    if largo is not None and largo > LIMITE_SOLICITUD:
        return jsonify({
            'status': 'error',
            'msg': 'La solicitud supera el tamaño permitido. El PDF máximo es de 10 MB.',
            'errores': {'pdf': 'El PDF supera los 10 MB permitidos.'},
        }), 413
    return None


@serologias_bp.route('/api/serologias/semanas')
@login_requerido
@manejar_errores
def api_semanas():
    """Semanas disponibles en cascada para los filtros activos (sin anuladas)."""
    filtros = services.normalizar_filtros(request.args)
    return jsonify({
        'status': 'ok',
        'semanas': services.listar_semanas_disponibles(filtros),
    })


@serologias_bp.route('/api/serologias/mediciones', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_crear_medicion():
    """Crea una medición nueva (multipart/form-data o JSON)."""
    demasiado_grande = _solicitud_demasiado_grande()
    if demasiado_grande:
        return demasiado_grande
    usuario_id, usuario_nombre = _usuario()
    resultado = services.crear_medicion(
        _datos(), _archivo_pdf(), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Medición de serología guardada correctamente.',
        'id': resultado['id'],
    })


@serologias_bp.route('/api/serologias/mediciones/<int:id_medicion>', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_actualizar_medicion(id_medicion: int):
    """Actualiza una medición activa existente."""
    demasiado_grande = _solicitud_demasiado_grande()
    if demasiado_grande:
        return demasiado_grande
    usuario_id, usuario_nombre = _usuario()
    services.actualizar_medicion(
        id_medicion, _datos(), _archivo_pdf(), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Medición de serología actualizada correctamente.',
        'id': id_medicion,
    })


@serologias_bp.route(
    '/api/serologias/mediciones/<int:id_medicion>/anular', methods=['POST'],
)
@login_requerido
@administracion_requerida
@manejar_errores
def api_anular_medicion(id_medicion: int):
    """Anula lógicamente una medición (solo Superadmin)."""
    usuario_id, usuario_nombre = _usuario()
    datos = request.get_json(silent=True) or request.form
    services.anular_medicion(
        id_medicion, datos.get('motivo'), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'La medición fue anulada y quedó registrada en auditoría.',
        'id': id_medicion,
    })
