# models/hisopados/services.py
"""Reglas de negocio, validacion y consolidado de hisopados de superficies."""
import re
from collections import defaultdict
from datetime import date

from models.base import get_db_connection
from models.hisopados import fotos as fotos_archivo
from models.hisopados import model
from models.hisopados.schemas import (
    AGRUPACIONES, DETECCIONES, ErrorValidacion, INDICADORES,
    MAX_FOTOS_POR_MUESTRA, SEDES, ZONAS,
)

PATRON_FECHA = re.compile(r'^\d{4}-\d{2}-\d{2}$')

_CAMPOS_MUESTRA_FORM = (
    'lugar', 'punto',
    'salmonella_deteccion', 'salmonella_recuento',
    'escherichia_deteccion', 'escherichia_recuento',
    'coliformes_deteccion', 'coliformes_recuento',
    'pseudomonas_deteccion', 'pseudomonas_cultivo',
    'mohos_deteccion', 'mohos_recuento', 'hongos', 'observaciones',
)

_RESULTADOS_DETECCION = (
    ('salmonella', 'Salmonella', 'salmonella_deteccion', 'salmonella_recuento', 'sal_pos', 'sal_neg'),
    ('escherichia', 'Escherichia coli', 'escherichia_deteccion', 'escherichia_recuento', 'esc_pos', 'esc_neg'),
    ('coliformes', 'Coliformes', 'coliformes_deteccion', 'coliformes_recuento', 'col_pos', 'col_neg'),
    ('pseudomonas', 'Pseudomonas', 'pseudomonas_deteccion', None, 'pse_pos', 'pse_neg'),
    ('mohos', 'Mohos y levaduras', 'mohos_deteccion', 'mohos_recuento', 'moh_pos', 'moh_neg'),
    ('hongos', 'Hongos', 'hongos', None, 'hon_pos', 'hon_neg'),
)

# Variables del consolidado y como se reporta cada una en el laboratorio.
VARIABLES_CONSOLIDADO = (
    {
        'clave': 'salmonella',
        'etiqueta': 'Salmonella',
        'deteccion': 'salmonella_deteccion',
        'recuento': 'salmonella_recuento',
        'positivo_label': 'Positivo / Se aisló',
        'negativo_label': 'Negativo / No se aisló',
        'positivo_resumen': 'positivas',
        'negativo_resumen': 'negativas',
        'alias_observacion': ('salmonella',),
    },
    {
        'clave': 'escherichia',
        'etiqueta': 'Escherichia coli',
        'deteccion': 'escherichia_deteccion',
        'recuento': 'escherichia_recuento',
        'positivo_label': 'Positivo / Se aisló',
        'negativo_label': 'Negativo / No se aisló',
        'positivo_resumen': 'positivas',
        'negativo_resumen': 'negativas',
        'alias_observacion': ('escherichia', 'e. coli', 'e.coli'),
    },
    {
        'clave': 'coliformes',
        'etiqueta': 'Coliformes',
        'deteccion': 'coliformes_deteccion',
        'recuento': 'coliformes_recuento',
        'positivo_label': 'Positivo / Se aisló',
        'negativo_label': 'Negativo / No se aisló',
        'positivo_resumen': 'positivas',
        'negativo_resumen': 'negativas',
        'alias_observacion': ('coliformes',),
    },
    {
        'clave': 'pseudomonas',
        'etiqueta': 'Pseudomonas',
        'deteccion': 'pseudomonas_deteccion',
        'cultivo': 'pseudomonas_cultivo',
        'positivo_label': 'Se aisló',
        'negativo_label': 'No se aisló',
        'positivo_resumen': 'positivas',
        'negativo_resumen': 'negativas',
        'alias_observacion': ('pseudomonas',),
    },
    {
        'clave': 'mohos',
        'etiqueta': 'Mohos y levaduras',
        'deteccion': 'mohos_deteccion',
        'recuento': 'mohos_recuento',
        'positivo_label': 'Positivo / Se aisló',
        'negativo_label': 'Negativo / No se aisló',
        'positivo_resumen': 'positivas',
        'negativo_resumen': 'negativas',
        'alias_observacion': ('mohos',),
    },
    {
        'clave': 'hongos',
        'etiqueta': 'Hongos',
        'texto': 'hongos',
        'positivo_label': 'Con hongos',
        'negativo_label': 'No se aisló',
        'positivo_resumen': 'con hongos',
        'negativo_resumen': 'no se aisló',
        'alias_observacion': ('hongos',),
    },
)

