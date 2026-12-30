"""
Vistas del modulo de Gestion Ambiental.

Navegacion:
    /ga                     hub con General, Produccion y Levante
    /ga/general             consolidados de empresa (5 modulos)
    /ga/general/<modulo>    detalle de un consolidado
    /ga/produccion          temas de la linea Produccion
    /ga/produccion/<tema>   tablero de la linea
    /ga/levante             temas de la linea Levante
    /ga/levante/<tema>      tablero de la linea

El modulo es de solo lectura: lee los indicadores migrados desde los
aplicativos de AppSheet (base `master_ga`).
"""

import calendar
import os
import re
import uuid
from datetime import date, timedelta
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from models import archivos
from models.base import get_ga_connection
from models.gestion_ambiental import services
from models.gestion_ambiental.consultas import anios_con_datos
from models.gestion_ambiental import captura
from models.gestion_ambiental import captura_registros
from models.gestion_ambiental import expedientes_ambientales as expedientes_docs
from models.gestion_ambiental import hoja_vida_equipos
from models.gestion_ambiental import residuos_resumen
from models.gestion_ambiental.estructura import (
    MODULOS_GENERAL,
    MODULOS_HUB,
    modulo_general,
)
from models.gestion_ambiental.general import (
    INDICADORES_GENERAL,
    LINEAS_GENERAL,
    SEDES_GENERAL,
    capturas_de,
    conteo_general,
    expedientes_ambientales_de,
    huella_carbono_de,
    indicadores_de_submodulo,
    indicadores_general,
    submodulos_de,
    temas_indicadores_de,
)
from models.gestion_ambiental.general_services import (
    construir_tablero_general,
    datos_exportacion_general,
    grafico_lab_exacto,
    registros_detalle_general,
    serie_para_grafico_general,
)
from routes.routes import login_requerido

gestion_ambiental_bp = Blueprint('gestion_ambiental', __name__)

ROLES_CON_ACCESO = ('Gestion Ambiental', 'Superadmin')

# Codigos cortos de rango para la URL.
RANGOS = {
    'h': 'Histórico',
    'a': 'Año actual',
    '12': 'Últimos 12 meses',
    'm': 'Mes actual',
    'p': 'Personalizado',
}
RANGO_POR_DEFECTO = 'h'

# Nombres de mes para el filtro de indicadores (1 = enero).
MESES_NOMBRES = ('Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
                 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre',
                 'Diciembre')


