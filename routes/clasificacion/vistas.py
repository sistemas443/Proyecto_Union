import os
import uuid
import hmac
import time
import base64
import hashlib
import re
from datetime import datetime

from flask import (
    Blueprint, render_template, request, session, redirect, url_for, flash,
    current_app, jsonify,
)

from routes.routes import login_requerido
from models.clasificacion.services import get_clasificacion_all, get_semana_actual
from models.cabecera.services import get_cabecera_info
from models.lotes.services import get_lotes_distintos, get_lotes_agrupados
from models.comparador_lotes import construir_paneles, datos_lotes
from models.clasificacion_etapa1 import services as etapa1

clasificacion_bp = Blueprint('clasificacion', __name__)

VISTAS_TOTALES = ('principal', 'pre', 'post', 'maquina', 'fisico', 'historial')
MODULOS_ORDENADOS = sorted(etapa1.MODULOS.items(), key=lambda kv: kv[1]['orden'])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _usuario_actual():
    return {
        'id': session.get('user_id'),
        'nombre': session.get('user_nombre') or 'Usuario',
        'rol': session.get('user_rol') or '',
    }


def _pin_hash():
    pin = str(current_app.config.get('CLASIFICACION_KIOSK_PIN', '2580'))
    return hashlib.sha256(pin.encode('utf-8')).hexdigest()


def _guardar_evidencia_data_url(data_url):
    """Guarda una foto de evidencia recibida como data URL (captura offline)."""
    m = re.match(r'^data:image/(png|jpeg|jpg|webp);base64,(.+)$', str(data_url or ''), re.S)
    if not m:
        raise etapa1.ValidacionError('La evidencia de la captura offline no es válida.')
    extension = 'jpg' if m.group(1) in ('jpeg', 'jpg') else m.group(1)
    try:
        binario = base64.b64decode(m.group(2), validate=True)
    except Exception:
        raise etapa1.ValidacionError('La evidencia de la captura offline está dañada.')
    if len(binario) > 8 * 1024 * 1024:
        raise etapa1.ValidacionError('La imagen de evidencia no puede superar 8 MB.')
    carpeta = os.path.join(current_app.root_path, 'static', 'uploads', 'clasificacion')
    os.makedirs(carpeta, exist_ok=True)
    nombre = f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}.{extension}"
    with open(os.path.join(carpeta, nombre), 'wb') as archivo:
        archivo.write(binario)
    return nombre


def _eliminar_evidencia_archivo(nombre):
    """Borra una evidencia recien guardada si la sincronizacion no la uso."""
    try:
        if not nombre:
            return
        carpeta = os.path.join(current_app.root_path, 'static', 'uploads', 'clasificacion')
        ruta = os.path.join(carpeta, os.path.basename(str(nombre)))
        if os.path.isfile(ruta):
            os.remove(ruta)
    except Exception:
        pass


def _guardar_evidencia_archivo():
    archivo = request.files.get('foto_panel')
    if not archivo or not archivo.filename:
        return None
    nombre_original = archivo.filename
    extension = nombre_original.rsplit('.', 1)[-1].lower() if '.' in nombre_original else ''
    if extension not in ('jpg', 'jpeg', 'png', 'webp'):
        raise etapa1.ValidacionError('La evidencia debe ser una imagen JPG, PNG o WEBP.')
    try:
        archivo.stream.seek(0, os.SEEK_END)
        tamano = archivo.stream.tell()
        archivo.stream.seek(0)
    except Exception:
        tamano = 0
    if tamano > 8 * 1024 * 1024:
        raise etapa1.ValidacionError('La imagen de evidencia no puede superar 8 MB.')
    carpeta = os.path.join(current_app.root_path, 'static', 'uploads', 'clasificacion')
    os.makedirs(carpeta, exist_ok=True)
    nombre = f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}.{extension}"
    archivo.save(os.path.join(carpeta, nombre))
    return nombre


