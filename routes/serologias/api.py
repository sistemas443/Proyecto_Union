# -*- coding: utf-8 -*-
"""API JSON del módulo Serologías (captura, edición y anulación)."""
from __future__ import annotations

from functools import wraps
from traceback import format_exc
from uuid import uuid4

from flask import jsonify, render_template, request, session

from models.auditoria.services import registrar_error
from models.serologias import services
from models.serologias.schemas import (
    DuplicadoError, ErrorValidacion, PDF_MAX_BYTES,
)
from routes.routes import login_requerido
from routes.serologias import (
    edicion_requerida, eliminacion_requerida, serologias_bp,
)

LIMITE_SOLICITUD = PDF_MAX_BYTES + 2 * 1024 * 1024


def manejar_errores(funcion):
    """Traduce excepciones de negocio a respuestas JSON claras."""
    @wraps(funcion)
    def envuelta(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except DuplicadoError as error:
            return jsonify({
                'status': 'error',
                'msg': error.mensaje,
                'errores': error.errores,
                'existente': error.existente,
            }), 409
        except ErrorValidacion as error:
            return jsonify({
                'status': 'error',
                'msg': error.mensaje,
                'errores': error.errores,
            }), error.codigo or 400
        except Exception as exc:
            ref = uuid4().hex[:8]
            print(f'[SEROLOGIAS API] ref={ref}\n{format_exc()}')
            try:
                registrar_error(
                    tabla='serologia_medicion',
                    contexto=f'API Serologías · {request.method} {request.path}',
                    mensaje=f'{type(exc).__name__}: {exc}',
                    usuario_id=session.get('user_id'),
                    usuario_nombre=session.get('user_nombre') or 'Sistema',
                )
            except Exception:
                pass
            return jsonify({
                'status': 'error',
                'msg': f'Error interno al procesar la solicitud (ref: {ref})',
            }), 500
    return envuelta


def _usuario():
    return session.get('user_id'), session.get('user_nombre') or 'Usuario'


def _datos():
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form


def _archivo_pdf():
    archivo = request.files.get('pdf')
    if archivo is None or not getattr(archivo, 'filename', ''):
        return None
    return archivo


def _solicitud_demasiado_grande():
    largo = request.content_length
    if largo is not None and largo > LIMITE_SOLICITUD:
        return jsonify({
            'status': 'error',
            'msg': 'La solicitud supera el tamaño permitido. El PDF máximo es de 10 MB.',
            'errores': {'pdf': 'El PDF supera los 10 MB permitidos.'},
        }), 413
    return None


@serologias_bp.route('/api/serologias/semanas')
@login_requerido
@manejar_errores
def api_semanas():
    """Semanas disponibles en cascada para los filtros activos (sin anuladas)."""
    filtros = services.normalizar_filtros(request.args)
    return jsonify({
        'status': 'ok',
        'semanas': services.listar_semanas_disponibles(filtros),
    })


@serologias_bp.route('/api/serologias/fechas')
@login_requerido
@manejar_errores
def api_fechas():
    """Fechas con mediciones activas para el calendario de filtros (compatibilidad)."""
    filtros = services.normalizar_filtros(request.args)
    filtros['fecha'] = None
    return jsonify({
        'status': 'ok',
        'fechas': services.listar_fechas_disponibles(filtros),
    })


@serologias_bp.route('/api/serologias/filtros-disponibles')
@serologias_bp.route('/proceso-seguimiento-lotes/serologias/api/filtros-disponibles')
@login_requerido
@manejar_errores
def api_filtros_disponibles():
    """Opciones disponibles en cascada cruzada para todos los filtros activos."""
    filtros = services.normalizar_filtros(request.args)
    opciones = services.opciones_filtros_disponibles(filtros)
    return jsonify({'status': 'ok', **opciones})


@serologias_bp.route('/api/serologias/mediciones', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_crear_medicion():
    """Crea una medición nueva (multipart/form-data o JSON)."""
    demasiado_grande = _solicitud_demasiado_grande()
    if demasiado_grande:
        return demasiado_grande
    usuario_id, usuario_nombre = _usuario()
    resultado = services.crear_medicion(
        _datos(), _archivo_pdf(), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Medición de serología guardada correctamente.',
        'id': resultado['id'],
    })


@serologias_bp.route('/proceso-seguimiento-lotes/serologias/api/vista-general')
@serologias_bp.route('/api/serologias/vista-general')
@login_requerido
@manejar_errores
def api_vista_general():
    """Fragmento actualizado de la vista general para refresco live tras editar."""
    filtros = services.normalizar_filtros(request.args)
    modo = str(request.args.get('modo') or '').strip().lower()
    modo_listado = 'continuo' if modo in ('continuo', 'continuo-todos', 'todo') else 'paginas'
    try:
        pagina_solicitada = max(1, int(request.args.get('pagina') or 1))
    except (TypeError, ValueError):
        pagina_solicitada = 1
    consulta_realizada = services.hay_consulta(filtros)
    if consulta_realizada:
        resultado = services.listar_historico_agrupado(
            filtros,
            pagina=pagina_solicitada,
            lotes_por_pagina=None if modo_listado == 'continuo' else 10,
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
                'grupos': [],
                'pares_enfermedad_kit': 0,
            },
        }
    lotes_agrupados = resultado.get('lotes_pagina', [])
    totales_pagina = resultado.get('totales_pagina') or {}
    paginas = int(resultado.get('paginas') or 1)
    pagina_actual = int(resultado.get('pagina') or 1)
    paginas_lista = services.paginas_visibles(pagina_actual, paginas)
    query_filtros = services.construir_query_filtros(filtros)
    mostrar_enf = bool(resultado.get('mostrar_enf'))
    total = int(resultado.get('total') or 0)
    total_sueros = int(resultado.get('total_sueros') or 0)
    total_lotes = int(resultado.get('total_lotes') or 0)
    contexto = {
        'bloques': resultado.get('bloques') or [],
        'lotes_agrupados': lotes_agrupados,
        'mostrar_enf': mostrar_enf,
        'modo_listado': modo_listado,
        'pagina': pagina_actual,
        'paginas': paginas,
        'paginas_lista': paginas_lista,
        'total_lotes': total_lotes,
        'totales_pagina': totales_pagina,
        'query_filtros': query_filtros,
    }
    tabla_html = render_template('serologias/_tabla_unificada.html', **contexto)
    extras_html = render_template('serologias/_tabla_extras.html', **contexto)
    if modo_listado == 'continuo':
        contador = (
            f"Listado continuo · {total_lotes} lote{'' if total_lotes == 1 else 's'}"
            f" · {total} medici{'ón' if total == 1 else 'ones'}"
        )
    else:
        n_lotes = len(lotes_agrupados)
        contador = (
            f"Página {pagina_actual} de {paginas} · {n_lotes} lote{'' if n_lotes == 1 else 's'}"
            f" · {totales_pagina.get('n_mediciones') or 0} mediciones"
        )
    pill = f"{total} registro{'' if total == 1 else 's'} · {total_sueros:,} sueros"
    return jsonify({
        'status': 'ok',
        'tabla_html': tabla_html,
        'extras_html': extras_html,
        'datos_vista': resultado.get('datos_vista') or {},
        'contador': contador,
        'count_pill': pill,
        'hay_datos': bool(lotes_agrupados),
        'modo_listado': modo_listado,
        'mostrar_enf': mostrar_enf,
        'hay_kits_mezclados_lote': bool(resultado.get('hay_kits_mezclados_lote')),
        'total': total,
        'total_sueros': total_sueros,
        'total_lotes': total_lotes,
        'pagina': pagina_actual,
        'paginas': paginas,
    })