def gestion_ambiental_requerido(f):
    """Permite el acceso solo al rol Gestion Ambiental y a Superadmin."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('user_rol') not in ROLES_CON_ACCESO:
            if request.path.startswith('/api/'):
                return {'status': 'error', 'msg': 'Acceso restringido.'}, 403
            flash('Acceso denegado. Esta área es exclusiva de Gestión Ambiental.', 'error')
            return redirect(url_for('main.pantalla_principal'))
        return f(*args, **kwargs)
    return decorated_function


def _fecha_compacta(texto):
    """Convierte AAAAMMDD o AAAA-MM-DD en date; None si no es valido."""
    if not texto:
        return None
    texto = texto.strip().replace('-', '')
    if len(texto) != 8 or not texto.isdigit():
        return None
    try:
        return date(int(texto[:4]), int(texto[4:6]), int(texto[6:]))
    except ValueError:
        return None


def _rango(codigo, desde_txt, hasta_txt):
    """Traduce el codigo de rango a un par (desde, hasta)."""
    hoy = date.today()
    if codigo == 'a':
        return date(hoy.year, 1, 1), None
    if codigo == '12':
        return hoy - timedelta(days=365), None
    if codigo == 'm':
        return date(hoy.year, hoy.month, 1), None
    if codigo == 'p':
        return _fecha_compacta(desde_txt), _fecha_compacta(hasta_txt)
    return None, None


def _texto_rango(desde, hasta):
    """Descripcion legible del rango activo."""
    if not desde and not hasta:
        return 'Desde el primer registro'
    if desde and hasta:
        return '%s a %s' % (services.formatear_fecha(desde), services.formatear_fecha(hasta))
    if desde:
        return 'Desde %s' % services.formatear_fecha(desde)
    return 'Hasta %s' % services.formatear_fecha(hasta)


def _filtro_fechas(args):
    """
    Lee los filtros de fecha (``d``, ``h``, ``anio``, ``mes``) y devuelve el rango.

    Se conserva el parametro antiguo ``r`` para que los enlaces anteriores
    sigan funcionando. Si se elige un mes, ese mes manda (con el año elegido o
    el actual) y descarta las fechas sueltas. Si se elige un año y las fechas
    caben dentro de él, el año actua como limite amplio y las fechas lo
    recortan; si las fechas quedan fuera, mandan las fechas y se descarta el
    año. Sin ningun filtro se usa el preset de ``r``.

    Devuelve (desde, hasta, anio, mes, desde_param, hasta_param, codigo_rango).
    """
    hoy = date.today()
    desde_param = _fecha_compacta(args.get('d'))
    hasta_param = _fecha_compacta(args.get('h'))
    if desde_param and desde_param > hoy:
        desde_param = None
    if hasta_param and hasta_param > hoy:
        hasta_param = hoy
    if desde_param and hasta_param and desde_param > hasta_param:
        desde_param, hasta_param = hasta_param, desde_param

    anio = None
    texto_anio = (args.get('anio') or '').strip()
    if texto_anio.isdigit():
        valor = int(texto_anio)
        if 1900 <= valor <= hoy.year:
            anio = valor

    mes = None
    texto_mes = (args.get('mes') or '').strip()
    if texto_mes.isdigit():
        valor_mes = int(texto_mes)
        if 1 <= valor_mes <= 12:
            mes = valor_mes

    codigo = args.get('r', RANGO_POR_DEFECTO)
    if codigo not in RANGOS:
        codigo = RANGO_POR_DEFECTO

    # Un mes concreto manda sobre las fechas sueltas.
    if mes:
        anio_mes = anio or hoy.year
        inicio_mes = date(anio_mes, mes, 1)
        if mes == 12:
            fin_mes = date(anio_mes, 12, 31)
        else:
            fin_mes = date(anio_mes, mes + 1, 1) - timedelta(days=1)
        if inicio_mes > hoy:
            # Mes futuro: se ignora y se sigue con el resto de filtros.
            mes = None
        else:
            return (inicio_mes, min(fin_mes, hoy), anio_mes, mes, None, None,
                    codigo)

    desde, hasta = desde_param, hasta_param
    if anio:
        inicio = date(anio, 1, 1)
        fin = date(anio, 12, 31)
        fuera_del_anio = (
            (desde_param is not None and not inicio <= desde_param <= fin) or
            (hasta_param is not None and not inicio <= hasta_param <= fin)
        )
        if fuera_del_anio:
            # Las fechas explicitas no caben en el año elegido: mandan las
            # fechas y el selector de año vuelve a "Todos".
            anio = None
        else:
            desde = max(desde, inicio) if desde else inicio
            hasta = min(hasta, fin) if hasta else fin
    elif not desde and not hasta:
        desde, hasta = _rango(codigo, '', '')

    if hasta and hasta > hoy:
        hasta = hoy

    return desde, hasta, anio, mes, desde_param, hasta_param, codigo


def _texto_filtro(desde, hasta, anio, mes, desde_param, hasta_param):
    """Resumen legible del filtro: 'Año 2026', 'Marzo de 2026'..."""
    if mes:
        nombre = MESES_NOMBRES[mes - 1]
        return ('%s de %d' % (nombre, anio)) if anio else nombre
    if anio and not desde_param and not hasta_param:
        return 'Año %d' % anio
    if anio:
        return 'Año %d · %s' % (anio, _texto_rango(desde, hasta))
    return _texto_rango(desde, hasta)


def _anios_de_tabla(tabla, col_fecha):
    """Anios con registros en la tabla del modulo (filtro de anio)."""
    conn = None
    cur = None
    try:
        conn = get_ga_connection()
        cur = conn.cursor()
        cur.execute(
            'SELECT DISTINCT EXTRACT(YEAR FROM "%s")::int AS anio FROM %s '
            'WHERE "%s" IS NOT NULL AND "%s" <= CURRENT_DATE '
            'ORDER BY 1 DESC' % (col_fecha, tabla, col_fecha, col_fecha))
        return [int(fila[0]) for fila in cur.fetchall() if fila[0]]
    except Exception:
        return []
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def _anios_filtro(primera, ultima):
    """Años seleccionables, del más reciente al más antiguo."""
    hoy = date.today()
    inicio = primera.year if primera else 2014
    fin = hoy.year
    if ultima and ultima.year > fin:
        fin = ultima.year
    return list(range(fin, inicio - 1, -1))


def _migas(*partes):
    """Arma las migas de pan: cada parte es (nombre, url) o (nombre, None)."""
    return [{'nombre': nombre, 'url': url} for nombre, url in partes]


def _url_linea_con_resto(linea, resto, agua_completa=False):
    """
    URL de una linea conservando el resto de la ruta (compatibilidad).

    Las URL antiguas de sede (/ga/lourdes/agua...) mostraban el tablero
    completo del agua; por eso `agua_completa` las lleva a la vista completa
    en lugar de a la pagina de submodulos.
    """
    partes = [p for p in (resto or '').split('/') if p]
    if agua_completa and partes and partes[0] == 'agua':
        destino = ['completo'] + partes[1:]
        return url_for(
            'gestion_ambiental.linea_tablero',
            linea=linea,
            tema='agua',
            resto='/'.join(destino),
        )
    if not partes:
        return url_for('gestion_ambiental.linea_indicadores', linea=linea)
    if len(partes) == 1:
        return url_for(
            'gestion_ambiental.linea_tablero',
            linea=linea,
            tema=partes[0],
        )
    return url_for(
        'gestion_ambiental.linea_tablero',
        linea=linea,
        tema=partes[0],
        resto='/'.join(partes[1:]),
    )


@gestion_ambiental_bp.route('/gestion-ambiental')
@login_requerido
def tablero_largo():
    """Compatibilidad: la URL larga redirige a la portada."""
    return redirect(url_for('gestion_ambiental.inicio'), code=301)


@gestion_ambiental_bp.route('/ga')
@login_requerido
@gestion_ambiental_requerido
def inicio():
    """Hub de Gestion Ambiental: General, Produccion y Levante."""
    modulos = []
    for info in MODULOS_HUB:
        clave = info['clave']
        if clave == 'general':
            url = url_for('gestion_ambiental.general_consolidados')
            meta = '%d módulos de empresa' % len(MODULOS_GENERAL)
        else:
            linea = LINEAS_GENERAL[clave]
            activos = sum(
                1 for tema in linea['temas'].values() if tema['activo'])
            url = url_for('gestion_ambiental.linea_temas', linea=clave)
            meta = '%d temas ambientales' % activos
        modulos.append({
            'clave': clave,
            'nombre': info['nombre'],
            'descripcion': info['descripcion'],
            'icono': info['icono'],
            'icono_clave': 'ga_hub_%s' % clave,
            'url': url,
            'meta': meta,
        })
    return render_template('gestion_ambiental/inicio.html', modulos=modulos)


@gestion_ambiental_bp.route('/ga/sw.js')
def service_worker():
    """Service worker con alcance limitado al modulo de Gestion Ambiental (/ga)."""
    ruta = os.path.join(current_app.static_folder, 'js', 'ga', 'sw.js')
    respuesta = send_file(ruta, mimetype='application/javascript')
    respuesta.headers['Service-Worker-Allowed'] = '/ga'
    respuesta.headers['Cache-Control'] = 'no-cache'
    return respuesta


@gestion_ambiental_bp.route('/ga/general')
@login_requerido
@gestion_ambiental_requerido
def general_consolidados():
    """Consolidados de empresa que cuelgan de General."""
    modulos = []
    for info in MODULOS_GENERAL:
        fuentes = info['fuentes']
        if info['clave'] == 'hoja-vida-equipos':
            try:
                resumen = hoja_vida_equipos.resumen_hoja_vida()
                meta = '%d equipos · %d mantenimientos' % (
                    resumen['equipos'], resumen['mantenimientos'])
            except Exception:
                meta = 'Datos consolidados'
        elif not fuentes:
            meta = 'En construcción'
        elif len(fuentes) == 1:
            meta = '1 fuente · consolidado pendiente'
        else:
            meta = '%d fuentes · consolidado pendiente' % len(fuentes)
        modulos.append({
            'clave': info['clave'],
            'nombre': info['nombre'],
            'descripcion': info['descripcion'],
            'icono': info['icono'],
            'meta': meta,
            'url': url_for(
                'gestion_ambiental.general_modulo', modulo=info['clave']),
        })
    return render_template(
        'gestion_ambiental/general_consolidados.html',
        modulos=modulos,
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            ('General', None),
        ),
    )


@gestion_ambiental_bp.route('/ga/general/<modulo>')
@login_requerido
@gestion_ambiental_requerido
def general_modulo(modulo):
    """Detalle de un consolidado de empresa."""
    clave = (modulo or '').strip().lower()
    if clave in LINEAS_GENERAL:
        return redirect(
            url_for('gestion_ambiental.linea_temas', linea=clave), code=302)

    info = modulo_general(clave)
    if not info:
        return redirect(
            url_for('gestion_ambiental.general_consolidados'), code=302)

    if clave == 'hoja-vida-equipos':
        try:
            datos = hoja_vida_equipos.cargar_hoja_vida()
        except Exception as error:
            datos = {
                'error': str(error),
                'equipos': [],
                'mantenimientos': [],
                'resumen': {
                    'total_equipos': 0,
                    'total_mantenimientos': 0,
                    'total_areas': 0,
                    'areas': [],
                    'inversion_total': 0,
                    'costo_mantenimientos': 0,
                    'preventivos': 0,
                    'correctivos': 0,
                    'otros_mantenimientos': 0,
                    'equipos_con_mantenimiento': 0,
                    'equipos_sin_mantenimiento': 0,
                    'equipos_con_plan': 0,
                },
            }
        return render_template(
            'gestion_ambiental/hoja_vida_equipos.html',
            modulo=info,
            datos=datos,
            static_url=url_for('static', filename=''),
            migas=_migas(
                ('Módulos', url_for('gestion_ambiental.inicio')),
                ('General', url_for('gestion_ambiental.general_consolidados')),
                (info['nombre'], None),
            ),
        )

    fuentes = []
    for fuente in info['fuentes']:
        linea = LINEAS_GENERAL[fuente['linea']]
        tema = linea['temas'][fuente['tema']]
        fuentes.append({
            'linea': linea['nombre'],
            'tema': tema['nombre'],
            'descripcion': tema['descripcion'],
            'icono': tema['icono'],
            'indicadores': conteo_general(fuente['linea'], fuente['tema']),
            'url': url_for(
                'gestion_ambiental.linea_tablero',
                linea=fuente['linea'],
                tema=fuente['tema'],
            ),
        })

    return render_template(
        'gestion_ambiental/general_modulo.html',
        modulo=info,
        fuentes=fuentes,
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            ('General', url_for('gestion_ambiental.general_consolidados')),
            (info['nombre'], None),
        ),
    )


EXTENSIONES_FOTO_EQUIPO = ('.jpg', '.jpeg', '.png', '.webp')
MAX_BYTES_FOTO_EQUIPO = 5 * 1024 * 1024


def _tipo_imagen_bytes(datos):
    """Detecta el formato real de una imagen por su firma binaria."""
    if datos.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if datos.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if len(datos) >= 12 and datos.startswith(b'RIFF') and datos[8:12] == b'WEBP':
        return 'webp'
    return None


@gestion_ambiental_bp.route(
    '/ga/api/hoja-vida-equipos/<equipo_id>/foto', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_hoja_vida_equipo_foto(equipo_id):
    """Guarda o reemplaza la foto de un equipo de la hoja de vida."""
    archivo = request.files.get('foto')
    if archivo is None or not (archivo.filename or '').strip():
        return jsonify({
            'status': 'error',
            'msg': 'Selecciona una imagen para el equipo.',
        }), 400

    extension = os.path.splitext(archivo.filename)[1].lower()
    if extension not in EXTENSIONES_FOTO_EQUIPO:
        return jsonify({
            'status': 'error',
            'msg': 'Formato no permitido. Usa JPG, PNG o WEBP.',
        }), 400

    datos = archivo.read(MAX_BYTES_FOTO_EQUIPO + 1)
    if not datos or len(datos) > MAX_BYTES_FOTO_EQUIPO:
        return jsonify({
            'status': 'error',
            'msg': 'La imagen debe pesar como máximo 5 MB.',
        }), 400

    tipo_real = _tipo_imagen_bytes(datos)
    extension_tipo = 'jpg' if extension == '.jpeg' else extension.lstrip('.')
    if not tipo_real or tipo_real != extension_tipo:
        return jsonify({
            'status': 'error',
            'msg': 'El archivo no corresponde a una imagen JPG, PNG o WEBP válida.',
        }), 400

    id_limpio = re.sub(r'[^A-Za-z0-9_-]+', '_', equipo_id)[:80] or 'equipo'
    nombre = 'equipo_%s_%s.%s' % (id_limpio, uuid.uuid4().hex[:8], tipo_real)
    carpeta = archivos.ruta_uploads('ga', 'equipos')
    archivos.asegurar(carpeta)
    destino = os.path.join(carpeta, nombre)
    with open(destino, 'wb') as salida:
        salida.write(datos)

    ruta_publica = 'uploads/ga/equipos/' + nombre
    try:
        actualizados = hoja_vida_equipos.actualizar_foto(
            equipo_id, ruta_publica)
    except Exception:
        try:
            os.remove(destino)
        except OSError:
            pass
        raise

    if not actualizados:
        try:
            os.remove(destino)
        except OSError:
            pass
        return jsonify({
            'status': 'error',
            'msg': 'El equipo no existe.',
        }), 404

    return jsonify({
        'status': 'ok',
        'msg': 'Foto actualizada.',
        'imagen_url': archivos.url_publica(ruta_publica),
        'imagen_ref': ruta_publica,
    })


# --- Compatibilidad con las rutas anteriores de General -------------------

@gestion_ambiental_bp.route('/ga/general/produccion')
@gestion_ambiental_bp.route('/ga/general/produccion/<path:resto>')
@login_requerido
@gestion_ambiental_requerido
def legacy_general_produccion(resto=''):
    """Redirige la antigua ruta de General/Produccion a la nueva linea."""
    return redirect(_url_linea_con_resto('produccion', resto), code=301)


@gestion_ambiental_bp.route('/ga/general/levante')
@gestion_ambiental_bp.route('/ga/general/levante/<path:resto>')
@login_requerido
@gestion_ambiental_requerido
def legacy_general_levante(resto=''):
    """Redirige la antigua ruta de General/Levante a la nueva linea."""
    return redirect(_url_linea_con_resto('levante', resto), code=301)


@gestion_ambiental_bp.route('/ga/lourdes')
@gestion_ambiental_bp.route('/ga/lourdes/<path:resto>')
@login_requerido
@gestion_ambiental_requerido
def legacy_lourdes(resto=''):
    """Lourdes corresponde a la linea de Levante."""
    return redirect(
        _url_linea_con_resto('levante', resto, agua_completa=True), code=301)


@gestion_ambiental_bp.route('/ga/vargas')
@gestion_ambiental_bp.route('/ga/vargas/<path:resto>')
@login_requerido
@gestion_ambiental_requerido
def legacy_vargas(resto=''):
    """Vargas corresponde a la linea de Produccion."""
    return redirect(
        _url_linea_con_resto('produccion', resto, agua_completa=True), code=301)


# --- Lineas de Produccion y Levante ---------------------------------------

@gestion_ambiental_bp.route('/ga/<linea>')
@login_requerido
@gestion_ambiental_requerido
def linea_temas(linea):
    """Portada de una linea: acceso a sus indicadores."""
    linea_actual = (linea or '').strip().lower()
    if linea_actual == 'general':
        return redirect(
            url_for('gestion_ambiental.general_consolidados'), code=302)
    if linea_actual not in LINEAS_GENERAL:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    info = LINEAS_GENERAL[linea_actual]
    activos = sum(
        1 for tema in temas_indicadores_de(linea_actual).values()
        if tema['activo'])
    return render_template(
        'gestion_ambiental/linea_inicio.html',
        linea=info,
        linea_slug=linea_actual,
        temas_activos=activos,
        capturas_total=len(capturas_de(linea_actual)),
        icono_capturacion_clave='ga_linea_%s_capturacion' % linea_actual,
        volver_url=url_for('gestion_ambiental.inicio'),
        volver_texto='Menú principal',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'], None),
        ),
    )


@gestion_ambiental_bp.route('/ga/<linea>/indicadores')
@login_requerido
@gestion_ambiental_requerido
def linea_indicadores(linea):
    """Temas e indicadores de una linea de Gestion Ambiental."""
    linea_actual = (linea or '').strip().lower()
    if linea_actual == 'general':
        return redirect(
            url_for('gestion_ambiental.general_consolidados'), code=302)
    if linea_actual not in LINEAS_GENERAL:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    info = LINEAS_GENERAL[linea_actual]
    temas_visibles = temas_indicadores_de(linea_actual)
    if not temas_visibles:
        return redirect(
            url_for('gestion_ambiental.linea_temas', linea=linea_actual),
            code=302)
    etiquetas = {}
    for clave, tema in temas_visibles.items():
        if not tema['activo']:
            etiquetas[clave] = 'En construcción'
        elif submodulos_de(linea_actual, clave):
            etiquetas[clave] = '%d módulos' % len(
                submodulos_de(linea_actual, clave))
        else:
            n_ind = conteo_general(linea_actual, clave)
            etiquetas[clave] = '%d indicador%s' % (
                n_ind, '' if n_ind == 1 else 'es')

    return render_template(
        'gestion_ambiental/general_temas.html',
        linea=info,
        linea_slug=linea_actual,
        temas=temas_visibles,
        etiquetas=etiquetas,
        volver_url=url_for('gestion_ambiental.linea_temas', linea=linea_actual),
        volver_texto=info['nombre'],
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_actual)),
            ('Indicadores', None),
        ),
    )


@gestion_ambiental_bp.route('/ga/<linea>/capturacion')
@login_requerido
@gestion_ambiental_requerido
def linea_capturacion(linea):
    """Formatos de captura de datos de una linea."""
    linea_actual = (linea or '').strip().lower()
    if linea_actual == 'general':
        return redirect(
            url_for('gestion_ambiental.general_consolidados'), code=302)
    if linea_actual not in LINEAS_GENERAL:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    info = LINEAS_GENERAL[linea_actual]
    tarjetas = []
    for item in capturas_de(linea_actual):
        tarjeta = dict(item)
        clave_modulo = '%s-%s' % (item.get('clave'), linea_actual)
        slug_icono = re.sub(r'[^a-z0-9]+', '_', (item.get('clave') or '').lower()).strip('_')
        tarjeta['icono_clave'] = 'ga_captura_%s_%s' % (linea_actual, slug_icono)
        if item.get('tipo') == 'tablero':
            tarjeta['url'] = url_for(
                'gestion_ambiental.linea_tablero',
                linea=linea_actual, tema=item.get('tema'))
            tarjeta['accion'] = item.get('accion') or 'Ver indicadores'
        elif item.get('clave') == 'expedientes-ambientales':
            tarjeta['url'] = url_for(
                'gestion_ambiental.expedientes_ambientales',
                linea=linea_actual)
            tarjeta['accion'] = item.get('accion') or 'Abrir'
        elif item.get('clave') == 'huella-carbono':
            tarjeta['url'] = url_for(
                'gestion_ambiental.huella_carbono', linea=linea_actual)
            tarjeta['accion'] = item.get('accion') or 'Abrir'
        elif item.get('proximamente'):
            tarjeta['url'] = None
            tarjeta['accion'] = item.get('accion') or 'Próximamente'
        elif item.get('clave') == 'agua-consumo':
            planta = 'lourdes' if linea_actual == 'levante' else 'vargas'
            tarjeta['url'] = url_for(
                'gestion_ambiental.captura_consumo_agua', sede=planta)
            tarjeta['accion'] = 'Capturar'
        elif captura_registros.modulo(clave_modulo):
            tarjeta['url'] = url_for(
                'gestion_ambiental.captura_registro', clave=clave_modulo)
            tarjeta['accion'] = 'Capturar'
        else:
            # Formatos que aún no tienen captura en la web: se dejan
            # inhabilitados para no enviar al usuario a otro tablero.
            tarjeta['url'] = None
            tarjeta['accion'] = item.get('accion') or 'En construcción'
        tarjetas.append(tarjeta)

    return render_template(
        'gestion_ambiental/capturacion.html',
        linea=info,
        linea_slug=linea_actual,
        tarjetas=tarjetas,
        volver_url=url_for('gestion_ambiental.linea_temas', linea=linea_actual),
        volver_texto=info['nombre'],
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_actual)),
            ('Capturación de datos', None),
        ),
    )


MODULOS_BASE_CAPTURA = {
    'expedientes-ambientales': {
        'nombre': 'Expedientes ambientales',
        'descripcion': 'Expedientes y documentos ambientales de la planta.',
        'icono': 'bx-folder',
        'detalle': (
            'Módulo base creado. Aquí se agregará el formulario para registrar '
            'y consultar los expedientes ambientales.'
        ),
    },
    'huella-carbono': {
        'nombre': 'Huella de carbono',
        'descripcion': 'Registro y seguimiento de la huella de carbono.',
        'icono': 'bx-globe',
        'detalle': (
            'Módulo base creado. Aquí se agregará el formulario para registrar '
            'y consultar la huella de carbono.'
        ),
    },
}


def _render_modulo_base(clave):
    modulo = MODULOS_BASE_CAPTURA.get(clave)
    if not modulo:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)
    linea_slug = (request.args.get('linea') or 'produccion').strip().lower()
    if linea_slug not in LINEAS_GENERAL:
        linea_slug = 'produccion'
    info = LINEAS_GENERAL[linea_slug]
    return render_template(
        'gestion_ambiental/modulo_base.html',
        modulo=modulo,
        modulo_clave=clave,
        linea=info,
        linea_slug=linea_slug,
        volver_url=url_for(
            'gestion_ambiental.linea_capturacion', linea=linea_slug),
        volver_texto='Capturación de datos',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            (modulo['nombre'], None),
        ),
    )


@gestion_ambiental_bp.route('/ga/expedientes-ambientales')
@login_requerido
@gestion_ambiental_requerido
def expedientes_ambientales():
    """Expedientes ambientales: en Producción muestra sus submódulos."""
    linea_slug = (request.args.get('linea') or 'produccion').strip().lower()
    if linea_slug not in LINEAS_GENERAL:
        linea_slug = 'produccion'
    if linea_slug != 'produccion':
        return _render_modulo_base('expedientes-ambientales')

    modulo = MODULOS_BASE_CAPTURA['expedientes-ambientales']
    info = LINEAS_GENERAL[linea_slug]
    tarjetas = []
    for item in expedientes_ambientales_de(linea_slug):
        tarjeta = dict(item)
        slug_icono = re.sub(
            r'[^a-z0-9]+', '_', (item.get('clave') or '').lower()).strip('_')
        tarjeta['icono_clave'] = 'ga_expedientes_%s_%s' % (
            linea_slug, slug_icono)
        tarjeta['url'] = url_for(
            'gestion_ambiental.expediente_ambiental_detalle',
            clave=item['clave'], linea=linea_slug)
        tarjeta['meta'] = (
            'Documentos' if expedientes_docs.es_categoria(item['clave'])
            else 'Abrir')
        tarjetas.append(tarjeta)

    return render_template(
        'gestion_ambiental/expedientes_ambientales.html',
        modulo=modulo,
        linea=info,
        linea_slug=linea_slug,
        tarjetas=tarjetas,
        volver_url=url_for(
            'gestion_ambiental.linea_capturacion', linea=linea_slug),
        volver_texto='Capturación de datos',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            (modulo['nombre'], None),
        ),
    )


def _contexto_expediente_explorador(categoria):
    """Datos comunes del explorador de una categoría de expedientes."""
    linea_slug = 'produccion'
    info = LINEAS_GENERAL[linea_slug]
    modulo = next((
        item for item in expedientes_ambientales_de(linea_slug)
        if item['clave'] == categoria
    ), {
        'clave': categoria,
        'nombre': expedientes_docs.nombre_categoria(categoria),
        'detalle': '',
        'icono': 'bx-folder',
    })
    return linea_slug, info, modulo


def _migas_expediente_explorador(info, linea_slug, modulo):
    return _migas(
        ('Módulos', url_for('gestion_ambiental.inicio')),
        (info['nombre'],
         url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
        ('Capturación de datos',
         url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
        ('Expedientes ambientales', url_for(
            'gestion_ambiental.expedientes_ambientales', linea=linea_slug)),
        (modulo['nombre'], None),
    )


def _datos_explorador_expedientes(grupos, categoria):
    """Datos compactos para el explorador de carpetas y documentos."""
    docs_por_carpeta = {}
    total_docs = 0

    def doc_json(d):
        return {
            'id': d.get('id'),
            'anio': d.get('anio'),
            'nombre': d.get('nombre'),
            'titulo': d.get('titulo'),
            'descripcion': d.get('descripcion'),
            'radicado': d.get('radicado'),
            'fecha': d.get('fecha'),
            'subruta': d.get('subruta'),
            'ruta': d.get('ruta'),
            'carpeta': ((d.get('ruta') or '').rsplit('/', 1)[0]
                        if '/' in (d.get('ruta') or '') else ''),
            'extension': d.get('extension'),
            'tipo': d.get('tipo'),
            'tipo_clave': d.get('tipo_clave'),
            'icono': d.get('icono'),
            'grupo': d.get('grupo'),
            'grupo_nombre': d.get('grupo_nombre'),
            'grupo_icono': d.get('grupo_icono'),
            'previsualizable': bool(d.get('previsualizable')),
            'tamano': d.get('tamano'),
            'tamano_txt': d.get('tamano_txt'),
            'subido': bool(d.get('subido')),
            'url': url_for(
                'gestion_ambiental.expediente_categoria_archivo',
                categoria=categoria, ruta=d.get('ruta')),
            'url_descarga': url_for(
                'gestion_ambiental.expediente_categoria_archivo',
                categoria=categoria, ruta=d.get('ruta'), descargar=1),
        }

    def nodo_carpeta(carpeta, anio):
        ruta = carpeta.get('ruta') or ''
        docs_por_carpeta[ruta] = [
            doc_json(d) for d in carpeta.get('docs') or []]
        return {
            'id': ruta,
            'nombre': carpeta.get('nombre') or '',
            'tipo': 'carpeta',
            'anio': anio,
            'total': carpeta.get('total') or 0,
            'docs_count': len(carpeta.get('docs') or []),
            'carpetas': [
                nodo_carpeta(sub, anio)
                for sub in carpeta.get('carpetas') or []
            ],
        }

    arbol = []
    for grupo in grupos:
        tipo = grupo.get('tipo') or 'anio'
        anio = grupo.get('anio')
        id_grupo = grupo.get('id') or str(anio)
        total_docs += grupo.get('total') or 0
        if tipo == 'general':
            docs_por_carpeta['_general'] = [
                doc_json(d) for d in grupo.get('docs') or []]
            continue
        docs_por_carpeta[id_grupo] = [
            doc_json(d) for d in grupo.get('docs') or []]
        arbol.append({
            'id': id_grupo,
            'nombre': grupo.get('nombre') or id_grupo,
            'tipo': tipo,
            'anio': anio,
            'total': grupo.get('total') or 0,
            'docs_count': len(grupo.get('docs') or []),
            'carpetas': [
                nodo_carpeta(c, anio)
                for c in grupo.get('carpetas') or []
            ],
        })
    return {
        'arbol': arbol,
        'docs': docs_por_carpeta,
        'total': total_docs,
    }


def _render_explorador_expedientes(categoria):
    """Renderiza el explorador centralizado de una categoría de expedientes."""
    categoria = (categoria or '').strip().lower()
    if not expedientes_docs.es_categoria(categoria):
        return redirect(url_for('gestion_ambiental.inicio'), code=302)
    linea_slug = (request.args.get('linea') or 'produccion').strip().lower()
    if linea_slug not in LINEAS_GENERAL:
        linea_slug = 'produccion'
    if linea_slug != 'produccion':
        return redirect(url_for(
            'gestion_ambiental.expedientes_ambientales',
            linea=linea_slug), code=302)

    linea_slug, info, modulo = _contexto_expediente_explorador(categoria)
    grupos = expedientes_docs.listar_documentos(categoria)
    datos_explorador = _datos_explorador_expedientes(grupos, categoria)
    carpeta_abs, carpeta_inicial = expedientes_docs.resolver_carpeta(
        request.args.get('carpeta') or '', categoria)
    if not carpeta_abs:
        carpeta_inicial = ''
    hoy = date.today()
    config_explorador = {
        'carpeta_inicial': carpeta_inicial,
        'hoy': hoy.isoformat(),
        'anio_actual': hoy.year,
        'categoria': categoria,
        'raiz_nombre': modulo['nombre'],
    }
    return render_template(
        'gestion_ambiental/expediente_explorador.html',
        modulo=modulo,
        linea=info,
        linea_slug=linea_slug,
        categoria=categoria,
        datos_explorador=datos_explorador,
        config_explorador=config_explorador,
        total_docs=datos_explorador['total'],
        hoy_iso=hoy.isoformat(),
        anio_actual=hoy.year,
        volver_url=url_for(
            'gestion_ambiental.expedientes_ambientales', linea=linea_slug),
        volver_texto='Expedientes ambientales',
        migas=_migas_expediente_explorador(info, linea_slug, modulo),
    )


def _linea_expediente_valida(linea_slug):
    if linea_slug not in LINEAS_GENERAL:
        return 'produccion'
    return linea_slug


@gestion_ambiental_bp.route(
    '/ga/expedientes-ambientales/<categoria>/guardar', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def expediente_categoria_guardar(categoria):
    """Guarda un registro y sus archivos en la categoría indicada."""
    categoria = (categoria or '').strip().lower()
    if not expedientes_docs.es_categoria(categoria):
        return redirect(url_for('gestion_ambiental.inicio'), code=303)
    linea_slug = _linea_expediente_valida((
        request.args.get('linea') or request.form.get('linea')
        or 'produccion').strip().lower())
    if linea_slug != 'produccion':
        return redirect(url_for(
            'gestion_ambiental.expedientes_ambientales',
            linea=linea_slug), code=303)

    archivos = request.files.getlist('archivos')
    anio_form = (request.form.get('anio') or '').strip()
    carpeta_form = (request.form.get('carpeta') or '').strip()
    carpeta_redirect = ''
    try:
        guardados = expedientes_docs.guardar_registros(
            request.form.get('fecha'),
            request.form.get('radicado'),
            anio_form,
            request.form.get('descripcion'),
            archivos,
            session.get('user_id'),
            carpeta_texto=carpeta_form or None,
            categoria=categoria,
        )
    except ValueError as error:
        flash(str(error), 'danger')
    except Exception as error:
        print(f"[GA EXPEDIENTES] No se pudo guardar el registro: {error}")
        flash('No se pudo guardar el registro. Inténtalo de nuevo.', 'danger')
    else:
        if len(guardados) == 1:
            flash('Archivo guardado correctamente.', 'success')
        else:
            flash(
                '%d archivos guardados correctamente.' % len(guardados),
                'success')
        carpeta_redirect = guardados[0].get('carpeta') if guardados else ''

    if not carpeta_redirect:
        _, carpeta_valida = expedientes_docs.resolver_carpeta(
            carpeta_form, categoria)
        if carpeta_valida:
            carpeta_redirect = carpeta_valida
    parametros = {'linea': linea_slug, 'clave': categoria}
    if carpeta_redirect:
        parametros['carpeta'] = carpeta_redirect
    return redirect(url_for(
        'gestion_ambiental.expediente_ambiental_detalle', **parametros),
        code=303)


@gestion_ambiental_bp.route(
    '/ga/expedientes-ambientales/<categoria>/carpeta', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def expediente_categoria_carpeta(categoria):
    """Crea una subcarpeta dentro de la estructura de la categoría."""
    categoria = (categoria or '').strip().lower()
    if not expedientes_docs.es_categoria(categoria):
        return redirect(url_for('gestion_ambiental.inicio'), code=303)
    linea_slug = _linea_expediente_valida((
        request.args.get('linea') or request.form.get('linea')
        or 'produccion').strip().lower())
    if linea_slug != 'produccion':
        return redirect(url_for(
            'gestion_ambiental.expedientes_ambientales',
            linea=linea_slug), code=303)

    padre_form = (request.form.get('carpeta_padre') or '').strip()
    nombre = request.form.get('nombre') or ''
    carpeta_redirect = ''
    try:
        nueva = expedientes_docs.crear_carpeta(
            padre_form, nombre, categoria)
    except ValueError as error:
        flash(str(error), 'danger')
    except Exception as error:
        print(f"[GA EXPEDIENTES] No se pudo crear la carpeta: {error}")
        flash('No se pudo crear la carpeta. Inténtalo de nuevo.', 'danger')
    else:
        carpeta_redirect = nueva
        flash('Carpeta creada correctamente.', 'success')

    if not carpeta_redirect:
        _, padre_valido = expedientes_docs.resolver_carpeta(
            padre_form, categoria)
        if padre_valido:
            carpeta_redirect = padre_valido
    parametros = {'linea': linea_slug, 'clave': categoria}
    if carpeta_redirect:
        parametros['carpeta'] = carpeta_redirect
    return redirect(url_for(
        'gestion_ambiental.expediente_ambiental_detalle', **parametros),
        code=303)


@gestion_ambiental_bp.route(
    '/ga/expedientes-ambientales/<categoria>/archivo/<path:ruta>')
@login_requerido
@gestion_ambiental_requerido
def expediente_categoria_archivo(categoria, ruta):
    """Sirve un archivo de una categoría de expedientes."""
    categoria = (categoria or '').strip().lower()
    if not expedientes_docs.es_categoria(categoria):
        abort(404)
    ruta_abs = expedientes_docs.resolver_archivo(ruta, categoria)
    if not ruta_abs:
        abort(404)
    nombre = os.path.basename(ruta_abs)
    extension = os.path.splitext(nombre)[1].lower()
    descargar = request.args.get('descargar') == '1'
    permitir_inline = (
        expedientes_docs.es_previsualizable(extension)
        and not descargar)
    return send_file(
        ruta_abs,
        mimetype=expedientes_docs.mime_de(ruta_abs),
        as_attachment=not permitir_inline,
        download_name=nombre,
        conditional=True,
    )


@gestion_ambiental_bp.route('/ga/expedientes-ambientales/<clave>')
@login_requerido
@gestion_ambiental_requerido
def expediente_ambiental_detalle(clave):
    """Explorador o página base de una categoría de Expedientes ambientales."""
    clave_norm = (clave or '').strip().lower()
    if expedientes_docs.es_categoria(clave_norm):
        return _render_explorador_expedientes(clave_norm)
    linea_slug = (request.args.get('linea') or 'produccion').strip().lower()
    if linea_slug not in LINEAS_GENERAL:
        linea_slug = 'produccion'
    if linea_slug != 'produccion':
        return redirect(url_for(
            'gestion_ambiental.expedientes_ambientales',
            linea=linea_slug), code=302)

    modulo = next((
        item for item in expedientes_ambientales_de(linea_slug)
        if item['clave'] == clave_norm
    ), None)
    if not modulo:
        return redirect(url_for(
            'gestion_ambiental.expedientes_ambientales',
            linea=linea_slug), code=302)

    info = LINEAS_GENERAL[linea_slug]
    slug_icono = re.sub(
        r'[^a-z0-9]+', '_', (modulo.get('clave') or '').lower()).strip('_')
    return render_template(
        'gestion_ambiental/expediente_modulo.html',
        modulo=modulo,
        icono_clave='ga_expedientes_%s_%s' % (linea_slug, slug_icono),
        linea=info,
        linea_slug=linea_slug,
        volver_url=url_for(
            'gestion_ambiental.expedientes_ambientales', linea=linea_slug),
        volver_texto='Expedientes ambientales',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            ('Expedientes ambientales', url_for(
                'gestion_ambiental.expedientes_ambientales',
                linea=linea_slug)),
            (modulo['nombre'], None),
        ),
    )


@gestion_ambiental_bp.route('/ga/huella-carbono')
@login_requerido
@gestion_ambiental_requerido
def huella_carbono():
    """Huella de carbono: combustible y energía por unidad de producción."""
    modulo = MODULOS_BASE_CAPTURA['huella-carbono']
    linea_slug = (request.args.get('linea') or 'produccion').strip().lower()
    if linea_slug not in LINEAS_GENERAL:
        linea_slug = 'produccion'
    info = LINEAS_GENERAL[linea_slug]
    tarjetas = []
    for item in huella_carbono_de(linea_slug):
        tarjeta = dict(item)
        slug_icono = re.sub(
            r'[^a-z0-9]+', '_', (item.get('clave') or '').lower()).strip('_')
        tarjeta['icono_clave'] = 'ga_captura_%s_%s' % (
            linea_slug, slug_icono)
        if item.get('tipo') == 'tablero':
            tarjeta['url'] = url_for(
                'gestion_ambiental.linea_tablero',
                linea=linea_slug, tema=item.get('tema'))
            n_ind = conteo_general(linea_slug, item.get('tema'))
            tarjeta['meta'] = '%d indicador%s' % (
                n_ind, '' if n_ind == 1 else 'es')
        else:
            tarjeta['url'] = url_for(
                'gestion_ambiental.captura_registro',
                clave='%s-%s' % (item.get('clave'), linea_slug))
            tarjeta['meta'] = 'Capturar'
        tarjetas.append(tarjeta)

    return render_template(
        'gestion_ambiental/huella_carbono.html',
        modulo=modulo,
        linea=info,
        linea_slug=linea_slug,
        tarjetas=tarjetas,
        volver_url=url_for(
            'gestion_ambiental.linea_capturacion', linea=linea_slug),
        volver_texto='Capturación de datos',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            (modulo['nombre'], None),
        ),
    )


@gestion_ambiental_bp.route('/ga/captura/consumo-agua')
@login_requerido
@gestion_ambiental_requerido
def captura_consumo_agua():
    """Formulario de captura de Consumo de agua (Lourdes o Vargas)."""
    sede = (request.args.get('sede') or 'lourdes').strip().lower()
    if sede not in captura.SEDES:
        sede = 'lourdes'
    conf = captura.SEDES[sede]
    linea_slug = 'levante' if sede == 'lourdes' else 'produccion'
    info = LINEAS_GENERAL[linea_slug]
    hoy = date.today()
    # Permite abrir el formulario en una fecha concreta desde el histórico.
    fecha_sel = _fecha_compacta(request.args.get('fecha'))
    fecha_inicial = (fecha_sel or hoy)

    return render_template(
        'gestion_ambiental/captura_consumo_agua.html',
        sede=sede,
        conf=conf,
        sedes=captura.SEDES,
        linea=info,
        hoy=hoy.isoformat(),
        fecha_inicial=fecha_inicial.isoformat(),
        ultima=captura.ultima(sede, antes_de=fecha_inicial),
        registros=captura.listar(sede, 6),
        volver_url=url_for('gestion_ambiental.linea_capturacion', linea=linea_slug),
        volver_texto='Capturación de datos',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            ('Consumo de agua', None),
        ),
    )


@gestion_ambiental_bp.route('/ga/captura/consumo-agua/historico')
@login_requerido
@gestion_ambiental_requerido
def historico_consumo_agua():
    """Tabla con todo el histórico de consumo de agua de una sede."""
    sede = (request.args.get('sede') or 'lourdes').strip().lower()
    if sede not in captura.SEDES:
        sede = 'lourdes'
    conf = captura.SEDES[sede]
    linea_slug = 'levante' if sede == 'lourdes' else 'produccion'
    info = LINEAS_GENERAL[linea_slug]

    desde = _fecha_compacta(request.args.get('desde'))
    hasta = _fecha_compacta(request.args.get('hasta'))
    desde_param, hasta_param = desde, hasta

    # Filtro rápido por año y mes: manda sobre las fechas sueltas.
    hoy = date.today()
    texto_anio = (request.args.get('anio') or '').strip()
    anio_sel = (int(texto_anio)
                if texto_anio.isdigit() and 2014 <= int(texto_anio) <= hoy.year
                else None)
    texto_mes = (request.args.get('mes') or '').strip()
    mes_sel = (int(texto_mes)
               if texto_mes.isdigit() and 1 <= int(texto_mes) <= 12
               else None)
    if mes_sel:
        anio_base = anio_sel or hoy.year
        anio_sel = anio_base
        desde = date(anio_base, mes_sel, 1)
        siguiente = (date(anio_base + 1, 1, 1) if mes_sel == 12
                     else date(anio_base, mes_sel + 1, 1))
        hasta = min(siguiente - timedelta(days=1), hoy)
        desde_param = hasta_param = None
    elif anio_sel:
        desde = date(anio_sel, 1, 1)
        hasta = min(date(anio_sel, 12, 31), hoy)
        desde_param = hasta_param = None

    solo = request.args.get('solo', '1') != '0'
    try:
        pagina = int(request.args.get('pagina') or 1)
    except (TypeError, ValueError):
        pagina = 1

    datos = captura.historico(sede, desde, hasta, solo, pagina)
    anios = _anios_de_tabla(conf['tabla'], conf['fecha']) or [hoy.year]
    balance_anio = anio_sel or max(anios)
    balance = captura.balance_hidrico(sede, balance_anio)

    return render_template(
        'gestion_ambiental/captura_consumo_agua_historico.html',
        sede=sede,
        conf=conf,
        sedes=captura.SEDES,
        linea=info,
        datos=datos,
        grafica=captura.promedios_mensuales(sede, desde, hasta),
        balance=balance,
        desde=desde.isoformat() if desde else '',
        hasta=hasta.isoformat() if hasta else '',
        desde_form=desde_param.isoformat() if desde_param else '',
        hasta_form=hasta_param.isoformat() if hasta_param else '',
        anio_sel=anio_sel,
        mes_sel=mes_sel,
        anios=anios,
        meses=[(i, n) for i, n in enumerate(
            ('Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
             'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'), 1)],
        solo=solo,
        puede_eliminar=session.get('user_rol') == 'Superadmin',
        volver_url=url_for('gestion_ambiental.linea_capturacion', linea=linea_slug),
        volver_texto='Capturación de datos',
        migas=_migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_slug)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion', linea=linea_slug)),
            ('Consumo de agua',
             url_for('gestion_ambiental.captura_consumo_agua', sede=sede)),
            ('Histórico', None),
        ),
    )


@gestion_ambiental_bp.route('/ga/api/captura/consumo-agua/existente')
@login_requerido
@gestion_ambiental_requerido
def api_consumo_agua_existente():
    """Datos de un registro ya guardado para una fecha concreta."""
    sede = (request.args.get('sede') or '').strip().lower()
    fecha = _fecha_compacta(request.args.get('fecha'))
    if sede not in captura.SEDES or not fecha:
        return jsonify({'status': 'error', 'msg': 'Datos no válidos.'}), 400

    datos = captura.obtener(sede, fecha)
    datos['firma_url'] = (archivos.url_publica(datos['firma'])
                          if datos.get('firma') else None)
    datos['status'] = 'ok'
    return jsonify(datos)


@gestion_ambiental_bp.route('/ga/api/captura/consumo-agua', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_captura_consumo_agua():
    """Guarda un registro de consumo de agua."""
    datos = request.get_json(silent=True) or {}
    ok, mensaje, extra = captura.guardar(
        (datos.get('sede') or '').strip().lower(), datos,
        session.get('user_id'), session.get('user_nombre'))
    respuesta = {'status': 'ok' if ok else 'error', 'msg': mensaje}
    respuesta.update(extra)
    return jsonify(respuesta), (200 if ok else 400)


@gestion_ambiental_bp.route('/ga/api/captura/consumo-agua/eliminar',
                              methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_consumo_agua_eliminar():
    """Elimina un registro de consumo de agua. Exclusivo de Superadmin."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify({
            'status': 'error',
            'msg': 'Solo el rol Superadmin puede eliminar registros.'
        }), 403
    datos = request.get_json(silent=True) or {}
    sede = (datos.get('sede') or '').strip().lower()
    ok, mensaje = captura.eliminar(sede, datos.get('id'))
    if not ok:
        return jsonify({'status': 'error', 'msg': mensaje}), 400
    return jsonify({'status': 'ok', 'msg': mensaje})


