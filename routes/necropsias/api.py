# routes/necropsias/api.py
"""
API JSON del módulo Necropsias y mortalidad.

Rutas:
    GET  /api/necropsias                 listado con filtros y paginación
    GET  /api/necropsias/lotes           lotes con necropsias (activos primero)
    GET  /api/necropsias/catalogos       sistemas, hallazgos, causas, cuidadores
    GET  /api/necropsias/<id>            detalle con aves, hallazgos e imágenes
    POST /api/necropsias                 crear necropsia
    POST /api/necropsias/<id>/aves       agregar ave
    POST /api/necropsias/aves/<id>/hallazgos   guardar hallazgos del ave
    GET  /archivos/<uuid>                servir foto autenticada
"""
from datetime import date, timedelta
import io
import os
from urllib.parse import urlencode

from flask import (Blueprint, current_app, jsonify, request, send_file, render_template,
                   abort, flash, redirect, url_for, session)

from models.catalogos_comunes import normalizar_texto
from models.necropsias.consultas import Necropsias
from routes.routes import login_requerido

necropsias_bp = Blueprint('necropsias', __name__)

# Roles que pueden ver el módulo (los mismos que ven Producción)
ROLES_NECROPSIAS = ('Superadmin', 'Editor', 'Lector', 'PRODUCCION', 'Director de Planta', 'Veterinario')


@necropsias_bp.before_request
def _restringir_rol():
    if 'user_id' not in session:
        return None
    from models.permisos_roles import es_veterinario
    if session.get('user_rol') in ROLES_NECROPSIAS or es_veterinario():
        return None
    if request.path.startswith('/api/'):
        return jsonify({'status': 'error', 'msg': 'Acceso restringido.'}), 403
    flash('Acceso restringido. Este módulo es de Producción.', 'warning')
    return redirect(url_for('main.pantalla_principal'))


# ---------------------------------------------------------------------------
# Pantallas
# ---------------------------------------------------------------------------
def _agrupar_por_lote(items):
    grupos = []
    for it in items:
        if not grupos or grupos[-1]['lote'] != it['lote']:
            grupos.append({
                'lote': it['lote'],
                'estado': it['estado_lote'],
                'filas': [],
                'aves': 0,
                'hallazgos': 0,
            })
        g = grupos[-1]
        g['filas'].append(it)
        g['aves'] += it['aves'] or 0
        g['hallazgos'] += it['hallazgos'] or 0
    return grupos


def _filtros_pantalla():
    return {
        'lote': (request.args.get('lote') or '').strip() or None,
        'desde': (request.args.get('desde') or '').strip() or None,
        'hasta': (request.args.get('hasta') or '').strip() or None,
        'responsable': (request.args.get('responsable') or '').strip() or None,
        'causa': (request.args.get('causa') or '').strip() or None,
        'q': (request.args.get('q') or '').strip() or None,
    }


@necropsias_bp.route('/proceso-seguimiento-lotes')
@login_requerido
def proceso_seguimiento_lotes():
    """Portada de procedimientos de lotes (necropsias y próximos análisis)."""
    return render_template('necropsias/proceso_seguimiento_lotes.html')


@necropsias_bp.route('/proceso-seguimiento-lotes/evaluacion-sistema-digestivo')
@login_requerido
def evaluacion_sistema_digestivo():
    """Vista con las dos opciones de evaluación del sistema digestivo."""
    return render_template('necropsias/proceso_digestivo.html')


