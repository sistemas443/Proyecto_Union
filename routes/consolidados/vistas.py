"""Grilla de Consolidados L+P. En Fase A ninguna vista destino existe:
todos los botones se muestran como Próximamente."""
import base64
import hashlib
import io
from traceback import format_exc
from uuid import uuid4

from flask import (Blueprint, Response, abort, jsonify, redirect,
                   render_template, request, session, url_for)
from routes.routes import login_requerido
from models.base import get_db_connection
from models.consolidados.tarjetas import (
    guardar_tarjeta,
    listar_iconos,
    listar_tarjetas,
    obtener_icono,
    quitar_icono,
)

consolidados_bp = Blueprint('consolidados', __name__)

# Orden de la grilla de Consolidados L+P (ver Excel de referencia).
# url=None -> botón deshabilitado con badge "Próximamente".
BOTONES = [
    # Fila 1
    {'titulo': 'PRIMER HUEVO (#1)', 'icono': '🥚', 'hoja': 'H2', 'endpoint': 'consolidados.primer_huevo'},
    {'titulo': 'HUEVOS SEMANAL', 'icono': '📦', 'hoja': 'H3', 'endpoint': 'consolidados.huevos_semanal'},
    {'titulo': 'KILOS SEMANAL', 'icono': '⚖️', 'hoja': 'H4', 'endpoint': 'consolidados.kilos_semanal'},
    {'titulo': '% MORTALIDAD SEMANAL', 'icono': '☠️', 'hoja': 'H10', 'endpoint': 'consolidados.mort_semanal'},
    {'titulo': 'PESO AVE', 'icono': '🐤', 'hoja': 'H6', 'endpoint': 'consolidados.peso_aves'},
    # Fila 2
    {'titulo': 'SALDO AVES', 'icono': '🐔', 'hoja': 'H8', 'endpoint': 'consolidados.saldo_aves'},
    {'titulo': '% PRODUCCIÓN', 'icono': '📈', 'hoja': 'H9', 'endpoint': 'consolidados.porc_produccion'},
    {'titulo': '% MORT. ACUMULADA', 'icono': '☠️', 'hoja': 'H11', 'endpoint': 'consolidados.mort_acumulada'},
    {'titulo': 'CANTIDAD DE AVES MUERTAS SEMANAL', 'icono': '📉', 'hoja': 'H5', 'endpoint': 'consolidados.mortalidad_semanal'},
    {'titulo': 'PESO HUEVO', 'icono': '⚪', 'hoja': 'PESO HUEVO', 'endpoint': 'consolidados.peso_huevo'},
    {'titulo': 'UNIFORMIDAD', 'icono': '🎯', 'hoja': 'Uniformidad', 'endpoint': 'consolidados.uniformidad'},
    # Fila 3
    {'titulo': 'CONVERSIÓN SEMANAL', 'icono': '🔄', 'hoja': 'H14', 'endpoint': 'consolidados.conv_semanal'},
    {'titulo': 'CONVERSIÓN ACUMULADA', 'icono': '🔁', 'hoja': 'H15', 'endpoint': 'consolidados.conv_acumulada'},
    {'titulo': 'MASA HUEVO SEMANAL', 'icono': '🧮', 'hoja': 'H16', 'endpoint': 'consolidados.masa_semanal'},
    {'titulo': 'MASA HUEVO ACUMULADA', 'icono': '🧮', 'hoja': 'H17', 'endpoint': 'consolidados.masa_acumulada'},
    {'titulo': 'PRIMERA SEMANA LEVANTE', 'icono': '🌱', 'hoja': 'H18', 'endpoint': 'consolidados.primera_semana_levante'},
    # Fila 4
    {'titulo': 'HUEVOS AVE ALOJADA', 'icono': '🥚', 'hoja': 'H12', 'endpoint': 'consolidados.huevos_ave_alojada'},
    {'titulo': 'GRAMOS AVES', 'icono': '🌾', 'hoja': 'H13', 'endpoint': 'consolidados.gramos_aves'},
    {'titulo': 'DATOS DE LEVANTE', 'icono': '📋', 'hoja': 'H19', 'endpoint': 'consolidados.datos_levante'},
    {'titulo': 'CONSUMO AGUA SEMANAL', 'icono': '💧', 'hoja': 'H7', 'endpoint': 'consolidados.consumo_agua'},
    {'titulo': '% MORTALIDAD GENERAL', 'icono': '📊', 'hoja': 'PORCENTAJE MORTALIDAD GENERAL', 'endpoint': 'consolidados.mort_general'},
    {'titulo': '% SEMANAL ROTURA DE HUEVO', 'icono': '🥚', 'hoja': '% SEMANAL ROTURA DE HUEVO', 'endpoint': 'consolidados.rotura_huevo'},
    {'titulo': '% ACUMULADOS CLASIFICACIÓN', 'icono': '🍳', 'hoja': '% ACOMULADOS CLASIFICACIÓN', 'endpoint': 'consolidados.acumulados_clasificadora'},
    {'titulo': 'EVALUACIÓN SISTEMA DIGESTIVO', 'icono': '🧬', 'hoja': 'SISTEMA DIGESTIVO', 'endpoint': 'consolidados.sistema_digestivo'},
]


