"""Endpoints de los iconos personalizados de los encabezados de Produccion."""

import io
from collections import deque

from flask import Blueprint, Response, abort, jsonify, request, session

from models.produccion_iconos import (
    guardar_icono,
    obtener_icono,
    quitar_icono,
)
from routes.routes import login_requerido

produccion_iconos_bp = Blueprint('produccion_iconos', __name__)

# Encabezados de Produccion que admiten icono personalizado.
CLAVES = {
    'lotes',
    'primera_semana',
    'semanal_levante',
    'diario',
    'semanal',
    'clasificacion',
    'grafico_primera_semana',
    'grafico_semanal_levante',
    'grafico_general',
    'grafico_conversion',
    'necropsias',
    'necropsia_nueva',
    'necropsias_catalogos',
    'necropsias_resumen',
    'necropsias_indicadores',
    # Tarjetas de Procedimientos Lotes
    'procedimientos_mortalidad',
    'procedimientos_digestivo_s6',
    'procedimientos_digestivo_s12',
    'procedimientos_luxometria',
    'procedimientos_histopatologias',
    'procedimientos_hisopados',
    # Tarjetas del hub de Indicadores de necropsias
    'necropsias_ind_condiciones',
    'necropsias_ind_lesiones',
    'necropsias_ind_causa_muerte',
    # Pestañas del registro de clasificación de huevo (Etapa 1)
    'clasif_principal',
    'clasif_pre',
    'clasif_post',
    'clasif_maquina',
    'clasif_fisico',
    'clasif_historial',
    # Tarjetas de Capturación de datos de Gestión Ambiental
    'ga_captura_produccion_agua_consumo',
    'ga_captura_produccion_agua_lab',
    'ga_captura_produccion_agua_insitu',
    'ga_captura_produccion_agua_residual',
    'ga_captura_produccion_abono_lab',
    'ga_captura_produccion_residuos',
    'ga_captura_produccion_combustible',
    'ga_captura_produccion_energia',
    'ga_captura_produccion_gallinaza',
    'ga_captura_produccion_mortalidad_indicador',
    'ga_captura_produccion_gallinaza_ave',
    'ga_captura_produccion_expedientes_ambientales',
    'ga_captura_produccion_huella_carbono',
    'ga_captura_produccion_control_roedores',
    'ga_captura_levante_agua_consumo',
    'ga_captura_levante_agua_lab',
    'ga_captura_levante_agua_insitu',
    'ga_captura_levante_agua_residual',
    'ga_captura_levante_pollinaza_lab',
    'ga_captura_levante_mortalidad_indicador',
    'ga_captura_levante_residuos',
    'ga_captura_levante_combustible',
    'ga_captura_levante_pollinaza_traz',
    'ga_captura_levante_expedientes_ambientales',
    'ga_captura_levante_huella_carbono',
    'ga_captura_levante_control_roedores',
    # Tarjetas de Expedientes ambientales (Producción)
    'ga_expedientes_produccion_licencias_construccion',
    'ga_expedientes_produccion_archivos_planeacion',
    'ga_expedientes_produccion_olor',
    'ga_expedientes_produccion_uso_suelos',
    'ga_expedientes_produccion_vertimientos',
    'ga_expedientes_produccion_otros',
    # Tarjetas de Expedientes ambientales (Levante)
    'ga_expedientes_levante_licencias_construccion',
    'ga_expedientes_levante_archivos_planeacion',
    'ga_expedientes_levante_olor',
    'ga_expedientes_levante_uso_suelos',
    'ga_expedientes_levante_vertimientos',
    'ga_expedientes_levante_otros',
    # Tarjetas del hub principal de Gestión Ambiental (/ga)
    'ga_hub_general',
    'ga_hub_produccion',
    'ga_hub_levante',
    # Tarjeta Capturación de datos en portada de cada línea
    'ga_linea_produccion_capturacion',
    'ga_linea_levante_capturacion',
}