_ALIAS_OBSERVACION_TODOS = tuple(
    alias
    for _meta in VARIABLES_CONSOLIDADO
    for alias in _meta.get('alias_observacion', ())
)


def _limpiar_texto(valor):
    texto = str(valor if valor is not None else '')
    texto = texto.replace('\r\n', '\n').replace('\r', '\n')
    texto = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', texto)
    return texto.strip()


def _texto(valor, maximo, etiqueta, campo=None, obligatorio=False):
    texto = _limpiar_texto(valor)
    if obligatorio and not texto:
        raise ErrorValidacion(f'{etiqueta} es obligatorio.', campo or etiqueta.lower())
    if len(texto) > maximo:
        raise ErrorValidacion(
            f'{etiqueta} no puede superar {maximo} caracteres.', campo or etiqueta.lower())
    return texto or None


def _fecha(valor):
    texto = _limpiar_texto(valor)
    if not texto or not PATRON_FECHA.match(texto):
        raise ErrorValidacion('La fecha del reporte no es válida.', 'fecha')
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ErrorValidacion('La fecha del reporte no es válida.', 'fecha')


def _entero_positivo(valor, mensaje, campo):
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ErrorValidacion(mensaje, campo)
    if numero <= 0:
        raise ErrorValidacion(mensaje, campo)
    return numero


def _recuento(valor, etiqueta, campo):
    texto = _limpiar_texto(valor)
    if not texto:
        return None
    texto = texto.replace(' ', '')
    if not re.match(r'^\d+$', texto):
        raise ErrorValidacion(
            f'{etiqueta} debe ser un número entero mayor o igual a 0.', campo)
    return int(texto)


def _deteccion(valor, etiqueta, campo):
    texto = _limpiar_texto(valor)
    if not texto:
        return None
    if texto not in DETECCIONES:
        raise ErrorValidacion(
            f'{etiqueta} debe ser "Se aisló" o "No se aisló".', campo)
    return texto


def _zona_etiqueta(zona):
    return (ZONAS.get(zona or '') or {}).get('etiqueta', zona or '—')


def _sede_etiqueta(sede):
    if not sede:
        return '—'
    return SEDES.get(sede, sede)


def etiqueta_zona(zona):
    return _zona_etiqueta(zona)


def etiqueta_sede(sede):
    return _sede_etiqueta(sede)


def _resumen_deteccion(pos, neg, total):
    pos = int(pos or 0)
    neg = int(neg or 0)
    total = int(total or 0)
    sin_dato = max(0, total - pos - neg)
    if pos > 0:
        return {
            'clase': 'bad',
            'texto': f'{pos}/{total} Se aisló',
            'pos': pos, 'neg': neg, 'sin_dato': sin_dato,
        }
    if total > 0 and neg >= total:
        return {
            'clase': 'ok',
            'texto': 'No se aisló',
            'pos': pos, 'neg': neg, 'sin_dato': sin_dato,
        }
    if neg > 0:
        return {
            'clase': 'neutral',
            'texto': f'{neg}/{total} No se aisló',
            'pos': pos, 'neg': neg, 'sin_dato': sin_dato,
        }
    return {
        'clase': 'neutral',
        'texto': 'Sin dato',
        'pos': pos, 'neg': neg, 'sin_dato': sin_dato,
    }


def _resumen_detecciones_filas(filas):
    total = len(filas)
    salida = {}
    for clave, etiqueta, campo_det, campo_rec, _pk, _nk in _RESULTADOS_DETECCION:
        pos = neg = 0
        for fila in filas:
            estado = _positivo_fila(fila, clave)
            if estado is True:
                pos += 1
            elif estado is False:
                neg += 1
        resumen = _resumen_deteccion(pos, neg, total)
        if clave == 'hongos' and pos > 0:
            resumen['texto'] = f'{pos}/{total} Con hongos'
        salida[clave] = {
            'etiqueta': etiqueta,
            **resumen,
        }
    return salida