@gestion_ambiental_bp.route('/ga/<linea>/<tema>')
@gestion_ambiental_bp.route('/ga/<linea>/<tema>/<path:resto>')
@login_requerido
@gestion_ambiental_requerido
def linea_tablero(linea, tema, resto=''):
    """
    Tema de una linea: submodulos, tablero o indicador concreto.

    La ruta admite varios niveles: /agua (submodulos), /agua/in-situ
    (modulos hijos), /agua/in-situ/ph (tablero) y
    /agua/laboratorio/g_turbiedad (indicador dentro de un tablero).
    """
    linea_actual = (linea or '').strip().lower()
    if linea_actual == 'general':
        return redirect(
            url_for('gestion_ambiental.general_consolidados'), code=302)
    if linea_actual not in LINEAS_GENERAL:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    info_linea = LINEAS_GENERAL[linea_actual]
    tema_actual = (tema or '').strip().lower()
    if tema_actual not in info_linea['temas']:
        return redirect(url_for(
            'gestion_ambiental.linea_indicadores', linea=linea_actual), code=302)
    if not info_linea['temas'][tema_actual]['activo']:
        flash('Este tema estará disponible próximamente.', 'info')
        return redirect(url_for(
            'gestion_ambiental.linea_indicadores', linea=linea_actual), code=302)

    en_capturacion = (linea_actual, tema_actual) in {
        ('produccion', 'mortalidad'),
        ('produccion', 'gallinaza'),
        ('levante', 'mortalidad'),
    }
    en_huella_carbono = (
        linea_actual == 'produccion' and tema_actual == 'energia')
    sede_filtro = info_linea['sede']
    partes = [p for p in (resto or '').split('/') if p]
    es_completo = (
        tema_actual == 'agua'
        and bool(partes)
        and partes[0] in ('completo', 'todos')
    )
    submodulos = [] if es_completo else submodulos_de(linea_actual, tema_actual)
    seccion = None
    hijo = None

    def url_pagina(ruta=None):
        """URL de una página del tema (sin rango)."""
        argumentos = {'linea': linea_actual, 'tema': tema_actual}
        if ruta:
            argumentos['resto'] = '/'.join(ruta)
        return url_for('gestion_ambiental.linea_tablero', **argumentos)

    def tarjetas(items, prefijo=None):
        """Copia los submódulos con su URL y el conteo que muestra la tarjeta."""
        salida = []
        for item in items:
            copia = dict(item)
            copia['url'] = url_pagina(
                ([prefijo] if prefijo else []) + [item['clave']])
            if item.get('hijos'):
                n_hijos = len(item['hijos'])
                copia['meta'] = '%d módulo%s' % (
                    n_hijos, '' if n_hijos == 1 else 's')
            else:
                n_ind = len(indicadores_de_submodulo(
                    linea_actual, item, tema_actual))
                copia['meta'] = '%d indicador%s' % (
                    n_ind, '' if n_ind == 1 else 'es')
            salida.append(copia)
        return salida

    # --- Vista completa del agua: todos los parametros en un solo tablero ---
    if es_completo:
        tema_info = info_linea['temas'][tema_actual]
        prefijo = ['completo']
        lista = indicadores_general(linea_actual, tema_actual)
        titulo = tema_info['nombre']
        icono = tema_info['icono']
        volver_url = url_pagina()
        volver_texto = tema_info['nombre']
        indicador = partes[1] if len(partes) > 1 else None

    # --- Página de submódulos (solo para temas con estructura propia) ---
    elif submodulos:
        if not partes:
            tema_info = info_linea['temas'][tema_actual]
            return render_template(
                'gestion_ambiental/general_secciones.html',
                linea=info_linea,
                linea_slug=linea_actual,
                tema=tema_info,
                tema_slug=tema_actual,
                titulo=tema_info['nombre'],
                subtitulo=tema_info['descripcion'],
                icono=tema_info['icono'],
                migas=_migas(
                    ('Módulos', url_for('gestion_ambiental.inicio')),
                    (info_linea['nombre'],
                     url_for('gestion_ambiental.linea_temas',
                             linea=linea_actual)),
                    ('Indicadores',
                     url_for('gestion_ambiental.linea_indicadores',
                             linea=linea_actual)),
                    (tema_info['nombre'], None),
                ),
                volver_url=url_for(
                    'gestion_ambiental.linea_indicadores', linea=linea_actual),
                volver_texto='Indicadores',
                tarjetas=tarjetas(submodulos),
                ver_todos_url=(
                    url_pagina(['completo'])
                    if tema_actual == 'agua' else None
                ),
            )

        seccion = next((s for s in submodulos if s['clave'] == partes[0]), None)
        if not seccion:
            return redirect(url_pagina(), code=302)

        if seccion.get('hijos'):
            if len(partes) == 1:
                return render_template(
                    'gestion_ambiental/general_secciones.html',
                    linea=info_linea,
                    linea_slug=linea_actual,
                    tema=info_linea['temas'][tema_actual],
                    tema_slug=tema_actual,
                    titulo=seccion['nombre'],
                    subtitulo=seccion.get('descripcion', ''),
                    icono=seccion.get('icono', 'bx-grid-alt'),
                    migas=_migas(
                        ('Módulos', url_for('gestion_ambiental.inicio')),
                        (info_linea['nombre'],
                         url_for('gestion_ambiental.linea_temas',
                                 linea=linea_actual)),
                        ('Indicadores',
                         url_for('gestion_ambiental.linea_indicadores',
                                 linea=linea_actual)),
                        (info_linea['temas'][tema_actual]['nombre'],
                         url_pagina()),
                        (seccion['nombre'], None),
                    ),
                    volver_url=url_pagina(),
                    volver_texto=info_linea['temas'][tema_actual]['nombre'],
                    tarjetas=tarjetas(
                        seccion['hijos'], prefijo=seccion['clave']),
                )

            hijo = next(
                (h for h in seccion['hijos'] if h['clave'] == partes[1]), None)
            if not hijo:
                return redirect(url_pagina([seccion['clave']]), code=302)

            prefijo = [seccion['clave'], hijo['clave']]
            lista = indicadores_de_submodulo(linea_actual, hijo, tema_actual)
            titulo = hijo['nombre']
            icono = hijo.get('icono') or seccion.get('icono') or 'bx-grid-alt'
            volver_url = url_pagina([seccion['clave']])
            volver_texto = seccion['nombre']
            indicador = partes[2] if len(partes) > 2 else None
        else:
            prefijo = [seccion['clave']]
            lista = indicadores_de_submodulo(
                linea_actual, seccion, tema_actual)
            titulo = seccion['nombre']
            icono = seccion.get('icono', 'bx-grid-alt')
            volver_url = url_pagina()
            volver_texto = info_linea['temas'][tema_actual]['nombre']
            indicador = partes[1] if len(partes) > 1 else None
    else:
        prefijo = []
        lista = indicadores_general(linea_actual, tema_actual)
        titulo = info_linea['temas'][tema_actual]['nombre']
        icono = info_linea['temas'][tema_actual]['icono']
        if en_huella_carbono:
            volver_url = url_for(
                'gestion_ambiental.huella_carbono', linea=linea_actual)
            volver_texto = 'Huella de carbono'
        elif en_capturacion:
            volver_url = url_for(
                'gestion_ambiental.linea_capturacion', linea=linea_actual)
            volver_texto = 'Capturación de datos'
        else:
            volver_url = url_for(
                'gestion_ambiental.linea_indicadores', linea=linea_actual)
            volver_texto = 'Indicadores'
        indicador = partes[0] if partes else None

    disponibles = {i['id'] for i in lista}
    ind_foco = None
    if indicador:
        ind_foco = next(
            (i for i in lista if i['id'] == indicador.strip().lower()), None)
        if not ind_foco or ind_foco['id'] not in disponibles:
            return redirect(url_pagina(prefijo), code=302)

    desde, hasta, anio_sel, mes_sel, desde_param, hasta_param, codigo_rango = _filtro_fechas(
        request.args)

    def url_general(indicador_=None):
        """URL del tablero conservando la ruta y los filtros activos."""
        ruta = list(prefijo)
        if indicador_:
            ruta.append(indicador_)
        argumentos = {
            'linea': linea_actual,
            'tema': tema_actual,
        }
        if ruta:
            argumentos['resto'] = '/'.join(ruta)
        if anio_sel:
            argumentos['anio'] = anio_sel
        if mes_sel:
            argumentos['mes'] = mes_sel
        if desde_param:
            argumentos['d'] = desde_param.isoformat()
        if hasta_param:
            argumentos['h'] = hasta_param.isoformat()
        if (not anio_sel and not mes_sel and not desde_param and not hasta_param
                and codigo_rango != RANGO_POR_DEFECTO):
            argumentos['r'] = codigo_rango
        return url_for('gestion_ambiental.linea_tablero', **argumentos)

    if en_huella_carbono:
        migas = _migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info_linea['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_actual)),
            ('Capturación de datos',
             url_for('gestion_ambiental.linea_capturacion',
                     linea=linea_actual)),
            ('Huella de carbono', volver_url),
            (info_linea['temas'][tema_actual]['nombre'], None),
        )
    elif en_capturacion:
        migas = _migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info_linea['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_actual)),
            ('Capturación de datos', volver_url),
            (info_linea['temas'][tema_actual]['nombre'], None),
        )
    else:
        migas = _migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info_linea['nombre'],
             url_for('gestion_ambiental.linea_temas', linea=linea_actual)),
            ('Indicadores',
             url_for('gestion_ambiental.linea_indicadores',
                     linea=linea_actual)),
        )
        if es_completo:
            migas.append({
                'nombre': info_linea['temas'][tema_actual]['nombre'],
                'url': url_pagina(),
            })
            migas.append({'nombre': 'Vista completa', 'url': None})
        elif submodulos:
            migas.append({
                'nombre': info_linea['temas'][tema_actual]['nombre'],
                'url': url_pagina(),
            })
            if seccion:
                if hijo:
                    migas.append({
                        'nombre': seccion['nombre'],
                        'url': url_pagina([seccion['clave']]),
                    })
                    migas.append({'nombre': hijo['nombre'], 'url': None})
                else:
                    migas.append(
                        {'nombre': seccion['nombre'], 'url': None})
        else:
            migas.append({
                'nombre': info_linea['temas'][tema_actual]['nombre'],
                'url': None,
            })

    contexto = {
        'sedes_general': SEDES_GENERAL,
        'sede_general': sede_filtro,
        'linea': info_linea,
        'linea_slug': linea_actual,
        'tema': info_linea['temas'][tema_actual],
        'tema_slug': tema_actual,
        'titulo': titulo,
        'icono': icono,
        'migas': migas,
        'volver_url': volver_url,
        'volver_texto': volver_texto,
        'rangos': RANGOS,
        'rango': codigo_rango,
        'desde_iso': desde.isoformat() if desde else '',
        'hasta_iso': hasta.isoformat() if hasta else '',
        'desde_form': desde_param.isoformat() if desde_param else '',
        'hasta_form': hasta_param.isoformat() if hasta_param else '',
        'anio_sel': anio_sel,
        'mes_sel': mes_sel,
        'meses': [(i, nombre) for i, nombre in enumerate(MESES_NOMBRES, start=1)],
        'anios': [],
        'hoy_iso': date.today().isoformat(),
        'filtros_activos': bool(anio_sel or mes_sel or desde_param or hasta_param),
        'rango_texto': _texto_filtro(
            desde, hasta, anio_sel, mes_sel, desde_param, hasta_param),
        'url_general': url_general,
        'url_actual': url_general(ind_foco['id'] if ind_foco else None),
        'error': None,
    }

    try:
        tablero_datos = construir_tablero_general(
            linea=linea_actual, tema=tema_actual, desde=desde, hasta=hasta,
            indicador_id=ind_foco['id'] if ind_foco else None,
            indicadores=lista,
        )
    except Exception as error:
        print('[GESTION AMBIENTAL] Error al consultar General: %s' % error)
        contexto['error'] = (
            'No fue posible consultar los indicadores. '
            'Verifica la conexión e inténtalo de nuevo.'
        )
        contexto.update({
            'kpi_foco': None,
            'secciones': [],
            'resumen': None,
            'grafico': None,
            'tabla_detalle': {'columnas': [], 'filas': []},
            'export_data': None,
            'historico': (None, None),
        })
        return render_template(
            'gestion_ambiental/general_tablero.html', **contexto), 503

    if not tablero_datos['kpi_foco']:
        return redirect(url_pagina(prefijo), code=302)

    formato = (request.args.get('formato') or '').strip().lower()
    if formato == 'tabla':
        return jsonify(registros_detalle_general(
            tablero_datos['kpi_foco'], sede_filtro, desde, hasta))
    if formato == 'export':
        lista_kpis = [kpi for seccion in tablero_datos['secciones']
                      for kpi in seccion['indicadores']]
        export_data = datos_exportacion_general(
            tablero_datos['kpi_foco'], lista_kpis, sede_filtro,
            contexto['rango_texto'],
            etiqueta='GA - %s' % info_linea['nombre'],
        )
        export_data['tabla'] = registros_detalle_general(
            tablero_datos['kpi_foco'], sede_filtro, desde, hasta)
        return jsonify(export_data)

    # Histórico completo también en General, para poder cambiar de año.
    ind_anios = ind_foco
    if not ind_anios:
        kpi_foco = tablero_datos.get('kpi_foco') or {}
        ind_anios = kpi_foco.get('indicador')
    anios_ind = anios_con_datos(sede_filtro, ind_anios) if ind_anios else []
    contexto['anios'] = anios_ind or [date.today().year]

    grafico = serie_para_grafico_general(tablero_datos['kpi_foco'], sede_filtro)
    grafico['opcionales'] = services.opcionales_para_grafico(
        tablero_datos['kpi_foco']['indicador'],
        sede_filtro,
        desde,
        hasta,
        grafico['fechas'],
    )

    contexto.update({
        'kpi_foco': tablero_datos['kpi_foco'],
        'resumen': tablero_datos['resumen'],
        'secciones': tablero_datos['secciones'],
        'grafico': grafico,
        'historico': (tablero_datos['resumen']['primera_fecha'],
                      tablero_datos['resumen']['ultima_fecha']),
    })
    return render_template('gestion_ambiental/general_tablero.html', **contexto)

