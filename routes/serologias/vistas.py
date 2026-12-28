# -*- coding: utf-8 -*-
"""Páginas HTML, descarga de PDF y exportación de Serologías."""
from __future__ import annotations

import io
from datetime import date, datetime

from flask import (
    abort, flash, make_response, redirect, render_template, request, send_file,
    url_for,
)

from models.serologias import adjuntos, services
from models.serologias.schemas import ErrorValidacion
from routes.routes import login_requerido
from routes.serologias import (
    puede_administrar, puede_editar, puede_eliminar, serologias_bp,
)

LOTES_POR_PAGINA = 10
MIMETYPE_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MIMETYPE_PDF = 'application/pdf'


def _respuesta_validacion_400(mensaje: str):
    from markupsafe import escape
    html = (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<title>Error 400 — Serologías</title></head><body>'
        '<h1>Error 400</h1>'
        f'<p>{escape(mensaje)}</p>'
        '</body></html>'
    )
    respuesta = make_response(html, 400)
    respuesta.headers['Content-Type'] = 'text/html; charset=utf-8'
    respuesta.headers['Cache-Control'] = 'no-store'
    return respuesta


def _redirigir_si_sin_edicion():
    if not puede_editar():
        flash('No tienes permisos para capturar o editar mediciones de serología.', 'warning')
        return redirect(url_for('serologias.listado'))
    return None


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/')
@serologias_bp.route('/proceso-seguimiento-lotes/serologias')
@login_requerido
def listado():
    """Vista general tipo Excel en una única tabla continua por lote."""
    try:
        filtros = services.normalizar_filtros(request.args)
    except ErrorValidacion as exc:
        if exc.errores.get('id_kit'):
            return _respuesta_validacion_400(exc.mensaje)
        flash(exc.mensaje, 'warning')
        return redirect(url_for('serologias.listado'))

    semanas = services.listar_semanas_disponibles(filtros)
    if filtros.get('semana') is not None and filtros['semana'] not in semanas:
        filtros['semana'] = None

    modo_listado = (
        'continuo'
        if str(request.args.get('modo') or '').strip().lower() in ('continuo', 'continuo-todos', 'todo')
        else 'paginas'
    )
    consulta_realizada = services.hay_consulta(filtros)
    try:
        pagina = max(1, int(request.args.get('pagina') or 1))
    except (TypeError, ValueError):
        pagina = 1
    if consulta_realizada:
        resultado = services.listar_historico_agrupado(
            filtros,
            pagina=pagina,
            lotes_por_pagina=None if modo_listado == 'continuo' else LOTES_POR_PAGINA,
        )
    else:
        resultado = {
            'total': 0,
            'total_sueros': 0,
            'filas': [],
            'bloques': [],
            'lotes': [],
            'lotes_pagina': [],
            'total_lotes': 0,
            'pagina': 1,
            'paginas': 1,
            'lotes_por_pagina': 0,
            'totales_pagina': {
                'sumas_g': [0] * 19,
                'sumas_g_fmt': [''] * 19,
                'total_sueros': 0,
                'n_mediciones': 0,
                'n_lotes': 0,
                'enfermedades': [],
                'kits': [],
                'mezcla': False,
            },
            'mostrar_enf': False,
            'hay_kits_mezclados_lote': False,
            'datos_vista': {
                'filas': [],
                'bloques': [],
                'lotes': [],
                'pares_enfermedad_kit': 0,
            },
        }
    opciones_filtros = services.opciones_filtros_disponibles(filtros)
    catalogos = services.listar_catalogos_filtros()
    query_filtros = services.construir_query_filtros(filtros)
    orden = filtros.get('orden', 'desc')
    paginas = int(resultado.get('paginas') or 1)
    pagina_actual = int(resultado.get('pagina') or 1)
    paginas_lista = services.paginas_visibles(pagina_actual, paginas)
    vista_inicial = (
        'analisis'
        if str(request.args.get('vista') or '').strip().lower() == 'analisis'
        else 'listado'
    )

    return render_template(
        'serologias/listado.html',
        bloques=resultado['bloques'],
        lotes_agrupados=resultado.get('lotes_pagina', []),
        total_lotes=resultado.get('total_lotes', 0),
        totales_pagina=resultado.get('totales_pagina') or {},
        mostrar_enf=bool(resultado.get('mostrar_enf')),
        hay_kits_mezclados_lote=bool(resultado.get('hay_kits_mezclados_lote')),
        modo_listado=modo_listado,
        pagina=pagina_actual,
        paginas=paginas,
        paginas_lista=paginas_lista,
        total=resultado['total'],
        total_sueros=resultado['total_sueros'],
        datos_vista=resultado['datos_vista'],
        consulta_realizada=consulta_realizada,
        filtros=filtros,
        orden=orden,
        semanas=opciones_filtros.get('semanas') or semanas,
        fechas=opciones_filtros.get('fechas') or [],
        lotes=opciones_filtros.get('lotes') or [],
        catalogos=catalogos,
        opciones_filtros=opciones_filtros,
        query_filtros=query_filtros,
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
        puede_anular=puede_eliminar(),
        tab_activa='listado',
        vista_inicial=vista_inicial,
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
    return render_template(
        'serologias/formulario.html',
        modo='nuevo',
        existente=None,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        fecha_max=hoy,
        puede_editar=True,
        puede_eliminar=puede_eliminar(),
        puede_anular=puede_eliminar(),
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
    return render_template(
        'serologias/formulario.html',
        modo='editar',
        existente=existente,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        fecha_max=date.today().isoformat(),
        puede_editar=True,
        puede_eliminar=puede_eliminar(),
        puede_anular=puede_eliminar(),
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
        if exc.errores.get('id_kit'):
            return _respuesta_validacion_400(exc.mensaje)
        flash(exc.mensaje, 'warning')
        return redirect(url_for('serologias.listado'))

    contenido = services.exportar_mediciones_excel(filtros)
    nombre = f"Serologias_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    respuesta = send_file(
        io.BytesIO(contenido),
        mimetype=MIMETYPE_XLSX,
        as_attachment=True,
        download_name=nombre,
        max_age=0,
    )
    respuesta.headers['Cache-Control'] = 'private, no-store, max-age=0'
    return respuesta


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/exportar.pdf')
@login_requerido
def exportar_pdf():
    """Descarga un .pdf horizontal con las mediciones de los filtros activos."""
    try:
        filtros = services.normalizar_filtros(request.args)
    except ErrorValidacion as exc:
        if exc.errores.get('id_kit'):
            return _respuesta_validacion_400(exc.mensaje)
        flash(exc.mensaje, 'warning')
        return redirect(url_for('serologias.listado'))

    contenido = services.exportar_mediciones_pdf(filtros)
    nombre = f"Serologias_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    respuesta = send_file(
        io.BytesIO(contenido),
        mimetype=MIMETYPE_PDF,
        as_attachment=True,
        download_name=nombre,
        max_age=0,
    )
    respuesta.headers['Cache-Control'] = 'private, no-store, max-age=0'
    return respuesta


# Registra las rutas de la API al importar el módulo.
from routes.serologias import api  # noqa: E402,F401