def listar_reportes(filtros=None):
    filtros = filtros or {}
    limpios = {}
    zona = _limpiar_texto(filtros.get('zona')).lower()
    if zona in ZONAS:
        limpios['zona'] = zona
    sede = _limpiar_texto(filtros.get('sede')).upper()
    if sede in SEDES:
        limpios['sede'] = sede
    proceso = _limpiar_texto(filtros.get('proceso'))
    if proceso:
        limpios['proceso'] = proceso[:80]
    lugar = _limpiar_texto(filtros.get('lugar'))
    if lugar:
        limpios['lugar'] = lugar[:160]
    q = _limpiar_texto(filtros.get('q'))
    if q:
        limpios['q'] = q[:100]
    for clave in ('desde', 'hasta'):
        valor = _limpiar_texto(filtros.get(clave))
        if valor and PATRON_FECHA.match(valor):
            try:
                limpios[clave] = date.fromisoformat(valor).isoformat()
            except ValueError:
                pass

    reportes = model.listar_reportes(limpios)
    for r in reportes:
        total = int(r.get('total_muestras') or 0)
        resumen_hongos = _resumen_deteccion(r.get('hon_pos'), r.get('hon_neg'), total)
        if int(r.get('hon_pos') or 0) > 0:
            resumen_hongos['texto'] = f"{int(r.get('hon_pos'))}/{total} Con hongos"
        r['detecciones'] = {
            'salmonella': _resumen_deteccion(r.get('sal_pos'), r.get('sal_neg'), total),
            'escherichia': _resumen_deteccion(r.get('esc_pos'), r.get('esc_neg'), total),
            'coliformes': _resumen_deteccion(r.get('col_pos'), r.get('col_neg'), total),
            'pseudomonas': _resumen_deteccion(r.get('pse_pos'), r.get('pse_neg'), total),
            'mohos': _resumen_deteccion(r.get('moh_pos'), r.get('moh_neg'), total),
            'hongos': resumen_hongos,
        }
        sal = r['detecciones']['salmonella']
        if sal['pos'] > 0:
            r['resultado_general'], r['resultado_label'], r['resultado_clase'] = (
                'positivo', 'Con Salmonella', 'bad')
        elif total > 0 and sal['neg'] >= total:
            r['resultado_general'], r['resultado_label'], r['resultado_clase'] = (
                'negativo', 'Sin Salmonella', 'ok')
        else:
            r['resultado_general'], r['resultado_label'], r['resultado_clase'] = (
                'pendiente', 'Sin dato', 'warn')
        r['zona_label'] = _zona_etiqueta(r.get('zona'))
        r['sede_label'] = _sede_etiqueta(r.get('sede'))
    return reportes


def resumen_reportes(reportes):
    return {
        'total_reportes': len(reportes),
        'total_muestras': sum(int(r.get('total_muestras') or 0) for r in reportes),
        'muestras_salmonella': sum(int(r.get('sal_pos') or 0) for r in reportes),
        'muestras_mohos': sum(int(r.get('moh_pos') or 0) for r in reportes),
    }


