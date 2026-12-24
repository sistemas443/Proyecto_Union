# routes/calificacion_lotes/vistas.py
from flask import Blueprint, jsonify, render_template, request, session

from routes.routes import login_requerido
from models.calificacion import services
from models.lotes.services import get_lotes_agrupados

calificacion_bp = Blueprint('calificacion_lotes', __name__)


def _lotes_agrupados_evaluables(lotes, rol=None):
    """Agrupa los lotes evaluables en ACTIVOS/CONCLUIDOS como los demás selectores."""
    por_nombre = {lote['lote']: lote for lote in lotes}
    grupos = []
    for grupo in get_lotes_agrupados(rol):
        filtrados = []
        for item in grupo['lotes']:
            info = por_nombre.get(item['nombre'])
            if not info:
                continue
            fila = dict(item)
            fila.update(info)
            fila['variedad'] = item.get('variedad') or info.get('variedad') or ''
            filtrados.append(fila)
        if filtrados:
            grupos.append({
                'id': grupo['id'],
                'titulo': grupo['titulo'],
                'estado': grupo['estado'],
                'prefijo': grupo['prefijo'],
                'lotes': filtrados,
            })
    return grupos


@calificacion_bp.route('/calificacion-lotes')
@login_requerido
def vista_calificacion():
    """Pantalla de calificación: el lote y la semana se eligen aquí."""
    lotes = services.listar_lotes()
    lotes_agrupados = _lotes_agrupados_evaluables(lotes, session.get('user_rol'))
    lotes_visibles = [lote for grupo in lotes_agrupados for lote in grupo['lotes']]

    lote_inicial = lotes_visibles[0] if lotes_visibles else None
    semanas = services.listar_semanas(lote_inicial['id']) if lote_inicial else []

    return render_template(
        'produccion/calificacion_lotes.html',
        lotes=lotes,
        lotes_agrupados=lotes_agrupados,
        semanas=semanas,
        lote_inicial=lote_inicial,
        semana_inicial=semanas[-1] if semanas else None,
        escala=services.escala_visible(),
        fuente_guia=services.FUENTE_GUIA,
    )


@calificacion_bp.route('/calificacion-lotes/semanas/<int:lote_id>')
@login_requerido
def api_semanas(lote_id):
    """Semanas con datos para el lote elegido."""
    return jsonify({'status': 'ok', 'semanas': services.listar_semanas(lote_id)})


@calificacion_bp.route('/calificacion-lotes/serie/<int:lote_id>')
@login_requerido
def api_serie(lote_id):
    """Serie del gráfico general del lote (para la vista previa)."""
    try:
        datos = services.serie_general(lote_id)
    except Exception as e:
        print(f"[ERROR SERIE CALIFICACION]: {e}")
        return jsonify({
            'status': 'error',
            'mensaje': 'No se pudo cargar el gráfico del lote.',
        }), 500

    if not datos['semanas']:
        return jsonify({
            'status': 'sin_datos',
            'mensaje': 'El lote no tiene datos para el gráfico general.',
        })

    return jsonify({'status': 'ok', **datos})


@calificacion_bp.route('/calificacion-lotes/evaluar')
@login_requerido
def api_evaluar():
    """Calcula la calificación de un lote en una semana."""
    lote_id = request.args.get('lote_id', type=int)
    semana = request.args.get('semana', type=int)

    if not lote_id or not semana:
        return jsonify({'status': 'error', 'mensaje': 'Seleccione lote y semana.'}), 400

    lote = services.buscar_lote(services.listar_lotes(), lote_id)
    if not lote:
        return jsonify({
            'status': 'error',
            'mensaje': 'El lote no tiene semanas con datos para calificar.',
        }), 404

    try:
        resultado = services.evaluar(lote_id, semana, lote=lote)
    except Exception as e:
        print(f"[ERROR CALIFICACION LOTE]: {e}")
        return jsonify({
            'status': 'error',
            'mensaje': 'No se pudo calcular la calificación.',
        }), 500

    return jsonify(resultado)
