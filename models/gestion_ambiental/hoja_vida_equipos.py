# -*- coding: utf-8 -*-
"""Lectura del consolidado Hoja de vida equipos de Gestion Ambiental.

Los datos viven en las tablas `general_hoja_vida_equipos` y
`general_hoja_vida_mantenimientos` de master_ga y las fotos en el almacén
central de archivos (`AVICOLA_ARCHIVOS_DIR`).
"""

import os
from collections import defaultdict

from models import archivos
from models.base import get_ga_connection

RAIZ_EQUIPOS = archivos.ruta_uploads('ga', 'equipos')

ORDEN_AREAS = [
    'Oficina', 'Laboratorio', 'PTAP', 'Mortalidad', 'Jardinería',
    'Invernadero',
]


def _texto(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _numero(valor):
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _fecha_iso(valor):
    if valor is None:
        return None
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()
    texto = str(valor).strip()
    return texto[:10] if texto else None


def _resolver_imagen(ref):
    """Devuelve la URL pública de una imagen guardada en el almacén central."""
    limpio = _texto(ref)
    if not limpio:
        return None
    if limpio.startswith(('data:', 'blob:', 'http://', 'https://')):
        return limpio
    if limpio.startswith('/archivos/'):
        return limpio
    limpio = limpio.replace('\\', '/')
    raiz = os.path.normpath(archivos.ruta_uploads('ga', 'equipos'))
    candidatos = [limpio, os.path.basename(limpio)]
    for candidato in candidatos:
        candidato = candidato.lstrip('/')
        ruta = os.path.normpath(os.path.join(raiz, candidato))
        try:
            dentro = os.path.commonpath([raiz, ruta]) == raiz
        except ValueError:
            dentro = False
        if dentro and os.path.isfile(ruta):
            rel = os.path.relpath(ruta, raiz).replace('\\', '/')
            return archivos.url_publica('uploads/ga/equipos/' + rel)
    return None


def _consulta(conn, sql):
    cur = conn.cursor()
    try:
        cur.execute(sql)
        columnas = [d[0] for d in cur.description]
        return [dict(zip(columnas, fila)) for fila in cur.fetchall()]
    finally:
        cur.close()


def cargar_hoja_vida():
    """Devuelve equipos, mantenimientos y resumen para la vista."""
    conn = get_ga_connection()
    try:
        filas_eq = _consulta(
            conn,
            """
            SELECT id, origen, area, id_origen, id_producto,
                   codigo_identificacion, nombre_equipo, marca, referencia,
                   serie_modelo, capacidad, voltaje, amperaje, fase,
                   rpm_entrada_salida, localizacion, proveedor,
                   detalles_funcion, especificaciones, repuestos_lubricantes,
                   fallas_comunes, disponibilidad_manuales, garantia_compra,
                   precio, fecha_adquisicion, fecha_registro, imagen
            FROM general_hoja_vida_equipos
            ORDER BY area, nombre_equipo, codigo_identificacion, id
            """,
        )
        filas_mt = _consulta(
            conn,
            """
            SELECT id, origen, area, id_equipo, fecha, persona_que_realiza,
                   tipo_mantenimiento, componente_reparado, garantia,
                   proximo_mantenimiento, observaciones, repuestos_usados,
                   costo_reparacion, foto_evidencia, firma
            FROM general_hoja_vida_mantenimientos
            ORDER BY fecha DESC NULLS LAST, id DESC
            """,
        )
    finally:
        conn.close()

    equipos = []
    for fila in filas_eq:
        ref_imagen = _texto(fila.get('imagen'))
        equipos.append({
            'id': fila['id'],
            'origen': _texto(fila.get('origen')),
            'area': _texto(fila.get('area')),
            'id_origen': _texto(fila.get('id_origen')),
            'id_producto': _texto(fila.get('id_producto')),
            'codigo': _texto(fila.get('codigo_identificacion')),
            'nombre': _texto(fila.get('nombre_equipo')) or 'Equipo sin nombre',
            'marca': _texto(fila.get('marca')),
            'referencia': _texto(fila.get('referencia')),
            'serie': _texto(fila.get('serie_modelo')),
            'capacidad': _texto(fila.get('capacidad')),
            'voltaje': _texto(fila.get('voltaje')),
            'amperaje': _texto(fila.get('amperaje')),
            'fase': _texto(fila.get('fase')),
            'rpm': _texto(fila.get('rpm_entrada_salida')),
            'localizacion': _texto(fila.get('localizacion')),
            'proveedor': _texto(fila.get('proveedor')),
            'detalles_funcion': _texto(fila.get('detalles_funcion')),
            'especificaciones': _texto(fila.get('especificaciones')),
            'repuestos_lubricantes': _texto(fila.get('repuestos_lubricantes')),
            'fallas_comunes': _texto(fila.get('fallas_comunes')),
            'disponibilidad_manuales': _texto(
                fila.get('disponibilidad_manuales')),
            'garantia_compra': _texto(fila.get('garantia_compra')),
            'precio': _numero(fila.get('precio')),
            'fecha_adquisicion': _fecha_iso(fila.get('fecha_adquisicion')),
            'fecha_registro': _fecha_iso(fila.get('fecha_registro')),
            'imagen_ref': ref_imagen,
            'imagen_url': _resolver_imagen(ref_imagen),
        })

    equipos.sort(key=lambda e: (
        ORDEN_AREAS.index(e['area']) if e['area'] in ORDEN_AREAS else 99,
        (e['nombre'] or '').lower(),
        (e['codigo'] or '').lower(),
        e['id'],
    ))
    equipos_por_id = {e['id']: e for e in equipos}

    mantenimientos = []
    por_equipo = defaultdict(list)
    for fila in filas_mt:
        equipo = equipos_por_id.get(fila.get('id_equipo')) or {}
        ref_foto = _texto(fila.get('foto_evidencia'))
        ref_firma = _texto(fila.get('firma'))
        item = {
            'id': fila['id'],
            'origen': _texto(fila.get('origen')),
            'area': _texto(fila.get('area')) or equipo.get('area'),
            'id_equipo': _texto(fila.get('id_equipo')),
            'equipo_nombre': equipo.get('nombre') or 'Equipo no encontrado',
            'equipo_codigo': equipo.get('codigo'),
            'equipo_localizacion': equipo.get('localizacion'),
            'fecha': _fecha_iso(fila.get('fecha')),
            'persona_que_realiza': _texto(fila.get('persona_que_realiza')),
            'tipo_mantenimiento': _texto(fila.get('tipo_mantenimiento')),
            'componente_reparado': _texto(fila.get('componente_reparado')),
            'garantia': _texto(fila.get('garantia')),
            'proximo_mantenimiento': _texto(
                fila.get('proximo_mantenimiento')),
            'observaciones': _texto(fila.get('observaciones')),
            'repuestos_usados': _texto(fila.get('repuestos_usados')),
            'costo_reparacion': _numero(fila.get('costo_reparacion')),
            'foto_evidencia_ref': ref_foto,
            'foto_evidencia_url': _resolver_imagen(ref_foto),
            'firma_ref': ref_firma,
            'firma_url': _resolver_imagen(ref_firma),
        }
        mantenimientos.append(item)
        por_equipo[item['id_equipo']].append(item)

    for equipo in equipos:
        lista = por_equipo.get(equipo['id'], [])
        ultimo = lista[0] if lista else None
        proximo = next(
            (m['proximo_mantenimiento'] for m in lista
             if m.get('proximo_mantenimiento')), None)
        if proximo:
            estado = 'con_plan'
        elif lista:
            estado = 'sin_programar'
        else:
            estado = 'sin_mantenimiento'
        equipo['mantenimientos_count'] = len(lista)
        equipo['ultimo_mantenimiento'] = ultimo['fecha'] if ultimo else None
        equipo['ultimo_tipo'] = (
            ultimo['tipo_mantenimiento'] if ultimo else None)
        equipo['ultimo_responsable'] = (
            ultimo['persona_que_realiza'] if ultimo else None)
        equipo['proximo_mantenimiento'] = proximo
        equipo['estado_mantenimiento'] = estado

    areas_presentes = {e['area'] for e in equipos if e['area']}
    areas = [a for a in ORDEN_AREAS if a in areas_presentes]
    areas += sorted(areas_presentes - set(areas))

    tipos = [
        (m.get('tipo_mantenimiento') or '').upper()
        for m in mantenimientos
    ]
    preventivos = sum(1 for t in tipos if 'PREVENT' in t)
    correctivos = sum(1 for t in tipos if 'CORRECT' in t)
    inversion = sum(e['precio'] or 0 for e in equipos)
    costo_mtto = sum(m['costo_reparacion'] or 0 for m in mantenimientos)
    con_mtto = sum(1 for e in equipos if e['mantenimientos_count'])
    con_plan = sum(1 for e in equipos if e['estado_mantenimiento'] == 'con_plan')

    resumen = {
        'total_equipos': len(equipos),
        'total_mantenimientos': len(mantenimientos),
        'total_areas': len(areas),
        'areas': areas,
        'inversion_total': inversion,
        'costo_mantenimientos': costo_mtto,
        'preventivos': preventivos,
        'correctivos': correctivos,
        'otros_mantenimientos': len(mantenimientos) - preventivos - correctivos,
        'equipos_con_mantenimiento': con_mtto,
        'equipos_sin_mantenimiento': len(equipos) - con_mtto,
        'equipos_con_plan': con_plan,
    }
    return {
        'equipos': equipos,
        'mantenimientos': mantenimientos,
        'resumen': resumen,
    }


def actualizar_foto(equipo_id, ruta_publica):
    """Actualiza la ruta de la foto de un equipo. Devuelve filas afectadas."""
    conn = get_ga_connection()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                """
                UPDATE general_hoja_vida_equipos
                SET imagen = %s, actualizado_en = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (ruta_publica, equipo_id),
            )
            actualizados = cur.rowcount
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
        return actualizados
    finally:
        conn.close()


def resumen_hoja_vida():
    """Conteos breves para la tarjeta de General."""
    conn = get_ga_connection()
    try:
        cur = conn.cursor()
        try:
            cur.execute('SELECT COUNT(*) FROM general_hoja_vida_equipos')
            equipos = cur.fetchone()[0]
            cur.execute(
                'SELECT COUNT(*) FROM general_hoja_vida_mantenimientos')
            mantenimientos = cur.fetchone()[0]
        finally:
            cur.close()
    finally:
        conn.close()
    return {'equipos': equipos, 'mantenimientos': mantenimientos}