def parsear_formulario(form):
    zona = _limpiar_texto(form.get('zona')).lower()
    if zona not in ZONAS:
        raise ErrorValidacion('Selecciona una zona válida.', 'zona')
    sede = _limpiar_texto(form.get('sede')).upper() or None
    if sede and sede not in SEDES:
        raise ErrorValidacion('La sede seleccionada no es válida.', 'sede')
    if zona == 'galpones' and not sede:
        raise ErrorValidacion('Selecciona la sede del muestreo.', 'sede')
    fecha = _fecha(form.get('fecha'))
    proceso = _texto(form.get('proceso'), 80, 'El proceso', 'proceso', obligatorio=True)

    arrays = {}
    for campo in _CAMPOS_MUESTRA_FORM:
        arrays[campo] = form.getlist(campo)
    keys = form.getlist('muestra_key')
    ids = form.getlist('muestra_id')
    total = max([len(keys), len(ids)] + [len(v) for v in arrays.values()])

    info_zona = ZONAS[zona]
    muestras = []
    vistos = set()
    for i in range(total):
        valores = {
            campo: _limpiar_texto(arrays[campo][i]) if i < len(arrays[campo]) else ''
            for campo in _CAMPOS_MUESTRA_FORM
        }
        key = _limpiar_texto(keys[i]) if i < len(keys) else ''
        id_bruto = _limpiar_texto(ids[i]) if i < len(ids) else ''

        if not id_bruto and not any(valores[c] for c in _CAMPOS_MUESTRA_FORM):
            continue

        if not key:
            key = f'fila_{i + 1}'
        if key in vistos:
            raise ErrorValidacion('Hay una fila de muestra duplicada en el formulario.')
        vistos.add(key)

        id_muestra = None
        if id_bruto:
            id_muestra = _entero_positivo(
                id_bruto, 'La referencia de una muestra no es válida.', 'muestra_id')

        numero = len(muestras) + 1
        lugar = _texto(
            valores['lugar'], 160,
            f'{info_zona["lugar_label"]} de la muestra {numero}',
            'lugar', obligatorio=True)
        punto = _texto(
            valores['punto'], 160,
            f'{info_zona["punto_label"]} de la muestra {numero}', 'punto',
            obligatorio=bool(info_zona.get('punto_obligatorio')))

        muestra = {
            'key': key,
            'id': id_muestra,
            'lugar': lugar,
            'punto': punto,
        }
        for clave, etiqueta, campo_det, campo_rec, _pk, _nk in _RESULTADOS_DETECCION:
            if campo_det == 'hongos':
                muestra['hongos'] = _texto(
                    valores.get('hongos'), 300,
                    f'El cultivo de hongos de la muestra {numero}', 'hongos')
                continue
            muestra[campo_det] = _deteccion(
                valores.get(campo_det), f'{etiqueta} de la muestra {numero}', campo_det)
            if campo_rec:
                muestra[campo_rec] = _recuento(
                    valores.get(campo_rec), f'El recuento de {etiqueta} de la muestra {numero}', campo_rec)
        muestra['pseudomonas_cultivo'] = _texto(
            valores.get('pseudomonas_cultivo'), 200,
            f'El cultivo de Pseudomonas de la muestra {numero}', 'pseudomonas_cultivo')
        muestra['observaciones'] = _texto(
            valores.get('observaciones'), 400,
            f'Las observaciones de la muestra {numero}', 'observaciones')
        muestras.append(muestra)

    if not muestras:
        raise ErrorValidacion('Agrega al menos una muestra al reporte.', 'muestras')

    eliminar_fotos = []
    for valor in form.getlist('eliminar_foto'):
        try:
            id_foto = int(str(valor).strip())
            if id_foto > 0:
                eliminar_fotos.append(id_foto)
        except (TypeError, ValueError):
            continue

    cabecera = {
        'zona': zona,
        'sede': sede,
        'fecha': fecha,
        'proceso': proceso,
    }
    return cabecera, muestras, eliminar_fotos


def _archivos_por_muestra(files, muestras):
    salida = {}
    for muestra in muestras:
        archivos = [
            archivo for archivo in files.getlist(f"fotos_{muestra['key']}")
            if archivo and getattr(archivo, 'filename', '')
        ]
        if len(archivos) > MAX_FOTOS_POR_MUESTRA:
            raise ErrorValidacion(
                f'Cada muestra permite como máximo {MAX_FOTOS_POR_MUESTRA} fotos.')
        salida[muestra['key']] = archivos
    return salida