def _clave_boton(boton):
    """Clave estable de la tarjeta: sufijo del endpoint."""
    endpoint = boton.get('endpoint') or ''
    return endpoint.split('.')[-1] if endpoint else 'tarjeta'


CLAVES_TARJETAS = {_clave_boton(b) for b in BOTONES}


def _titulo_original(clave):
    for boton in BOTONES:
        if _clave_boton(boton) == clave:
            return boton['titulo']
    return clave


def _crear_thumb(data, mime):
    """Miniatura de 96x96 para incrustar en el HTML (PNG)."""
    if not data or not mime:
        return None, None
    if mime == 'image/svg+xml':
        return data, mime

    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as imagen:
            imagen.seek(0)
            imagen.load()
            try:
                resample = Image.Resampling.LANCZOS
            except AttributeError:
                resample = Image.LANCZOS
            imagen.thumbnail((96, 96), resample)
            if imagen.mode not in ('RGBA', 'RGB'):
                imagen = imagen.convert('RGBA')
            salida = io.BytesIO()
            imagen.save(salida, format='PNG', optimize=True)
            return salida.getvalue(), 'image/png'
    except Exception as e:
        print(f"[CONSOLIDADOS TARJETAS] No se pudo crear la miniatura: {e}")
        return data, mime


def _data_uri(data, mime):
    if not data or not mime:
        return ''
    return 'data:{};base64,{}'.format(
        mime, base64.b64encode(bytes(data)).decode('ascii')
    )


def _icono_item(clave, icono):
    """Devuelve (data_uri, url_fallback) para la tarjeta."""
    if not icono:
        return '', ''

    data = icono.get('icono_thumb') or icono.get('icono_data')
    mime = icono.get('icono_thumb_mime') or icono.get('icono_mime')
    if not data:
        return '', ''

    data = bytes(data)
    if mime and len(data) <= 48 * 1024:
        return _data_uri(data, mime), ''

    actualizado = icono.get('actualizado_en')
    version = int(actualizado.timestamp()) if actualizado else 0
    return '', url_for('consolidados.icono_tarjeta', clave=clave, v=version)


@consolidados_bp.route('/consolidados')
@login_requerido
def vista_consolidados():
    """Muestra la grilla de botones de Consolidados L+P."""
    overrides = listar_tarjetas()
    iconos = listar_iconos()

    botones = []
    for boton in BOTONES:
        item = dict(boton)
        clave = _clave_boton(boton)
        item['clave'] = clave
        item['titulo_original'] = boton['titulo']
        custom = overrides.get(clave) or {}
        if custom.get('titulo'):
            item['titulo'] = custom['titulo']

        if clave == 'sistema_digestivo':
            # Icono fijo solicitado para el modulo digestivo.
            inline, fallback = '', url_for(
                'static', filename='img/digestivo/gallina_digestivo.png')
        else:
            inline, fallback = _icono_item(clave, iconos.get(clave))
        item['icono_inline'] = inline
        item['icono_url'] = fallback
        botones.append(item)

    return render_template('consolidados/index.html', botones=botones)