def _volver_principal(registro_id=None, vista='principal'):
    if registro_id:
        return redirect(url_for('clasificacion.registro_clasificacion',
                                vista=vista, registro_id=registro_id))
    return redirect(url_for('clasificacion.registro_clasificacion', vista=vista))


# ---------------------------------------------------------------------------
# Vista principal del módulo
# ---------------------------------------------------------------------------

@clasificacion_bp.route('/clasificacion/registro')
@login_requerido
def registro_clasificacion():
    """Registro de clasificación de huevo · Etapa 1."""
    usuario = _usuario_actual()
    rol = usuario['rol']
    if not etapa1.rol_pertenece(rol):
        flash('Acceso denegado. Este módulo es exclusivo del personal de clasificación.', 'error')
        return redirect(url_for('main.pantalla_principal'))

    # ---- Operadores: solo sus módulos asignados y solo el registro activo ----
    modulos_operador = etapa1.modulos_de_rol(rol)
    if modulos_operador:
        vista = request.args.get('vista') or modulos_operador[0]
        if vista not in modulos_operador:
            vista = modulos_operador[0]
        activo = etapa1.get_registro_activo()
        datos = activo['modulos_data'].get(vista) if activo else None
        return render_template(
            'clasificacion/operador.html',
            usuario=usuario,
            rol=rol,
            modulo=vista,
            modulo_info=etapa1.MODULOS[vista],
            modulos_permitidos=[(k, etapa1.MODULOS[k]['label']) for k in modulos_operador],
            modulos=etapa1.MODULOS,
            registro=activo,
            datos=datos,
            editable=(activo is not None and datos is None),
            categorias=etapa1.CATEGORIAS,
            categoria_label=etapa1.CATEGORIA_LABEL,
            fis_factores=etapa1.FIS_FACTORES,
            pin_hash=_pin_hash(),
            snapshot_inicial=etapa1.snapshot_activo(rol),
        )

    # ---- Supervisor / Líder / Superadmin ----
    vista = request.args.get('vista', 'principal')
    if vista not in VISTAS_TOTALES:
        vista = 'principal'
    registro_id = request.args.get('registro_id', type=int)
    activo = etapa1.get_registro_activo()
    registro = etapa1.get_registro(registro_id) if registro_id else activo
    if registro_id and not registro:
        flash('El registro solicitado no existe.', 'error')
        return redirect(url_for('clasificacion.registro_clasificacion', vista='principal'))

    es_activo = bool(registro and activo and registro['id'] == activo['id'])

    modulo = None
    datos_modulo = None
    editable_modulo = False
    if vista in etapa1.MODULOS and registro:
        modulo = vista
        datos_modulo = registro['modulos_data'].get(modulo)
        if registro['estado'] != 'ANULADO':
            if rol == etapa1.ROL_SUPERADMIN:
                editable_modulo = True
            elif rol in (etapa1.ROL_SUPERVISOR, etapa1.ROL_LIDER) and es_activo and datos_modulo is None:
                editable_modulo = True

    editable_principal = bool(registro) and etapa1.puede_editar_principal(usuario, registro)
    lotes = etapa1.listar_lotes() if vista == 'principal' else []
    historial = etapa1.listar_historial_resumen(100) if vista == 'historial' else []
    total_historial = etapa1.contar_registros()
    auditoria = etapa1.listar_auditoria(registro['id']) if (registro and vista == 'principal') else []

    rol_badge = {
        etapa1.ROL_SUPERVISOR: ('Supervisor Clasificación', 'sup'),
        etapa1.ROL_LIDER: ('Líder de Clasificación', 'lider'),
        etapa1.ROL_SUPERADMIN: ('Superadmin', 'admin'),
    }.get(rol, (rol, 'sup'))

    return render_template(
        'clasificacion/registro.html',
        usuario=usuario,
        rol=rol,
        rol_badge=rol_badge,
        vista=vista,
        registro=registro,
        registro_activo=activo,
        es_activo=es_activo,
        modulo=modulo,
        modulo_info=etapa1.MODULOS.get(modulo) if modulo else None,
        datos_modulo=datos_modulo,
        editable_modulo=editable_modulo,
        editable_principal=editable_principal,
        puede_crear=rol in (etapa1.ROL_SUPERVISOR, etapa1.ROL_LIDER, etapa1.ROL_SUPERADMIN),
        es_supervisor=rol in (etapa1.ROL_SUPERVISOR, etapa1.ROL_SUPERADMIN),
        puede_anular=rol == etapa1.ROL_LIDER,
        puede_eliminar=rol in (etapa1.ROL_LIDER, etapa1.ROL_SUPERADMIN),
        puede_desbloquear=rol in (etapa1.ROL_SUPERVISOR, etapa1.ROL_LIDER, etapa1.ROL_SUPERADMIN),
        lotes=lotes,
        historial=historial,
        total_historial=total_historial,
        auditoria=auditoria,
        modulos=etapa1.MODULOS,
        modulos_ordenados=MODULOS_ORDENADOS,
        categorias=etapa1.CATEGORIAS,
        categoria_label=etapa1.CATEGORIA_LABEL,
        fis_factores=etapa1.FIS_FACTORES,
        es_operador=False,
        ahora=datetime.now(),
    )


