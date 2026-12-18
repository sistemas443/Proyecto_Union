# routes/digestivo/api.py
"""API JSON del modulo de evaluacion de sistema digestivo."""
from functools import wraps
from traceback import format_exc
from uuid import uuid4

from flask import jsonify, request, send_from_directory, session

from models.digestivo import model as digestivo_model, services
from models.digestivo.fotos import CARPETA_SUBIDAS
from models.digestivo.schemas import SEMANAS_HABILITADAS, ErrorConflicto, ErrorValidacion
from routes.digestivo import (
    digestivo_bp, edicion_requerida, eliminacion_requerida,
)
from routes.routes import login_requerido


def manejar_errores(funcion):
    """Traduce excepciones de negocio a respuestas JSON claras."""
    @wraps(funcion)
    def envuelta(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except ErrorValidacion as error:
            return jsonify({'status': 'error', 'msg': error.mensaje, 'campo': error.campo}), 400
        except ErrorConflicto as error:
            return jsonify({
                'status': 'error',
                'msg': str(error),
                'id_existente': getattr(error, 'id_existente', None),
            }), 409
        except Exception:
            ref = uuid4().hex[:8]
            print(f'[DIGESTIVO API] ref={ref} {format_exc()}')
            return jsonify({
                'status': 'error',
                'msg': f'Error interno al procesar la solicitud (ref: {ref})',
            }), 500
    return envuelta


def _usuario():
    return session.get('user_id'), session.get('user_nombre') or 'Usuario'


def _datos():
    return request.get_json(silent=True) or request.form


def _semana_habilitada(semana):
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/lotes')
@login_requerido
@manejar_errores
def api_lotes(semana):
    """Lotes activos para registrar o lotes evaluados para consultar."""
    _semana_habilitada(semana)
    modo = (request.args.get('modo') or 'registro').lower()
    incluir_peso = (request.args.get('incluir_peso') or '') in ('1', 'true', 'si')
    with digestivo_model.conexion_lectura_digestivo():
        if modo == 'consulta':
            lotes = services.listar_lotes(
                semana, solo_evaluados=True, incluir_peso=incluir_peso,
                rol=session.get('user_rol'))
        else:
            lotes = services.listar_lotes(
                semana, incluir_peso=incluir_peso, rol=session.get('user_rol'))
    return jsonify({'status': 'ok', 'lotes': lotes})


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/peso/<int:id_lote>')
@login_requerido
@manejar_errores
def api_peso(semana, id_lote):
    """Peso de semanal levante para el lote seleccionado."""
    _semana_habilitada(semana)
    with digestivo_model.conexion_lectura_digestivo():
        peso = services.peso_lote(id_lote, semana)
    return jsonify({'status': 'ok', 'peso': peso})


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/evaluaciones')
@login_requerido
@manejar_errores
def api_evaluaciones(semana):
    """Listado general de evaluaciones activas de la semana."""
    _semana_habilitada(semana)
    with digestivo_model.conexion_lectura_digestivo():
        evaluaciones = services.listar_evaluaciones(semana)
    return jsonify({
        'status': 'ok',
        'evaluaciones': evaluaciones,
    })


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/evaluacion/<int:id_evaluacion>')
@login_requerido
@manejar_errores
def api_detalle(semana, id_evaluacion):
    """Detalle completo de una evaluacion."""
    _semana_habilitada(semana)
    with digestivo_model.conexion_lectura_digestivo():
        datos = services.detalle_evaluacion(id_evaluacion)
    if not datos:
        return jsonify({'status': 'error', 'msg': 'La evaluación no existe.'}), 404
    if int(datos.get('semana') or 0) != int(semana):
        return jsonify({
            'status': 'error',
            'msg': 'La evaluación no corresponde a la semana indicada.',
        }), 404
    return jsonify({'status': 'ok', 'evaluacion': datos})


@digestivo_bp.route('/api/digestivo/semana-<int:semana>', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_crear(semana):
    """Registra una evaluacion nueva."""
    _semana_habilitada(semana)
    datos = _datos()
    usuario_id, usuario_nombre = _usuario()
    resultado = services.crear_evaluacion(
        semana=semana,
        id_lote=datos.get('id_lote'),
        fecha=datos.get('fecha'),
        aves=datos.get('aves'),
        observaciones=datos.get('observaciones'),
        usuario_id=usuario_id,
        usuario_nombre=usuario_nombre,
        id_cliente=datos.get('id_cliente'),
        origen=datos.get('origen') or 'online',
        id_cuidador=datos.get('id_cuidador'),
        id_responsable=datos.get('id_responsable'),
        id_quien_diligencia=datos.get('id_quien_diligencia'),
    )
    return jsonify({'status': 'ok', **resultado}), 201


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/<int:id_evaluacion>', methods=['PUT'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_actualizar(semana, id_evaluacion):
    """Edita una evaluacion en sitio."""
    _semana_habilitada(semana)
    datos = _datos()
    usuario_id, usuario_nombre = _usuario()
    resultado = services.actualizar_evaluacion(
        id_evaluacion=id_evaluacion,
        semana=semana,
        id_lote=datos.get('id_lote'),
        fecha=datos.get('fecha'),
        aves=datos.get('aves'),
        observaciones=datos.get('observaciones'),
        usuario_id=usuario_id,
        usuario_nombre=usuario_nombre,
        id_cuidador=datos.get('id_cuidador'),
        id_responsable=datos.get('id_responsable'),
        id_quien_diligencia=datos.get('id_quien_diligencia'),
    )
    return jsonify({'status': 'ok', **resultado})


@digestivo_bp.route('/api/digestivo/semana-<int:semana>/<int:id_evaluacion>', methods=['DELETE'])
@login_requerido
@eliminacion_requerida
@manejar_errores
def api_anular(semana, id_evaluacion):
    """Anula logicamente una evaluacion (solo Superadmin)."""
    _semana_habilitada(semana)
    datos = _datos()
    usuario_id, usuario_nombre = _usuario()
    resultado = services.anular_evaluacion(
        id_evaluacion, usuario_id, usuario_nombre, datos.get('motivo'),
    )
    return jsonify({'status': 'ok', **resultado})


@digestivo_bp.route('/api/digestivo/catalogos/<tipo>', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_crear_catalogo(tipo):
    """Alta rapida de cuidadores, responsables o quien diligencia."""
    datos = request.get_json(silent=True) or {}
    creado = services.crear_catalogo_digestivo(
        tipo,
        datos.get('nombre'),
        galpon=datos.get('galpon'),
        cargo=datos.get('cargo'),
    )
    return jsonify({'status': 'ok', 'data': creado}), 201


@digestivo_bp.route(
    '/api/digestivo/catalogos/<tipo>/<int:id_registro>',
    methods=['POST'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_actualizar_catalogo(tipo, id_registro):
    """Edita nombre/galpon/cargo de un registro de catalogo existente."""
    datos = request.get_json(silent=True) or {}
    actualizado = services.actualizar_catalogo_digestivo(
        tipo,
        id_registro,
        datos.get('nombre'),
        galpon=datos.get('galpon'),
        cargo=datos.get('cargo'),
    )
    return jsonify({'status': 'ok', 'data': actualizado})


@digestivo_bp.route(
    '/api/digestivo/catalogos/<tipo>/<int:id_registro>/estado',
    methods=['POST'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_estado_catalogo(tipo, id_registro):
    """Activa o inactiva un registro de los catalogos del modulo."""
    datos = request.get_json(silent=True) or {}
    resultado = services.cambiar_estado_catalogo_digestivo(
        tipo, id_registro, bool(datos.get('activo')))
    return jsonify({'status': 'ok', 'data': resultado})


@digestivo_bp.route(
    '/api/digestivo/catalogos/<tipo>/<int:id_registro>/eliminar',
    methods=['POST'],
)
@login_requerido
@manejar_errores
def api_eliminar_catalogo(tipo, id_registro):
    """Elimina un registro de catalogo. Solo Superadmin."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify({
            'status': 'error',
            'msg': 'Solo el Superadmin puede eliminar registros de catálogo.',
        }), 403
    resultado = services.eliminar_catalogo_digestivo(tipo, id_registro)
    return jsonify({'status': 'ok', 'data': resultado})


@digestivo_bp.route('/api/digestivo/evaluacion/<int:id_evaluacion>/fotos', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_subir_foto(id_evaluacion):
    """Sube una foto de bolsa, bazo, molleja o intestino."""
    id_ave_bruto = request.form.get('id_ave')
    item = (request.form.get('item') or '').lower()
    archivo = request.files.get('archivo') or request.files.get('foto')
    if not id_ave_bruto:
        raise ErrorValidacion('Falta la referencia del ave.')
    try:
        id_ave = int(str(id_ave_bruto).strip())
    except (TypeError, ValueError):
        raise ErrorValidacion('La referencia del ave no es válida.', 'id_ave')
    if id_ave <= 0:
        raise ErrorValidacion('La referencia del ave no es válida.', 'id_ave')
    usuario_id, usuario_nombre = _usuario()
    resultado = services.agregar_foto(
        id_ave, item, archivo, usuario_id, usuario_nombre,
        id_evaluacion=id_evaluacion,
        orden=request.form.get('orden'),
    )
    return jsonify({'status': 'ok', 'foto': resultado}), 201


@digestivo_bp.route('/api/digestivo/fotos/<int:id_foto>')
@login_requerido
def api_ver_foto(id_foto):
    """Entrega la imagen protegida por sesion."""
    with digestivo_model.conexion_lectura_digestivo():
        foto = digestivo_model.obtener_foto(id_foto)
    if not foto:
        return jsonify({'status': 'error', 'msg': 'La foto no existe.'}), 404
    return send_from_directory(CARPETA_SUBIDAS, foto['ruta'])


@digestivo_bp.route('/api/digestivo/fotos/<int:id_foto>', methods=['DELETE'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_anular_foto(id_foto):
    """Anula logicamente una foto."""
    usuario_id, usuario_nombre = _usuario()
    return jsonify({
        'status': 'ok',
        **services.anular_foto(id_foto, usuario_id, usuario_nombre),
    })