@consolidados_bp.route('/consolidados/tarjeta/<clave>/icono')
@login_requerido
def icono_tarjeta(clave):
    """Sirve el icono personalizado guardado en la base."""
    icono = obtener_icono(clave)
    data = (icono or {}).get('icono_thumb') or (icono or {}).get('icono_data')
    if not data:
        abort(404)

    mime = ((icono or {}).get('icono_thumb_mime') or
            (icono or {}).get('icono_mime') or 'application/octet-stream')
    headers = {
        'Cache-Control': 'public, max-age=86400',
        'X-Content-Type-Options': 'nosniff',
    }
    if mime == 'image/svg+xml':
        headers['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'"
    return Response(bytes(data), mimetype=mime, headers=headers)


@consolidados_bp.route('/consolidados/tarjeta/<clave>', methods=['POST'])
@login_requerido
def editar_tarjeta(clave):
    """Guarda el título y/o el icono de una tarjeta (solo Superadmin)."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify(ok=False, error='Solo Superadmin puede editar las tarjetas.'), 403
    if clave not in CLAVES_TARJETAS:
        return jsonify(ok=False, error='Tarjeta no válida'), 404

    titulo = (request.form.get('titulo') or '').strip()[:120] or None
    archivo = request.files.get('icono')
    data = mime = nombre = None

    if archivo and archivo.filename:
        data = archivo.read()
        if len(data) > 512 * 1024:
            return jsonify(ok=False, error='El icono no puede superar 512 KB'), 400

        mime = (archivo.mimetype or '').lower()
        permitidos = {
            'image/png', 'image/jpeg', 'image/webp',
            'image/gif', 'image/svg+xml',
        }
        if mime not in permitidos:
            return jsonify(ok=False, error='Formato de imagen no permitido'), 400

        if mime == 'image/svg+xml':
            inicio = data[:2000].decode('utf-8', 'ignore').lower()
            if '<svg' not in inicio:
                return jsonify(ok=False, error='El SVG no es válido'), 400

        nombre = archivo.filename[:160]

    thumb = thumb_mime = None
    if data:
        thumb, thumb_mime = _crear_thumb(data, mime)

    try:
        guardar_tarjeta(
            clave, titulo, data, mime, nombre, thumb, thumb_mime,
            session.get('user_id')
        )
    except Exception as e:
        print(f"[CONSOLIDADOS TARJETAS] No se pudo guardar {clave}: {e}")
        return jsonify(ok=False, error='No se pudo guardar la tarjeta'), 500

    icono = obtener_icono(clave)
    inline, fallback = _icono_item(clave, icono)
    return jsonify(
        ok=True,
        titulo=titulo or _titulo_original(clave),
        icono_inline=inline,
        icono_url=fallback,
    )


@consolidados_bp.route('/consolidados/tarjeta/<clave>/quitar-icono', methods=['POST'])
@login_requerido
def quitar_icono_tarjeta(clave):
    """Quita el icono personalizado y deja el emoji original."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify(ok=False, error='Solo Superadmin puede editar las tarjetas.'), 403
    if clave not in CLAVES_TARJETAS:
        return jsonify(ok=False, error='Tarjeta no válida'), 404

    try:
        quitar_icono(clave)
    except Exception as e:
        print(f"[CONSOLIDADOS TARJETAS] No se pudo quitar el icono {clave}: {e}")
        return jsonify(ok=False, error='No se pudo quitar el icono'), 500

    actual = listar_tarjetas().get(clave) or {}
    return jsonify(
        ok=True,
        icono_inline='',
        icono_url='',
        titulo=actual.get('titulo') or _titulo_original(clave),
    )


@consolidados_bp.route('/api/consolidados/version')
@login_requerido
def consolidados_version():
    """Devuelve un hash del estado actual de las tablas que alimentan consolidados.

    El frontend lo consulta cada 30s; si el hash cambia, actualiza la matriz
    en sitio sin recargar la pagina.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT
                (SELECT COALESCE(MAX(fecha)::text, '') FROM auditoria_cambios
                 WHERE tabla IN ('bd_vargas', 'data_diario', 'semanal_levante',
                                 'primera_semana', 'cabecera_lotes',
                                 'clasificacion_produccion')),
                (SELECT COUNT(*)::text || ':' || COALESCE(MAX(fecha_fin_sem)::text, '') FROM bd_vargas),
                (SELECT COUNT(*)::text || ':' || COALESCE(MAX(fecha_dia)::text, '') FROM data_diario),
                (SELECT COUNT(*)::text FROM semanal_levante),
                (SELECT COUNT(*)::text FROM primera_semana_activa),
                (SELECT COUNT(*)::text FROM cabecera_lotes),
                (SELECT COUNT(*)::text FROM clasificacion_produccion)
        """)
        estado = '|'.join(str(x) for x in cur.fetchone())
        version = hashlib.md5(estado.encode('utf-8')).hexdigest()
        return jsonify({'version': version})
    except Exception as e:
        print(f"[CONSOLIDADOS VERSION] {e}")
        return jsonify({'version': 'error'})
    finally:
        cur.close()
        conn.close()