@necropsias_bp.route('/necropsias')
@necropsias_bp.route('/necropsias/')
@login_requerido
def pagina_listado():
    # Enlaces antiguos "Ver pendientes" (?pendientes=1) llevan a la vista existente.
    if request.args.get('pendientes') == '1':
        return redirect(url_for('necropsias.pagina_rescate'))
    filtros = _filtros_pantalla()
    desde = date.fromisoformat(filtros['desde']) if filtros['desde'] else None
    hasta = date.fromisoformat(filtros['hasta']) if filtros['hasta'] else None

    pagina = max(1, _entero('pagina', 1))
    por_pagina = 50
    datos = Necropsias.listar(filtros, pagina=pagina, por_pagina=por_pagina, agrupar=False)
    paginas = max(1, (datos['total'] + por_pagina - 1) // por_pagina)
    if pagina > paginas:
        pagina = paginas
        datos = Necropsias.listar(filtros, pagina=pagina, por_pagina=por_pagina, agrupar=False)

    query = {k: v for k, v in filtros.items() if v}
    query_sin_lote = urlencode({k: v for k, v in filtros.items() if v and k != 'lote'})
    lotes = Necropsias.lotes_sidebar(desde, hasta)
    return render_template(
        'necropsias/listado.html',
        items=datos['items'],
        total=datos['total'],
        total_todos=sum(l['necropsias'] for l in lotes),
        pagina=pagina,
        paginas=paginas,
        por_pagina=por_pagina,
        query_string=urlencode(query),
        query_sin_lote=query_sin_lote,
        lotes=lotes,
        filtros=filtros,
        puede_editar=_puede_editar(),
    )


@necropsias_bp.route('/necropsias/<int:id_necropsia>')
@login_requerido
def pagina_detalle(id_necropsia):
    datos = Necropsias.detalle(id_necropsia)
    if not datos:
        abort(404)

    sistemas = {}
    for h in datos['hallazgos']:
        sistemas.setdefault(h['sistema'], []).append(h)

    imagenes = {}
    for i in datos['imagenes']:
        imagenes.setdefault(i['numero_ave'], []).append(i)

    # Fotos agrupadas por sistema para el consolidado.
    fotos_por_sistema = {}
    for i in datos['imagenes']:
        clave = i.get('sistema') or 'Sin sistema'
        fotos_por_sistema.setdefault(clave, []).append(i)

    causas = {}
    for a in datos['aves']:
        if a['causa']:
            causas[a['causa']] = causas.get(a['causa'], 0) + 1
    causas = sorted(causas.items(), key=lambda x: (-x[1], x[0]))

    return render_template(
        'necropsias/detalle.html',
        d=datos,
        sistemas=sistemas,
        imagenes=imagenes,
        fotos_por_sistema=fotos_por_sistema,
        causas=causas,
        puede_editar=_puede_editar(),
    )


@necropsias_bp.route('/necropsias/nueva')
@login_requerido
def pagina_nueva():
    if not _puede_editar():
        flash('Modo lectura: no puedes crear necropsias.', 'warning')
        return redirect(url_for('necropsias.pagina_listado'))
    return render_template(
        'necropsias/nueva.html',
        lotes=Necropsias.lotes(),
        catalogos=Necropsias.catalogos(),
        hoy=date.today().isoformat(),
    )


def _lotes_por_estado(lotes):
    """Separa los lotes con necropsias en ACTIVOS y CONCLUIDOS."""
    grupos = {'ACTIVO': [], 'CONCLUIDO': []}
    for l in lotes:
        estado = (l.get('estado') or 'ACTIVO').upper()
        grupos.setdefault(estado, []).append(l)

    def orden(lote):
        # 73-10 antes que 73-7: prefijo y consecutivo numéricos, descendentes.
        partes = (lote.get('lote') or '').split('-')
        prefijo = int(partes[0]) if partes[0].isdigit() else 0
        consec = 0
        if len(partes) > 1 and partes[1].isdigit():
            consec = int(partes[1])
        return (prefijo, consec, lote.get('fecha') or '')

    for lista in grupos.values():
        lista.sort(key=orden, reverse=True)
    return grupos


@necropsias_bp.route('/necropsias/indicadores')
@login_requerido
def pagina_indicadores():
    """Menú de indicadores del módulo de necropsias."""
    hoy = date.today()
    resumen = Necropsias.resumen(date(hoy.year, 1, 1), hoy)
    return render_template(
        'necropsias/indicadores_hub.html',
        resumen=resumen,
        anio=hoy.year,
    )


@necropsias_bp.route('/necropsias/indicadores/condiciones-ave')
@login_requerido
def pagina_indicadores_condiciones():
    """Indicadores de condición corporal y calificación de calcio."""
    desde_txt = (request.args.get('desde') or '').strip()
    hasta_txt = (request.args.get('hasta') or '').strip()

    # El filtro de lote admite varios valores (lote=a&lote=b) o separados por coma.
    lotes_sel = []
    for valor in request.args.getlist('lote'):
        for parte in str(valor).split(','):
            parte = parte.strip()
            if parte and parte not in lotes_sel:
                lotes_sel.append(parte)

    hoy = date.today()
    # Por defecto: solo el año en curso.
    desde = date(hoy.year, 1, 1)
    hasta = hoy
    if desde_txt:
        try:
            desde = date.fromisoformat(desde_txt[:10])
        except ValueError:
            pass
    else:
        desde_txt = desde.isoformat()
    if hasta_txt:
        try:
            hasta = date.fromisoformat(hasta_txt[:10])
        except ValueError:
            pass
    else:
        hasta_txt = hasta.isoformat()

    grupos = _lotes_por_estado(Necropsias.lotes())

    return render_template(
        'necropsias/indicadores.html',
        filas=Necropsias.indicadores_condiciones(desde, hasta, lotes_sel or None),
        lotes_activos=grupos.get('ACTIVO', []),
        lotes_concluidos=grupos.get('CONCLUIDO', []),
        filtros={'desde': desde_txt, 'hasta': hasta_txt, 'lotes': lotes_sel},
        anio=hoy.year,
    )


def _rango_periodo(periodo, hoy=None):
    """Devuelve (desde, hasta, desde_txt, hasta_txt) para un periodo elegido."""
    hoy = hoy or date.today()
    if periodo == 'mes':
        desde, hasta = date(hoy.year, hoy.month, 1), hoy
    elif periodo == 'mes_anterior':
        hasta = date(hoy.year, hoy.month, 1) - timedelta(days=1)
        desde = date(hasta.year, hasta.month, 1)
    elif periodo == '30':
        desde, hasta = hoy - timedelta(days=29), hoy
    elif periodo == '90':
        desde, hasta = hoy - timedelta(days=89), hoy
    elif periodo == 'todo':
        return None, None, '', ''
    else:  # anio
        desde, hasta = date(hoy.year, 1, 1), hoy
    return desde, hasta, desde.isoformat(), hasta.isoformat()


@necropsias_bp.route('/necropsias/indicadores/lesiones')
@login_requerido
def pagina_indicadores_lesiones():
    """Consolidado de lesiones encontradas por sistema y necropsia."""
    desde_txt = (request.args.get('desde') or '').strip()
    hasta_txt = (request.args.get('hasta') or '').strip()
    periodo = (request.args.get('periodo') or '').strip()

    lotes_sel = []
    for valor in request.args.getlist('lote'):
        for parte in str(valor).split(','):
            parte = parte.strip()
            if parte and parte not in lotes_sel:
                lotes_sel.append(parte)

    hoy = date.today()
    desde = hasta = None
    if periodo and periodo != 'personalizado':
        # Los periodos preestablecidos mandan sobre las fechas que vengan en la URL.
        desde, hasta, desde_txt, hasta_txt = _rango_periodo(periodo, hoy)
    elif desde_txt or hasta_txt:
        periodo = 'personalizado'
        if desde_txt:
            try:
                desde = date.fromisoformat(desde_txt[:10])
            except ValueError:
                desde_txt = ''
        if hasta_txt:
            try:
                hasta = date.fromisoformat(hasta_txt[:10])
            except ValueError:
                hasta_txt = ''
    else:
        periodo = 'anio'
        desde, hasta, desde_txt, hasta_txt = _rango_periodo(periodo, hoy)

    datos = Necropsias.indicadores_lesiones(desde, hasta, lotes_sel or None)
    necropsias = datos['necropsias']
    total_cols = len(necropsias)

    por_pagina = 12
    try:
        inicio = int(request.args.get('inicio') or 0)
    except (TypeError, ValueError):
        inicio = 0
    inicio = max(0, (inicio // por_pagina) * por_pagina)
    if total_cols and inicio >= total_cols:
        inicio = ((total_cols - 1) // por_pagina) * por_pagina
    columnas = necropsias[inicio:inicio + por_pagina]
    fin = inicio + len(columnas)

    def _enlace(nuevo_inicio):
        parametros = {'inicio': nuevo_inicio}
        if periodo:
            parametros['periodo'] = periodo
        if desde_txt:
            parametros['desde'] = desde_txt
        if hasta_txt:
            parametros['hasta'] = hasta_txt
        if lotes_sel:
            parametros['lote'] = lotes_sel
        return url_for('necropsias.pagina_indicadores_lesiones', **parametros)

    grupos = _lotes_por_estado(Necropsias.lotes())

    return render_template(
        'necropsias/indicadores_lesiones.html',
        necropsias=necropsias,
        sistemas=datos['sistemas'],
        columnas=columnas,
        inicio=inicio,
        fin=fin,
        total_cols=total_cols,
        por_pagina=por_pagina,
        url_anterior=_enlace(max(0, inicio - por_pagina)) if inicio > 0 else None,
        url_siguiente=_enlace(inicio + por_pagina) if fin < total_cols else None,
        lotes_activos=grupos.get('ACTIVO', []),
        lotes_concluidos=grupos.get('CONCLUIDO', []),
        filtros={'desde': desde_txt, 'hasta': hasta_txt,
                 'lotes': lotes_sel, 'periodo': periodo},
        anio=hoy.year,
    )


@necropsias_bp.route('/necropsias/indicadores/causa-muerte')
@login_requerido
def pagina_indicadores_causa_muerte():
    """Indicador de causa de muerte por necropsia."""
    desde_txt = (request.args.get('desde') or '').strip()
    hasta_txt = (request.args.get('hasta') or '').strip()
    periodo = (request.args.get('periodo') or '').strip()

    lotes_sel = []
    for valor in request.args.getlist('lote'):
        for parte in str(valor).split(','):
            parte = parte.strip()
            if parte and parte not in lotes_sel:
                lotes_sel.append(parte)

    hoy = date.today()
    desde = hasta = None
    if periodo and periodo != 'personalizado':
        desde, hasta, desde_txt, hasta_txt = _rango_periodo(periodo, hoy)
    elif desde_txt or hasta_txt:
        periodo = 'personalizado'
        if desde_txt:
            try:
                desde = date.fromisoformat(desde_txt[:10])
            except ValueError:
                desde_txt = ''
        if hasta_txt:
            try:
                hasta = date.fromisoformat(hasta_txt[:10])
            except ValueError:
                hasta_txt = ''
    else:
        periodo = 'anio'
        desde, hasta, desde_txt, hasta_txt = _rango_periodo(periodo, hoy)

    datos = Necropsias.indicadores_causas(desde, hasta, lotes_sel or None)
    por_lote = Necropsias.indicadores_causas_por_lote(desde, hasta, lotes_sel or None)
    necropsias = datos['necropsias']
    total_cols = len(necropsias)

    por_pagina = 12
    try:
        inicio = int(request.args.get('inicio') or 0)
    except (TypeError, ValueError):
        inicio = 0
    inicio = max(0, (inicio // por_pagina) * por_pagina)
    if total_cols and inicio >= total_cols:
        inicio = ((total_cols - 1) // por_pagina) * por_pagina
    columnas = necropsias[inicio:inicio + por_pagina]
    fin = inicio + len(columnas)

    def _enlace(nuevo_inicio):
        parametros = {'inicio': nuevo_inicio}
        if periodo:
            parametros['periodo'] = periodo
        if desde_txt:
            parametros['desde'] = desde_txt
        if hasta_txt:
            parametros['hasta'] = hasta_txt
        if lotes_sel:
            parametros['lote'] = lotes_sel
        return url_for('necropsias.pagina_indicadores_causa_muerte', **parametros)

    grupos = _lotes_por_estado(Necropsias.lotes())

    return render_template(
        'necropsias/indicadores_causa_muerte.html',
        necropsias=necropsias,
        causas=datos['causas'],
        por_lote=por_lote,
        columnas=columnas,
        inicio=inicio,
        fin=fin,
        total_cols=total_cols,
        por_pagina=por_pagina,
        url_anterior=_enlace(max(0, inicio - por_pagina)) if inicio > 0 else None,
        url_siguiente=_enlace(inicio + por_pagina) if fin < total_cols else None,
        lotes_activos=grupos.get('ACTIVO', []),
        lotes_concluidos=grupos.get('CONCLUIDO', []),
        filtros={'desde': desde_txt, 'hasta': hasta_txt,
                 'lotes': lotes_sel, 'periodo': periodo},
        anio=hoy.year,
    )


@necropsias_bp.route('/necropsias/rescate')
@login_requerido
def pagina_rescate():
    """Ver y recuperar los registros guardados sin conexión en este dispositivo."""
    if not _puede_editar():
        flash('Modo lectura: no puedes sincronizar registros pendientes.', 'warning')
        return redirect(url_for('necropsias.pagina_listado'))
    return render_template('necropsias/rescate.html')


@necropsias_bp.route('/necropsias/captura-guiada')
@login_requerido
def pagina_captura_guiada():
    """Asistente paso a paso: datos, aves una por una y hallazgos."""
    if not _puede_editar():
        flash('Modo lectura: no puedes crear necropsias.', 'warning')
        return redirect(url_for('necropsias.pagina_listado'))
    return render_template(
        'necropsias/captura_guiada.html',
        lotes=Necropsias.lotes(),
        catalogos=Necropsias.catalogos(),
        hoy=date.today().isoformat(),
    )


@necropsias_bp.route('/necropsias/sw.js')
def service_worker():
    """Service worker con alcance limitado al módulo (/necropsias/)."""
    ruta = os.path.join(current_app.static_folder, 'js', 'necropsias', 'sw.js')
    respuesta = send_file(ruta, mimetype='application/javascript')
    respuesta.headers['Service-Worker-Allowed'] = '/necropsias'
    respuesta.headers['Cache-Control'] = 'no-cache'
    return respuesta


@necropsias_bp.route('/necropsias/resumen')
@login_requerido
def pagina_resumen():
    fecha_txt = (request.args.get('fecha') or '').strip()
    try:
        fecha = date.fromisoformat(fecha_txt[:10]) if fecha_txt else date.today()
    except ValueError:
        fecha = date.today()
    return render_template(
        'necropsias/resumen.html',
        fecha=fecha,
        filas=Necropsias.resumen_fecha(fecha),
    )


@necropsias_bp.route('/necropsias/catalogos')
@login_requerido
def pagina_catalogos():
    origen = (request.args.get('origen') or 'necropsias').strip().lower()
    if origen not in ('necropsias', 'digestivo'):
        origen = 'necropsias'

    if origen == 'digestivo':
        from routes.digestivo import puede_editar as puede_editar_digestivo
        if not puede_editar_digestivo():
            abort(403)
    elif not _puede_editar():
        abort(403)

    volver = (request.args.get('volver') or '').strip()
    if volver.endswith('?'):
        volver = volver[:-1]
    if '\\' in volver:
        volver = ''
    if origen == 'digestivo':
        prefijo = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo/'
        if not volver.startswith(prefijo):
            volver = url_for('necropsias.proceso_seguimiento_lotes')
    else:
        if not volver.startswith('/necropsias/'):
            volver = url_for('necropsias.pagina_nueva')

    catalogos = Necropsias.catalogos_gestion(
        incluir_inactivos=True,
        incluir_causas=(origen != 'digestivo'),
    )
    return render_template(
        'necropsias/catalogos.html',
        origen=origen,
        volver=volver,
        cuidadores=catalogos['cuidadores'],
        responsables=catalogos['responsables'],
        quienes_diligencia=catalogos['quienes_diligencia'],
        causas=catalogos['causas'],
    )


@necropsias_bp.route('/necropsias/<int:id_necropsia>/captura')
@login_requerido
def pagina_captura(id_necropsia):
    if not _puede_editar():
        flash('Modo lectura: no puedes editar necropsias.', 'warning')
        return redirect(url_for('necropsias.pagina_detalle', id_necropsia=id_necropsia))
    datos = Necropsias.detalle(id_necropsia)
    if not datos:
        abort(404)
    return render_template(
        'necropsias/captura.html',
        d=datos,
        catalogos=Necropsias.catalogos(),
    )


@necropsias_bp.route('/necropsias/aves/<int:id_ave>/editar')
@login_requerido
def pagina_editar_ave(id_ave):
    if not _puede_editar():
        flash('Modo lectura: no puedes editar necropsias.', 'warning')
        return redirect(url_for('necropsias.pagina_listado'))
    ave = Necropsias.detalle_ave(id_ave)
    if not ave:
        abort(404)
    return render_template(
        'necropsias/ave_editar.html',
        a=ave,
        catalogos=Necropsias.catalogos(),
    )


@necropsias_bp.route('/necropsias/<int:id_necropsia>/editar')
@login_requerido
def pagina_editar(id_necropsia):
    if not _puede_editar():
        flash('Modo lectura: no puedes editar necropsias.', 'warning')
        return redirect(url_for('necropsias.pagina_detalle', id_necropsia=id_necropsia))
    datos = Necropsias.detalle(id_necropsia)
    if not datos:
        abort(404)
    return render_template(
        'necropsias/editar.html',
        d=datos,
        lotes=Necropsias.lotes(),
        catalogos=Necropsias.catalogos(),
    )


def ok(data):
    return jsonify({'status': 'ok', 'data': data})


def error(msg, code=400):
    return jsonify({'status': 'error', 'msg': msg}), code


def _fecha_arg(nombre):
    valor = (request.args.get(nombre) or '').strip()
    if not valor:
        return None
    try:
        return date.fromisoformat(valor[:10])
    except ValueError:
        raise ValueError(f"La fecha '{nombre}' no tiene formato AAAA-MM-DD.")


def _entero(nombre, defecto):
    valor = request.args.get(nombre)
    try:
        return int(valor)
    except (TypeError, ValueError):
        return defecto


# Roles que pueden crear o modificar registros del módulo.
ROLES_EDICION = ('Superadmin', 'Editor', 'PRODUCCION')


def _puede_editar():
    return session.get('user_rol') in ROLES_EDICION


def _texto(valor, obligatorio=True, limite=150, campo='nombre'):
    return normalizar_texto(
        valor, limite=limite, obligatorio=obligatorio, campo=campo)


def _galpon(valor):
    """Galpón: entero opcional."""
    if valor in (None, ''):
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise ValueError('El galpón debe ser un número.')
    if numero < 0:
        raise ValueError('El galpón no puede ser negativo.')
    return numero


@necropsias_bp.route('/api/necropsias/lotes')
@login_requerido
def api_lotes():
    try:
        return ok(Necropsias.lotes(_fecha_arg('desde'), _fecha_arg('hasta')))
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudieron cargar los lotes: {e}', 500)


@necropsias_bp.route('/api/necropsias')
@login_requerido
def api_listar():
    try:
        filtros = {
            'lote': request.args.get('lote'),
            'desde': _fecha_arg('desde'),
            'hasta': _fecha_arg('hasta'),
            'responsable': request.args.get('responsable'),
            'causa': request.args.get('causa'),
            'q': request.args.get('q'),
        }
        return ok(Necropsias.listar(filtros, _entero('pagina', 1), _entero('por_pagina', 25)))
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo cargar el listado: {e}', 500)


@necropsias_bp.route('/api/necropsias/catalogos')
@login_requerido
def api_catalogos():
    try:
        return ok(Necropsias.catalogos())
    except Exception as e:
        return error(f'No se pudieron cargar los catálogos: {e}', 500)


@necropsias_bp.route('/api/necropsias/catalogos/<tipo>', methods=['POST'])
@login_requerido
def api_catalogo_crear(tipo):
    if not _puede_editar():
        return error('No tienes permiso para modificar los catálogos.', 403)
    datos = request.get_json(silent=True) or {}
    try:
        nombre = _texto(
            datos.get('nombre'), limite=120 if tipo == 'causa' else 150)
        if tipo == 'cuidador':
            creado = Necropsias.crear_cuidador(
                nombre, _galpon(datos.get('galpon'))
            )
        elif tipo == 'responsable':
            creado = Necropsias.crear_responsable(
                nombre,
                _texto(datos.get('cargo'), obligatorio=False,
                       limite=120, campo='cargo')
            )
        elif tipo == 'quien_diligencia':
            creado = Necropsias.crear_quien_diligencia(nombre)
        elif tipo == 'causa':
            creado = Necropsias.crear_causa(nombre)
        else:
            return error('Tipo de catálogo no válido.', 404)
        return jsonify({'status': 'ok', 'data': creado}), 201
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo guardar: {e}', 500)


@necropsias_bp.route('/api/necropsias/catalogos/<tipo>/<int:id_registro>', methods=['POST'])
@login_requerido
def api_catalogo_actualizar(tipo, id_registro):
    if not _puede_editar():
        return error('No tienes permiso para modificar los catálogos.', 403)
    datos = request.get_json(silent=True) or {}
    try:
        nombre = _texto(
            datos.get('nombre'), limite=120 if tipo == 'causa' else 150)
        if tipo == 'cuidador':
            actualizados = Necropsias.actualizar_cuidador(
                id_registro, nombre, _galpon(datos.get('galpon'))
            )
        elif tipo == 'responsable':
            actualizados = Necropsias.actualizar_responsable(
                id_registro, nombre,
                _texto(datos.get('cargo'), obligatorio=False,
                       limite=120, campo='cargo')
            )
        elif tipo == 'quien_diligencia':
            actualizados = Necropsias.actualizar_quien_diligencia(
                id_registro, nombre
            )
        elif tipo == 'causa':
            actualizados = Necropsias.actualizar_causa(id_registro, nombre)
        else:
            return error('Tipo de catálogo no válido.', 404)
        return ok({'id': id_registro, 'actualizados': actualizados})
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo actualizar: {e}', 500)


@necropsias_bp.route('/api/necropsias/catalogos/<tipo>/<int:id_registro>/estado', methods=['POST'])
@login_requerido
def api_catalogo_estado(tipo, id_registro):
    if not _puede_editar():
        return error('No tienes permiso para modificar los catálogos.', 403)
    datos = request.get_json(silent=True) or {}
    activo = bool(datos.get('activo'))
    try:
        if tipo == 'cuidador':
            Necropsias.estado_cuidador(id_registro, activo)
        elif tipo == 'responsable':
            Necropsias.estado_responsable(id_registro, activo)
        elif tipo == 'quien_diligencia':
            Necropsias.estado_quien_diligencia(id_registro, activo)
        elif tipo == 'causa':
            Necropsias.estado_causa(id_registro, activo)
        else:
            return error('Tipo de catálogo no válido.', 404)
        return ok({'id': id_registro, 'activo': activo})
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo cambiar el estado: {e}', 500)


@necropsias_bp.route('/api/necropsias/catalogos/<tipo>/<int:id_registro>/eliminar', methods=['POST'])
@login_requerido
def api_catalogo_eliminar(tipo, id_registro):
    """Elimina un registro de catálogo. Solo Superadmin."""
    if session.get('user_rol') != 'Superadmin':
        return error('Solo el Superadmin puede eliminar registros de catálogo.', 403)
    try:
        if tipo == 'cuidador':
            resultado = Necropsias.eliminar_cuidador(id_registro)
        elif tipo == 'responsable':
            resultado = Necropsias.eliminar_responsable(id_registro)
        elif tipo == 'quien_diligencia':
            resultado = Necropsias.eliminar_quien_diligencia(id_registro)
        elif tipo == 'causa':
            resultado = Necropsias.eliminar_causa(id_registro)
        else:
            return error('Tipo de catálogo no válido.', 404)
        return ok(resultado)
    except ValueError as e:
        mensaje = str(e)
        if 'No se puede eliminar' in mensaje:
            codigo = 409
        elif 'no existe' in mensaje.lower():
            codigo = 404
        else:
            codigo = 400
        return error(mensaje, codigo)
    except Exception as e:
        return error(f'No se pudo eliminar: {e}', 500)


@necropsias_bp.route('/api/necropsias/<int:id_necropsia>')
@login_requerido
def api_detalle(id_necropsia):
    try:
        datos = Necropsias.detalle(id_necropsia)
        if not datos:
            return error('La necropsia no existe o fue eliminada.', 404)
        return ok(datos)
    except Exception as e:
        return error(f'No se pudo cargar el detalle: {e}', 500)


@necropsias_bp.route('/api/necropsias', methods=['POST'])
@login_requerido
def api_crear():
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    datos = request.get_json(silent=True) or {}
    if not datos.get('lote'):
        return error('El lote es obligatorio.', 400)
    if not datos.get('fecha'):
        return error('La fecha es obligatoria.', 400)
    try:
        datos['fecha'] = date.fromisoformat(str(datos['fecha'])[:10])
        from flask import session
        nuevo = Necropsias.crear(datos, session.get('user_id'))
        return jsonify({'status': 'ok', 'data': {'id': nuevo}}), 201
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo crear la necropsia: {e}', 500)


@necropsias_bp.route('/api/necropsias/<int:id_necropsia>/eliminar', methods=['POST'])
@login_requerido
def api_eliminar(id_necropsia):
    """Elimina la necropsia y todo lo relacionado. Solo Superadmin."""
    if session.get('user_rol') != 'Superadmin':
        return error('Solo el Superadmin puede eliminar necropsias.', 403)
    try:
        resultado = Necropsias.eliminar(id_necropsia)
        return ok(resultado)
    except ValueError as e:
        return error(str(e), 404)
    except Exception as e:
        return error(f'No se pudo eliminar la necropsia: {e}', 500)


@necropsias_bp.route('/api/necropsias/<int:id_necropsia>', methods=['POST'])
@login_requerido
def api_actualizar(id_necropsia):
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    datos = request.get_json(silent=True) or {}
    if not datos.get('lote'):
        return error('El lote es obligatorio.', 400)
    if not datos.get('fecha'):
        return error('La fecha es obligatoria.', 400)
    try:
        datos['fecha'] = date.fromisoformat(str(datos['fecha'])[:10])
        Necropsias.actualizar(id_necropsia, datos)
        return ok({'id': id_necropsia})
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo actualizar la necropsia: {e}', 500)


@necropsias_bp.route('/api/necropsias/<int:id_necropsia>/aves', methods=['POST'])
@login_requerido
def api_agregar_ave(id_necropsia):
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    datos = request.get_json(silent=True) or {}
    try:
        nuevo = Necropsias.agregar_ave(id_necropsia, datos)
        return jsonify({'status': 'ok', 'data': {'id': nuevo}}), 201
    except Exception as e:
        return error(f'No se pudo agregar el ave: {e}', 500)


@necropsias_bp.route('/api/necropsias/aves/<int:id_ave>', methods=['POST'])
@login_requerido
def api_actualizar_ave(id_ave):
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    datos = request.get_json(silent=True) or {}
    if not datos.get('numero_ave'):
        return error('El número de ave es obligatorio.', 400)
    try:
        id_nec = Necropsias.actualizar_ave(id_ave, datos)
        return ok({'id': id_ave, 'id_necropsia': id_nec})
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:
        return error(f'No se pudo actualizar el ave: {e}', 500)


@necropsias_bp.route('/api/necropsias/aves/<int:id_ave>/hallazgos', methods=['POST'])
@login_requerido
def api_guardar_hallazgos(id_ave):
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    datos = request.get_json(silent=True) or {}
    hallazgos = datos.get('hallazgos')
    if not isinstance(hallazgos, list):
        return error('Debe enviar una lista de hallazgos.', 400)
    try:
        total = Necropsias.guardar_hallazgos(id_ave, hallazgos, bool(datos.get('reemplazar')))
        return ok({'guardados': total})
    except Exception as e:
        return error(f'No se pudieron guardar los hallazgos: {e}', 500)


@necropsias_bp.route('/api/necropsias/aves/<int:id_ave>/imagenes', methods=['POST'])
@login_requerido
def api_subir_imagen(id_ave):
    """Adjunta una foto a un ave. Campo 'foto', opcional 'id_sistema' y 'orden'."""
    if not _puede_editar():
        return error('Modo lectura: no puedes modificar necropsias.', 403)
    archivo = request.files.get('foto')
    if not archivo or not archivo.filename:
        return error('Selecciona una imagen.', 400)

    mime = (archivo.mimetype or '').lower()
    if not mime.startswith('image/'):
        return error('El archivo debe ser una imagen.', 400)

    datos = archivo.read()
    if not datos:
        return error('La imagen está vacía.', 400)
    if len(datos) > 8 * 1024 * 1024:
        return error('La imagen no puede superar 8 MB.', 400)

    # Verifica que sea una imagen real, no solo la extensión.
    try:
        from PIL import Image
        with Image.open(io.BytesIO(datos)) as imagen:
            imagen.verify()
    except Exception:
        return error('El archivo no es una imagen válida.', 400)

    try:
        id_sistema = int(request.form.get('id_sistema')) if request.form.get('id_sistema') else None
    except (TypeError, ValueError):
        id_sistema = None

    try:
        orden = int(request.form.get('orden') or 1)
    except (TypeError, ValueError):
        orden = 1
    if orden < 1 or orden > 3:
        orden = 1

    try:
        id_imagen = Necropsias.guardar_imagen(
            id_ave, datos, mime, id_sistema=id_sistema, orden=orden,
            nombre=archivo.filename[:160],
        )
        return jsonify({'status': 'ok', 'data': {'id': id_imagen}}), 201
    except Exception as e:
        return error(f'No se pudo guardar la imagen: {e}', 500)


@necropsias_bp.route('/archivos/<uuid_archivo>')
@login_requerido
def archivo(uuid_archivo):
    ruta, mime = Necropsias.ruta_archivo(uuid_archivo)
    if not ruta:
        return error('El archivo no existe.', 404)
    return send_file(ruta, mimetype=mime, conditional=True, max_age=31536000)
