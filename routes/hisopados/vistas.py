# routes/hisopados/vistas.py
"""Pantallas del modulo de hisopados de superficies."""
from datetime import date

from flask import (
    abort, flash, redirect, render_template, request, send_from_directory,
    session, url_for,
)

from models.hisopados import model, services
from models.hisopados.fotos import CARPETA_SUBIDAS
from models.hisopados.schemas import ErrorValidacion, SEDES, ZONAS
from routes.hisopados import (
    hisopados_bp, puede_editar, puede_eliminar,
)
from routes.routes import login_requerido


def _filtros_listado():
    return {
        'q': (request.args.get('q') or '').strip(),
        'zona': (request.args.get('zona') or '').strip().lower(),
        'sede': (request.args.get('sede') or '').strip().upper(),
        'lugar': (request.args.get('lugar') or '').strip(),
        'proceso': (request.args.get('proceso') or '').strip(),
        'desde': (request.args.get('desde') or '').strip(),
        'hasta': (request.args.get('hasta') or '').strip(),
    }


def _contexto_formulario(borrador, es_edicion):
    return {
        'borrador': borrador,
        'es_edicion': es_edicion,
        'config_zonas': ZONAS,
        'sedes': SEDES,
        'puede_editar': puede_editar(),
        'puede_eliminar': puede_eliminar(),
    }


def _muestra_vacia(key='n_1'):
    return {
        'key': key, 'id': None, 'fotos': [], 'lugar': '', 'punto': '',
        'salmonella_deteccion': '', 'salmonella_recuento': '',
        'escherichia_deteccion': '', 'escherichia_recuento': '',
        'coliformes_deteccion': '', 'coliformes_recuento': '',
        'pseudomonas_deteccion': '', 'pseudomonas_cultivo': '',
        'mohos_deteccion': '', 'mohos_recuento': '', 'hongos': '',
        'observaciones': '',
    }


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre')
@login_requerido
def lista():
    filtros = _filtros_listado()
    reportes = services.listar_reportes(filtros)
    return render_template(
        'hisopados/lista.html',
        reportes=reportes,
        resumen=services.resumen_reportes(reportes),
        filtros=filtros,
        zonas=ZONAS,
        sedes=SEDES,
        lugares=model.lugares_distintos(),
        procesos=model.procesos_distintos(),
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
    )


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/nuevo',
                   methods=['GET', 'POST'])
@login_requerido
def nuevo():
    if not puede_editar():
        flash('No tienes permisos para registrar hisopados de superficies.', 'warning')
        return redirect(url_for('hisopados.lista'))

    if request.method == 'POST':
        try:
            id_reporte = services.crear_reporte(
                request.form, request.files,
                session.get('user_id'), session.get('user_nombre'),
            )
            flash('Reporte de hisopado guardado correctamente.', 'success')
            return redirect(url_for('hisopados.detalle', id_reporte=id_reporte))
        except ErrorValidacion as error:
            flash(error.mensaje, 'danger')
            borrador = services.borrador_desde_form(request.form)
        except Exception as error:
            print(f'[HISOPADOS] Error al crear reporte: {error}')
            flash('No se pudo guardar el reporte. Intenta de nuevo.', 'danger')
            borrador = services.borrador_desde_form(request.form)
    else:
        borrador = {
            'id': None,
            'zona': 'galpones',
            'sede': '',
            'fecha': date.today().isoformat(),
            'proceso': ZONAS['galpones']['procesos'][0],
            'muestras': [_muestra_vacia('n_1')],
        }

    return render_template(
        'hisopados/formulario.html',
        **_contexto_formulario(borrador, es_edicion=False),
    )


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/<int:id_reporte>')
@login_requerido
def detalle(id_reporte):
    reporte = services.obtener_reporte(id_reporte)
    if not reporte:
        flash('El reporte de hisopado no existe o fue eliminado.', 'warning')
        return redirect(url_for('hisopados.lista'))
    return render_template(
        'hisopados/detalle.html',
        reporte=reporte,
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
    )


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/<int:id_reporte>/editar',
                   methods=['GET', 'POST'])
@login_requerido
def editar(id_reporte):
    if not puede_editar():
        flash('No tienes permisos para editar hisopados de superficies.', 'warning')
        return redirect(url_for('hisopados.lista'))

    reporte_original = services.obtener_reporte(id_reporte)
    if not reporte_original:
        flash('El reporte de hisopado no existe o fue eliminado.', 'warning')
        return redirect(url_for('hisopados.lista'))

    if request.method == 'POST':
        try:
            services.actualizar_reporte(
                id_reporte, request.form, request.files,
                session.get('user_id'), session.get('user_nombre'),
            )
            flash('Reporte de hisopado actualizado correctamente.', 'success')
            return redirect(url_for('hisopados.detalle', id_reporte=id_reporte))
        except ErrorValidacion as error:
            flash(error.mensaje, 'danger')
            borrador = services.borrador_desde_form(request.form, reporte_original)
        except Exception as error:
            print(f'[HISOPADOS] Error al actualizar reporte {id_reporte}: {error}')
            flash('No se pudo actualizar el reporte. Intenta de nuevo.', 'danger')
            borrador = services.borrador_desde_form(request.form, reporte_original)
    else:
        borrador = services.reporte_para_edicion(id_reporte)

    return render_template(
        'hisopados/formulario.html',
        **_contexto_formulario(borrador, es_edicion=True),
    )


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/<int:id_reporte>/eliminar',
                   methods=['POST'])
@login_requerido
def eliminar(id_reporte):
    if not puede_eliminar():
        flash('Solo el rol Superadmin puede eliminar reportes de hisopados.', 'warning')
        return redirect(url_for('hisopados.detalle', id_reporte=id_reporte))
    try:
        eliminado = services.eliminar_reporte(
            id_reporte, session.get('user_id'), request.form.get('motivo'))
    except ErrorValidacion as error:
        flash(error.mensaje, 'danger')
        return redirect(url_for('hisopados.detalle', id_reporte=id_reporte))
    except Exception as error:
        print(f'[HISOPADOS] Error al eliminar reporte {id_reporte}: {error}')
        flash('No se pudo eliminar el reporte. Intenta de nuevo.', 'danger')
        return redirect(url_for('hisopados.detalle', id_reporte=id_reporte))
    if eliminado:
        flash('Reporte de hisopado eliminado.', 'success')
    else:
        flash('El reporte ya no existe o fue eliminado.', 'warning')
    return redirect(url_for('hisopados.lista'))


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/consolidado')
@login_requerido
def consolidado():
    filtros = {
        clave: (request.args.get(clave) or '').strip()
        for clave in ('zona', 'sede', 'lugar', 'proceso', 'desde', 'hasta', 'indicador', 'agrupar')
    }
    datos = services.consolidado(filtros)
    return render_template(
        'hisopados/consolidado.html',
        datos=datos,
        filtros=datos['filtros'],
    )


@hisopados_bp.route('/proceso-seguimiento-lotes/hisopados-arrastre/foto/<int:id_foto>')
@login_requerido
def ver_foto(id_foto):
    foto = model.obtener_foto_activa(id_foto)
    if not foto:
        abort(404)
    return send_from_directory(CARPETA_SUBIDAS, foto['ruta'])
