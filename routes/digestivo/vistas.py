# routes/digestivo/vistas.py
"""Paginas del modulo de evaluacion de sistema digestivo."""
from flask import abort, render_template, request

from models.digestivo import services
from models.digestivo.schemas import SEMANAS_HABILITADAS, SEMANA_ETIQUETA
from routes.digestivo import digestivo_bp, puede_editar, puede_eliminar
from routes.routes import login_requerido


@digestivo_bp.route('/consolidados/evaluaciones-ave')
@login_requerido
def portada():
    """Portada con los accesos a Semana 6 y Semana 12."""
    return render_template(
        'digestivo/evaluaciones_ave.html',
        semanas=SEMANA_ETIQUETA,
        habilitadas=SEMANAS_HABILITADAS,
    )


@digestivo_bp.route('/consolidados/evaluaciones-ave/semana-<int:semana>')
@login_requerido
def semana(semana):
    """Vista de registro y consulta de una semana."""
    if semana not in SEMANAS_HABILITADAS:
        return render_template('digestivo/proximamente.html', semana=semana), 200
    return render_template(
        'digestivo/semana.html',
        semana=semana,
        etiqueta=SEMANA_ETIQUETA.get(semana, f'Semana {semana}'),
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
        consulta_inicial=request.args.get('consultar', ''),
    )


@digestivo_bp.route('/consolidados/evaluaciones-ave/semana-<int:semana>/resultado/<int:id_evaluacion>')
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
