from flask import request, jsonify, session
from routes.clasificacion.vistas import clasificacion_bp
from routes.routes import login_requerido, editor_requerido, superadmin_requerido
from models.clasificacion.services import update_clasificacion_field, update_clasificacion_fields, recalcular_lote_completo_clasificacion
from models.cabecera.services import get_cabecera_info
from routes.permisos_columnas import (
    MENSAJE_COLUMNA_CALCULADA,
    MENSAJE_TAB_TB_SUPERADMIN,
    es_columna_calculada,
    puede_editar_columna_tab_tb,
)
from models.auditoria.services import registrar_error


@clasificacion_bp.route('/api/clasificacion/actualizar', methods=['POST'])
@login_requerido
@editor_requerido
def actualizar_clasificacion():
    data = request.get_json(silent=True) or {}
    id_reg, columna, valor = data.get('id'), data.get('columna', '').strip(), data.get('valor', '')
    if not id_reg or not columna:
        return jsonify({'status': 'error', 'msg': 'Parámetros incompletos'}), 400
    if not puede_editar_columna_tab_tb(columna):
        return jsonify({'status': 'error', 'msg': MENSAJE_TAB_TB_SUPERADMIN}), 403
    if es_columna_calculada('clasificacion', columna):
        return jsonify({'status': 'error', 'msg': MENSAJE_COLUMNA_CALCULADA}), 400
    try:
        ok = update_clasificacion_fields([{'id': int(id_reg), 'columna': columna, 'valor': valor}])
        if ok:
            return jsonify({'status': 'ok'})
        registrar_error(
            tabla='clasificacion_produccion',
            contexto='Guardar dato en línea',
            mensaje=f'{columna}: el valor no es válido para esa columna',
            id_fila=id_reg,
            usuario_id=session.get('user_id'),
            usuario_nombre=session.get('user_nombre', 'Desconocido'),
        )
        return jsonify({'status': 'error',
                        'msg': 'No se pudo guardar el dato. Verifique el valor ingresado e intente de nuevo.'}), 400
    except Exception as e:
        print(f"[ERROR CRÍTICO EN API CLASIFICACIÓN]: {e}")
        registrar_error(
            tabla='clasificacion_produccion',
            contexto='Guardar dato en línea',
            mensaje=f'{columna}: {type(e).__name__}: {e}',
            id_fila=id_reg,
            usuario_id=session.get('user_id'),
            usuario_nombre=session.get('user_nombre', 'Desconocido'),
        )
        return jsonify({'status': 'error', 'msg': 'Error interno de red.'}), 500


@clasificacion_bp.route('/api/clasificacion/actualizar-lote', methods=['POST'])
@login_requerido
@editor_requerido
def actualizar_clasificacion_lote():
    """Guarda varios cambios de una tabla en una sola transacción."""
    data = request.get_json(silent=True) or {}
    cambios = data.get('cambios')
    if not isinstance(cambios, list) or not cambios:
        return jsonify({'status': 'error', 'msg': 'No hay cambios para guardar.'}), 400
    if len(cambios) > 5000:
        return jsonify({'status': 'error', 'msg': 'Demasiadas celdas en una sola operación.'}), 400

    for cambio in cambios:
        if not isinstance(cambio, dict):
            return jsonify({'status': 'error', 'msg': 'Formato de cambio inválido.'}), 400
        columna = str(cambio.get('columna') or '').strip()
        if not cambio.get('id') or not columna:
            return jsonify({'status': 'error', 'msg': 'Parámetros incompletos'}), 400
        if not puede_editar_columna_tab_tb(columna):
            return jsonify({'status': 'error', 'msg': MENSAJE_TAB_TB_SUPERADMIN}), 403
        if es_columna_calculada('clasificacion', columna):
            return jsonify({'status': 'error', 'msg': MENSAJE_COLUMNA_CALCULADA}), 400

    try:
        ok = update_clasificacion_fields(cambios)
        if ok:
            return jsonify({'status': 'ok', 'guardados': len(cambios)})
        registrar_error(
            tabla='clasificacion_produccion',
            contexto='Guardar datos en lote',
            mensaje=f'{len(cambios)} cambio(s) no válidos para la tabla',
            usuario_id=session.get('user_id'),
            usuario_nombre=session.get('user_nombre', 'Desconocido'),
        )
        return jsonify({'status': 'error',
                        'msg': 'No se pudo guardar el dato. Verifique el valor ingresado e intente de nuevo.'}), 400
    except Exception as e:
        print(f"[ERROR CRÍTICO EN API CLASIFICACIÓN LOTE]: {e}")
        registrar_error(
            tabla='clasificacion_produccion',
            contexto='Guardar datos en lote',
            mensaje=f'{type(e).__name__}: {e}',
            usuario_id=session.get('user_id'),
            usuario_nombre=session.get('user_nombre', 'Desconocido'),
        )
        return jsonify({'status': 'error', 'msg': 'Error interno de red.'}), 500


@clasificacion_bp.route('/api/clasificacion/recalcular', methods=['POST'])
@login_requerido
@superadmin_requerido
def recalcular_clas_lote():
    data = request.get_json(silent=True) or {}
    lote = data.get('lote')

    cabecera = get_cabecera_info(lote)
    if not cabecera:
        return jsonify({'status': 'error', 'msg': 'Lote no encontrado'}), 404

    exito = recalcular_lote_completo_clasificacion(cabecera['id'])
    if exito:
        return jsonify({'status': 'ok'})

    registrar_error(
        tabla='clasificacion_produccion',
        contexto='Recalcular lote',
        mensaje=f'No se pudo recalcular el lote {lote}',
        id_lote=cabecera['id'],
        usuario_id=session.get('user_id'),
        usuario_nombre=session.get('user_nombre', 'Desconocido'),
    )
    return jsonify({'status': 'error', 'msg': 'Error en el servidor al recalcular'}), 500