@consolidados_bp.route('/consolidados/primer-huevo')
@login_requerido
def primer_huevo():
    """Renderiza la vista Primer Huevo con indicadores y matriz por dia."""
    from models.consolidados import services as consolidados_services
    from models.consolidados.primer_huevo_grafico import get_series_primer_huevo

    matriz = consolidados_services.get_matriz_primer_huevo()
    grafico = get_series_primer_huevo(matriz)

    # Metadatos de los lotes para el selector compartido de graficos
    panel_lotes = []
    try:
        from models.lotes.clasificacion import fetch_clasificacion_lotes
        info = fetch_clasificacion_lotes()
    except Exception:
        info = {}

    for lote in (matriz.get('lotes') or []):
        datos = info.get(lote) or {}
        fecha = datos.get('fecha_recepcion')
        panel_lotes.append({
            'nombre': lote,
            'estado': datos.get('estado') or 'ACTIVO',
            'variedad': datos.get('variedad') or '',
            'marca': datos.get('marca_galpon') or '',
            'fecha': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
        })

    # Variedad y marca del galpón en el tooltip de cada serie
    for serie in grafico:
        datos = info.get(serie.get('lote')) or {}
        serie['variedad'] = datos.get('variedad') or ''
        serie['marca'] = datos.get('marca_galpon') or ''

    return render_template(
        'consolidados/primer_huevo.html',
        matriz=matriz,
        grafico=grafico,
        panel_lotes=panel_lotes,
    )


@consolidados_bp.route('/consolidados/huevos-semanal')
@login_requerido
def huevos_semanal():
    """Renderiza la matriz de huevos semanales por lote."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_huevos_semanal_detalle()
    return render_template('consolidados/huevos_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/kilos-semanal')
@login_requerido
def kilos_semanal():
    """Renderiza la matriz de kilos semanales por lote."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_kilos_semanal_detalle()
    return render_template('consolidados/kilos_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/mortalidad-semanal')
@login_requerido
def mortalidad_semanal():
    """Renderiza la matriz de mortalidad semanal por lote."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_mortalidad_semanal_detalle()
    return render_template('consolidados/mortalidad_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/peso-aves')
@login_requerido
def peso_aves():
    """Renderiza la matriz de peso de aves con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_peso_aves_detalle()
    return render_template('consolidados/peso_aves.html', datos=datos)


