# routes/talento_humano/vistas.py
"""
Blueprint Talento Humano - Gestión de Colaboradores
Accesible para el rol 'Talento humano' y para 'Superadmin'
"""
import os
import datetime
from decimal import Decimal
from flask import (Blueprint, render_template, request, jsonify, redirect, url_for,
                   flash, session, current_app, send_file, abort)
from werkzeug.utils import secure_filename

from routes.routes import login_requerido
from models.talento_humano.colaborador import Colaborador
from models.talento_humano.capacitaciones import Capacitacion
from models.talento_humano.experiencia import Experiencia
from models.talento_humano.familiares import Familiar
from models.talento_humano.salud_ocupacional import ExamenMedico
from models.talento_humano.maestros import EPS, ARL, Talla, Catalogo
from models.talento_humano.documentos import Documento
from models.talento_humano.estudios import Estudio
from models.talento_humano.cursos import Curso
from models.talento_humano.epp_sst import EppSST
from models.talento_humano.reportes import ReportesTH
from models.talento_humano.desempeno import Desempeno, MINIMO_APROBACION
from models.talento_humano.evaluaciones_programadas import EvaluacionesProgramadas
from models.talento_humano.texto import normalizar_opcion

# Roles con acceso completo al módulo de gestión humana
ROLES_MODULO = ('Talento humano', 'Superadmin')


