# -*- coding: utf-8 -*-
"""Páginas HTML, descarga de PDF y exportación de Serologías."""
from __future__ import annotations

import io
from datetime import date, datetime

from flask import (
    abort, flash, redirect, render_template, request, send_file, url_for,
)

from models.serologias import adjuntos, services
from models.serologias.schemas import ErrorValidacion
from routes.routes import login_requerido
from routes.serologias import (
    puede_administrar, puede_editar, serologias_bp,
)

POR_PAGINA = 25
MIMETYPE_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _redirigir_si_sin_edicion():
    if not puede_editar():
        flash('No tienes permisos para capturar o editar mediciones de serología.', 'warning')
        return redirect(url_for('serologias.listado'))
    return None


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/')
@serologias_bp.route('/proceso-seguimiento-lotes/serologias')
@login_requerido
def listado():
    """Vista general tipo Excel agrupada por lote, enfermedad y kit."""
    try:
        filtros = services.normalizar_filtros(request.args)
    except ErrorValidacion as exc:
        flash(exc.mensaje, 'warning')
        return redirect(url_for('serologias.listado'))

    semanas = services.listar_semanas_disponibles(filtros)
    if filtros.get('semana') is not None and filtros['semana'] not in semanas:
        filtros['semana'] = None

    consulta_realizada = services.hay_consulta(filtros)
    if consulta_realizada:
        resultado = services.listar_historico_agrupado(filtros)
    else:
        resultado = {
            'total': 0,
            'total_aves': 0,
            'bloques': [],
            'datos_vista': {
                'filas': [],
                'bloques': [],
                'pares_enfermedad_kit': 0,
            },
        }
    lotes = services.listar_lotes_selector()
    catalogos = services.listar_catalogos_filtros()
    query_filtros = services.construir_query_filtros(filtros)
    orden = filtros.get('orden', 'desc')

    return render_template(
        'serologias/listado.html',
        bloques=resultado['bloques'],
        total=resultado['total'],
        total_aves=resultado['total_aves'],
        datos_vista=resultado['datos_vista'],
        consulta_realizada=consulta_realizada,
        filtros=filtros,
        orden=orden,
        semanas=semanas,
        lotes=lotes,
        catalogos=catalogos,
        query_filtros=query_filtros,
        puede_editar=puede_editar(),
        puede_anular=puede_administrar(),
        tab_activa='listado',
    )


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/nueva')
@login_requerido
def nueva():
    """Formulario manual de una medición nueva."""
    redireccion = _redirigir_si_sin_edicion()
    if redireccion:
        return redireccion

    lotes = services.listar_lotes_selector()
    catalogos = services.listar_catalogos_formulario(None)
    valores = services.valores_formulario(None)
    hoy = date.today().isoformat()
    valores['fecha'] = hoy
    granjas = sorted({
        granja
        for lote in lotes
        for granja in (lote.get('granja_prod'), lote.get('granja_lev'))
        if granja
    } | {'VARGAS', 'LOURDES'})
    return render_template(
        'serologias/formulario.html',
        modo='nuevo',
        existente=None,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        granjas=granjas,
        fecha_max=hoy,
        puede_editar=True,
        puede_anular=puede_administrar(),
        tab_activa='formulario',
    )


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/<int:id_medicion>/editar')
@login_requerido
def editar(id_medicion: int):
    """Formulario manual en modo edición de una medición activa."""
    redireccion = _redirigir_si_sin_edicion()
    if redireccion:
        return redireccion

    existente = services.obtener_medicion_edicion(id_medicion)
    if not existente:
        flash('La medición solicitada no existe.', 'warning')
        return redirect(url_for('serologias.listado'))
    if existente.get('anulado_en'):
        flash('No se puede editar una medición anulada.', 'warning')
        return redirect(url_for('serologias.listado'))

    lotes = services.listar_lotes_selector()
    catalogos = services.listar_catalogos_formulario(existente)
    valores = services.valores_formulario(existente)
    granjas = sorted({
        granja
        for lote in lotes
        for granja in (lote.get('granja_prod'), lote.get('granja_lev'))
        if granja
    } | {'VARGAS', 'LOURDES'})
    return render_template(
        'serologias/formulario.html',
        modo='editar',
        existente=existente,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        granjas=granjas,
        fecha_max=date.today().isoformat(),
        puede_editar=True,
        puede_anular=puede_administrar(),
        tab_activa='formulario',
    )


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/adjunto/<int:id_adjunto>')
@login_requerido
def adjunto(id_adjunto: int):
    """Sirve el PDF adjunto de forma autenticada (inline o descarga)."""
    registro = services.obtener_adjunto_para_descarga(id_adjunto)
    if not registro:
        abort(404)
    ruta = adjuntos.resolver_pdf(registro.get('ruta_relativa'))
    if not ruta:
        abort(404)

    descargar = request.args.get('descargar') == '1'
    nombre = registro.get('nombre_original') or 'documento.pdf'
    respuesta = send_file(
        str(ruta),
        mimetype='application/pdf',
        as_attachment=descargar,
        download_name=nombre,
        max_age=0,
    )
    respuesta.headers['Cache-Control'] = 'private, no-store, max-age=0'
    respuesta.headers['X-Content-Type-Options'] = 'nosniff'
    return respuesta


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/exportar.xlsx')
@login_requerido
def exportar_excel():
    """Descarga un .xlsx con las mediciones que cumplen los filtros activos."""
    try:
        filtros = services.normalizar_filtros(request.args)
    except ErrorValidacion as exc:
        flash(exc.mensaje, 'warning')
        return redirect(url_for('serologias.listado'))

    contenido = services.exportar_mediciones_excel(filtros)
    nombre = f"Serologias_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return send_file(
        io.BytesIO(contenido),
        mimetype=MIMETYPE_XLSX,
        as_attachment=True,
        download_name=nombre,
        max_age=0,
    )


# Registra las rutas de la API al importar el módulo.
from routes.serologias import api  # noqa: E402,F401