def crear_reporte(form, files, usuario_id, usuario_nombre=None):
    cabecera, muestras, _ = parsear_formulario(form)
    archivos_por = _archivos_por_muestra(files, muestras)

    conn = get_db_connection()
    cur = conn.cursor()
    rutas_creadas = []
    try:
        id_reporte = model.insertar_reporte(cur, {**cabecera, 'usuario_id': usuario_id})
        for orden, muestra in enumerate(muestras, start=1):
            id_muestra = model.insertar_muestra(cur, id_reporte, muestra, orden)
            for archivo in archivos_por.get(muestra['key'], []):
                meta = fotos_archivo.guardar_foto(archivo, id_reporte)
                rutas_creadas.append(meta['ruta'])
                model.insertar_foto(cur, id_muestra, meta, usuario_id)
        conn.commit()
        return id_reporte
    except Exception:
        conn.rollback()
        for ruta in rutas_creadas:
            fotos_archivo.eliminar_archivo(ruta)
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_reporte(id_reporte, form, files, usuario_id, usuario_nombre=None):
    if not model.obtener_reporte(id_reporte):
        raise ErrorValidacion('El reporte no existe o fue eliminado.')

    cabecera, muestras, eliminar_fotos = parsear_formulario(form)
    actuales = model.listar_muestras(id_reporte)
    ids_actuales = {int(m['id']) for m in actuales}
    ids_enviados = []
    for muestra in muestras:
        if muestra['id'] is not None:
            if muestra['id'] not in ids_actuales:
                raise ErrorValidacion('Una de las muestras ya no pertenece a este reporte.')
            ids_enviados.append(muestra['id'])
    if len(set(ids_enviados)) != len(ids_enviados):
        raise ErrorValidacion('Hay una muestra repetida en el formulario.')

    archivos_por = _archivos_por_muestra(files, muestras)

    conn = get_db_connection()
    cur = conn.cursor()
    rutas_creadas = []
    try:
        model.actualizar_reporte(cur, id_reporte, {**cabecera, 'usuario_id': usuario_id})
        model.eliminar_fotos_por_ids(cur, id_reporte, eliminar_fotos, usuario_id)

        for id_muestra in (ids_actuales - set(ids_enviados)):
            model.eliminar_muestra(cur, id_muestra, id_reporte, usuario_id)

        for orden, muestra in enumerate(muestras, start=1):
            archivos = archivos_por.get(muestra['key'], [])
            if muestra['id'] is not None:
                id_muestra = muestra['id']
                model.actualizar_muestra(cur, id_muestra, id_reporte, muestra, orden)
                activas = model.contar_fotos_activas(cur, id_muestra)
            else:
                id_muestra = model.insertar_muestra(cur, id_reporte, muestra, orden)
                activas = 0

            if activas + len(archivos) > MAX_FOTOS_POR_MUESTRA:
                raise ErrorValidacion(
                    f'La muestra {orden} supera el máximo de {MAX_FOTOS_POR_MUESTRA} fotos.')

            for archivo in archivos:
                meta = fotos_archivo.guardar_foto(archivo, id_reporte)
                rutas_creadas.append(meta['ruta'])
                model.insertar_foto(cur, id_muestra, meta, usuario_id)

        conn.commit()
        return id_reporte
    except Exception:
        conn.rollback()
        for ruta in rutas_creadas:
            fotos_archivo.eliminar_archivo(ruta)
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_reporte(id_reporte, usuario_id, motivo=None):
    motivo = _texto(motivo, 500, 'El motivo de eliminación', 'motivo')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        eliminado = model.eliminar_reporte(cur, id_reporte, usuario_id, motivo)
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def obtener_reporte(id_reporte):
    cabecera = model.obtener_reporte(id_reporte)
    if not cabecera:
        return None
    muestras = model.listar_muestras(id_reporte)
    fotos = model.fotos_de_reporte(id_reporte)
    fotos_por_muestra = {}
    for foto in fotos:
        fotos_por_muestra.setdefault(foto['id_muestra'], []).append(foto)
    for muestra in muestras:
        muestra['fotos'] = fotos_por_muestra.get(muestra['id'], [])

    cabecera['muestras'] = muestras
    cabecera['total_muestras'] = len(muestras)
    cabecera['total_fotos'] = len(fotos)
    cabecera['detecciones'] = _resumen_detecciones_filas(muestras)
    cabecera['zona_label'] = _zona_etiqueta(cabecera.get('zona'))
    cabecera['sede_label'] = _sede_etiqueta(cabecera.get('sede'))

    sal = cabecera['detecciones']['salmonella']
    if sal['pos'] > 0:
        cabecera['resultado_general'], cabecera['resultado_label'], cabecera['resultado_clase'] = (
            'positivo', 'Con Salmonella', 'bad')
    elif muestras and sal['neg'] >= len(muestras):
        cabecera['resultado_general'], cabecera['resultado_label'], cabecera['resultado_clase'] = (
            'negativo', 'Sin Salmonella', 'ok')
    else:
        cabecera['resultado_general'], cabecera['resultado_label'], cabecera['resultado_clase'] = (
            'pendiente', 'Sin dato', 'warn')
    return cabecera