# Decorador específico para Talento Humano
def talento_humano_requerido(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('user_rol') not in ROLES_MODULO:
            if request.path.startswith('/api/'):
                return jsonify({'status': 'error', 'msg': 'Acceso denegado. Solo Talento Humano.'}), 403
            flash("Acceso denegado. Este módulo es exclusivo para Talento Humano.", "error")
            return redirect(url_for('main.pantalla_principal'))
        return f(*args, **kwargs)
    return decorated_function


# Roles que pueden entrar al módulo de evaluaciones (con alcance propio)
ROLES_EVALUACION = ('Talento humano', 'Superadmin', 'Líder de proceso', 'Coordinador administrativo')


def evaluacion_requerido(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('user_rol') not in ROLES_EVALUACION:
            if request.path.startswith('/api/'):
                return jsonify({'status': 'error', 'msg': 'Acceso denegado.'}), 403
            flash("Acceso denegado. No tienes permiso para las evaluaciones.", "error")
            return redirect(url_for('main.pantalla_principal'))
        return f(*args, **kwargs)
    return decorated_function


def alcance_evaluacion():
    """Filtro de alcance según el rol: área (líder) o solo líderes (coordinador)."""
    rol = session.get('user_rol')
    if rol == 'Líder de proceso':
        return {'area': (session.get('user_area') or '').strip() or None, 'solo_lideres': False}
    if rol == 'Coordinador administrativo':
        return {'area': None, 'solo_lideres': True}
    return {'area': None, 'solo_lideres': False}


def _en_alcance(cargo, area):
    """Valida que un colaborador pertenezca al alcance del usuario."""
    alc = alcance_evaluacion()
    if alc['area']:
        return (area or '').strip() == alc['area']
    if alc['solo_lideres']:
        c = (cargo or '').strip().lower()
        return c.startswith('lider') or c.startswith('líder')
    return True


talento_humano_bp = Blueprint('talento_humano', __name__, url_prefix='/talento_humano')


def _json_fila(row):
    """Convierte una fila de BD a dict serializable (fechas ISO, Decimal -> float)."""
    out = {}
    for k, v in dict(row).items():
        if isinstance(v, (datetime.datetime, datetime.date)):
            out[k] = v.isoformat()
        elif isinstance(v, Decimal):
            out[k] = float(v)
        else:
            out[k] = v
    return out


# ============================================================
# VISTA PRINCIPAL: LISTA DE COLABORADORES
# ============================================================
@talento_humano_bp.route('/colaboradores')
@login_requerido
@talento_humano_requerido
def colaboradores():
    """Vista principal con tabla, buscador y paginación"""
    # Filtros desde query params.
    # El estado solo alterna entre ACTIVO (predeterminado) y RETIRADO.
    estado = (request.args.get('estado', '') or '').strip().lower()
    estado = 'RETIRADO' if estado == 'retirado' else 'ACTIVO'
    filtros = {
        'busqueda': request.args.get('busqueda', '').strip(),
        'estado': estado,
        'area': request.args.get('area', ''),
        'cargo': request.args.get('cargo', ''),
    }
    # Limpiar vacíos
    filtros = {k: v for k, v in filtros.items() if v}

    pagina = request.args.get('pagina', 1, type=int)
    por_pagina = 50
    # Params de consulta sin 'pagina' para construir los enlaces de paginación
    params_sin_pagina = {k: v for k, v in request.args.items() if k != 'pagina'}

    colaboradores_lista, total = Colaborador.get_all(filtros, pagina, por_pagina)
    total_paginas = (total + por_pagina - 1) // por_pagina

    # Listas para filtros dropdown
    areas = Colaborador.get_areas_unicas()
    cargos = Colaborador.get_cargos_unicos()
    estados = Colaborador.ESTADOS

    return render_template(
        'talento_humano/colaboradores.html',
        colaboradores=colaboradores_lista,
        filtros=filtros,
        pagina=pagina,
        params_sin_pagina=params_sin_pagina,
        total_paginas=total_paginas,
        total=total,
        areas=areas,
        cargos=cargos,
        estados=estados
    )


# ============================================================
# VISTA: HOJA DE VIDA / FICHA COMPLETA DEL COLABORADOR
# ============================================================
@talento_humano_bp.route('/colaboradores/<int:id>/ficha')
@login_requerido
@talento_humano_requerido
def ficha_colaborador(id):
    """Hoja de Vida consolidada e imprimible."""
    colaborador = Colaborador.get_by_id(id)
    if not colaborador:
        flash('Colaborador no encontrado.', 'error')
        return redirect(url_for('talento_humano.colaboradores'))

    jefe = None
    if colaborador.get('jefe_inmediato_id'):
        jefe = Colaborador.get_by_id(colaborador['jefe_inmediato_id'])

    return render_template(
        'talento_humano/ficha_colaborador.html',
        c=colaborador,
        jefe=jefe,
        capacitaciones=Capacitacion.get_all(id, activas_solo=False),
        examenes=ExamenMedico.get_all(id),
        experiencia=Experiencia.get_all(id),
        familiares=Familiar.get_all(id),
        estudios=Estudio.get_all(id),
        cursos=Curso.get_all(id),
        documentos=Documento.get_all(id),
        resumen_docs=Documento.get_resumen(id),
        hoy=datetime.date.today(),
        por_vencer_hasta=datetime.date.today() + datetime.timedelta(days=30),
        grupos_epp=EppSST.agrupar_por_elemento(
            _entregas_epp_seguras(colaborador.get('num_doc'))
        ),
    )


def _entregas_epp_seguras(num_doc):
    """Consulta master_sst sin tumbar la ficha si la base SST no responde."""
    try:
        return EppSST.get_entregas_por_documento(num_doc)
    except Exception:
        current_app.logger.warning(
            'No se pudo consultar master_sst para documento %s', num_doc, exc_info=True
        )
        return []


# ============================================================
# API: ENTREGAS EPP DESDE MASTER_SST (SOLO LECTURA)
# ============================================================
@talento_humano_bp.route('/api/colaboradores/<int:id>/epp')
@login_requerido
@talento_humano_requerido
def api_colaborador_epp(id):
    """Devuelve el historial de entregas EPP del colaborador (base master_sst)."""
    colaborador = Colaborador.get_by_id(id)
    if not colaborador:
        return jsonify({'status': 'error', 'msg': 'Colaborador no encontrado'}), 404
    try:
        entregas = EppSST.get_entregas_por_documento(colaborador.get('num_doc'))
    except Exception:
        current_app.logger.warning(
            'No se pudo consultar master_sst en el endpoint EPP', exc_info=True
        )
        return jsonify({'status': 'error', 'msg': 'No se pudo consultar la base SST'}), 502
    return jsonify({'status': 'ok', 'entregas': entregas})


# ============================================================
# REPORTES / INDICADORES DE TALENTO HUMANO
# ============================================================
@talento_humano_bp.route('/reportes/<tema>')
@login_requerido
@talento_humano_requerido
def reporte_tema(tema):
    """Vista de un indicador/reporte construido desde colaboradores."""
    reporte = ReportesTH.obtener(tema)
    if not reporte:
        abort(404)
    return render_template(
        'talento_humano/reportes/reporte.html',
        tema=tema,
        reporte=reporte,
    )


# ============================================================
# EVALUACIÓN DE DESEMPEÑO
# ============================================================
@talento_humano_bp.route('/evaluaciones')
@login_requerido
@evaluacion_requerido
def evaluaciones():
    """Listado de evaluaciones de desempeño, agrupado por área (según alcance)."""
    grupos = Desempeno.listar_agrupado(**alcance_evaluacion())
    total = sum(len(g['evaluaciones']) for g in grupos)
    return render_template('talento_humano/evaluaciones/listado.html',
                           grupos=grupos, total=total)


@talento_humano_bp.route('/evaluaciones/pendientes')
@login_requerido
@evaluacion_requerido
def evaluaciones_pendientes():
    """Vista administradora: pendientes por evaluación, según el alcance del rol."""
    alc = alcance_evaluacion()
    es_lider = session.get('user_rol') == 'Líder de proceso'
    mi_area = (session.get('user_area') or '').strip()

    todos = EvaluacionesProgramadas.get_pendientes(
        area=alc['area'], solo_lideres=alc['solo_lideres'])

    areas = sorted(
        {(i.get('area') or '').strip() or 'Sin área' for i in todos},
        key=lambda a: (a == 'Sin área', a.lower()),
    )

    area_f = request.args.get('area', '').strip()
    if es_lider:
        area_f = mi_area
    estado_f = request.args.get('estado', '').strip()
    q = request.args.get('q', '').strip()

    items = todos
    if area_f:
        items = [i for i in items if ((i.get('area') or '').strip() or 'Sin área') == area_f]
    if estado_f in ('proxima', 'en_ventana', 'vencida'):
        items = [i for i in items if i['estado'] == estado_f]
    if q:
        qq = q.lower()
        items = [i for i in items
                 if qq in (i.get('nombre_completo') or '').lower()
                 or qq in (i.get('num_doc') or '').lower()]

    anios = EvaluacionesProgramadas.agrupar(items)
    total = EvaluacionesProgramadas.totales(items)

    return render_template('talento_humano/evaluaciones/pendientes.html',
                           anios=anios, total=total, areas=areas,
                           area_f=area_f, estado_f=estado_f, q=q,
                           es_lider=es_lider, mi_area=mi_area)


@talento_humano_bp.route('/evaluaciones/nueva', methods=['GET', 'POST'])
@login_requerido
@evaluacion_requerido
def evaluacion_nueva():
    colaboradores = Desempeno.get_colaboradores_activos(**alcance_evaluacion())

    # Colaborador seleccionado: por query string en GET o por form en POST
    colaborador_id = request.values.get('colaborador_id', type=int)
    col_sel = Colaborador.get_by_id(colaborador_id) if colaborador_id else None

    # Validar que el colaborador pertenezca al alcance del usuario
    if col_sel and not _en_alcance(col_sel.get('cargo'), col_sel.get('area')):
        flash('Ese colaborador no pertenece a tu alcance.', 'error')
        return redirect(url_for('talento_humano.evaluaciones_pendientes'))

    area = col_sel.get('area') if col_sel else None
    criterios = Desempeno.get_criterios(area) if area else Desempeno.get_criterios(None)

    # Ciclo de evaluación (cuando se llega desde la vista de pendientes)
    ciclo_tipo = request.values.get('ciclo_tipo') or None
    ciclo_numero = request.values.get('ciclo_numero', type=int)
    ciclo_info = None
    if colaborador_id and ciclo_tipo and ciclo_numero:
        ciclo_info = EvaluacionesProgramadas.ciclo_de(colaborador_id, ciclo_tipo, ciclo_numero)

    # Jefe inmediato sugerido como evaluador
    jefe_id = col_sel.get('jefe_inmediato_id') if col_sel else None
    jefe_nombre = None
    if jefe_id:
        jefe = Colaborador.get_by_id(jefe_id)
        jefe_nombre = jefe.get('nombre_completo') if jefe else None

    if request.method == 'POST':
        if not colaborador_id:
            flash('Debe seleccionar el colaborador a evaluar.', 'error')
            return redirect(url_for('talento_humano.evaluacion_nueva'))

        # Validaciones del ciclo (si la evaluación viene desde "Pendientes")
        if ciclo_tipo and ciclo_numero:
            info = EvaluacionesProgramadas.ciclo_de(colaborador_id, ciclo_tipo, ciclo_numero)
            if not info:
                flash('El ciclo indicado no corresponde a este colaborador.', 'error')
                return redirect(url_for('talento_humano.evaluaciones_pendientes'))
            if info['estado'] == 'proxima':
                flash('Aún no abre la ventana para este ciclo (desde '
                      + info['fecha_objetivo'].strftime('%d/%m/%Y') + ').', 'error')
                return redirect(url_for('talento_humano.evaluaciones_pendientes'))
            if EvaluacionesProgramadas.esta_realizado(colaborador_id, ciclo_tipo, ciclo_numero):
                flash('Ya existe una evaluación registrada para este ciclo.', 'error')
                return redirect(url_for('talento_humano.evaluaciones_pendientes'))

        data = {
            'colaborador_id': colaborador_id,
            'evaluador_id': request.form.get('evaluador_id', type=int),
            'evaluador_nombre': request.form.get('evaluador_nombre', '').strip() or None,
            'periodo_inicio': request.form.get('periodo_inicio') or None,
            'periodo_fin': request.form.get('periodo_fin') or None,
            'fecha_evaluacion': request.form.get('fecha_evaluacion') or None,
            'estado': request.form.get('estado', 'Finalizada'),
            'aspectos_positivos': request.form.get('aspectos_positivos', '').strip() or None,
            'aspectos_fortalecer': request.form.get('aspectos_fortalecer', '').strip() or None,
            'objetivos': request.form.get('objetivos', '').strip() or None,
            'area': area,
            'creado_por': session.get('user_id'),
            'ciclo_tipo': ciclo_tipo,
            'ciclo_numero': ciclo_numero,
            'detalles': [],
        }
        if data['evaluador_id']:
            ev_col = Colaborador.get_by_id(data['evaluador_id'])
            data['evaluador_nombre'] = ev_col.get('nombre_completo') if ev_col else data['evaluador_nombre']
        for c in criterios:
            for ind in c['indicadores']:
                ev = request.form.get(f'score_evaluador_{ind["id"]}', type=int)
                au = request.form.get(f'score_autoevaluacion_{ind["id"]}', type=int)
                data['detalles'].append({
                    'criterio_id': c['id'],
                    'indicador_id': ind['id'],
                    'score_evaluador': ev if ev in (1, 2, 3, 4, 5) else None,
                    'score_autoevaluacion': au if au in (1, 2, 3, 4, 5) else None,
                })
        nuevo_id = Desempeno.crear(data)
        flash('Evaluación guardada correctamente.', 'success')
        return redirect(url_for('talento_humano.evaluacion_detalle', id=nuevo_id))

    return render_template('talento_humano/evaluaciones/formulario.html',
                           criterios=criterios, colaboradores=colaboradores,
                           colaborador_sel=col_sel, area=area,
                           jefe_id=jefe_id, jefe_nombre=jefe_nombre,
                           ciclo_tipo=ciclo_tipo, ciclo_numero=ciclo_numero,
                           ciclo_info=ciclo_info)


@talento_humano_bp.route('/evaluaciones/<int:id>')
@login_requerido
@evaluacion_requerido
def evaluacion_detalle(id):
    ev = Desempeno.get_by_id(id)
    if not ev:
        abort(404)
    if not _en_alcance(ev.get('cargo'), ev.get('area_colaborador')):
        flash('No tienes permiso para ver esa evaluación.', 'error')
        return redirect(url_for('talento_humano.evaluaciones'))
    return render_template('talento_humano/evaluaciones/detalle.html',
                           ev=ev, minimo=MINIMO_APROBACION)


@talento_humano_bp.route('/evaluaciones/<int:id>/eliminar', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_eliminar(id):
    if Desempeno.eliminar(id):
        flash('Evaluación eliminada.', 'success')
    else:
        flash('No se encontró la evaluación.', 'error')
    return redirect(url_for('talento_humano.evaluaciones'))


# ============================================================
# CATÁLOGO DE CRITERIOS E INDICADORES (por área)
# ============================================================
@talento_humano_bp.route('/evaluaciones/catalogo')
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo():
    return render_template('talento_humano/evaluaciones/catalogo.html',
                           criterios=Desempeno.get_criterios_catalogo(),
                           areas=Desempeno.get_areas())


@talento_humano_bp.route('/evaluaciones/catalogo/criterio', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo_criterio():
    nombre = request.form.get('nombre', '').strip()
    if nombre:
        Desempeno.crear_criterio(nombre)
        flash('Criterio agregado.', 'success')
    return redirect(url_for('talento_humano.evaluacion_catalogo'))


@talento_humano_bp.route('/evaluaciones/catalogo/indicador', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo_indicador():
    criterio_id = request.form.get('criterio_id', type=int)
    descripcion = request.form.get('descripcion', '').strip()
    area = request.form.get('area', '').strip() or None
    if criterio_id and descripcion:
        Desempeno.crear_indicador(criterio_id, descripcion, area)
        flash('Indicador agregado.', 'success')
    else:
        flash('Debe indicar criterio y descripción.', 'error')
    return redirect(url_for('talento_humano.evaluacion_catalogo'))


@talento_humano_bp.route('/evaluaciones/catalogo/indicador/<int:id>/apoyos', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo_indicador_apoyos(id):
    descripcion_clara = request.form.get('descripcion_clara', '').strip() or None
    pictograma = request.form.get('pictograma', '').strip() or None
    if Desempeno.actualizar_indicador_apoyos(id, descripcion_clara, pictograma):
        flash('Apoyos visuales actualizados.', 'success')
    else:
        flash('No se encontró la pregunta.', 'error')
    return redirect(url_for('talento_humano.evaluacion_catalogo'))


@talento_humano_bp.route('/evaluaciones/catalogo/indicador/<int:id>/eliminar', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo_indicador_eliminar(id):
    Desempeno.eliminar_indicador(id)
    flash('Indicador eliminado.', 'success')
    return redirect(url_for('talento_humano.evaluacion_catalogo'))


@talento_humano_bp.route('/evaluaciones/catalogo/criterio/<int:id>/eliminar', methods=['POST'])
@login_requerido
@talento_humano_requerido
def evaluacion_catalogo_criterio_eliminar(id):
    Desempeno.eliminar_criterio(id)
    flash('Criterio eliminado.', 'success')
    return redirect(url_for('talento_humano.evaluacion_catalogo'))


# ============================================================
# API: BUSCAR COLABORADORES (para TomSelect jefe inmediato)
# ============================================================
@talento_humano_bp.route('/api/colaboradores/buscar')
@login_requerido
@talento_humano_requerido
def api_buscar_colaboradores():
    """Endpoint para TomSelect: busca colaboradores activos"""
    termino = request.args.get('q', '').strip()
    excluir = request.args.get('excluir', type=int)
    limite = request.args.get('limit', 20, type=int)

    if not termino or len(termino) < 2:
        return jsonify({'status': 'ok', 'results': []})

    resultados = Colaborador.buscar_para_jefe(termino, excluir, limite)
    data = [
        {
            'id': r['id'],
            'text': f"{r['nombre_completo']} ({r['cargo'] or 'Sin cargo'} - {r['area'] or 'Sin área'})",
            'num_doc': r['num_doc'],
            'cargo': r['cargo'],
            'area': r['area']
        }
        for r in resultados
    ]
    return jsonify({'status': 'ok', 'results': data})


# ============================================================
# CREAR COLABORADOR
# ============================================================
@talento_humano_bp.route('/colaboradores/crear', methods=['GET', 'POST'])
@login_requerido
@talento_humano_requerido
def crear_colaborador():
    if request.method == 'GET':
        return redirect(url_for('talento_humano.colaboradores'))

    # POST - Procesar formulario
    try:
        data = _form_a_dict(request.form)
        foto = request.files.get('foto_perfil')

        nuevo_id = Colaborador.create(data, session['user_id'], foto)
        flash(f"Colaborador creado exitosamente (ID: {nuevo_id})", "success")
        return redirect(url_for('talento_humano.colaboradores'))

    except ValueError as e:
        flash(str(e), "error")
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR COLABORADOR]: {e}")
        flash("Error interno al crear colaborador. Verifique los datos.", "error")

    # Si error, volver con datos en sesión para repoblar (opcional)
    return redirect(url_for('talento_humano.colaboradores'))


# ============================================================
# EDITAR COLABORADOR
# ============================================================
@talento_humano_bp.route('/colaboradores/editar/<int:id>', methods=['GET', 'POST'])
@login_requerido
@talento_humano_requerido
def editar_colaborador(id):
    colaborador = Colaborador.get_by_id(id)
    if not colaborador:
        flash("Colaborador no encontrado", "error")
        return redirect(url_for('talento_humano.colaboradores'))

    if request.method == 'GET':
        # Para GET, podríamos renderizar modal con datos precargados via JS
        # Pero en este patrón usamos modal único con JS, así que redirigimos
        return redirect(url_for('talento_humano.colaboradores'))

    # POST - Actualizar
    try:
        data = _form_a_dict(request.form)
        data['id'] = id
        foto = request.files.get('foto_perfil')
        eliminar_foto = request.form.get('eliminar_foto') == '1'

        exito = Colaborador.update(id, data, session['user_id'], foto, eliminar_foto)
        if exito:
            flash("Colaborador actualizado exitosamente", "success")
        else:
            flash("No se pudo actualizar (¿colaborador inexistente?)", "error")

    except ValueError as e:
        flash(str(e), "error")
    except Exception as e:
        current_app.logger.error(f"[ERROR EDITAR COLABORADOR]: {e}")
        flash("Error interno al actualizar colaborador.", "error")

    return redirect(url_for('talento_humano.colaboradores'))


# ============================================================
# TOGGLE ESTADO (ACTIVO/INACTIVO)
# ============================================================
@talento_humano_bp.route('/api/colaboradores/toggle/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def toggle_estado_colaborador(id):
    ok, nuevo_estado = Colaborador.toggle_estado(id)
    if ok:
        return jsonify({'status': 'ok', 'estado': nuevo_estado})
    return jsonify({'status': 'error', 'msg': 'Colaborador no encontrado'}), 404


# ============================================================
# ELIMINAR (SOFT DELETE)
# ============================================================
@talento_humano_bp.route('/api/colaboradores/eliminar/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def eliminar_colaborador(id):
    # Validación: no auto-eliminarse (aunque rol es distinto, por seguridad)
    if int(id) == int(session.get('user_id')):
        return jsonify({'status': 'error', 'msg': 'No puedes eliminarte a ti mismo.'}), 400

    ok = Colaborador.soft_delete(id, session['user_id'])
    if ok:
        return jsonify({'status': 'ok'})
    return jsonify({'status': 'error', 'msg': 'Colaborador no encontrado'}), 404


# ============================================================
# OBTENER DATOS PARA MODAL EDICIÓN (AJAX)
# ============================================================
@talento_humano_bp.route('/api/colaboradores/<int:id>')
@login_requerido
@talento_humano_requerido
def api_get_colaborador(id):
    colab = Colaborador.get_by_id(id)
    if not colab:
        return jsonify({'status': 'error', 'msg': 'No encontrado'}), 404

    # Fechas en formato ISO (YYYY-MM-DD) para que los <input type="date"> las acepten
    return jsonify({'status': 'ok', 'colaborador': _json_fila(colab)})


# ============================================================
# CATÁLOGOS: EPS
# ============================================================

@talento_humano_bp.route('/api/eps')
@login_requerido
@talento_humano_requerido
def api_eps_list():
    """Lista EPS para selects"""
    eps_list = EPS.get_all()
    return jsonify({'status': 'ok', 'eps': [dict(e) for e in eps_list]})

@talento_humano_bp.route('/api/eps/crear', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_eps_crear():
    data = request.get_json(silent=True) or {}
    nombre = data.get('nombre', '').strip()
    codigo = data.get('codigo', '').strip() or None
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        nuevo_id = EPS.create(nombre, codigo)
        return jsonify({'status': 'ok', 'id': nuevo_id, 'nombre': normalizar_opcion(nombre)})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR EPS]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500

@talento_humano_bp.route('/api/eps/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_eps_actualizar(id):
    data = request.get_json(silent=True) or {}
    nombre = data.get('nombre', '').strip()
    codigo = data.get('codigo', '').strip() or None
    activa = data.get('activa', True)
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        ok = EPS.update(id, nombre, codigo, activa)
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'EPS no encontrada'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400

@talento_humano_bp.route('/api/eps/toggle/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_eps_toggle(id):
    nueva = EPS.toggle_activa(id)
    if nueva is not None:
        return jsonify({'status': 'ok', 'activa': nueva})
    return jsonify({'status': 'error', 'msg': 'EPS no encontrada'}), 404


# ============================================================
# CATÁLOGOS: ARL
# ============================================================
@talento_humano_bp.route('/api/arl')
@login_requerido
@talento_humano_requerido
def api_arl_list():
    """Lista ARL para selects"""
    arl_list = ARL.get_all()
    return jsonify({'status': 'ok', 'arl': [dict(a) for a in arl_list]})

@talento_humano_bp.route('/api/arl/crear', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_arl_crear():
    data = request.get_json(silent=True) or {}
    nombre = data.get('nombre', '').strip()
    codigo = data.get('codigo', '').strip() or None
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        nuevo_id = ARL.create(nombre, codigo)
        return jsonify({'status': 'ok', 'id': nuevo_id, 'nombre': normalizar_opcion(nombre)})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR ARL]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500

@talento_humano_bp.route('/api/arl/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_arl_actualizar(id):
    data = request.get_json(silent=True) or {}
    nombre = data.get('nombre', '').strip()
    codigo = data.get('codigo', '').strip() or None
    activa = data.get('activa', True)
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        ok = ARL.update(id, nombre, codigo, activa)
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'ARL no encontrada'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400

@talento_humano_bp.route('/api/arl/toggle/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_arl_toggle(id):
    nueva = ARL.toggle_activa(id)
    if nueva is not None:
        return jsonify({'status': 'ok', 'activa': nueva})
    return jsonify({'status': 'error', 'msg': 'ARL no encontrada'}), 404


# ============================================================
# CATÁLOGOS: TALLAS EPP (camisa, pantalón, botas, casco)
# ============================================================
@talento_humano_bp.route('/api/tallas/<tipo>')
@login_requerido
@talento_humano_requerido
def api_tallas_list(tipo):
    """Lista las tallas activas del tipo solicitado"""
    try:
        tallas = Talla.get_all(tipo)
    except ValueError:
        return jsonify({'status': 'error', 'msg': 'Tipo de talla no válido'}), 404
    return jsonify({'status': 'ok', 'tallas': [dict(t) for t in tallas]})

@talento_humano_bp.route('/api/tallas/<tipo>/crear', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_tallas_crear(tipo):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    codigo = str(data.get('codigo', '')).strip() or None
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        nuevo_id = Talla.create(tipo, nombre, codigo)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR TALLA {tipo}]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500
    return jsonify({'status': 'ok', 'id': nuevo_id, 'nombre': normalizar_opcion(nombre)})

@talento_humano_bp.route('/api/tallas/<tipo>/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_tallas_actualizar(tipo, id):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    codigo = str(data.get('codigo', '')).strip() or None
    activa = data.get('activa', True)
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        ok = Talla.update(tipo, id, nombre, codigo, activa)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    if ok:
        return jsonify({'status': 'ok'})
    return jsonify({'status': 'error', 'msg': 'Talla no encontrada'}), 404

@talento_humano_bp.route('/api/tallas/<tipo>/toggle/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_tallas_toggle(tipo, id):
    try:
        nueva = Talla.toggle_activa(tipo, id)
    except ValueError:
        return jsonify({'status': 'error', 'msg': 'Tipo de talla no válido'}), 404
    if nueva is not None:
        return jsonify({'status': 'ok', 'activa': nueva})
    return jsonify({'status': 'error', 'msg': 'Talla no encontrada'}), 404


# ============================================================
# CATÁLOGOS DE TEXTO LIBRE (departamento, ciudad, área, banco, etc.)
# Cada campo tiene su propia tabla.
# ============================================================
@talento_humano_bp.route('/api/catalogos/<campo>')
@login_requerido
@talento_humano_requerido
def api_catalogo_list(campo):
    """Lista los registros activos del catálogo solicitado"""
    try:
        registros = Catalogo.get_all(campo)
    except ValueError:
        return jsonify({'status': 'error', 'msg': 'Catálogo no válido'}), 404
    return jsonify({'status': 'ok', 'registros': [dict(r) for r in registros]})


@talento_humano_bp.route('/api/catalogos/<campo>/crear', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_catalogo_crear(campo):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        nuevo_id = Catalogo.create(campo, nombre)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR CATALOGO {campo}]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500
    return jsonify({'status': 'ok', 'id': nuevo_id, 'nombre': normalizar_opcion(nombre)})


@talento_humano_bp.route('/api/catalogos/<campo>/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_catalogo_actualizar(campo, id):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    activa = data.get('activa', True)
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        ok = Catalogo.update(campo, id, nombre, activa)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    if ok:
        return jsonify({'status': 'ok'})
    return jsonify({'status': 'error', 'msg': 'Registro no encontrado'}), 404


@talento_humano_bp.route('/api/catalogos/<campo>/toggle/<int:id>', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_catalogo_toggle(campo, id):
    try:
        nueva = Catalogo.toggle_activa(campo, id)
    except ValueError:
        return jsonify({'status': 'error', 'msg': 'Catálogo no válido'}), 404
    if nueva is not None:
        return jsonify({'status': 'ok', 'activa': nueva})
    return jsonify({'status': 'error', 'msg': 'Registro no encontrado'}), 404


# ============================================================
# GESTIÓN UNIFICADA DE CATÁLOGOS (editar / crear / activar)
# ============================================================
def _validar_grupo_catalogo(grupo, campo):
    if grupo == 'catalogo':
        if campo not in Catalogo.TABLAS:
            raise ValueError('Catálogo no válido')
    elif grupo == 'eps':
        pass
    elif grupo == 'arl':
        pass
    elif grupo == 'talla':
        if campo not in Talla.TABLAS:
            raise ValueError('Talla no válida')
    else:
        raise ValueError('Grupo no válido')


@talento_humano_bp.route('/api/gestion-catalogos/<grupo>/<campo>')
@login_requerido
@talento_humano_requerido
def api_gestion_catalogos_list(grupo, campo):
    try:
        _validar_grupo_catalogo(grupo, campo)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    if grupo == 'catalogo':
        registros = Catalogo.get_all(campo, activas_solo=False)
    elif grupo == 'eps':
        registros = EPS.get_all(activas_solo=False)
    elif grupo == 'arl':
        registros = ARL.get_all(activas_solo=False)
    else:
        registros = Talla.get_all(campo, activas_solo=False)
    return jsonify({'status': 'ok', 'registros': [dict(r) for r in registros]})


@talento_humano_bp.route('/api/gestion-catalogos/<grupo>/<campo>/crear', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_gestion_catalogos_crear(grupo, campo):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        _validar_grupo_catalogo(grupo, campo)
        if grupo == 'catalogo':
            nuevo = Catalogo.create(campo, nombre)
        elif grupo == 'eps':
            nuevo = EPS.create(nombre)
        elif grupo == 'arl':
            nuevo = ARL.create(nombre)
        else:
            nuevo = Talla.create(campo, nombre)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR CATALOGO {grupo}/{campo}]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500
    return jsonify({'status': 'ok', 'id': nuevo, 'nombre': normalizar_opcion(nombre)})


@talento_humano_bp.route('/api/gestion-catalogos/<grupo>/<campo>/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_gestion_catalogos_editar(grupo, campo, id):
    data = request.get_json(silent=True) or {}
    nombre = str(data.get('nombre', '')).strip()
    activa = data.get('activa', True)
    if not nombre:
        return jsonify({'status': 'error', 'msg': 'El nombre es obligatorio'}), 400
    try:
        _validar_grupo_catalogo(grupo, campo)
        if grupo == 'catalogo':
            ok = Catalogo.update(campo, id, nombre, activa)
        elif grupo == 'eps':
            ok = EPS.update(id, nombre, data.get('codigo'), activa)
        elif grupo == 'arl':
            ok = ARL.update(id, nombre, data.get('codigo'), activa)
        else:
            ok = Talla.update(campo, id, nombre, data.get('codigo'), activa)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR EDITAR CATALOGO {grupo}/{campo}]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500
    if not ok:
        return jsonify({'status': 'error', 'msg': 'Registro no encontrado'}), 404
    return jsonify({'status': 'ok'})


@talento_humano_bp.route('/api/gestion-catalogos/<grupo>/<campo>/<int:id>/toggle', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_gestion_catalogos_toggle(grupo, campo, id):
    if session.get('user_rol') != 'Superadmin':
        return jsonify({'status': 'error', 'msg': 'Solo Superadmin puede eliminar registros'}), 403
    try:
        _validar_grupo_catalogo(grupo, campo)
        if grupo == 'catalogo':
            nueva = Catalogo.toggle_activa(campo, id)
        elif grupo == 'eps':
            nueva = EPS.toggle_activa(id)
        elif grupo == 'arl':
            nueva = ARL.toggle_activa(id)
        else:
            nueva = Talla.toggle_activa(campo, id)
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    if nueva is None:
        return jsonify({'status': 'error', 'msg': 'Registro no encontrado'}), 404
    return jsonify({'status': 'ok', 'activa': nueva})


# ============================================================
# HELPERS
# ============================================================
CAMPOS_BOOL_FORM = (
    'discapacidad', 'victima_conflicto', 'comunidad_lgtbi',
    'desplazado', 'tiene_servicios_publicos', 'tiene_internet',
)

# Campos que llegan como múltiples valores (checkbox) y se guardan como texto separado por comas
CAMPOS_MULTI_FORM = ('tipo_discapacidad', 'servicios_publicos')


def _form_a_dict(form) -> dict:
    """Convierte request.form a dict con tipos correctos"""
    data = {}
    for key in form.keys():
        if key in CAMPOS_MULTI_FORM:
            continue  # se procesan aparte con getlist()
        value = form.get(key)
        if key in CAMPOS_BOOL_FORM:
            # Los <select> Sí/No envían "0"/"1"; los checkbox sólo llegan si están marcados
            data[key] = str(value).strip() not in ('', '0', 'false', 'False', 'None')
        elif key in ('estrato', 'jefe_inmediato_id'):
            data[key] = int(value) if value and value.isdigit() else None
        else:
            data[key] = value.strip() if isinstance(value, str) else value

    # Selección múltiple -> "LUZ, CELULAR"
    for key in CAMPOS_MULTI_FORM:
        seleccion = [v.strip() for v in form.getlist(key) if v and v.strip()]
        data[key] = ', '.join(seleccion) if seleccion else None

    # El booleano histórico se mantiene sincronizado con la nueva lista
    data['tiene_servicios_publicos'] = bool(data.get('servicios_publicos'))

    return data


# ============================================================
# CAPACITACIONES
# ============================================================

@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/capacitaciones')
@login_requerido
@talento_humano_requerido
def api_capacitaciones_list(colaborador_id):
    """Lista capacitaciones de un colaborador"""
    todas = request.args.get('todas', 'false').lower() == 'true'
    capacitaciones = Capacitacion.get_all(colaborador_id, activas_solo=not todas)
    return jsonify({'status': 'ok', 'capacitaciones': [_json_fila(c) for c in capacitaciones]})


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/capacitaciones', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_capacitacion_crear(colaborador_id):
    data = request.get_json(silent=True) or {}
    data['colaborador_id'] = colaborador_id
    if not data.get('tipo_capacitacion') or not data.get('nombre_curso'):
        return jsonify({'status': 'error', 'msg': 'Tipo y nombre son obligatorios'}), 400
    try:
        nuevo_id = Capacitacion.create(data, session['user_id'])
        return jsonify({'status': 'ok', 'id': nuevo_id})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR CAPACITACION]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/capacitaciones/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_capacitacion_actualizar(id):
    data = request.get_json(silent=True) or {}
    try:
        ok = Capacitacion.update(id, data, session['user_id'])
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Capacitación no encontrada'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400


@talento_humano_bp.route('/api/capacitaciones/<int:id>', methods=['DELETE'])
@login_requerido
@talento_humano_requerido
def api_capacitacion_eliminar(id):
    try:
        ok = Capacitacion.delete(id)
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Capacitación no encontrada'}), 404
    except Exception as e:
        current_app.logger.error(f"[ERROR ELIMINAR CAPACITACION]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/capacitaciones/vencidas')
@login_requerido
@talento_humano_requerido
def api_capacitaciones_vencidas():
    """Obtiene capacitaciones vencidas o por vencer (30 días)"""
    colaborador_id = request.args.get('colaborador_id', type=int)
    vencidas = Capacitacion.get_vencidas(colaborador_id)
    return jsonify({'status': 'ok', 'vencidas': [_json_fila(v) for v in vencidas]})


# ============================================================
# SALUD OCUPACIONAL - EXÁMENES MÉDICOS OCUPACIONALES (historial anual)
# ============================================================

@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/examenes-medicos')
@login_requerido
@talento_humano_requerido
def api_examenes_medicos_list(colaborador_id):
    """Lista los exámenes médicos ocupacionales de un colaborador"""
    examenes = ExamenMedico.get_all(colaborador_id)
    return jsonify({'status': 'ok', 'examenes': [_json_fila(e) for e in examenes]})


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/examenes-medicos', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_examen_medico_crear(colaborador_id):
    data = request.get_json(silent=True) or {}
    data['colaborador_id'] = colaborador_id
    try:
        nuevo_id = ExamenMedico.create(data, session['user_id'])
        return jsonify({'status': 'ok', 'id': nuevo_id})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR EXAMEN MEDICO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/examenes-medicos/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_examen_medico_actualizar(id):
    data = request.get_json(silent=True) or {}
    try:
        ok = ExamenMedico.update(id, data, session['user_id'])
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Examen médico no encontrado'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR ACTUALIZAR EXAMEN MEDICO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/examenes-medicos/<int:id>', methods=['DELETE'])
@login_requerido
@talento_humano_requerido
def api_examen_medico_eliminar(id):
    try:
        ok = ExamenMedico.delete(id, session.get('user_id'))
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Examen médico no encontrado'}), 404
    except Exception as e:
        current_app.logger.error(f"[ERROR ELIMINAR EXAMEN MEDICO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


# ============================================================
# EXPERIENCIA LABORAL
# ============================================================

@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/experiencia')
@login_requerido
@talento_humano_requerido
def api_experiencia_list(colaborador_id):
    """Lista experiencia laboral de un colaborador"""
    experiencia = Experiencia.get_all(colaborador_id)
    return jsonify({'status': 'ok', 'experiencia': [_json_fila(e) for e in experiencia]})


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/experiencia', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_experiencia_crear(colaborador_id):
    data = request.get_json(silent=True) or {}
    data['colaborador_id'] = colaborador_id
    if not data.get('empresa') or not data.get('cargo') or not data.get('fecha_inicio'):
        return jsonify({'status': 'error', 'msg': 'Empresa, cargo y fecha inicio son obligatorios'}), 400
    try:
        nuevo_id = Experiencia.create(data, session['user_id'])
        return jsonify({'status': 'ok', 'id': nuevo_id})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR EXPERIENCIA]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/experiencia/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_experiencia_actualizar(id):
    data = request.get_json(silent=True) or {}
    try:
        ok = Experiencia.update(id, data, session['user_id'])
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Experiencia no encontrada'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400


@talento_humano_bp.route('/api/experiencia/<int:id>', methods=['DELETE'])
@login_requerido
@talento_humano_requerido
def api_experiencia_eliminar(id):
    try:
        ok = Experiencia.delete(id)
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Experiencia no encontrada'}), 404
    except Exception as e:
        current_app.logger.error(f"[ERROR ELIMINAR EXPERIENCIA]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


# ============================================================
# FAMILIARES
# ============================================================

@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/familiares')
@login_requerido
@talento_humano_requerido
def api_familiares_list(colaborador_id):
    """Lista familiares de un colaborador"""
    solo_dependientes = request.args.get('dependientes', 'false').lower() == 'true'
    familiares = Familiar.get_all(colaborador_id, solo_dependientes=solo_dependientes)
    return jsonify({'status': 'ok', 'familiares': [_json_fila(f) for f in familiares]})


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/familiares', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_familiar_crear(colaborador_id):
    data = request.get_json(silent=True) or {}
    data['colaborador_id'] = colaborador_id
    if not data.get('tipo_familiar') or not data.get('nombre_completo'):
        return jsonify({'status': 'error', 'msg': 'Tipo familiar y nombre son obligatorios'}), 400
    try:
        nuevo_id = Familiar.create(data, session['user_id'])
        return jsonify({'status': 'ok', 'id': nuevo_id})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR CREAR FAMILIAR]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/familiares/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_familiar_actualizar(id):
    data = request.get_json(silent=True) or {}
    try:
        ok = Familiar.update(id, data, session['user_id'])
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Familiar no encontrado'}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400


@talento_humano_bp.route('/api/familiares/<int:id>', methods=['DELETE'])
@login_requerido
@talento_humano_requerido
def api_familiar_eliminar(id):
    try:
        ok = Familiar.delete(id)
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Familiar no encontrado'}), 404
    except Exception as e:
        current_app.logger.error(f"[ERROR ELIMINAR FAMILIAR]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/familiares/resumen')
@login_requerido
@talento_humano_requerido
def api_familiares_resumen(colaborador_id):
    """Resumen de familiares por tipo y dependientes"""
    resumen = Familiar.get_conteo_por_tipo(colaborador_id)
    dependientes = Familiar.get_dependientes(colaborador_id)
    return jsonify({
        'status': 'ok',
        'resumen': resumen,
        'dependientes': [_json_fila(d) for d in dependientes],
        'total_dependientes': len(dependientes)
    })


# ============================================================
# DOCUMENTOS
# ============================================================

@talento_humano_bp.route('/documentos')
@login_requerido
@talento_humano_requerido
def documentos_colaborador():
    """Página global de documentos por colaborador"""
    filtros = {
        'colaborador_id': request.args.get('colaborador_id', '').strip(),
        'tipo': request.args.get('tipo', '').strip(),
        'q': request.args.get('q', '').strip(),
        'estado': request.args.get('estado', '').strip() or 'todos',
    }
    filtros_limpios = {k: v for k, v in filtros.items() if v}

    documentos = [_json_fila(d) for d in Documento.get_global(filtros_limpios)]
    estadisticas = Documento.get_estadisticas()

    colaboradores_lista, _ = Colaborador.get_all({}, 1, 500)

    return render_template(
        'talento_humano/documentos.html',
        documentos=documentos,
        filtros=filtros,
        tipos=Documento.TIPOS,
        estadisticas=estadisticas,
        colaboradores=colaboradores_lista,
        max_size_mb=Documento.MAX_SIZE_MB,
        extensiones=sorted(Documento.EXTENSIONES),
    )


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/documentos')
@login_requerido
@talento_humano_requerido
def api_documentos_list(colaborador_id):
    """Lista de documentos del colaborador + resumen"""
    docs = Documento.get_all(colaborador_id)
    resumen = Documento.get_resumen(colaborador_id)
    return jsonify({
        'status': 'ok',
        'documentos': [_json_fila(d) for d in docs],
        'resumen': resumen,
        'tipos': list(Documento.TIPOS),
    })


@talento_humano_bp.route('/api/colaboradores/<int:colaborador_id>/documentos', methods=['POST'])
@login_requerido
@talento_humano_requerido
def api_documento_subir(colaborador_id):
    """Sube un documento (multipart/form-data)"""
    archivo = request.files.get('archivo')
    try:
        nuevo_id = Documento.create(colaborador_id, request.form, archivo, session['user_id'])
        return jsonify({
            'status': 'ok',
            'id': nuevo_id,
            'documento': _json_fila(Documento.get_by_id(nuevo_id)),
        })
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR SUBIR DOCUMENTO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno al subir el documento'}), 500


@talento_humano_bp.route('/api/documentos/<int:id>', methods=['PUT'])
@login_requerido
@talento_humano_requerido
def api_documento_actualizar(id):
    """Actualiza metadatos de un documento"""
    data = request.get_json(silent=True) or {}
    try:
        ok = Documento.update(id, data, session['user_id'])
        if not ok:
            return jsonify({'status': 'error', 'msg': 'Documento no encontrado'}), 404
        return jsonify({'status': 'ok', 'documento': _json_fila(Documento.get_by_id(id))})
    except ValueError as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 400
    except Exception as e:
        current_app.logger.error(f"[ERROR ACTUALIZAR DOCUMENTO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/documentos/<int:id>', methods=['DELETE'])
@login_requerido
@talento_humano_requerido
def api_documento_eliminar(id):
    """Elimina (baja lógica) un documento"""
    try:
        ok = Documento.delete(id, session.get('user_id'))
        if ok:
            return jsonify({'status': 'ok'})
        return jsonify({'status': 'error', 'msg': 'Documento no encontrado'}), 404
    except Exception as e:
        current_app.logger.error(f"[ERROR ELIMINAR DOCUMENTO]: {e}")
        return jsonify({'status': 'error', 'msg': 'Error interno'}), 500


@talento_humano_bp.route('/api/documentos/<int:id>/archivo')
@login_requerido
@talento_humano_requerido
def api_documento_archivo(id):
    """Ver (inline) o descargar (?descargar=1) el archivo"""
    doc = Documento.get_by_id(id)
    if not doc:
        abort(404)

    ruta = Documento.ruta_absoluta(doc['ruta_archivo'])
    if not os.path.exists(ruta):
        abort(404)

    descargar = request.args.get('descargar') == '1'
    return send_file(
        ruta,
        mimetype=doc.get('mime_type') or 'application/octet-stream',
        as_attachment=descargar,
        download_name=doc.get('nombre_original') or os.path.basename(ruta),
    )


@talento_humano_bp.route('/api/documentos')
@login_requerido
@talento_humano_requerido
def api_documentos_global():
    """Listado global filtrable (para refrescar la página sin recargar)"""
    filtros = {
        'colaborador_id': request.args.get('colaborador_id', '').strip(),
        'tipo': request.args.get('tipo', '').strip(),
        'q': request.args.get('q', '').strip(),
        'estado': request.args.get('estado', '').strip() or 'todos',
    }
    filtros_limpios = {k: v for k, v in filtros.items() if v}
    docs = Documento.get_global(filtros_limpios)
    return jsonify({
        'status': 'ok',
        'documentos': [_json_fila(d) for d in docs],
        'estadisticas': Documento.get_estadisticas(),
    })