# ============================================================
# CAPTURA GENÉRICA DE REGISTROS (residuos, combustibles, ...)
# ============================================================
def _contexto_registro(conf, clave, endpoint):
    info = LINEAS_GENERAL[conf['linea']]
    tema = clave.rsplit('-', 1)[0]
    en_huella = tema == 'combustible'
    lineas_modulo = []
    for slug in ('produccion', 'levante'):
        otro = captura_registros.modulo('%s-%s' % (tema, slug))
        if not otro:
            continue
        lineas_modulo.append({
            'nombre': LINEAS_GENERAL[slug]['nombre'],
            'activa': slug == conf['linea'],
            'url': url_for(endpoint, clave='%s-%s' % (tema, slug)),
        })
    if en_huella:
        volver_url = url_for(
            'gestion_ambiental.huella_carbono', linea=conf['linea'])
        volver_texto = 'Huella de carbono'
        migas = _migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'], url_for('gestion_ambiental.linea_temas',
                                    linea=conf['linea'])),
            ('Capturación de datos', url_for(
                'gestion_ambiental.linea_capturacion', linea=conf['linea'])),
            ('Huella de carbono', volver_url),
            (conf['nombre'], None),
        )
    else:
        volver_url = url_for(
            'gestion_ambiental.linea_capturacion', linea=conf['linea'])
        volver_texto = 'Capturación de datos'
        migas = _migas(
            ('Módulos', url_for('gestion_ambiental.inicio')),
            (info['nombre'], url_for('gestion_ambiental.linea_temas',
                                    linea=conf['linea'])),
            ('Capturación de datos', volver_url),
            (conf['nombre'], None),
        )
    return {
        'modulo': conf,
        'modulo_clave': clave,
        'linea': info,
        'lineas_modulo': lineas_modulo,
        'opciones_galpon': captura_registros.OPCIONES_GALPON,
        'volver_url': volver_url,
        'volver_texto': volver_texto,
        'migas': migas,
    }