@consolidados_bp.route('/consolidados/consumo-agua')
@login_requerido
def consumo_agua():
    """Renderiza la matriz de consumo de agua con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_consumo_agua_detalle()
    return render_template('consolidados/consumo_agua.html', datos=datos)


@consolidados_bp.route('/consolidados/saldo-aves')
@login_requerido
def saldo_aves():
    """Renderiza la matriz de saldo de aves por lote."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_saldo_aves_detalle()
    return render_template('consolidados/saldo_aves.html', datos=datos)


@consolidados_bp.route('/consolidados/porc-produccion')
@login_requerido
def porc_produccion():
    """Renderiza la matriz de % produccion con PROM geometrico y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_porc_produccion_detalle()
    return render_template('consolidados/porc_produccion.html', datos=datos)


@consolidados_bp.route('/consolidados/mort-acumulada')
@login_requerido
def mort_acumulada():
    """Renderiza la matriz de % mortalidad acumulada con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_mort_acumulada_detalle()
    return render_template('consolidados/mort_acumulada.html', datos=datos)


@consolidados_bp.route('/consolidados/mort-semanal')
@login_requerido
def mort_semanal():
    """Renderiza la matriz de % mortalidad semanal con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_mort_semanal_detalle()
    return render_template('consolidados/mort_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/mort-general')
@login_requerido
def mort_general():
    """Renderiza la serie semanal de % mortalidad general (todas las aves)."""
    from models.consolidados import services as consolidados_services
    anio = request.args.get('anio', type=int)
    datos = consolidados_services.get_mort_general_detalle(anio=anio)
    return render_template('consolidados/mort_general.html', datos=datos)


@consolidados_bp.route('/consolidados/huevos-ave-alojada')
@login_requerido
def huevos_ave_alojada():
    """Renderiza la matriz de huevos ave alojada con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_haa_detalle()
    return render_template('consolidados/haa.html', datos=datos)


@consolidados_bp.route('/consolidados/gramos-aves')
@login_requerido
def gramos_aves():
    """Renderiza la matriz de gramos/ave/dia con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_gramos_aves_detalle()
    return render_template('consolidados/gramos_aves.html', datos=datos)


@consolidados_bp.route('/consolidados/peso-huevo')
@login_requerido
def peso_huevo():
    """Renderiza la matriz de peso de huevo con PROM (sin TABLA)."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_peso_huevo_detalle()
    return render_template('consolidados/peso_huevo.html', datos=datos)


@consolidados_bp.route('/consolidados/uniformidad')
@login_requerido
def uniformidad():
    """Renderiza la matriz de % uniformidad con PROM (sin TABLA)."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_uniformidad_detalle()
    return render_template('consolidados/uniformidad.html', datos=datos)


@consolidados_bp.route('/consolidados/rotura-huevo')
@login_requerido
def rotura_huevo():
    """Clasificación semanal por lote con 12 columnas (hoja del Excel)."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_rotura_huevo_detalle()
    datos['grafico'] = consolidados_services.matriz_grafico_clasificacion(datos)
    return render_template('consolidados/rotura_huevo.html', datos=datos)


