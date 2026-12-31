# -*- coding: utf-8 -*-
"""Páginas HTML, descarga de PDF y exportación de Serologías."""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import (
    abort, flash, jsonify, make_response, redirect, render_template, request,
    send_file, url_for,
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


def _hoy_colombia() -> date:
    """Fecha actual en zona horaria local de Colombia."""
    try:
        return datetime.now(ZoneInfo('America/Bogota')).date()
    except Exception:
        return (datetime.utcnow() - timedelta(hours=5)).date()


def _fecha_registro_display(existente=None) -> str:
    """Texto readonly de fecha de registro: hoy en creación o creado_en en edición."""
    if existente and existente.get('creado_en'):
        valor = existente.get('creado_en')
        if isinstance(valor, datetime):
            return valor.strftime('%d/%m/%Y %H:%M')
        if isinstance(valor, date):
            return valor.strftime('%d/%m/%Y')
        texto = str(valor).strip()
        if texto:
            return texto.replace('T', ' ')[:16]
    return _hoy_colombia().strftime('%d/%m/%Y')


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

    modo_listado = (
        'continuo'
        if str(request.args.get('modo') or '').strip().lower() in ('continuo', 'continuo-todos', 'todo')
        else 'paginas'
    )
    vista_raw = str(request.args.get('vista') or '').strip().lower()
    if vista_raw == 'analisis':
        vista_inicial = 'analisis'
    elif vista_raw in (
        'serologias-x-enfermedad', 'serologias_x_enfermedad', 'x-enfermedad',
    ):
        vista_inicial = 'serologias-x-enfermedad'
    else:
        vista_inicial = 'listado'

    consulta_realizada = services.hay_consulta(filtros)
    # Al abrir directamente una pestaña de gráficos sin filtros de Listado
    # General, no se calculan ni serializan opciones/tabla del listado. Esos
    # datos se piden de forma diferida al cambiar a la pestaña Listado.
    listado_diferido = bool(vista_inicial != 'listado' and not consulta_realizada)
    if listado_diferido:
        opciones_filtros = {
            'lotes': [], 'enfermedades': [], 'kits': [], 'laboratorios': [],
            'semanas': [], 'fechas': [], 'codigos': [],
        }
        semanas = []
    else:
        # Una sola consulta a opciones filtrantes: de aquí salen también las
        # semanas válidas (antes se repetía la consulta de semanas y otra de
        # opciones, ambas sobre la vista).
        opciones_filtros = services.opciones_filtros_disponibles(filtros)
        semanas = [int(s) for s in (opciones_filtros.get('semanas') or [])]
        if filtros.get('semana') is not None and filtros['semana'] not in semanas:
            filtros['semana'] = None
            opciones_filtros = services.opciones_filtros_disponibles(filtros)
            semanas = [int(s) for s in (opciones_filtros.get('semanas') or [])]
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
    query_filtros = services.construir_query_filtros(filtros)
    orden = filtros.get('orden', 'desc')
    paginas = int(resultado.get('paginas') or 1)
    pagina_actual = int(resultado.get('pagina') or 1)
    paginas_lista = services.paginas_visibles(pagina_actual, paginas)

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
        opciones_filtros=opciones_filtros,
        query_filtros=query_filtros,
        puede_editar=puede_editar(),
        puede_eliminar=puede_eliminar(),
        puede_anular=puede_eliminar(),
        tab_activa='listado',
        vista_inicial=vista_inicial,
        listado_diferido=listado_diferido,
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
    hoy_obj = _hoy_colombia()
    hoy = hoy_obj.isoformat()
    valores['fecha'] = hoy
    return render_template(
        'serologias/formulario.html',
        modo='nuevo',
        existente=None,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        fecha_max=hoy,
        fecha_registro=_fecha_registro_display(None),
        fecha_registro_hoy=hoy_obj.strftime('%d/%m/%Y'),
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
    hoy_obj = _hoy_colombia()
    return render_template(
        'serologias/formulario.html',
        modo='editar',
        existente=existente,
        valores=valores,
        lotes=lotes,
        catalogos=catalogos,
        fecha_max=hoy_obj.isoformat(),
        fecha_registro=_fecha_registro_display(existente),
        fecha_registro_hoy=hoy_obj.strftime('%d/%m/%Y'),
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

    columnas = request.args.get('columnas')
    contenido = services.exportar_mediciones_excel(filtros, columnas=columnas)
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

    columnas = request.args.get('columnas')
    contenido = services.exportar_mediciones_pdf(filtros, columnas=columnas)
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


@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/exportar-vista.pdf', methods=['POST'],
)
@serologias_bp.route('/api/serologias/exportar-vista-pdf', methods=['POST'])
@login_requerido
def exportar_vista_pdf():
    """Genera el PDF horizontal de SEROLOGIAS-PRODUCCION o X ENFERMEDAD."""
    payload = request.get_json(silent=True) or {}
    try:
        contenido = services.exportar_reporte_grafico_pdf(payload)
    except ErrorValidacion as exc:
        respuesta = jsonify({
            'status': 'error',
            'msg': exc.mensaje,
            'errores': exc.errores,
        })
        respuesta.status_code = exc.codigo or 400
        return respuesta
    vista = str(payload.get('vista') or 'grafico').strip().lower()
    etiqueta = 'X_ENFERMEDAD' if 'x' in vista else 'PRODUCCION'
    nombre = f"Serologias_{etiqueta}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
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