def reporte_para_edicion(id_reporte):
    reporte = obtener_reporte(id_reporte)
    if not reporte:
        return None
    for muestra in reporte['muestras']:
        muestra['key'] = f"m_{muestra['id']}"
    return reporte


def borrador_desde_form(form, reporte_original=None):
    fotos_por_muestra = {}
    if reporte_original:
        for muestra in reporte_original.get('muestras') or []:
            fotos_por_muestra[int(muestra['id'])] = muestra.get('fotos') or []

    keys = form.getlist('muestra_key')
    ids = form.getlist('muestra_id')
    arrays = {campo: form.getlist(campo) for campo in _CAMPOS_MUESTRA_FORM}
    total = max([len(keys), len(ids)] + [len(v) for v in arrays.values()])
    muestras = []
    for i in range(total):
        key = _limpiar_texto(keys[i]) if i < len(keys) else f'fila_{i + 1}'
        if not key:
            key = f'fila_{i + 1}'
        id_bruto = _limpiar_texto(ids[i]) if i < len(ids) else ''
        id_muestra = int(id_bruto) if id_bruto.isdigit() else None
        muestra = {
            'key': key,
            'id': id_muestra,
            'fotos': fotos_por_muestra.get(id_muestra, []) if id_muestra else [],
        }
        for campo in _CAMPOS_MUESTRA_FORM:
            valores = arrays[campo]
            muestra[campo] = _limpiar_texto(valores[i]) if i < len(valores) else ''
        for campo in ('salmonella_deteccion', 'escherichia_deteccion', 'coliformes_deteccion',
                      'pseudomonas_deteccion', 'mohos_deteccion'):
            if muestra[campo] not in DETECCIONES:
                muestra[campo] = ''
        muestras.append(muestra)
    if not muestras:
        muestras = [{
            'key': 'n_1', 'id': None, 'fotos': [], 'lugar': '', 'punto': '',
            'salmonella_deteccion': '', 'salmonella_recuento': '',
            'escherichia_deteccion': '', 'escherichia_recuento': '',
            'coliformes_deteccion': '', 'coliformes_recuento': '',
            'pseudomonas_deteccion': '', 'pseudomonas_cultivo': '',
            'mohos_deteccion': '', 'mohos_recuento': '', 'hongos': '',
            'observaciones': '',
        }]
    return {
        'id': reporte_original['id'] if reporte_original else None,
        'zona': _limpiar_texto(form.get('zona')) or 'galpones',
        'sede': _limpiar_texto(form.get('sede')),
        'fecha': _limpiar_texto(form.get('fecha')),
        'proceso': _limpiar_texto(form.get('proceso')),
        'muestras': muestras,
    }


# ---------------------------------------------------------------------------
# Consolidado y comparativas por zona / lugar
# ---------------------------------------------------------------------------

