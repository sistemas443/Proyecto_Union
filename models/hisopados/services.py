# models/hisopados/services.py
"""Reglas de negocio y validacion de los hisopados de arrastre."""
import re
from datetime import date

from models.base import get_db_connection
from models.hisopados import fotos as fotos_archivo
from models.hisopados import model
from models.hisopados.schemas import (
    ErrorValidacion, MAX_FOTOS_POR_MUESTRA, RESULTADOS,
    TIPO_MUESTRA_DEFECTO,
)

PATRON_FECHA = re.compile(r'^\d{4}-\d{2}-\d{2}$')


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


def _clase_resultado(resultado):
    if resultado == 'positivo':
        return 'bad'
    if resultado == 'negativo':
        return 'ok'
    return 'warn'


def resultado_general(reporte):
    """Resultado consolidado del reporte a partir de sus muestras."""
    positivas = int(reporte.get('positivas') or 0)
    pendientes = int(reporte.get('pendientes') or 0)
    total = int(reporte.get('total_muestras') or 0)
    if positivas > 0:
        return 'positivo', 'Positivo', 'bad'
    if total == 0 or pendientes > 0:
        return 'pendiente', 'Pendiente', 'warn'
    return 'negativo', 'Negativo', 'ok'


def listar_lotes():
    return model.listar_lotes()


def listar_reportes(filtros=None):
    filtros = filtros or {}
    limpios = {}
    if filtros.get('id_lote'):
        try:
            id_lote = int(str(filtros['id_lote']).strip())
            if id_lote > 0:
                limpios['id_lote'] = id_lote
        except (TypeError, ValueError):
            pass
    if filtros.get('q'):
        q = _limpiar_texto(filtros['q'])
        if q:
            limpios['q'] = q[:100]
    for clave in ('desde', 'hasta'):
        valor = _limpiar_texto(filtros.get(clave))
        if valor and PATRON_FECHA.match(valor):
            try:
                limpios[clave] = date.fromisoformat(valor).isoformat()
            except ValueError:
                pass
    resultado_filtro = _limpiar_texto(filtros.get('resultado')).lower()
    if resultado_filtro not in RESULTADOS:
        resultado_filtro = ''

    reportes = model.listar_reportes(limpios)
    salida = []
    for reporte in reportes:
        clave, etiqueta, clase = resultado_general(reporte)
        if resultado_filtro and clave != resultado_filtro:
            continue
        reporte['resultado_general'] = clave
        reporte['resultado_label'] = etiqueta
        reporte['resultado_clase'] = clase
        salida.append(reporte)
    return salida


def resumen_reportes(reportes):
    total = len(reportes)
    muestras = sum(int(r.get('total_muestras') or 0) for r in reportes)
    positivos = sum(1 for r in reportes if r.get('resultado_general') == 'positivo')
    pendientes = sum(1 for r in reportes if r.get('resultado_general') == 'pendiente')
    return {
        'total_reportes': total,
        'total_muestras': muestras,
        'reportes_positivos': positivos,
        'reportes_pendientes': pendientes,
    }


def _parsear_muestras(form):
    keys = form.getlist('muestra_key')
    ids = form.getlist('muestra_id')
    sitios = form.getlist('sitio')
    resultados = form.getlist('resultado')
    serotipos = form.getlist('serotipo')
    observaciones = form.getlist('observacion_muestra')
    total = max(len(keys), len(ids), len(sitios), len(resultados), len(serotipos), len(observaciones))

    muestras = []
    vistos = set()
    for i in range(total):
        key = _limpiar_texto(keys[i]) if i < len(keys) else ''
        id_bruto = _limpiar_texto(ids[i]) if i < len(ids) else ''
        sitio_bruto = _limpiar_texto(sitios[i]) if i < len(sitios) else ''
        resultado_bruto = _limpiar_texto(resultados[i]) if i < len(resultados) else ''
        serotipo_bruto = _limpiar_texto(serotipos[i]) if i < len(serotipos) else ''
        obs_bruta = _limpiar_texto(observaciones[i]) if i < len(observaciones) else ''

        # Fila nueva completamente vacia: se ignora.
        if not id_bruto and not sitio_bruto and not serotipo_bruto and not obs_bruta:
            continue

        if not key:
            key = f'fila_{i + 1}'
        if key in vistos:
            raise ErrorValidacion('Hay una fila de muestra duplicada en el formulario.')
        vistos.add(key)

        id_muestra = None
        if id_bruto:
            id_muestra = _entero_positivo(id_bruto, 'La referencia de una muestra no es válida.', 'muestra_id')

        numero = len(muestras) + 1
        sitio = _texto(sitio_bruto, 200, f'El sitio/punto de la muestra {numero}',
                       'sitio', obligatorio=True)
        resultado = (resultado_bruto or 'pendiente').lower()
        if resultado not in RESULTADOS:
            raise ErrorValidacion(f'El resultado de la muestra {numero} no es válido.', 'resultado')
        serotipo = _texto(serotipo_bruto, 150, f'El agente/serotipo de la muestra {numero}', 'serotipo')
        observacion = _texto(obs_bruta, 500, f'La observación de la muestra {numero}', 'observacion')

        muestras.append({
            'key': key,
            'id': id_muestra,
            'sitio': sitio,
            'resultado': resultado,
            'serotipo': serotipo,
            'observaciones': observacion,
            'tipo_muestra': TIPO_MUESTRA_DEFECTO,
        })

    if not muestras:
        raise ErrorValidacion('Agrega al menos una muestra al reporte.', 'muestras')
    return muestras


