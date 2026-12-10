# routes/digestivo/vistas.py
"""Paginas del modulo de evaluacion de sistema digestivo."""
import os

from flask import abort, current_app, render_template, request, send_file, session

from models.digestivo import services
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
    lotes_registro = services.listar_lotes(semana, rol=session.get('user_rol'))
    evaluaciones_consulta = services.listar_evaluaciones(semana)
    historico_semana = services.historico_semana(semana)
    return render_template(
        'digestivo/semana.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
        consulta_inicial=request.args.get('consultar', ''),
        guardado=request.args.get('guardado', ''),
        anulado=request.args.get('anulado', ''),
        lotes_registro=lotes_registro,
        evaluaciones_consulta=evaluaciones_consulta,
        historico_semana=historico_semana,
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

    id_evaluacion = request.args.get('id_evaluacion', type=int)
    evaluacion = None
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
            })

    id_lote_inicial = request.args.get('lote', type=int)
    lote_inicial = None
    if id_lote_inicial is not None and not evaluacion:
        lote_inicial = next(
            (l for l in lotes_registro if int(l['id']) == int(id_lote_inicial)),
            None,
        )

    return render_template(
        'digestivo/formulario.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        evaluacion=evaluacion,
        lotes_registro=lotes_registro,
        lote_inicial=lote_inicial,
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
    datos = services.detalle_evaluacion(id_evaluacion)
    if not datos or datos.get('eliminado_en'):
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