def _positivo_fila(fila, clave):
    if clave == 'hongos':
        texto = _limpiar_texto(fila.get('hongos')).lower()
        if not texto:
            return None
        if texto.startswith('no se aisl') or texto in ('negativo', 'ausencia', 'no'):
            return False
        return True
    if clave == 'pseudomonas':
        det = fila.get('pseudomonas_deteccion')
        if det == 'Se aisló':
            return True
        if det == 'No se aisló':
            return False
        cultivo = _limpiar_texto(fila.get('pseudomonas_cultivo')).lower()
        if not cultivo:
            return None
        if cultivo.startswith('no se aisl') or cultivo in ('negativo', 'ausencia', 'no'):
            return False
        return True

    campo_det = {
        'salmonella': 'salmonella_deteccion',
        'escherichia': 'escherichia_deteccion',
        'coliformes': 'coliformes_deteccion',
        'mohos': 'mohos_deteccion',
    }[clave]
    campo_rec = {
        'salmonella': 'salmonella_recuento',
        'escherichia': 'escherichia_recuento',
        'coliformes': 'coliformes_recuento',
        'mohos': 'mohos_recuento',
    }[clave]
    det = fila.get(campo_det)
    rec = fila.get(campo_rec)
    if det == 'Se aisló' or (rec is not None and rec > 0):
        return True
    if det == 'No se aisló' or rec == 0:
        return False
    return None


def _valor_indicador(fila, indicador):
    if indicador.endswith('_pos'):
        clave = indicador[:-4]
        estado = _positivo_fila(fila, clave)
        return None if estado is None else (1.0 if estado else 0.0)
    valor = fila.get(indicador)
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _promedio(valores):
    utiles = [v for v in valores if v is not None]
    if not utiles:
        return None
    return round(sum(utiles) / len(utiles), 1)


def _formato_entero(valor):
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return str(valor)
    return f'{numero:,}'.replace(',', '.')


def _observacion_variable(fila, meta):
    obs = _limpiar_texto(fila.get('observaciones'))
    if not obs:
        return ''
    low = obs.lower()
    if any(alias in low for alias in meta.get('alias_observacion', ())):
        return obs
    if any(alias in low for alias in _ALIAS_OBSERVACION_TODOS):
        return ''
    return obs


def _evento_resultado(fila, meta):
    """Resultado especifico de una muestra para una variable, tal como se reporta."""
    clave = meta['clave']
    estado_bool = _positivo_fila(fila, clave)
    if estado_bool is True:
        estado = 'positivo'
    elif estado_bool is False:
        estado = 'negativo'
    else:
        estado = 'sin_dato'

    partes = []
    if meta.get('texto'):
        texto = _limpiar_texto(fila.get(meta['texto']))
        if texto:
            partes.append(texto)
    else:
        deteccion = _limpiar_texto(fila.get(meta['deteccion'])) if meta.get('deteccion') else ''
        if deteccion:
            partes.append(deteccion)
        cultivo = _limpiar_texto(fila.get(meta['cultivo'])) if meta.get('cultivo') else ''
        if cultivo:
            partes.append(cultivo)
        recuento = fila.get(meta['recuento']) if meta.get('recuento') else None
        if recuento is not None:
            partes.append(f'{_formato_entero(recuento)} UFC')

    return {
        'fecha': str(fila['fecha'])[:10],
        'zona': fila.get('zona'),
        'sede': _sede_etiqueta(fila.get('sede')) if fila.get('sede') else '',
        'proceso': _limpiar_texto(fila.get('proceso')),
        'lugar': _limpiar_texto(fila.get('lugar')),
        'punto': _limpiar_texto(fila.get('punto')),
        'estado': estado,
        'valor': ' · '.join(partes) if partes else 'Sin dato',
        'observacion': _observacion_variable(fila, meta),
    }


def _clave_grupo(fila, agrupar):
    if agrupar == 'zona':
        return _zona_etiqueta(fila.get('zona'))
    if agrupar == 'lugar':
        return _limpiar_texto(fila.get('lugar')) or 'Sin lugar'
    if agrupar == 'sede':
        return _sede_etiqueta(fila.get('sede'))
    return _limpiar_texto(fila.get('proceso')) or 'Sin proceso'