_KIOSK_PIN_INTENTOS = {}


@clasificacion_bp.route('/clasificacion/sw.js')
def service_worker_clasificacion():
    """Sirve el Service Worker con alcance /clasificacion/."""
    ruta = os.path.join(current_app.root_path, 'static', 'js', 'clasificacion', 'sw.js')
    try:
        with open(ruta, encoding='utf-8') as archivo:
            contenido = archivo.read()
    except Exception:
        return ('', 404)
    respuesta = current_app.response_class(contenido, mimetype='application/javascript')
    respuesta.headers['Service-Worker-Allowed'] = '/clasificacion/'
    respuesta.headers['Cache-Control'] = 'no-cache'
    return respuesta


@clasificacion_bp.route('/clasificacion/registro/offline/snapshot')
@login_requerido
def snapshot_offline():
    usuario = _usuario_actual()
    if not etapa1.rol_pertenece(usuario['rol']):
        return jsonify(ok=False, error='No autorizado.'), 403
    return jsonify(etapa1.snapshot_activo(usuario['rol']))


@clasificacion_bp.route('/clasificacion/registro/offline/sincronizar', methods=['POST'])
@login_requerido
def sincronizar_offline():
    usuario = _usuario_actual()
    data = request.get_json(silent=True) or {}
    try:
        foto_panel = None
        if str(data.get('modulo', '')) == 'maquina' and data.get('foto_data'):
            foto_panel = _guardar_evidencia_data_url(data.get('foto_data'))
        try:
            resultado = etapa1.guardar_modulo_offline(
                usuario,
                str(data.get('modulo', '')),
                data.get('registro_id'),
                data.get('datos') or {},
                str(data.get('id_cliente', '')),
                foto_panel=foto_panel,
            )
        except Exception:
            if foto_panel:
                _eliminar_evidencia_archivo(foto_panel)
            raise
        if foto_panel and resultado.get('duplicado'):
            # Un reintento de una captura ya sincronizada no necesita otra foto.
            _eliminar_evidencia_archivo(foto_panel)
        return jsonify(ok=True, duplicado=resultado['duplicado'],
                       registro_id=resultado['registro_id'], modulo=resultado['modulo'])
    except etapa1.ConflictoOffline as error:
        return jsonify(ok=False, conflicto=True, motivo=str(error)), 409
    except etapa1.ClasificacionError as error:
        return jsonify(ok=False, error=str(error)), 400