PERMITIDOS = {
    'image/png', 'image/jpeg', 'image/webp',
    'image/gif', 'image/svg+xml',
}
LIMITE_BYTES = 512 * 1024
TAMANO_THUMB = 128
LIMITE_INLINE = 64 * 1024


def _quitar_fondo_uniforme(imagen, tolerancia=42):
    """Hace transparente el fondo solido conectado a los bordes.

    Solo elimina el fondo continuo que llega hasta el borde de la imagen; los
    blancos interiores (por ejemplo el cuerpo de un ave o el brillo de un
    objeto) se conservan. Si la imagen ya trae transparencia o el borde no es
    de un color uniforme, se devuelve sin cambios.
    """
    rgba = imagen.convert('RGBA')
    ancho, alto = rgba.size
    if ancho < 4 or alto < 4:
        return rgba
    if rgba.split()[3].getextrema()[0] < 250:
        return rgba

    pix = rgba.load()
    borde = []
    for x in range(ancho):
        borde.append(pix[x, 0])
        borde.append(pix[x, alto - 1])
    for y in range(1, alto - 1):
        borde.append(pix[0, y])
        borde.append(pix[ancho - 1, y])

    # Color dominante del borde agrupado en bloques para tolerar ruido JPEG.
    cubos = {}
    for r, g, b, _ in borde:
        cubo = (r // 16, g // 16, b // 16)
        cubos[cubo] = cubos.get(cubo, 0) + 1
    cubo_bg, veces = max(cubos.items(), key=lambda kv: kv[1])
    if veces < len(borde) * 0.55:
        return rgba

    cercanos = [
        p for p in borde
        if (p[0] // 16, p[1] // 16, p[2] // 16) == cubo_bg
    ]
    bgr = sum(p[0] for p in cercanos) // len(cercanos)
    bgg = sum(p[1] for p in cercanos) // len(cercanos)
    bgb = sum(p[2] for p in cercanos) // len(cercanos)

    def es_fondo(r, g, b):
        return (abs(r - bgr) <= tolerancia and
                abs(g - bgg) <= tolerancia and
                abs(b - bgb) <= tolerancia)

    visitado = bytearray(ancho * alto)
    cola = deque()

    def intentar(x, y):
        indice = y * ancho + x
        if visitado[indice]:
            return
        visitado[indice] = 1
        r, g, b, _ = pix[x, y]
        if es_fondo(r, g, b):
            cola.append((x, y))

    for x in range(ancho):
        intentar(x, 0)
        intentar(x, alto - 1)
    for y in range(1, alto - 1):
        intentar(0, y)
        intentar(ancho - 1, y)

    while cola:
        x, y = cola.popleft()
        r, g, b, _ = pix[x, y]
        pix[x, y] = (r, g, b, 0)
        if x > 0:
            intentar(x - 1, y)
        if x < ancho - 1:
            intentar(x + 1, y)
        if y > 0:
            intentar(x, y - 1)
        if y < alto - 1:
            intentar(x, y + 1)

    return rgba


def _crear_thumb(data, mime, quitar_fondo=False):
    """Miniatura cuadrada para incrustar en el HTML."""
    if not data or not mime:
        return None, None
    if mime == 'image/svg+xml':
        return data, mime

    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(data)) as imagen:
            imagen.seek(0)
            imagen.load()
            imagen = ImageOps.exif_transpose(imagen)
            try:
                resample = Image.Resampling.LANCZOS
            except AttributeError:
                resample = Image.LANCZOS
            if imagen.mode != 'RGBA':
                imagen = imagen.convert('RGBA')
            if quitar_fondo:
                # Se analiza a un tamano manejable y luego se recorta.
                imagen.thumbnail((512, 512), resample)
                imagen = _quitar_fondo_uniforme(imagen)
            # Recorta el margen transparente: el dibujo debe llenar el icono.
            caja = imagen.split()[3].getbbox()
            if caja and caja != (0, 0, *imagen.size):
                margen = max(2, int(max(imagen.size) * 0.015))
                imagen = imagen.crop((
                    max(0, caja[0] - margen),
                    max(0, caja[1] - margen),
                    min(imagen.size[0], caja[2] + margen),
                    min(imagen.size[1], caja[3] + margen),
                ))
            imagen.thumbnail((TAMANO_THUMB, TAMANO_THUMB), resample)
            salida = io.BytesIO()
            imagen.save(salida, format='PNG', optimize=True)
            return salida.getvalue(), 'image/png'
    except Exception as e:
        print(f"[PRODUCCION ICONOS] No se pudo crear la miniatura: {e}")
        return data, mime


def _src_icono(clave, icono):
    """Data URI de la miniatura o URL con cache si es muy grande."""
    data = (icono or {}).get('icono_thumb') or (icono or {}).get('icono_data')
    mime = (icono or {}).get('icono_thumb_mime') or (icono or {}).get('icono_mime')
    if not data or not mime:
        return ''

    data = bytes(data)
    if len(data) <= LIMITE_INLINE:
        import base64

        return 'data:{};base64,{}'.format(
            mime, base64.b64encode(data).decode('ascii')
        )

    from flask import url_for

    actualizado = (icono or {}).get('actualizado_en')
    version = int(actualizado.timestamp()) if actualizado else 0
    return url_for('produccion_iconos.icono_ver', clave=clave, v=version)


@produccion_iconos_bp.route('/produccion/icono/<clave>/ver')
@login_requerido
def icono_ver(clave):
    """Sirve el icono guardado (respaldo cuando no conviene incrustarlo)."""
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


@produccion_iconos_bp.route('/produccion/icono/<clave>', methods=['POST'])
@login_requerido
def guardar(clave):
    """Guarda o reemplaza el icono de un encabezado (solo Superadmin)."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify(ok=False, error='Solo Superadmin puede editar los iconos.'), 403
    if clave not in CLAVES:
        return jsonify(ok=False, error='Opcion no valida'), 404

    archivo = request.files.get('icono')
    if not archivo or not archivo.filename:
        return jsonify(ok=False, error='Selecciona una imagen'), 400

    data = archivo.read()
    if len(data) > LIMITE_BYTES:
        return jsonify(ok=False, error='El icono no puede superar 512 KB'), 400

    mime = (archivo.mimetype or '').lower()
    if mime not in PERMITIDOS:
        return jsonify(ok=False, error='Formato de imagen no permitido'), 400

    if mime == 'image/svg+xml':
        inicio = data[:2000].decode('utf-8', 'ignore').lower()
        if '<svg' not in inicio:
            return jsonify(ok=False, error='El SVG no es valido'), 400

    # A las tarjetas de Gestion Ambiental se les quita el fondo solido de la
    # imagen para que el icono se integre con el recuadro de la tarjeta.
    thumb, thumb_mime = _crear_thumb(
        data, mime,
        quitar_fondo=clave.startswith(('ga_captura_', 'ga_expedientes_', 'ga_hub_', 'ga_linea_')))

    try:
        guardar_icono(
            clave, data, mime, archivo.filename[:160],
            thumb, thumb_mime, session.get('user_id')
        )
    except Exception as e:
        print(f"[PRODUCCION ICONOS] No se pudo guardar {clave}: {e}")
        return jsonify(ok=False, error='No se pudo guardar el icono'), 500

    icono = obtener_icono(clave)
    return jsonify(ok=True, icono=_src_icono(clave, icono))


@produccion_iconos_bp.route('/produccion/icono/<clave>/quitar', methods=['POST'])
@login_requerido
def quitar(clave):
    """Quita el icono personalizado y deja el icono del codigo."""
    if session.get('user_rol') != 'Superadmin':
        return jsonify(ok=False, error='Solo Superadmin puede editar los iconos.'), 403
    if clave not in CLAVES:
        return jsonify(ok=False, error='Opcion no valida'), 404

    try:
        quitar_icono(clave)
    except Exception as e:
        print(f"[PRODUCCION ICONOS] No se pudo quitar {clave}: {e}")
        return jsonify(ok=False, error='No se pudo quitar el icono'), 500

    return jsonify(ok=True)
