from flask import request, jsonify, session
from routes.semanal.vistas import semanal_bp
from routes.routes import login_requerido, editor_requerido
from models.base import get_db_connection, traducir_error
from models.semanal.services import update_semanal_field as update_produccion_field
from models.semanal_levante.services import update_semanal_field as update_levante_field
from routes.permisos_columnas import (
    MENSAJE_COLUMNA_CALCULADA,
    MENSAJE_TAB_TB_SUPERADMIN,
    es_columna_calculada,
    puede_editar_columna_tab_tb,
)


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
    modulo_calculadas = 'semanal_levante' if pantalla == 'levante' else 'semanal'
    if es_columna_calculada(modulo_calculadas, columna):
        return jsonify({'status': 'error', 'msg': MENSAJE_COLUMNA_CALCULADA}), 400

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
        filas_actualizadas = {}
        if pantalla == 'levante':
            ok, campos_actualizados, filas_actualizadas, msg = update_levante_field(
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
            respuesta = {'status': 'ok', 'updated_data': campos_actualizados}
            if pantalla == 'levante':
                respuesta['filas_actualizadas'] = filas_actualizadas
            return jsonify(respuesta)
        else:
            registrar_fallo(msg)
            return jsonify({'status': 'error', 'msg': traducir_error(msg)}), 400
    except Exception as e:
        print(f"[ERROR CRÍTICO EN API SEMANAL]: {e}")
        registrar_fallo(f"{type(e).__name__}: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno en conexión.'}), 500


@semanal_bp.route('/api/semanal/recalcular', methods=['POST'])
@login_requerido
@editor_requerido
def recalcular_semanal():
    """Recalcula la tabla semanal completa sin editar manualmente una celda calculada."""
    data = request.get_json(silent=True) or {}
    id_reg = data.get('id')
    if not id_reg:
        return jsonify({'status': 'error', 'msg': 'Parámetros incompletos'}), 400

    user_id = session.get('user_id')
    user_nombre = session.get('user_nombre', 'Desconocido')

    def registrar_fallo(mensaje):
        from models.auditoria.services import registrar_error
        registrar_error(
            tabla='bd_vargas',
            contexto='Recalcular tabla semanal',
            mensaje=mensaje,
            id_fila=int(id_reg),
            usuario_id=user_id,
            usuario_nombre=user_nombre,
        )

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT prod_huevo_real FROM bd_vargas WHERE id_sem_prod = %s",
                (int(id_reg),),
            )
            fila = cur.fetchone()
        finally:
            cur.close()
            conn.close()

        if not fila:
            return jsonify({'status': 'error', 'msg': 'No se encontró el registro semanal.'}), 404

        valor_actual = fila[0] if fila[0] is not None else ''
        ok, _campos, msg = update_produccion_field(
            int(id_reg), 'prod_huevo_real', valor_actual,
            usuario_id=user_id,
            usuario_nombre=user_nombre,
        )
        if ok:
            return jsonify({'status': 'ok'})
        registrar_fallo(f'prod_huevo_real: {msg}')
        return jsonify({'status': 'error', 'msg': traducir_error(msg)}), 400
    except Exception as e:
        print(f"[ERROR CRÍTICO RECALCULAR SEMANAL]: {e}")
        registrar_fallo(f"{type(e).__name__}: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno en conexión.'}), 500