def _js_config(conf):
    """Campos y grupos que consume el JS de captura/histórico."""
    campos = [
        {'col': col, 'etiqueta': etiqueta, 'tipo': tipo, 'requerido': requerido}
        for grupo in conf['grupos']
        for col, etiqueta, tipo, requerido in grupo['campos']
    ]
    grupos = [
        {'titulo': grupo['titulo'], 'cols': [c[0] for c in grupo['campos']]}
        for grupo in conf['grupos']
    ]
    calculos = [{'col': col, 'etiqueta': etiqueta}
                for col, etiqueta, _ in conf['calculos']]
    componentes = []
    if conf.get('componentes'):
        for grupo in conf['grupos'][1:]:
            componentes.append({
                'titulo': grupo['titulo'],
                'campos': [{'col': c, 'etiqueta': e, 'tipo': t}
                           for c, e, t, _r in grupo['campos']],
            })
    return campos, grupos, calculos, componentes


@gestion_ambiental_bp.route('/ga/registros/<clave>')
@login_requerido
@gestion_ambiental_requerido
def captura_registro(clave):
    """Formulario de captura de un módulo genérico."""
    conf = captura_registros.modulo(clave)
    if not conf:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    hoy = date.today()
    fecha_sel = _fecha_compacta(request.args.get('fecha'))
    contexto = _contexto_registro(conf, clave, 'gestion_ambiental.captura_registro')
    campos, grupos, calculos, componentes = _js_config(conf)
    visibles = [c for c in calculos if c['col'] in conf.get('calculos_visibles', [])]
    return render_template(
        'gestion_ambiental/captura_registros.html',
        hoy=hoy.isoformat(),
        fecha_inicial=(fecha_sel or hoy).isoformat(),
        ultimos=captura_registros.ultimos(clave),
        componentes=componentes,
        campos=campos,
        grupos=grupos,
        calculos=calculos,
        calculos_visibles=visibles,
        **contexto
    )