@clasificacion_bp.route('/clasificacion/respaldo-local')
@login_requerido
def respaldo_local():
    usuario = _usuario_actual()
    if not etapa1.rol_pertenece(usuario['rol']):
        flash('Acceso denegado.', 'error')
        return redirect(url_for('main.pantalla_principal'))
    return render_template(
        'clasificacion/respaldo_local.html',
        usuario=usuario,
        rol=usuario['rol'],
        pin_hash=_pin_hash(),
    )


@clasificacion_bp.route('/clasificacion/kiosk/desbloquear', methods=['POST'])
@login_requerido
def desbloquear_kiosco():
    """Valida el PIN de administrador para salir del modo kiosco de operario."""
    usuario = _usuario_actual()
    if not etapa1.rol_pertenece(usuario['rol']):
        return jsonify(ok=False, error='No autorizado.'), 403
    ahora = time.time()
    ip = request.remote_addr or 'local'
    registro = _KIOSK_PIN_INTENTOS.setdefault(ip, {'intentos': 0, 'bloqueado_hasta': 0})
    if ahora < registro['bloqueado_hasta']:
        return jsonify(ok=False, error='Demasiados intentos. Espere un minuto e intente de nuevo.'), 429
    datos = request.get_json(silent=True) or {}
    pin = str(datos.get('pin', '')).strip()
    esperado = str(current_app.config.get('CLASIFICACION_KIOSK_PIN', '2580'))
    if pin and hmac.compare_digest(pin, esperado):
        registro['intentos'] = 0
        registro['bloqueado_hasta'] = 0
        session['kiosk_admin_ok'] = True
        return jsonify(ok=True, puede_suplantar=bool(session.get('is_impersonating')))
    registro['intentos'] += 1
    if registro['intentos'] >= 5:
        registro['intentos'] = 0
        registro['bloqueado_hasta'] = ahora + 60
        return jsonify(ok=False, error='Demasiados intentos. Espere un minuto e intente de nuevo.'), 429
    return jsonify(ok=False, error='PIN incorrecto.'), 403


@clasificacion_bp.route('/clasificacion/registro/estado')
@login_requerido
def estado_registro_operador():
    """Sondeo liviano para que la pantalla del operador se actualice sola
    cuando el Supervisor o Líder crea/cambia el Registro principal activo."""
    return jsonify({'activo_id': etapa1.obtener_activo_id()})


@clasificacion_bp.route('/clasificacion/registro/<int:registro_id>/avance')
@login_requerido
def avance_registro(registro_id):
    """Sondeo para que el avance del registro se actualice sin recargar la página."""
    usuario = _usuario_actual()
    if not etapa1.rol_pertenece(usuario['rol']) or etapa1.es_operador(usuario['rol']):
        return jsonify({'status': 'error', 'msg': 'No autorizado.'}), 403
    registro = etapa1.get_registro(registro_id)
    if not registro:
        return jsonify({'status': 'error', 'msg': 'El registro no existe.'}), 404
    activo = etapa1.get_registro_activo()
    fmt = current_app.jinja_env.filters['numero_lat']

    modulos = {}
    for key, _info in MODULOS_ORDENADOS:
        md = registro['modulos_data'].get(key)
        if not md:
            modulos[key] = {'guardado': False, 'valor': ''}
            continue
        if key in ('pre', 'post'):
            valor = md.get('total')
        elif key == 'maquina':
            valor = md.get('total_producido')
        else:
            valor = md.get('total_real')
        modulos[key] = {'guardado': True, 'valor': fmt(valor)}

    diferencia = registro['diferenciavsreal']
    return jsonify({
        'ok': True,
        'registro_id': registro['id'],
        'activo_id': activo['id'] if activo else 0,
        'es_activo': bool(activo and registro['id'] == activo['id']),
        'estado': registro['estado'],
        'completo': bool(registro['completo']),
        'modulos_guardados': registro['modulos_guardados'],
        'faltantes': registro['faltantes_actuales'],
        'modulos': modulos,
        'totales': {
            'producido': fmt(registro['total_producido']),
            'fisico': fmt(registro['total_huevo_fisico']),
            'diferencia': ('+' if diferencia > 0 else '') + fmt(diferencia),
            'pre': fmt(registro['pre_total']),
            'maquina': fmt(registro['maquina_total']),
        },
    })


