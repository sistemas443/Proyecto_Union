from flask import request, jsonify, session
from routes.semanal.vistas import semanal_bp
from routes.routes import login_requerido, editor_requerido
from models.base import traducir_error
from models.semanal.services import update_semanal_field as update_produccion_field
from models.semanal_levante.services import update_semanal_field as update_levante_field
from routes.permisos_columnas import MENSAJE_TAB_TB_SUPERADMIN, puede_editar_columna_tab_tb


@semanal_bp.route('/api/semanal/actualizar', methods=['POST'])
@login_requerido
@editor_requerido
def actualizar_semanal():
    # End-point compartido. Usa una bandera ('pantalla') en el JSON para desviar el dato al servicio correspondiente
    data = request.get_json(silent=True) or {}
    id_reg, columna, valor = data.get('id'), data.get('columna', '').strip(), data.get('valor', '')
    pantalla = data.get('pantalla', 'produccion')
    
    user_id = session.get('user_id')
    user_nombre = session.get('user_nombre', 'Desconocido')

    if not id_reg or not columna:
        return jsonify({'status': 'error', 'msg': 'Parámetros incompletos'}), 400
    if not puede_editar_columna_tab_tb(columna):
        return jsonify({'status': 'error', 'msg': MENSAJE_TAB_TB_SUPERADMIN}), 403

    tabla_auditoria = 'semanal_levante' if pantalla == 'levante' else 'bd_vargas'

    def registrar_fallo(mensaje):
        from models.auditoria.services import registrar_error
        registrar_error(
            tabla=tabla_auditoria,
            contexto='Guardar dato en línea',
            mensaje=f'{columna}: {mensaje}',
            id_fila=id_reg,
            usuario_id=user_id,
            usuario_nombre=user_nombre,
        )

    try:
        if pantalla == 'levante':
            ok, campos_actualizados, msg = update_levante_field(
                int(id_reg), columna, valor,
                usuario_id=user_id,
                usuario_nombre=user_nombre
            )
        else:
            ok, campos_actualizados, msg = update_produccion_field(
                int(id_reg), columna, valor,
                usuario_id=user_id,
                usuario_nombre=user_nombre
            )

        if ok:
            return jsonify({'status': 'ok', 'updated_data': campos_actualizados})
        else:
            registrar_fallo(msg)
            return jsonify({'status': 'error', 'msg': traducir_error(msg)}), 400
    except Exception as e:
        print(f"[ERROR CRÍTICO EN API SEMANAL]: {e}")
        registrar_fallo(f"{type(e).__name__}: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno en conexión.'}), 500