@consolidados_bp.route('/consolidados/acumulados-clasificadora')
@login_requerido
def acumulados_clasificadora():
    """Renderiza la matriz acumulada con 12 columnas por lote (como el Excel)."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_acumulados_clasificadora_detalle()
    datos['grafico'] = consolidados_services.matriz_grafico_clasificacion(datos)
    return render_template('consolidados/acumulados_clasificadora.html', datos=datos)


@consolidados_bp.route('/consolidados/sistema-digestivo')
@login_requerido
def sistema_digestivo():
    """Subdivision de acceso a las vistas independientes de Semana 6 y 12."""
    semana = request.args.get('semana', type=int)
    if semana == 12:
        return redirect(url_for('consolidados.sistema_digestivo_semana12'))
    if semana == 6:
        return redirect(url_for('consolidados.sistema_digestivo_semana6'))
    return render_template('consolidados/sistema_digestivo_inicio.html')


def _render_sistema_digestivo(semana):
    from models.consolidados import digestivo
    datos = digestivo.get_digestivo_semana(semana)
    return render_template('consolidados/sistema_digestivo.html', datos=datos)


@consolidados_bp.route('/consolidados/sistema-digestivo/semana-6')
@login_requerido
def sistema_digestivo_semana6():
    """Vista independiente de Evaluacion del Sistema Digestivo, Semana 6."""
    return _render_sistema_digestivo(6)


@consolidados_bp.route('/consolidados/sistema-digestivo/semana-12')
@login_requerido
def sistema_digestivo_semana12():
    """Vista independiente de Evaluacion del Sistema Digestivo, Semana 12."""
    return _render_sistema_digestivo(12)


@consolidados_bp.route('/api/consolidados/sistema-digestivo')
@login_requerido
def api_sistema_digestivo():
    """Datos de una semana para la vista consolidada de sistema digestivo."""
    from models.consolidados import digestivo
    semana = request.args.get('semana', type=int) or 6
    if semana not in digestivo.SEMANAS:
        return jsonify({'status': 'error', 'msg': 'Semana no valida.'}), 400
    try:
        datos = digestivo.get_digestivo_semana(semana)
    except Exception:
        ref = uuid4().hex[:8]
        print(f'[CONSOLIDADOS DIGESTIVO API] ref={ref} {format_exc()}')
        return jsonify({
            'status': 'error',
            'msg': f'Error interno al procesar la solicitud (ref: {ref})',
        }), 500
    return jsonify({'status': 'ok', **datos})


@consolidados_bp.route('/consolidados/conv-semanal')
@login_requerido
def conv_semanal():
    """Renderiza la matriz de conversion semanal con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_conv_semanal_detalle()
    return render_template('consolidados/conv_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/conv-acumulada')
@login_requerido
def conv_acumulada():
    """Renderiza la matriz de conversion acumulada con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_conv_acumulada_detalle()
    return render_template('consolidados/conv_acumulada.html', datos=datos)


@consolidados_bp.route('/consolidados/masa-semanal')
@login_requerido
def masa_semanal():
    """Renderiza la matriz de masa de huevo semanal con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_masa_semanal_detalle()
    return render_template('consolidados/masa_semanal.html', datos=datos)


@consolidados_bp.route('/consolidados/masa-acumulada')
@login_requerido
def masa_acumulada():
    """Renderiza la matriz de masa de huevo acumulada con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_masa_acumulada_detalle()
    return render_template('consolidados/masa_acumulada.html', datos=datos)


@consolidados_bp.route('/consolidados/primera-semana-levante')
@login_requerido
def primera_semana_levante():
    """Renderiza la matriz Dia x Lote de peso corporal con PROM y TABLA."""
    from models.consolidados import services as consolidados_services
    datos = consolidados_services.get_primera_semana_levante_detalle()
    return render_template('consolidados/primera_semana_levante.html', datos=datos)


@consolidados_bp.route('/consolidados/datos-levante')
@login_requerido
def datos_levante():
    """Renderiza Datos de Levante con matrices por variable y consumo.

    Acepta ?variables=grad,peso para elegir las secciones de la serie semanal.
    Acepta ?lotes=69-10,70-12 para la matriz de consumo (por compatibilidad).
    """
    from models.consolidados import services as consolidados_services
    param_variables = request.args.get('variables')
    if param_variables is None:
        variables = None
    else:
        variables = [v.strip() for v in param_variables.split(',') if v.strip()]

    param_lotes = request.args.get('lotes', '')
    lotes = [l.strip() for l in param_lotes.split(',') if l.strip()]

    datos = consolidados_services.get_datos_levante(
        variables_param=variables, lotes_param=lotes or None
    )
    return render_template('consolidados/datos_levante.html', datos=datos)