@clasificacion_bp.route('/clasificacion/historial/estado')
@login_requerido
def historial_estado():
    """Sondeo del historial: reconcilia estados y devuelve las filas actuales."""
    usuario = _usuario_actual()
    if not etapa1.rol_pertenece(usuario['rol']) or etapa1.es_operador(usuario['rol']):
        return jsonify({'ok': False, 'msg': 'No autorizado.'}), 403
    registros = etapa1.listar_historial_resumen(100)
    fmt = current_app.jinja_env.filters['numero_lat']
    filas = []
    for r in registros:
        filas.append({
            'id': r['id'],
            'estado': r['estado'],
            'modulos_guardados': r['modulos_guardados'],
            'total_producido': fmt(r['total_producido']),
            'total_huevo_fisico': fmt(r['total_huevo_fisico']),
            'diferencia': ('+' if r['diferenciavsreal'] > 0 else '') + fmt(r['diferenciavsreal']),
            'faltantes': r['faltantes_lista'] if r['estado'] == 'INCOMPLETO' else [],
            'motivo_anulacion': (r['motivo_anulacion'] or '') if r['estado'] == 'ANULADO' else '',
            'responsable': r['responsable_nombre'] or '-',
        })
    return jsonify({'ok': True, 'filas': filas, 'total': len(filas)})


# ---------------------------------------------------------------------------
# Acciones del Registro principal
# ---------------------------------------------------------------------------

@clasificacion_bp.route('/clasificacion/registro/crear', methods=['POST'])
@login_requerido
def crear_registro_principal():
    usuario = _usuario_actual()
    try:
        nuevo_id = etapa1.crear_registro_principal(
            usuario,
            request.form.get('id_lote', ''),
            request.form.get('fecha', ''),
            request.form.get('observaciones', ''),
            request.form.get('responsable_firma', ''),
            request.form.get('contingencia') == '1',
        )
        flash('Registro principal creado. El lote ya está disponible en la pantalla de los operadores.', 'success')
        return _volver_principal(nuevo_id, 'principal')
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
        return _volver_principal(None, 'principal')


@clasificacion_bp.route('/clasificacion/registro/principal/editar', methods=['POST'])
@login_requerido
def editar_registro_principal():
    usuario = _usuario_actual()
    registro_id = request.form.get('registro_id', type=int)
    try:
        etapa1.actualizar_principal(
            usuario,
            registro_id,
            request.form.get('fecha', ''),
            request.form.get('observaciones', ''),
            request.form.get('responsable_firma', ''),
        )
        flash('Registro principal actualizado.', 'success')
        return _volver_principal(registro_id, 'principal')
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
        return _volver_principal(registro_id, 'principal')


@clasificacion_bp.route('/clasificacion/registro/principal/desbloquear', methods=['POST'])
@login_requerido
def desbloquear_responsable():
    usuario = _usuario_actual()
    registro_id = request.form.get('registro_id', type=int)
    try:
        etapa1.desbloquear_responsable(usuario, registro_id)
        flash('Responsable desbloqueado. Puedes registrar una nueva firma y guardar.', 'success')
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
    return _volver_principal(registro_id, 'principal')


# ---------------------------------------------------------------------------
# Guardar / editar módulos
# ---------------------------------------------------------------------------