def _graficos_historial(indicadores, desde, hasta,
                        linea='produccion', sede='vargas'):
    """Series de indicadores para el bloque inferior del histórico."""
    if not indicadores:
        return []
    try:
        tablero = construir_tablero_general(
            linea=linea, tema='agua', desde=desde, hasta=hasta,
            indicador_id=indicadores[0]['id'], indicadores=indicadores,
        )
    except Exception as error:
        print('[GESTION AMBIENTAL] Error en graficos del historico: %s' % error)
        return []

    salida = []
    for ind in indicadores:
        kpi = tablero['kpis'].get(ind['id'])
        if not kpi:
            continue
        grafico = serie_para_grafico_general(kpi, sede)
        grafico.update({
            'ultimo_txt': kpi['ultimo_txt'],
            'promedio_txt': kpi['promedio_txt'],
            'fecha_txt': kpi['fecha_txt'],
            'n': kpi['n'],
            'limite_texto': kpi['limite'],
            'estado': kpi['estado'],
        })
        salida.append(grafico)
    return salida


_RESIDUOS_CONSOLIDADO = (
    ('g_residuos_organicos', 'Orgánicos'),
    ('g_residuos_ordinarios', 'Ordinarios'),
    ('g_residuos_especiales', 'Especiales / peligrosos'),
    ('g_residuos_reciclables', 'Reciclables'),
    ('g_total_residuos', 'Total'),
)


