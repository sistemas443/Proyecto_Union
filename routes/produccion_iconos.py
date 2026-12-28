"""Endpoints de los iconos personalizados de los encabezados de Produccion."""

import io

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
    'ga_captura_levante_residuos',
    'ga_captura_levante_combustible',
    'ga_captura_levante_pollinaza_traz',
    'ga_captura_levante_expedientes_ambientales',
    'ga_captura_levante_huella_carbono',
    'ga_captura_levante_control_roedores',
}

PERMITIDOS = {
    'image/png', 'image/jpeg', 'image/webp',
    'image/gif', 'image/svg+xml',
}
LIMITE_BYTES = 512 * 1024
TAMANO_THUMB = 128
LIMITE_INLINE = 16 * 1024


def _crear_thumb(data, mime):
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

    thumb, thumb_mime = _crear_thumb(data, mime)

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