@clasificacion_bp.route('/clasificacion/registro/modulo/<modulo>/guardar', methods=['POST'])
@login_requerido
def guardar_modulo(modulo):
    usuario = _usuario_actual()
    registro_id = request.form.get('registro_id', type=int)
    try:
        foto_panel = _guardar_evidencia_archivo() if modulo == 'maquina' else None
        resultado = etapa1.guardar_modulo(
            usuario, modulo, registro_id, request.form.to_dict(), foto_panel=foto_panel,
        )
        flash(f'Módulo {etapa1.MODULOS[modulo]["label"]} guardado correctamente.', 'success')
        if etapa1.es_operador(usuario['rol']):
            vista = modulo if modulo in etapa1.modulos_de_rol(usuario['rol']) else None
            if vista:
                return redirect(url_for('clasificacion.registro_clasificacion', vista=vista))
            return redirect(url_for('clasificacion.registro_clasificacion'))
        return _volver_principal(resultado['registro_id'], modulo)
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
        if etapa1.es_operador(usuario['rol']):
            vista = modulo if modulo in etapa1.modulos_de_rol(usuario['rol']) else None
            if vista:
                return redirect(url_for('clasificacion.registro_clasificacion', vista=vista))
            return redirect(url_for('clasificacion.registro_clasificacion'))
        return _volver_principal(registro_id, modulo)


# ---------------------------------------------------------------------------
# Anular / eliminar (Líder de Clasificación)
# ---------------------------------------------------------------------------

@clasificacion_bp.route('/clasificacion/registro/anular', methods=['POST'])
@login_requerido
def anular_registro_principal():
    usuario = _usuario_actual()
    registro_id = request.form.get('registro_id', type=int)
    try:
        etapa1.anular_registro(usuario, registro_id, request.form.get('motivo', ''))
        flash('Registro anulado. Queda en el historial con su motivo.', 'success')
        return _volver_principal(None, 'historial')
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
        return _volver_principal(registro_id, 'principal')


@clasificacion_bp.route('/clasificacion/registro/eliminar', methods=['POST'])
@login_requerido
def eliminar_registro_principal():
    usuario = _usuario_actual()
    registro_id = request.form.get('registro_id', type=int)
    try:
        etapa1.eliminar_registro(usuario, registro_id)
        flash('Registro eliminado definitivamente.', 'success')
        return _volver_principal(None, 'historial')
    except etapa1.ClasificacionError as error:
        flash(str(error), 'error')
        return _volver_principal(registro_id, 'principal')


# ---------------------------------------------------------------------------
# Módulo semanal existente (sin cambios)
# ---------------------------------------------------------------------------

@clasificacion_bp.route('/clasificacion-produccion', methods=['GET', 'POST'])
@login_requerido
def clas_prod():
    if request.method == 'POST':
        lote_seleccionado = request.form.get('lote', '')
        if lote_seleccionado and lote_seleccionado != '':
            session['ultimo_lote'] = lote_seleccionado
    else:
        lote_seleccionado = request.args.get('lote') or session.get('ultimo_lote', '')

    embed = request.args.get('embed') == '1'
    if embed:
        lote_embed = (request.args.get('lote') or '').strip()
        if lote_embed:
            lote_seleccionado = lote_embed

    paneles, cantidad = construir_paneles(request)
    if paneles:
        lotes = get_lotes_distintos()
        return render_template(
            'produccion/comparador_modulo.html',
            paneles=paneles,
            cantidad=cantidad,
            lotes=lotes,
            lotes_agrupados=get_lotes_agrupados(session.get('user_rol')),
            datos_lotes=datos_lotes(lotes),
            endpoint=request.endpoint,
            titulo='Clasificación',
        )

    cabecera = get_cabecera_info(lote_seleccionado)
    semana_actual = get_semana_actual(cabecera.get('id')) if cabecera else None
    return render_template(
        'produccion/clas_prod.html',
        filas=get_clasificacion_all(lote_seleccionado, cabecera),
        lotes=get_lotes_distintos(),
        lotes_agrupados=get_lotes_agrupados(session.get('user_rol')),
        lote_seleccionado=lote_seleccionado,
        cabecera=cabecera,
        semana_actual=semana_actual,
    )