def _grafico_residuos_consolidado(graficos):
    """Une los residuos (kg) en un solo grafico de lineas por tipo."""
    if not graficos:
        return []
    por_id = {g.get('id'): g for g in graficos if g.get('id')}
    partes = []
    for base_id, etiqueta in _RESIDUOS_CONSOLIDADO:
        g = por_id.get(base_id) or por_id.get(base_id + '_lev')
        if g:
            partes.append((etiqueta, g))
    if len(partes) < 2:
        return graficos

    fechas = []
    etiqueta_por_fecha = {}
    for _, g in partes:
        for fecha, etiqueta in zip(g.get('fechas') or [],
                                   g.get('etiquetas') or []):
            if fecha not in etiqueta_por_fecha:
                fechas.append(fecha)
                etiqueta_por_fecha[fecha] = etiqueta
    fechas.sort()
    etiquetas = [etiqueta_por_fecha[f] for f in fechas]
    indice = {f: i for i, f in enumerate(fechas)}

    series = []
    consumidos = set()
    registros = 0
    for etiqueta, g in partes:
        consumidos.add(g.get('id'))
        if not (g.get('id') or '').startswith('g_total_residuos'):
            registros += int(g.get('n') or 0)
        fechas_g = g.get('fechas') or []
        series_g = g.get('series') or []
        for s in series_g:
            valores = [None] * len(fechas)
            for fecha, valor in zip(fechas_g, s.get('valores') or []):
                idx = indice.get(fecha)
                if idx is not None:
                    valores[idx] = valor
            series.append({
                'nombre': etiqueta if len(series_g) == 1 else (
                    s.get('nombre') or etiqueta),
                'valores': valores,
                'promedio': s.get('promedio'),
                'ultimo': s.get('ultimo'),
            })

    ref = partes[-1][1]
    for _, candidato in reversed(partes):
        vals_cand = ((candidato.get('series') or [{}])[0]
                     .get('valores') or [])
        if any(v is not None for v in vals_cand):
            ref = candidato
            break
    serie_ref = (ref.get('series') or [{}])[0]
    valores_ref = serie_ref.get('valores') or []
    ultimo = next((v for v in reversed(valores_ref) if v is not None), None)
    fecha_ultimo = ''
    for fecha, valor in reversed(list(zip(
            ref.get('fechas') or [], valores_ref))):
        if valor is not None:
            fecha_ultimo = etiqueta_por_fecha.get(fecha, '')
            break
    validos = [v for v in valores_ref if v is not None]
    ultimo_txt = ('{:,.2f}'.format(ultimo) if ultimo is not None else '—')
    promedio_txt = ('{:,.2f}'.format(sum(validos) / float(len(validos)))
                    if validos else '—')

    consolidado = {
        'id': 'g_residuos_consolidado',
        'nombre': 'Residuos generados por tipo',
        'eje_x': ref.get('eje_x') or 'Fecha (año y mes)',
        'eje_y': 'Residuos generados (kg)',
        'unidad': 'kg',
        'tipo_grafico': 'line',
        'granularidad': ref.get('granularidad') or 'mes',
        'decimales': ref.get('decimales', 2),
        'decimales_etiqueta': ref.get('decimales_etiqueta'),
        'estado': 'ok',
        'criterio': 'informativo',
        'limite_min': ref.get('limite_min'),
        'limite_max': ref.get('limite_max'),
        'limite_texto': ref.get('limite_texto') or 'sin límite',
        'etiqueta_limite_min': ref.get('etiqueta_limite_min'),
        'etiqueta_limite_max': ref.get('etiqueta_limite_max'),
        'ultimo_txt': ultimo_txt,
        'promedio_txt': promedio_txt,
        'fecha_txt': fecha_ultimo or 'Sin registros',
        'n': registros,
        'etiquetas': etiquetas,
        'fechas': fechas,
        'series': series,
        'opcionales': [],
        'mostrar_valores': False,
        'dimension': None,
        'referencia_valor': None,
        'referencia_texto': None,
    }
    return [consolidado] + [
        g for g in graficos if g.get('id') not in consumidos
    ]


def _rango_historial(args):
    """Fecha desde/hasta y año/mes seleccionados para el histórico."""
    desde = _fecha_compacta(args.get('desde'))
    hasta = _fecha_compacta(args.get('hasta'))
    anio_sel = args.get('anio', type=int)
    mes_sel = args.get('mes', type=int)

    if anio_sel and 2000 <= anio_sel <= 2100:
        if mes_sel and 1 <= mes_sel <= 12:
            desde = date(anio_sel, mes_sel, 1)
            hasta = date(
                anio_sel, mes_sel,
                calendar.monthrange(anio_sel, mes_sel)[1])
        else:
            mes_sel = None
            desde = date(anio_sel, 1, 1)
            hasta = date(anio_sel, 12, 31)
    elif mes_sel and 1 <= mes_sel <= 12:
        anio_sel = date.today().year
        desde = date(anio_sel, mes_sel, 1)
        hasta = date(
            anio_sel, mes_sel,
            calendar.monthrange(anio_sel, mes_sel)[1])
    else:
        anio_sel = None
        mes_sel = None

    return desde, hasta, anio_sel, mes_sel