def _estadisticas_grupo(filas, indicador):
    n = len(filas)
    resumen = {'muestras': n}
    for clave, _etiqueta, _det, _rec, _pk, _nk in _RESULTADOS_DETECCION:
        pos = neg = 0
        for fila in filas:
            estado = _positivo_fila(fila, clave)
            if estado is True:
                pos += 1
            elif estado is False:
                neg += 1
        base = pos + neg
        resumen[f'{clave}_pos'] = pos
        resumen[f'{clave}_pct'] = round(pos * 100.0 / base, 1) if base else None
    resumen['prom_coliformes'] = _promedio([f.get('coliformes_recuento') for f in filas])
    resumen['prom_mohos'] = _promedio([f.get('mohos_recuento') for f in filas])
    resumen['prom_salmonella'] = _promedio([f.get('salmonella_recuento') for f in filas])
    resumen['prom_escherichia'] = _promedio([f.get('escherichia_recuento') for f in filas])
    resumen['valor_indicador'] = _promedio([_valor_indicador(f, indicador) for f in filas])
    if indicador.endswith('_pos') and resumen['valor_indicador'] is not None:
        resumen['valor_indicador'] = round(resumen['valor_indicador'] * 100.0, 1)
    return resumen


def consolidado(filtros=None):
    """Consolidado: resultados especificos fecha a fecha por variable y zona."""
    filtros = filtros or {}
    limpios = {}
    zona = _limpiar_texto(filtros.get('zona')).lower()
    if zona in ZONAS:
        limpios['zona'] = zona
    sede = _limpiar_texto(filtros.get('sede')).upper()
    if sede in SEDES:
        limpios['sede'] = sede
    proceso = _limpiar_texto(filtros.get('proceso'))
    if proceso:
        limpios['proceso'] = proceso[:80]
    lugar = _limpiar_texto(filtros.get('lugar'))
    if lugar:
        limpios['lugar'] = lugar[:160]
    for clave in ('desde', 'hasta'):
        valor = _limpiar_texto(filtros.get(clave))
        if valor and PATRON_FECHA.match(valor):
            try:
                limpios[clave] = date.fromisoformat(valor).isoformat()
            except ValueError:
                pass

    filas = model.listar_mediciones_consolidado(limpios)
    fechas = sorted({str(f['fecha'])[:10] for f in filas})

    variables = []
    for meta in VARIABLES_CONSOLIDADO:
        eventos = [_evento_resultado(fila, meta) for fila in filas]
        por_zonas = {}
        for zona_clave in ZONAS:
            items = [e for e in eventos if e.get('zona') == zona_clave]
            positivas = sum(1 for e in items if e['estado'] == 'positivo')
            negativas = sum(1 for e in items if e['estado'] == 'negativo')
            por_zonas[zona_clave] = {
                'n': len(items),
                'positivas': positivas,
                'negativas': negativas,
                'sin_dato': len(items) - positivas - negativas,
                'con_dato': positivas + negativas,
            }
        con_datos = any(por_zonas[z]['con_dato'] > 0 for z in ZONAS)
        variables.append({
            'clave': meta['clave'],
            'etiqueta': meta['etiqueta'],
            'positivo_label': meta['positivo_label'],
            'negativo_label': meta['negativo_label'],
            'positivo_resumen': meta['positivo_resumen'],
            'negativo_resumen': meta['negativo_resumen'],
            'por_zonas': por_zonas,
            'resultados': eventos,
            'total_muestras': len(eventos),
            'con_datos': con_datos,
        })

    zonas_presentes = {f.get('zona') for f in filas if f.get('zona') in ZONAS}
    resumen_general = {
        'muestras': len(filas),
        'reportes': len({f['id_reporte'] for f in filas}),
        'zonas_con_datos': len(zonas_presentes),
        'variables_con_datos': sum(1 for v in variables if v['con_datos']),
    }

    opciones = {
        'zonas': [{'valor': k, 'etiqueta': v['etiqueta']} for k, v in ZONAS.items()],
        'sedes': [{'valor': k, 'etiqueta': v} for k, v in SEDES.items()],
        'lugares': model.lugares_distintos(),
        'procesos': model.procesos_distintos(),
    }

    return {
        'filtros': {
            'zona': zona if zona in ZONAS else '',
            'sede': sede if sede in SEDES else '',
            'lugar': lugar,
            'proceso': proceso,
            'desde': _limpiar_texto(filtros.get('desde')),
            'hasta': _limpiar_texto(filtros.get('hasta')),
        },
        'opciones': opciones,
        'zonas': ZONAS,
        'resumen': resumen_general,
        'variables': variables,
        'fechas': fechas,
    }