def parsear_formulario(form):
    """Valida la cabecera y las muestras enviadas por el formulario."""
    fecha = _fecha(form.get('fecha'))
    id_lote = _entero_positivo(form.get('id_lote'), 'Selecciona un lote válido.', 'id_lote')
    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote seleccionado no existe.', 'id_lote')

    galpon = _texto(form.get('galpon'), 120, 'El galpón', 'galpon')
    laboratorio = _texto(form.get('laboratorio'), 150, 'El laboratorio', 'laboratorio')
    observaciones = _texto(form.get('observaciones'), 2000, 'Las observaciones generales', 'observaciones')
    muestras = _parsear_muestras(form)

    eliminar_fotos = []
    for valor in form.getlist('eliminar_foto'):
        try:
            id_foto = int(str(valor).strip())
            if id_foto > 0:
                eliminar_fotos.append(id_foto)
        except (TypeError, ValueError):
            continue

    cabecera = {
        'id_lote': lote['id'],
        'lote': lote['lote'],
        'fecha': fecha,
        'galpon': galpon,
        'laboratorio': laboratorio,
        'observaciones': observaciones,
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
    """Crea un reporte con sus muestras y fotos en una sola transaccion."""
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
    """Actualiza cabecera, muestras y fotos de un reporte existente."""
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

        ids_eliminar = ids_actuales - set(ids_enviados)
        for id_muestra in ids_eliminar:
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
    """Reporte completo con muestras y fotos agrupadas."""
    cabecera = model.obtener_reporte(id_reporte)
    if not cabecera:
        return None
    muestras = model.listar_muestras(id_reporte)
    fotos = model.fotos_de_reporte(id_reporte)
    fotos_por_muestra = {}
    for foto in fotos:
        fotos_por_muestra.setdefault(foto['id_muestra'], []).append(foto)

    positivas = negativas = pendientes = 0
    for muestra in muestras:
        muestra['fotos'] = fotos_por_muestra.get(muestra['id'], [])
        resultado = (muestra.get('resultado') or 'pendiente').lower()
        muestra['resultado_label'] = RESULTADOS.get(resultado, 'Pendiente')
        muestra['resultado_clase'] = _clase_resultado(resultado)
        if resultado == 'positivo':
            positivas += 1
        elif resultado == 'negativo':
            negativas += 1
        else:
            pendientes += 1

    cabecera['muestras'] = muestras
    cabecera['total_muestras'] = len(muestras)
    cabecera['positivas'] = positivas
    cabecera['negativas'] = negativas
    cabecera['pendientes'] = pendientes
    cabecera['total_fotos'] = len(fotos)
    clave, etiqueta, clase = resultado_general(cabecera)
    cabecera['resultado_general'] = clave
    cabecera['resultado_label'] = etiqueta
    cabecera['resultado_clase'] = clase
    return cabecera


def reporte_para_edicion(id_reporte):
    reporte = obtener_reporte(id_reporte)
    if not reporte:
        return None
    for muestra in reporte['muestras']:
        muestra['key'] = f"m_{muestra['id']}"
    return reporte


def borrador_desde_form(form, reporte_original=None):
    """Conserva lo digitado cuando el guardado falla por validacion."""
    fotos_por_muestra = {}
    if reporte_original:
        for muestra in reporte_original.get('muestras') or []:
            fotos_por_muestra[int(muestra['id'])] = muestra.get('fotos') or []

    id_lote_bruto = _limpiar_texto(form.get('id_lote'))
    id_lote = int(id_lote_bruto) if id_lote_bruto.isdigit() else id_lote_bruto

    keys = form.getlist('muestra_key')
    ids = form.getlist('muestra_id')
    sitios = form.getlist('sitio')
    resultados = form.getlist('resultado')
    serotipos = form.getlist('serotipo')
    observaciones = form.getlist('observacion_muestra')
    total = max(len(keys), len(ids), len(sitios), len(resultados), len(serotipos), len(observaciones))
    muestras = []
    for i in range(total):
        key = _limpiar_texto(keys[i]) if i < len(keys) else f'fila_{i + 1}'
        if not key:
            key = f'fila_{i + 1}'
        id_bruto = _limpiar_texto(ids[i]) if i < len(ids) else ''
        resultado = (_limpiar_texto(resultados[i]) if i < len(resultados) else 'pendiente').lower()
        if resultado not in RESULTADOS:
            resultado = 'pendiente'
        sitio = _limpiar_texto(sitios[i]) if i < len(sitios) else ''
        serotipo = _limpiar_texto(serotipos[i]) if i < len(serotipos) else ''
        obs = _limpiar_texto(observaciones[i]) if i < len(observaciones) else ''
        id_muestra = int(id_bruto) if id_bruto.isdigit() else None
        muestras.append({
            'key': key,
            'id': id_muestra,
            'sitio': sitio,
            'resultado': resultado,
            'serotipo': serotipo,
            'observaciones': obs,
            'fotos': fotos_por_muestra.get(id_muestra, []) if id_muestra else [],
        })
    if not muestras:
        muestras = [{
            'key': 'n_1', 'id': None, 'sitio': '', 'resultado': 'pendiente',
            'serotipo': '', 'observaciones': '', 'fotos': [],
        }]
    return {
        'id': reporte_original['id'] if reporte_original else None,
        'fecha': _limpiar_texto(form.get('fecha')),
        'id_lote': id_lote,
        'galpon': _limpiar_texto(form.get('galpon')),
        'laboratorio': _limpiar_texto(form.get('laboratorio')),
        'observaciones': _limpiar_texto(form.get('observaciones')),
        'muestras': muestras,
    }