@serologias_bp.route('/api/serologias/mediciones/<int:id_medicion>/edicion')
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/mediciones/<int:id_medicion>/edicion',
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_edicion_medicion(id_medicion: int):
    """Datos completos para la edición inline del modal de detalle."""
    raw = services.obtener_medicion_edicion(id_medicion)
    if not raw or raw.get('anulado_en'):
        raise ErrorValidacion('La medición no existe o está anulada.', codigo=404)
    medicion = services.obtener_medicion_detalle_json(id_medicion)
    if not medicion:
        raise ErrorValidacion('La medición no existe o está anulada.', codigo=404)
    from datetime import date
    return jsonify({
        'status': 'ok',
        'medicion': medicion,
        'valores': services.valores_formulario(raw),
        'catalogos': services.listar_catalogos_formulario(raw),
        'lotes': services.listar_lotes_selector(),
        'fecha_max': date.today().isoformat(),
    })


@serologias_bp.route('/api/serologias/mediciones/<int:id_medicion>', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_actualizar_medicion(id_medicion: int):
    """Actualiza una medición activa existente."""
    demasiado_grande = _solicitud_demasiado_grande()
    if demasiado_grande:
        return demasiado_grande
    usuario_id, usuario_nombre = _usuario()
    services.actualizar_medicion(
        id_medicion, _datos(), _archivo_pdf(), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Medición de serología actualizada correctamente.',
        'id': id_medicion,
    })


@serologias_bp.route(
    '/api/serologias/mediciones/<int:id_medicion>/anular', methods=['POST'],
)
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/mediciones/<int:id_medicion>/anular',
    methods=['POST'],
)
@login_requerido
@eliminacion_requerida
@manejar_errores
def api_anular_medicion(id_medicion: int):
    """Anula lógicamente una medición (solo Superadmin)."""
    usuario_id, usuario_nombre = _usuario()
    datos = request.get_json(silent=True) or request.form
    services.anular_medicion(
        id_medicion, datos.get('motivo'), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'La medición fue anulada y quedó registrada en auditoría.',
        'id': id_medicion,
    })