def _graficos_historial_por_clave(clave, conf, desde, hasta,
                                  indicador_id=None):
    """Indicadores y series que se muestran debajo de la tabla."""
    graficos_hist = []
    lab_indicadores = []
    lab_indicador_sel = None

    if clave in ('agua-insitu-produccion', 'agua-insitu-levante'):
        ids = (('prom_ph_diario', 'prom_cloro_diario', 'hierro_ptap')
               if clave == 'agua-insitu-produccion'
               else ('prom_ph_diario', 'prom_cloro_diario'))
        base = [i for i in indicadores_general(conf['linea'], 'agua')
                if i.get('id') in ids]
        base.sort(key=lambda i: ids.index(i['id']))
        graficos_hist = _graficos_historial(
            base, desde, hasta, conf['linea'], conf['sede'])
    elif clave in ('combustible-produccion', 'combustible-levante'):
        # Indicadores de combustibles de la linea, unificados aqui desde
        # que se retiraron del apartado de Indicadores.
        base = [i for i in INDICADORES_GENERAL
                if i.get('tema') == 'combustibles'
                and conf.get('sede') in i.get('sedes', ())]
        graficos_hist = _graficos_historial(
            base, desde, hasta, conf['linea'], conf['sede'])
    elif clave in ('residuos-produccion', 'residuos-levante'):
        # Indicadores de residuos de la linea, unificados en un solo
        # grafico de lineas (los kg comparten eje; el % va aparte).
        base = [i for i in INDICADORES_GENERAL
                if i.get('tema') == 'residuos'
                and conf.get('sede') in i.get('sedes', ())]
        graficos_hist = _grafico_residuos_consolidado(
            _graficos_historial(
                base, desde, hasta, conf['linea'], conf['sede']))
    elif clave in ('agua-residual-produccion', 'agua-residual-levante'):
        # Indicadores de agua residual: mismo selector que el laboratorio.
        # Se leen del catalogo de General porque ya no se listan en el
        # apartado de indicadores (allí quedaron unificados en captura).
        sede_conf = conf.get('sede')
        base = [i for i in INDICADORES_GENERAL
                if i.get('tema') == 'agua' and i.get('grupo') == 'residual'
                and sede_conf in i.get('sedes', ())]
        lab_indicadores = [
            {'id': i['id'], 'nombre': i['nombre'],
             'unidad': i.get('unidad') or ''}
            for i in base
        ]
        solicitado = (indicador_id or '').strip().lower()
        seleccionado = next((i for i in base if i['id'] == solicitado), None)
        if seleccionado is None and base:
            seleccionado = base[0]
        if seleccionado:
            lab_indicador_sel = seleccionado['id']
            graficos_hist = _graficos_historial(
                [seleccionado], desde, hasta, conf['linea'], conf['sede'])
    elif clave in ('agua-lab-produccion', 'agua-lab-levante'):
        base = [i for i in indicadores_general(conf['linea'], 'agua')
                if i.get('grupo') == 'laboratorio']
        lab_indicadores = [
            {'id': i['id'], 'nombre': i['nombre'],
             'unidad': i.get('unidad') or ''}
            for i in base
        ]
        solicitado = (indicador_id or '').strip().lower()
        seleccionado = next((i for i in base if i['id'] == solicitado), None)
        if seleccionado is None and base:
            seleccionado = next(
                (i for i in base if i['id'] == 'turbiedad'), base[0])
        if seleccionado:
            lab_indicador_sel = seleccionado['id']
            grafico = grafico_lab_exacto(
                seleccionado, desde, hasta, conf.get('sede'))
            if grafico:
                graficos_hist = [grafico]
            else:
                graficos_hist = _graficos_historial(
                    [seleccionado], desde, hasta, conf['linea'], conf['sede'])

    return graficos_hist, lab_indicadores, lab_indicador_sel


@gestion_ambiental_bp.route('/ga/registros/<clave>/historico')
@login_requerido
@gestion_ambiental_requerido
def historico_registro(clave):
    """Histórico paginado de un módulo genérico."""
    conf = captura_registros.modulo(clave)
    if not conf:
        return redirect(url_for('gestion_ambiental.inicio'), code=302)

    desde, hasta, anio_sel, mes_sel = _rango_historial(request.args)
    solo = request.args.get('solo', '1') != '0'
    pagina = request.args.get('pagina', 1, type=int) or 1

    datos = captura_registros.historico(clave, desde, hasta, solo, pagina)
    graficos_hist, lab_indicadores, lab_indicador_sel = (
        _graficos_historial_por_clave(
            clave, conf, desde, hasta, request.args.get('indicador')))
    resumen_residuos = None
    if clave in ('residuos-produccion', 'residuos-levante'):
        anio_resumen = (anio_sel or (desde.year if desde else None)
                        or (hasta.year if hasta else None)
                        or date.today().year)
        try:
            resumen_residuos = residuos_resumen.resumen_anual(
                clave, anio_resumen, desde=desde, hasta=hasta)
            if resumen_residuos:
                if anio_sel and mes_sel:
                    resumen_residuos['periodo_txt'] = '%s %d' % (
                        MESES_NOMBRES[mes_sel - 1], anio_sel)
                    resumen_residuos['es_anual'] = False
                elif anio_sel:
                    resumen_residuos['periodo_txt'] = str(anio_sel)
                    resumen_residuos['es_anual'] = True
                elif desde and hasta:
                    if (desde.month == 1 and desde.day == 1
                            and hasta.month == 12 and hasta.day == 31
                            and desde.year == hasta.year):
                        resumen_residuos['periodo_txt'] = str(desde.year)
                        resumen_residuos['es_anual'] = True
                    else:
                        resumen_residuos['periodo_txt'] = '%s - %s' % (
                            desde.strftime('%d/%m/%Y'),
                            hasta.strftime('%d/%m/%Y'))
                        resumen_residuos['es_anual'] = False
                elif desde or hasta:
                    fecha_txt = (desde or hasta).strftime('%d/%m/%Y')
                    resumen_residuos['periodo_txt'] = '%s %s' % (
                        'desde' if desde else 'hasta', fecha_txt)
                    resumen_residuos['es_anual'] = False
                else:
                    resumen_residuos['periodo_txt'] = str(anio_resumen)
                    resumen_residuos['es_anual'] = True
                if not resumen_residuos.get('es_anual'):
                    for item in resumen_residuos.get('resumen', []):
                        if item.get('label') == 'TOTAL RESIDUOS GENERADOS AL AÑO':
                            item['label'] = 'TOTAL RESIDUOS GENERADOS EN EL PERIODO'
                            break
        except Exception as error:
            print('[GESTION AMBIENTAL] Error en resumen de residuos: %s'
                  % error)

    contexto = _contexto_registro(conf, clave, 'gestion_ambiental.historico_registro')
    campos, grupos, calculos, componentes = _js_config(conf)
    anios = _anios_de_tabla(conf['tabla'], conf['fecha_col']) or [date.today().year]
    meses = [(i, nombre) for i, nombre in enumerate(MESES_NOMBRES, start=1)]
    return render_template(
        'gestion_ambiental/historico_registros.html',
        datos=datos,
        componentes=componentes,
        campos=campos,
        grupos=grupos,
        calculos=calculos,
        graficos_hist=graficos_hist,
        resumen_residuos=resumen_residuos,
        lab_indicadores=lab_indicadores,
        lab_indicador_sel=lab_indicador_sel,
        anio_sel=anio_sel,
        mes_sel=mes_sel,
        anios=anios,
        meses=meses,
        desde=desde.isoformat() if desde else '',
        hasta=hasta.isoformat() if hasta else '',
        solo=solo,
        puede_eliminar=session.get('user_rol') == 'Superadmin',
        **contexto
    )


@gestion_ambiental_bp.route('/ga/registros/<clave>/historico/graficos')
@login_requerido
@gestion_ambiental_requerido
def graficos_historial(clave):
    """Series de los indicadores del histórico, sin recargar la página."""
    conf = captura_registros.modulo(clave)
    if not conf:
        return jsonify({'status': 'error', 'msg': 'Módulo no válido.'}), 404

    desde, hasta, anio_sel, mes_sel = _rango_historial(request.args)
    graficos, lab_indicadores, lab_sel = _graficos_historial_por_clave(
        clave, conf, desde, hasta, request.args.get('indicador'))
    return jsonify({
        'status': 'ok',
        'graficos': graficos,
        'lab_indicadores': lab_indicadores,
        'lab_indicador_sel': lab_sel,
        'anio_sel': anio_sel,
        'mes_sel': mes_sel,
        'desde': desde.isoformat() if desde else '',
        'hasta': hasta.isoformat() if hasta else '',
    })


@gestion_ambiental_bp.route('/ga/api/registros/<clave>/existente')
@login_requerido
@gestion_ambiental_requerido
def api_registro_existente(clave):
    """Datos del registro de una fecha para prellenar el formulario."""
    conf = captura_registros.modulo(clave)
    fecha = _fecha_compacta(request.args.get('fecha'))
    if not conf or not fecha:
        return jsonify({'status': 'error', 'msg': 'Datos no válidos.'}), 400
    datos = captura_registros.obtener(clave, fecha)
    return jsonify(dict({'status': 'ok'}, **datos))


@gestion_ambiental_bp.route('/ga/api/registros/<clave>/preview', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_registro_preview(clave):
    """Calcula los campos derivados sin guardar (vista previa en vivo)."""
    conf = captura_registros.modulo(clave)
    if not conf:
        return jsonify({'status': 'error', 'msg': 'Módulo no válido.'}), 404
    datos = request.get_json(silent=True) or {}
    return jsonify({'status': 'ok',
                    'calculos': captura_registros.previsualizar(clave, datos)})


@gestion_ambiental_bp.route('/ga/api/registros/<clave>', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_registro_guardar(clave):
    """Guarda (crea o actualiza) el registro de una fecha."""
    conf = captura_registros.modulo(clave)
    if not conf:
        return jsonify({'status': 'error', 'msg': 'Módulo no válido.'}), 404

    datos = request.get_json(silent=True) or {}
    ok, mensaje, _extra = captura_registros.guardar(
        clave, datos,
        usuario_id=session.get('user_id'),
        usuario_nombre=session.get('user_nombre'),
    )
    if not ok:
        return jsonify({'status': 'error', 'msg': mensaje}), 400
    return jsonify({'status': 'ok', 'msg': mensaje})


@gestion_ambiental_bp.route('/ga/api/registros/<clave>/eliminar', methods=['POST'])
@login_requerido
@gestion_ambiental_requerido
def api_registro_eliminar(clave):
    """Elimina un registro del histórico. Exclusivo de Superadmin."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify({
            'status': 'error',
            'msg': 'Solo el rol Superadmin puede eliminar registros.'
        }), 403
    conf = captura_registros.modulo(clave)
    if not conf:
        return jsonify({'status': 'error', 'msg': 'Módulo no válido.'}), 404
    datos = request.get_json(silent=True) or {}
    id_registro = datos.get('id')
    ok, mensaje = captura_registros.eliminar(clave, id_registro)
    if not ok:
        return jsonify({'status': 'error', 'msg': mensaje}), 400
    return jsonify({'status': 'ok', 'msg': mensaje})
