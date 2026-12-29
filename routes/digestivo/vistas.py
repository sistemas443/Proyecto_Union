# routes/digestivo/vistas.py
"""Paginas del modulo de evaluacion de sistema digestivo."""
import os

from flask import (abort, current_app, flash, redirect, render_template, request,
                   send_file, session, url_for)

from models.digestivo import model as digestivo_model, services
from models.digestivo.schemas import SEMANAS_HABILITADAS, SEMANA_ETIQUETA
from routes.digestivo import digestivo_bp, puede_editar, puede_eliminar
from routes.routes import login_requerido


@digestivo_bp.route(
    '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo/sw.js'
)
def service_worker():
    """Service worker con alcance limitado al modulo digestivo."""
    ruta = os.path.join(
        current_app.static_folder, 'js', 'digestivo', 'sw.js')
    respuesta = send_file(ruta, mimetype='application/javascript')
    respuesta.headers['Service-Worker-Allowed'] = (
        '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo')
    respuesta.headers['Cache-Control'] = 'no-cache'
    return respuesta


@digestivo_bp.route(
    '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo/semana-<int:semana>'
)
@login_requerido
def semana(semana):
    """Vista de registro y consulta de una semana."""
    if semana not in SEMANAS_HABILITADAS:
        abort(404)
    with digestivo_model.conexion_lectura_digestivo():
        evaluaciones_raw, aves_por_evaluacion, referencias = services.datos_semana(
            semana)
        evaluaciones_consulta = services.listar_evaluaciones(
            semana,
            evaluaciones=evaluaciones_raw,
            aves_por_evaluacion=aves_por_evaluacion,
            referencias=referencias,
        )
        historico_semana = services.historico_semana(
            semana,
            evaluaciones=evaluaciones_raw,
            aves_por_evaluacion=aves_por_evaluacion,
            referencias=referencias,
        )
        lotes_registro = services.listar_lotes(
            semana, incluir_peso=True, rol=session.get('user_rol'))
        lotes_consulta = [l for l in lotes_registro if l.get('ya_evaluado')]
    datos_iniciales = {
        'lotesRegistro': lotes_registro,
        'lotesConsulta': lotes_consulta,
        'evaluaciones': evaluaciones_consulta,
    }
    return render_template(
        'digestivo/semana.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
        consulta_inicial=request.args.get('consultar', ''),
        guardado=request.args.get('guardado', ''),
        anulado=request.args.get('anulado', ''),
        evaluaciones_consulta=evaluaciones_consulta,
        historico_semana=historico_semana,
        datos_iniciales=datos_iniciales,
    )


@digestivo_bp.route(
    '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo/'
    'semana-<int:semana>/formulario'
)
@login_requerido
def formulario(semana):
    """Vista normal de registro/edicion, sin modal ni overlay."""
    if semana not in SEMANAS_HABILITADAS:
        abort(404)
    if not puede_editar():
        flash('Modo lectura: no tienes permisos para registrar evaluaciones.', 'warning')
        return redirect(url_for('digestivo.semana', semana=semana))

    id_evaluacion = request.args.get('id_evaluacion', type=int)
    evaluacion = None
    with digestivo_model.conexion_lectura_digestivo():
        if id_evaluacion is not None:
            evaluacion = services.detalle_evaluacion(id_evaluacion)
            if not evaluacion or evaluacion.get('eliminado_en'):
                abort(404)
            if int(evaluacion['semana']) != int(semana):
                abort(404)

        lotes_registro = services.listar_lotes(
            semana, incluir_peso=True, rol=session.get('user_rol'))
        if evaluacion:
            # El lote de una evaluacion historica/concluida puede no estar en la
            # lista de lotes activos; se agrega para que el selector lo muestre.
            if not any(int(l['id']) == int(evaluacion['id_lote']) for l in lotes_registro):
                lotes_registro.insert(0, {
                    'id': evaluacion['id_lote'],
                    'lote': evaluacion['lote'],
                    'variedad': evaluacion.get('variedad') or '',
                    'estado': evaluacion.get('estado_lote') or 'CONCLUIDO',
                    'fecha_recepcion': None,
                    'ya_evaluado': True,
                    'puede_registrar': False,
                })

        id_lote_inicial = request.args.get('lote', type=int)
        lote_inicial = None
        if id_lote_inicial is not None and not evaluacion:
            lote_inicial = next(
                (l for l in lotes_registro if int(l['id']) == int(id_lote_inicial)),
                None,
            )
        catalogos = services.catalogos_formulario(evaluacion)

    return render_template(
        'digestivo/formulario.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        evaluacion=evaluacion,
        lotes_registro=lotes_registro,
        lote_inicial=lote_inicial,
        catalogos=catalogos,
        datos_iniciales={
            'lotes': lotes_registro,
            'evaluacion': evaluacion,
            'loteInicial': lote_inicial['id'] if lote_inicial else None,
        },
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
    )


@digestivo_bp.route(
    '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo/'
    'semana-<int:semana>/resultado/<int:id_evaluacion>'
)
@login_requerido
def resultado(semana, id_evaluacion):
    """Resultado del registro con promedios, historico y tabla completa."""
    if semana not in SEMANAS_HABILITADAS:
        abort(404)
    with digestivo_model.conexion_lectura_digestivo():
        datos = services.detalle_evaluacion(id_evaluacion)
    if not datos or datos.get('eliminado_en'):
        abort(404)
    if int(datos.get('semana') or 0) != int(semana):
        abort(404)
    return render_template(
        'digestivo/resultado.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        datos=datos,
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
    )


# Registra las rutas de la API al importar el blueprint.
from routes.digestivo import api  # noqa: E402,F401