@serologias_bp.route(
    '/api/serologias/personas',
    methods=['GET'],
)
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/personas',
    methods=['GET'],
)
@login_requerido
@manejar_errores
def api_personas_catalogo():
    """Lista los catálogos compartidos de quién diligencia y técnicos."""
    return jsonify({
        'status': 'ok',
        'personas': services.listar_personas_catalogo(),
    })


@serologias_bp.route(
    '/api/serologias/personas/<tipo>',
    methods=['POST'],
)
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/personas/<tipo>',
    methods=['POST'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_persona_crear(tipo: str):
    """Crea una persona en el catálogo compartido desde el modal de Serologías."""
    datos = request.get_json(silent=True) or request.form
    usuario_id, usuario_nombre = _usuario()
    creado = services.crear_persona_catalogo(tipo, datos, usuario_id, usuario_nombre)
    return jsonify({
        'status': 'ok',
        'msg': 'Registro agregado correctamente.',
        'data': creado,
    }), 201


@serologias_bp.route(
    '/api/serologias/personas/<tipo>/<int:id_registro>',
    methods=['POST'],
)
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/personas/<tipo>/<int:id_registro>',
    methods=['POST'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_persona_actualizar(tipo: str, id_registro: int):
    """Edita el nombre de una persona del catálogo compartido."""
    datos = request.get_json(silent=True) or request.form
    usuario_id, usuario_nombre = _usuario()
    actualizado = services.actualizar_persona_catalogo(
        tipo, id_registro, datos, usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Registro actualizado correctamente.',
        'data': actualizado,
    })


@serologias_bp.route(
    '/api/serologias/personas/<tipo>/<int:id_registro>/estado',
    methods=['POST'],
)
@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/personas/<tipo>/<int:id_registro>/estado',
    methods=['POST'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_persona_estado(tipo: str, id_registro: int):
    """Activa o inactiva una persona del catálogo compartido."""
    datos = request.get_json(silent=True) or request.form
    datos = datos or {}
    usuario_id, usuario_nombre = _usuario()
    actualizado = services.cambiar_estado_persona_catalogo(
        tipo, id_registro, bool(datos.get('activo')),
        usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Estado actualizado correctamente.',
        'data': actualizado,
    })


@serologias_bp.route('/api/serologias/catalogos/<tipo>', methods=['POST'])
@login_requerido
@edicion_requerida
@manejar_errores
def api_crear_catalogo(tipo: str):
    """Alta rápida de enfermedad, kit ELISA o laboratorio desde el formulario."""
    datos = request.get_json(silent=True) or request.form
    usuario_id, usuario_nombre = _usuario()
    creado = services.crear_catalogo_rapido(
        tipo, datos, usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Registro agregado correctamente al catálogo.',
        'data': creado,
    }), 201


@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/mediciones/<int:id_medicion>/pg-resaltado',
    methods=['PATCH'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_pg_resaltado(id_medicion: int):
    """Compatibilidad: persiste el resaltado manual de PG."""
    datos = request.get_json(silent=True) or {}
    usuario_id, usuario_nombre = _usuario()
    resultado = services.actualizar_pg_resaltado(
        id_medicion, datos.get('pg_resaltado'), usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': 'Resaltado de PG actualizado.',
        'id': resultado['id'],
        'pg_resaltado': resultado['pg_resaltado'],
    })


@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/mediciones/<int:id_medicion>/resaltado',
    methods=['PATCH'],
)
@login_requerido
@edicion_requerida
@manejar_errores
def api_resaltado(id_medicion: int):
    """Persiste el resaltado manual PG/MIN/MAX (verde/rojo/sin resaltar)."""
    datos = request.get_json(silent=True) or {}
    campo = datos.get('campo') or 'pg'
    color = datos.get('color', datos.get('valor'))
    usuario_id, usuario_nombre = _usuario()
    resultado = services.actualizar_resaltado(
        id_medicion, campo, color, usuario_id, usuario_nombre,
    )
    return jsonify({
        'status': 'ok',
        'msg': f"Resaltado de {resultado['campo'].upper()} actualizado.",
        'id': resultado['id'],
        'campo': resultado['campo'],
        'color': resultado['resaltado'],
        'resaltado': resultado['resaltado'],
    })


@serologias_bp.route(
    '/proceso-seguimiento-lotes/serologias/api/analisis-enfermedad-lote',
)
@login_requerido
@manejar_errores
def api_analisis_enfermedad_lote():
    """Datos del análisis Enfermedad-Lote (solo mediciones activas)."""
    lote_ids = (
        request.args.getlist('lote_ids')
        + request.args.getlist('lote_ids[]')
    )
    datos = services.obtener_analisis_enfermedad_lote(
        enfermedad_id=request.args.get('enfermedad_id', type=int),
        lote_id=request.args.get('lote_id', type=int),
        kit_id=request.args.get('kit_id', type=int),
        lote_ids=lote_ids,
    )
    return jsonify({'status': 'ok', **datos})
