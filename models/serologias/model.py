# -*- coding: utf-8 -*-
"""Modelo de datos y consultas SQL del módulo Serologías."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg2.extras

from models.base import get_db_connection
from models.serologias.schemas import (
    CATALOGO_PERSONAS, CATALOGOS_RAPIDOS, G_FIELDS, HISTOGRAM_BINS,
    TABLAS_CATALOGO,
)


def _dict_rows(cur):
    return [dict(r) for r in cur.fetchall()]


def listar_catalogos(incluir_inactivos: bool = False, cur=None) -> dict[str, list[dict]]:
    """Devuelve enfermedades, laboratorios y kits."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        salida = {}
        for clave, (tabla, _etiqueta) in TABLAS_CATALOGO.items():
            sql = f'SELECT id, codigo, nombre, activo, orden FROM public.{tabla}'
            if not incluir_inactivos:
                sql += ' WHERE activo = TRUE'
            sql += ' ORDER BY orden, nombre, id'
            cur.execute(sql)
            salida[clave] = [dict(r) for r in cur.fetchall()]
        return salida
    finally:
        if propio:
            cur.close()
            conn.close()


def obtener_catalogo_item(tipo: str, item_id: int, cur) -> dict | None:
    datos = TABLAS_CATALOGO.get(tipo)
    if not datos:
        return None
    tabla = datos[0]
    cur.execute(f'SELECT id, codigo, nombre, activo FROM public.{tabla} WHERE id = %s', (item_id,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def obtener_sede_por_codigo(cur, codigo: str) -> dict | None:
    """Busca una sede del catálogo normalizado por código o nombre."""
    texto = str(codigo or '').strip()
    if not texto:
        return None
    cur.execute("""
        SELECT id, codigo, nombre, activo, orden
        FROM public.catalogo_sedes
        WHERE upper(btrim(codigo)) = upper(btrim(%s))
           OR lower(btrim(nombre)) = lower(btrim(%s))
        LIMIT 1
    """, (texto, texto))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def buscar_catalogo_duplicado(cur, tipo: str, codigo: str, nombre: str) -> dict | None:
    """Busca duplicados normalizados (código o nombre) en el catálogo rápido."""
    datos = CATALOGOS_RAPIDOS.get(tipo)
    if not datos:
        return None
    tabla = datos[0]
    cur.execute(
        f'SELECT id, codigo, nombre, activo FROM public.{tabla} '
        'WHERE upper(btrim(codigo)) = upper(btrim(%s)) '
        '   OR lower(btrim(nombre)) = lower(btrim(%s)) LIMIT 1',
        (codigo, nombre),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def insertar_catalogo_rapido(cur, tipo: str, codigo: str, nombre: str) -> dict:
    """Inserta un registro nuevo en enfermedad, kit o laboratorio."""
    datos = CATALOGOS_RAPIDOS.get(tipo)
    if not datos:
        raise ValueError('Tipo de catálogo no válido.')
    tabla = datos[0]
    cur.execute(
        f'SELECT COALESCE(MAX(orden), 0)::smallint + 1 AS siguiente '
        f'FROM public.{tabla}'
    )
    orden = int(cur.fetchone()['siguiente'])
    cur.execute(
        f'INSERT INTO public.{tabla} (codigo, nombre, activo, orden) '
        'VALUES (%s, %s, TRUE, %s) '
        'RETURNING id, codigo, nombre, activo, orden',
        (codigo, nombre, orden),
    )
    return dict(cur.fetchone())


def obtener_persona_catalogo(cur, tipo: str, item_id: int) -> dict | None:
    """Lee una persona de los catalogos compartidos de Necropsias/Digestivo."""
    datos = CATALOGO_PERSONAS.get(tipo)
    if not datos:
        return None
    tabla = datos[0]
    cur.execute(f'SELECT id, nombre, activo FROM public.{tabla} WHERE id = %s', (item_id,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def _tabla_persona(tipo: str) -> tuple[str, bool]:
    """Devuelve (tabla, tiene_cargo) para el tipo canonico de persona."""
    clave = str(tipo or '').strip().lower()
    if clave in ('quien_diligencia', 'quienes_diligencia'):
        return 'catalogo_quien_diligencia', False
    if clave in ('responsable', 'responsables', 'tecnico', 'técnico'):
        return 'catalogo_responsables', True
    raise ValueError('Tipo de catálogo no válido.')


def listar_personas_catalogo(cur, tipo: str, incluir_inactivos: bool = True) -> list[dict]:
    """Lista el catalogo compartido de quien diligencia o responsables/tecnicos."""
    tabla, tiene_cargo = _tabla_persona(tipo)
    filtro = '' if incluir_inactivos else 'WHERE activo = TRUE'
    columnas = 'id, nombre, activo' + (', cargo' if tiene_cargo else '')
    cur.execute(
        f'SELECT {columnas} FROM public.{tabla} {filtro} '
        'ORDER BY activo DESC, nombre ASC, id ASC'
    )
    return [dict(fila) for fila in cur.fetchall()]


def obtener_persona_por_id(cur, tipo: str, id_registro: int) -> dict | None:
    tabla, tiene_cargo = _tabla_persona(tipo)
    columnas = 'id, nombre, activo' + (', cargo' if tiene_cargo else '')
    cur.execute(
        f'SELECT {columnas} FROM public.{tabla} WHERE id = %s',
        (id_registro,),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def insertar_persona_catalogo(cur, tipo: str, nombre: str) -> dict:
    tabla, tiene_cargo = _tabla_persona(tipo)
    if tiene_cargo:
        cur.execute(
            f'INSERT INTO public.{tabla} (nombre, activo) VALUES (%s, TRUE) '
            'RETURNING id, nombre, cargo, activo',
            (nombre,),
        )
    else:
        cur.execute(
            f'INSERT INTO public.{tabla} (nombre, activo) VALUES (%s, TRUE) '
            'RETURNING id, nombre, activo',
            (nombre,),
        )
    return dict(cur.fetchone())


def actualizar_persona_catalogo(cur, tipo: str, id_registro: int, nombre: str) -> dict | None:
    tabla, tiene_cargo = _tabla_persona(tipo)
    if tiene_cargo:
        cur.execute(
            f'SELECT id, nombre, cargo FROM public.{tabla} WHERE id = %s FOR UPDATE',
            (id_registro,),
        )
        actual = cur.fetchone()
        if not actual:
            return None
        anterior = str(actual.get('nombre') or '').strip()
        cur.execute(
            f'UPDATE public.{tabla} SET nombre = %s WHERE id = %s '
            'RETURNING id, nombre, cargo, activo',
            (nombre, id_registro),
        )
        fila = dict(cur.fetchone())
        if anterior and anterior.upper() != nombre.strip().upper():
            cur.execute("""
                UPDATE public.cabecera_lotes
                   SET responsable_tecnico = %s
                 WHERE UPPER(TRIM(responsable_tecnico)) = UPPER(%s)
            """, (nombre, anterior))
        return fila
    cur.execute(
        f'SELECT id, nombre FROM public.{tabla} WHERE id = %s FOR UPDATE',
        (id_registro,),
    )
    if not cur.fetchone():
        return None
    cur.execute(
        f'UPDATE public.{tabla} SET nombre = %s WHERE id = %s '
        'RETURNING id, nombre, activo',
        (nombre, id_registro),
    )
    return dict(cur.fetchone())


def cambiar_estado_persona_catalogo(cur, tipo: str, id_registro: int, activo: bool) -> dict | None:
    tabla, tiene_cargo = _tabla_persona(tipo)
    columnas = 'id, nombre, activo' + (', cargo' if tiene_cargo else '')
    cur.execute(
        f'UPDATE public.{tabla} SET activo = %s WHERE id = %s '
        f'RETURNING {columnas}',
        (bool(activo), id_registro),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def _fecha_iso(valor) -> str:
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)[:10] if valor else ''


def _prefijo_lote(lote) -> str:
    """Prefijo para agrupar lotes en el selector (ej. 69 de '69-10')."""
    texto = str(lote or '').strip()
    if not texto:
        return 'Otros'
    return texto.split('-')[0].strip() or 'Otros'


def listar_lotes_selector(cur=None) -> list[dict]:
    """Lotes de cabecera_lotes para selectores (activos primero)."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT c.id, c.lote, c.variedad, c.granja_prod, c.granja_lev,
                   c.tipo_galpon, c.marca_galpon, c.fecha_recepcion,
                   c.fecha_encasetamiento, e.nombre AS empresa,
                   COALESCE(le.estado, 'ACTIVO') AS estado
            FROM public.cabecera_lotes c
            LEFT JOIN public.empresas e ON e.id = c.empresa_id
            LEFT JOIN public.vw_lote_estado le ON le.id = c.id
            WHERE c.lote IS NOT NULL AND btrim(c.lote) <> ''
            ORDER BY CASE WHEN COALESCE(le.estado, 'ACTIVO') = 'ACTIVO' THEN 0 ELSE 1 END,
                     c.lote
        """)
        salida = []
        for r in cur.fetchall():
            d = dict(r)
            d['empresa'] = d.get('empresa') or ''
            d['variedad'] = d.get('variedad') or ''
            d['granja'] = d.get('granja_prod') or d.get('granja_lev') or ''
            d['galpon'] = d.get('marca_galpon') or ''
            d['fecha_recepcion'] = _fecha_iso(d.get('fecha_recepcion'))
            d['fecha_encasetamiento'] = _fecha_iso(d.get('fecha_encasetamiento'))
            d['fecha_base'] = d['fecha_recepcion'] or d['fecha_encasetamiento'] or ''
            d['prefijo'] = _prefijo_lote(d.get('lote'))
            salida.append(d)
        return salida
    finally:
        if propio:
            cur.close()
            conn.close()


def obtener_lote(id_lote: int, cur) -> dict | None:
    cur.execute("""
        SELECT c.id, c.lote, c.variedad, c.granja_prod, c.granja_lev,
               c.tipo_galpon, c.marca_galpon, c.fecha_recepcion,
               c.fecha_encasetamiento, e.nombre AS empresa,
               COALESCE(le.estado, 'ACTIVO') AS estado
        FROM public.cabecera_lotes c
        LEFT JOIN public.empresas e ON e.id = c.empresa_id
        LEFT JOIN public.vw_lote_estado le ON le.id = c.id
        WHERE c.id = %s
    """, (id_lote,))
    fila = cur.fetchone()
    if not fila:
        return None
    d = dict(fila)
    d['empresa'] = d.get('empresa') or ''
    d['granja'] = d.get('granja_prod') or d.get('granja_lev') or ''
    d['galpon'] = d.get('marca_galpon') or ''
    d['fecha_recepcion'] = _fecha_iso(d.get('fecha_recepcion'))
    d['fecha_encasetamiento'] = _fecha_iso(d.get('fecha_encasetamiento'))
    d['fecha_base'] = d['fecha_recepcion'] or d['fecha_encasetamiento'] or ''
    d['prefijo'] = _prefijo_lote(d.get('lote'))
    return d


def buscar_duplicado(cur, datos: dict, excluir_id: int | None = None) -> dict | None:
    """Busca una medición activa que choque con la llave lógica."""
    sql = """
        SELECT m.id, m.fecha, m.semana, m.codigo_historia, m.id_lote,
               m.id_enfermedad, m.id_kit, m.id_laboratorio,
               l.lote, enf.nombre AS enfermedad_nombre, kit.nombre AS kit_nombre
        FROM public.serologia_medicion m
        JOIN public.cabecera_lotes l ON l.id = m.id_lote
        JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad
        JOIN public.serologia_kit kit ON kit.id = m.id_kit
        WHERE m.anulado_en IS NULL
          AND upper(btrim(m.codigo_historia)) = upper(btrim(%s))
          AND m.id_lote = %s
          AND coalesce(upper(btrim(m.sububicacion_galpon)), '') =
              coalesce(upper(btrim(%s)), '')
          AND m.semana = %s
          AND m.id_enfermedad = %s
          AND m.id_kit = %s
    """
    params: list[Any] = [
        datos['codigo_historia'], datos['id_lote'], datos.get('sububicacion_galpon') or '',
        datos['semana'], datos['id_enfermedad'], datos['id_kit'],
    ]
    if excluir_id is not None:
        sql += ' AND m.id <> %s'
        params.append(excluir_id)
    sql += ' LIMIT 1'
    cur.execute(sql, tuple(params))
    fila = cur.fetchone()
    if not fila:
        return None
    d = dict(fila)
    d['fecha'] = _fecha_iso(d.get('fecha'))
    return d


def insertar_medicion(cur, datos: dict, usuario_id: int | None) -> int:
    columnas = [
        'fecha', 'codigo_historia', 'granja_sede', 'id_lote', 'sububicacion_galpon',
        'semana', 'id_enfermedad', 'id_laboratorio', 'id_kit',
        'media_g', 'cv_pct', 'minimo', 'maximo',
    ] + list(G_FIELDS) + [
        'muestras_negativas', 'muestras_dudosas', 'muestras_positivas',
        'media_aritmetica', 'desviacion_estandar', 'cutoff_sp',
        'id_reporte_laboratorio', 'lote_kit',
        'fecha_ingreso_lab', 'fecha_analisis_lab', 'fecha_emision_lab',
        'motivo_muestreo', 'vacuna_via', 'tratamiento_activo',
        'id_quien_diligencia', 'id_tecnico',
        'observaciones', 'creado_por', 'actualizado_por',
    ]
    valores = [
        datos['fecha'], datos['codigo_historia'], datos.get('granja_sede'),
        datos['id_lote'], datos.get('sububicacion_galpon'),
        datos['semana'], datos['id_enfermedad'], datos['id_laboratorio'], datos['id_kit'],
        datos['media_g'], datos['cv_pct'], datos['minimo'], datos['maximo'],
    ] + [datos.get(g, 0) for g in G_FIELDS] + [
        datos.get('muestras_negativas'),
        datos.get('muestras_dudosas'),
        datos.get('muestras_positivas'), datos.get('media_aritmetica'),
        datos.get('desviacion_estandar'), datos.get('cutoff_sp'),
        datos.get('id_reporte_laboratorio'), datos.get('lote_kit'),
        datos.get('fecha_ingreso_lab'), datos.get('fecha_analisis_lab'),
        datos.get('fecha_emision_lab'), datos.get('motivo_muestreo'),
        datos.get('vacuna_via'), datos.get('tratamiento_activo'),
        datos.get('id_quien_diligencia'), datos.get('id_tecnico'),
        datos.get('observaciones'), usuario_id, usuario_id,
    ]
    placeholders = ', '.join(['%s'] * len(columnas))
    cur.execute(
        f'INSERT INTO public.serologia_medicion ({", ".join(columnas)}) '
        f'VALUES ({placeholders}) RETURNING id',
        tuple(valores),
    )
    return cur.fetchone()['id']


def actualizar_medicion(cur, id_medicion: int, datos: dict, usuario_id: int | None) -> None:
    asignaciones = [
        'fecha = %s', 'codigo_historia = %s', 'granja_sede = %s',
        'id_lote = %s', 'sububicacion_galpon = %s', 'semana = %s',
        'id_enfermedad = %s', 'id_laboratorio = %s', 'id_kit = %s',
        'media_g = %s', 'cv_pct = %s', 'minimo = %s', 'maximo = %s',
    ]
    valores: list[Any] = [
        datos['fecha'], datos['codigo_historia'], datos.get('granja_sede'),
        datos['id_lote'], datos.get('sububicacion_galpon'), datos['semana'],
        datos['id_enfermedad'], datos['id_laboratorio'], datos['id_kit'],
        datos['media_g'], datos['cv_pct'], datos['minimo'], datos['maximo'],
    ]
    for g in G_FIELDS:
        asignaciones.append(f'{g} = %s')
        valores.append(datos.get(g, 0))
    campos_extra = (
        'muestras_negativas', 'muestras_dudosas', 'muestras_positivas',
        'media_aritmetica', 'desviacion_estandar', 'cutoff_sp',
        'id_reporte_laboratorio', 'lote_kit',
        'fecha_ingreso_lab', 'fecha_analisis_lab', 'fecha_emision_lab',
        'motivo_muestreo', 'vacuna_via', 'tratamiento_activo',
        'id_quien_diligencia', 'id_tecnico',
    )
    for campo in campos_extra:
        asignaciones.append(f'{campo} = %s')
        valores.append(datos.get(campo))
    asignaciones.append('observaciones = %s')
    valores.append(datos.get('observaciones'))
    asignaciones.extend(['actualizado_por = %s', 'actualizado_en = now()'])
    valores.extend([usuario_id, id_medicion])
    cur.execute(
        f'UPDATE public.serologia_medicion SET {", ".join(asignaciones)} '
        'WHERE id = %s AND anulado_en IS NULL RETURNING id',
        tuple(valores),
    )
    if not cur.fetchone():
        raise ValueError('La medición no existe o está anulada.')


def obtener_medicion(cur, id_medicion: int, incluir_anulada: bool = True) -> dict | None:
    sql = 'SELECT * FROM public.vw_serologia_medicion WHERE id = %s'
    if not incluir_anulada:
        sql += ' AND anulado_en IS NULL'
    cur.execute(sql, (id_medicion,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def anular_medicion(cur, id_medicion: int, motivo: str, usuario_id: int | None) -> bool:
    cur.execute("""
        UPDATE public.serologia_medicion
        SET anulado_en = now(), anulado_por = %s, motivo_anulacion = %s,
            actualizado_por = %s, actualizado_en = now()
        WHERE id = %s AND anulado_en IS NULL
        RETURNING id
    """, (usuario_id, motivo, usuario_id, id_medicion))
    return bool(cur.fetchone())


def actualizar_resaltado(
    cur, id_medicion: int, campo: str, valor: str | None, usuario_id: int | None,
) -> dict | None:
    """Persiste el resaltado manual (verde/rojo/NULL) de PG, MIN o MAX."""
    columnas = {
        'pg': 'pg_resaltado',
        'min': 'min_resaltado',
        'max': 'max_resaltado',
    }
    columna = columnas.get(str(campo or '').strip().lower())
    if not columna:
        raise ValueError('Campo de resaltado no válido.')
    cur.execute(
        f"""
        UPDATE public.serologia_medicion
        SET {columna} = %s, actualizado_por = %s, actualizado_en = now()
        WHERE id = %s AND anulado_en IS NULL
        RETURNING id, {columna} AS resaltado
        """,
        (valor, usuario_id, id_medicion),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def actualizar_pg_resaltado(
    cur, id_medicion: int, valor: str | None, usuario_id: int | None,
) -> dict | None:
    """Compatibilidad: actualiza el resaltado de la celda PG."""
    resultado = actualizar_resaltado(cur, id_medicion, 'pg', valor, usuario_id)
    if not resultado:
        return None
    return {'id': resultado['id'], 'pg_resaltado': resultado.get('resaltado')}


def obtener_adjunto(cur, id_medicion: int) -> dict | None:
    cur.execute("""
        SELECT id, id_medicion, nombre_original, nombre_archivo, ruta_relativa,
               mime, tamano_bytes, hash_sha256
        FROM public.serologia_adjunto
        WHERE id_medicion = %s
    """, (id_medicion,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def obtener_adjunto_por_id(cur, id_adjunto: int) -> dict | None:
    cur.execute("""
        SELECT a.id, a.id_medicion, a.nombre_original, a.nombre_archivo,
               a.ruta_relativa, a.mime, a.tamano_bytes, a.hash_sha256,
               m.anulado_en
        FROM public.serologia_adjunto a
        JOIN public.serologia_medicion m ON m.id = a.id_medicion
        WHERE a.id = %s
    """, (id_adjunto,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def insertar_adjunto(cur, id_medicion: int, info: dict, usuario_id: int | None) -> int:
    cur.execute("""
        INSERT INTO public.serologia_adjunto
            (id_medicion, nombre_original, nombre_archivo, ruta_relativa, mime,
             tamano_bytes, hash_sha256, subido_por)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        id_medicion, info['nombre_original'], info['nombre_archivo'],
        info['ruta_relativa'], info['mime'], info['tamano_bytes'],
        info['hash_sha256'], usuario_id,
    ))
    return cur.fetchone()['id']


def actualizar_adjunto(cur, id_medicion: int, info: dict, usuario_id: int | None) -> int:
    cur.execute("""
        UPDATE public.serologia_adjunto
        SET nombre_original = %s, nombre_archivo = %s, ruta_relativa = %s,
            mime = %s, tamano_bytes = %s, hash_sha256 = %s,
            subido_por = %s, creado_en = now()
        WHERE id_medicion = %s
        RETURNING id
    """, (
        info['nombre_original'], info['nombre_archivo'], info['ruta_relativa'],
        info['mime'], info['tamano_bytes'], info['hash_sha256'], usuario_id,
        id_medicion,
    ))
    fila = cur.fetchone()
    if fila:
        return fila['id']
    return insertar_adjunto(cur, id_medicion, info, usuario_id)


def eliminar_adjunto(cur, id_medicion: int) -> int | None:
    cur.execute('SELECT id FROM public.serologia_adjunto WHERE id_medicion = %s', (id_medicion,))
    fila = cur.fetchone()
    if not fila:
        return None
    cur.execute('DELETE FROM public.serologia_adjunto WHERE id_medicion = %s', (id_medicion,))
    return fila['id']


def _where_mediciones(filtros: dict, incluir_anuladas: bool) -> tuple[str, list[Any]]:
    condiciones: list[str] = []
    params: list[Any] = []
    if not incluir_anuladas:
        condiciones.append('m.anulado_en IS NULL')
    if filtros.get('lotes'):
        condiciones.append('m.id_lote = ANY(%s)')
        params.append(list(filtros['lotes']))
    if filtros.get('semana') is not None:
        condiciones.append('m.semana = %s')
        params.append(filtros['semana'])
    if filtros.get('fecha'):
        condiciones.append('m.fecha = %s')
        params.append(filtros['fecha'])
    if filtros.get('id_enfermedad'):
        condiciones.append('m.id_enfermedad = %s')
        params.append(filtros['id_enfermedad'])
    if filtros.get('id_laboratorio'):
        condiciones.append('m.id_laboratorio = %s')
        params.append(filtros['id_laboratorio'])
    if filtros.get('id_kit'):
        condiciones.append('m.id_kit = %s')
        params.append(filtros['id_kit'])
    if filtros.get('codigo'):
        codigo = filtros['codigo'].replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        condiciones.append("m.codigo_historia ILIKE %s ESCAPE '\\'")
        params.append(f'%{codigo}%')
    where = ' AND '.join(condiciones) if condiciones else '1=1'
    return where, params


def listar_semanas_disponibles(filtros: dict) -> list[int]:
    """Semanas distintas con mediciones activas que cumplen los filtros activos.

    Evalúa todos los filtros recibidos excepto ``semana``, de modo que el
    selector pueda ofrecer las semanas disponibles para los demás criterios.
    Las mediciones anuladas nunca se cuentan.
    """
    filtros_semanas = dict(filtros or {})
    filtros_semanas['semana'] = None
    filtros_semanas['incluir_anuladas'] = False
    where, params = _where_mediciones(filtros_semanas, False)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            f'SELECT DISTINCT m.semana FROM public.serologia_medicion m '
            f'WHERE {where} ORDER BY m.semana ASC',
            tuple(params),
        )
        return [int(r['semana']) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def listar_fechas_disponibles(filtros: dict) -> list[dict]:
    """Fechas con mediciones activas y su cantidad, para el calendario de filtros.

    Aplica todos los filtros activos excepto ``fecha`` para que el calendario
    pueda marcar los días disponibles del resto de la consulta.
    """
    filtros_fechas = dict(filtros or {})
    filtros_fechas['fecha'] = None
    filtros_fechas['incluir_anuladas'] = False
    where, params = _where_mediciones(filtros_fechas, False)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            f'SELECT m.fecha::text AS fecha, COUNT(*)::integer AS total '
            f'FROM public.vw_serologia_medicion m '
            f'WHERE {where} AND m.fecha IS NOT NULL '
            'GROUP BY m.fecha ORDER BY m.fecha ASC',
            tuple(params),
        )
        return [
            {'fecha': str(r['fecha'])[:10], 'total': int(r['total'] or 0)}
            for r in cur.fetchall()
        ]
    finally:
        cur.close()
        conn.close()


def opciones_filtros(filtros: dict) -> dict:
    """Opciones disponibles en cascada cruzada para los filtros activos.

    Cada dimensión se calcula aplicando todos los filtros activos excepto el
    propio, de modo que las opciones reflejen únicamente valores con
    mediciones activas compatibles con el resto de la selección.
    """
    filtros = dict(filtros or {})

    def _where_excluyendo(campo: str) -> tuple[str, list[Any]]:
        copia = dict(filtros)
        if campo == 'lotes':
            copia['lotes'] = []
        elif campo == 'semana':
            copia['semana'] = None
        elif campo == 'fecha':
            copia['fecha'] = None
        elif campo == 'id_enfermedad':
            copia['id_enfermedad'] = None
        elif campo == 'id_laboratorio':
            copia['id_laboratorio'] = None
        elif campo == 'id_kit':
            copia['id_kit'] = None
        elif campo == 'codigo':
            copia['codigo'] = None
        return _where_mediciones(copia, False)

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        where_lotes, params_lotes = _where_excluyendo('lotes')
        cur.execute(
            f'SELECT DISTINCT m.id_lote, m.lote '
            f'FROM public.vw_serologia_medicion m '
            f"WHERE {where_lotes} AND m.lote IS NOT NULL AND btrim(m.lote) <> '' "
            'ORDER BY m.lote ASC',
            tuple(params_lotes),
        )
        lotes = [
            {'id': int(r['id_lote'] or 0), 'lote': str(r['lote'] or '')}
            for r in cur.fetchall()
        ]

        where_enf, params_enf = _where_excluyendo('id_enfermedad')
        cur.execute(
            f'SELECT DISTINCT m.id_enfermedad, m.enfermedad_codigo, m.enfermedad_nombre '
            f'FROM public.vw_serologia_medicion m WHERE {where_enf} '
            'ORDER BY m.enfermedad_codigo ASC, m.enfermedad_nombre ASC',
            tuple(params_enf),
        )
        enfermedades = [
            {
                'id': int(r['id_enfermedad'] or 0),
                'codigo': str(r['enfermedad_codigo'] or ''),
                'nombre': str(r['enfermedad_nombre'] or ''),
            }
            for r in cur.fetchall()
        ]

        where_kit, params_kit = _where_excluyendo('id_kit')
        cur.execute(
            f'SELECT DISTINCT m.id_kit, m.kit_nombre '
            f'FROM public.vw_serologia_medicion m WHERE {where_kit} '
            'ORDER BY m.kit_nombre ASC, m.id_kit ASC',
            tuple(params_kit),
        )
        kits = [
            {'id': int(r['id_kit'] or 0), 'nombre': str(r['kit_nombre'] or '')}
            for r in cur.fetchall()
        ]

        where_lab, params_lab = _where_excluyendo('id_laboratorio')
        cur.execute(
            f'SELECT DISTINCT m.id_laboratorio, m.laboratorio_nombre '
            f'FROM public.vw_serologia_medicion m WHERE {where_lab} '
            'ORDER BY m.laboratorio_nombre ASC, m.id_laboratorio ASC',
            tuple(params_lab),
        )
        laboratorios = [
            {'id': int(r['id_laboratorio'] or 0), 'nombre': str(r['laboratorio_nombre'] or '')}
            for r in cur.fetchall()
        ]

        where_semana, params_semana = _where_excluyendo('semana')
        cur.execute(
            f'SELECT DISTINCT m.semana FROM public.vw_serologia_medicion m '
            f'WHERE {where_semana} ORDER BY m.semana ASC',
            tuple(params_semana),
        )
        semanas = [int(r['semana']) for r in cur.fetchall() if r['semana'] is not None]

        where_fecha, params_fecha = _where_excluyendo('fecha')
        cur.execute(
            f'SELECT m.fecha::text AS fecha, COUNT(*)::integer AS total '
            f'FROM public.vw_serologia_medicion m '
            f'WHERE {where_fecha} AND m.fecha IS NOT NULL '
            'GROUP BY m.fecha ORDER BY m.fecha ASC',
            tuple(params_fecha),
        )
        fechas = [
            {'fecha': str(r['fecha'])[:10], 'total': int(r['total'] or 0)}
            for r in cur.fetchall()
        ]

        where_codigo, params_codigo = _where_excluyendo('codigo')
        cur.execute(
            f'SELECT DISTINCT m.codigo_historia FROM public.vw_serologia_medicion m '
            f"WHERE {where_codigo} AND m.codigo_historia IS NOT NULL "
            "AND btrim(m.codigo_historia) <> '' "
            'ORDER BY m.codigo_historia ASC LIMIT 1500',
            tuple(params_codigo),
        )
        codigos = [str(r['codigo_historia'] or '') for r in cur.fetchall()]

        return {
            'lotes': lotes,
            'enfermedades': enfermedades,
            'kits': kits,
            'laboratorios': laboratorios,
            'semanas': semanas,
            'fechas': fechas,
            'codigos': codigos,
        }
    finally:
        cur.close()
        conn.close()


def listar_mediciones(
    filtros: dict,
    pagina: int = 1,
    por_pagina: int = 25,
    incluir_anuladas: bool = False,
) -> dict:
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        where, params = _where_mediciones(filtros, incluir_anuladas)
        cur.execute(f'SELECT COUNT(*)::integer AS total FROM public.vw_serologia_medicion m WHERE {where}', tuple(params))
        total = cur.fetchone()['total']
        pagina = max(1, int(pagina or 1))
        por_pagina = max(1, min(200, int(por_pagina or 25)))
        paginas = max(1, (total + por_pagina - 1) // por_pagina)
        if pagina > paginas:
            pagina = paginas
        offset = (pagina - 1) * por_pagina
        cur.execute(
            f'SELECT m.* FROM public.vw_serologia_medicion m WHERE {where} '
            'ORDER BY m.fecha DESC, m.id DESC LIMIT %s OFFSET %s',
            tuple(params + [por_pagina, offset]),
        )
        filas = [dict(r) for r in cur.fetchall()]
        return {
            'total': total,
            'pagina': pagina,
            'por_pagina': por_pagina,
            'paginas': paginas,
            'filas': filas,
        }
    finally:
        cur.close()
        conn.close()


def listar_mediciones_exportar(filtros: dict, incluir_anuladas: bool = False) -> list[dict]:
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        where, params = _where_mediciones(filtros, incluir_anuladas)
        cur.execute(
            f'SELECT m.* FROM public.vw_serologia_medicion m WHERE {where} '
            'ORDER BY m.fecha DESC, m.id DESC',
            tuple(params),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def listar_mediciones_vista(filtros: dict, incluir_anuladas: bool = False) -> list[dict]:
    """Todas las mediciones filtradas con el nombre de quien las registró.

    Se usa en la vista general agrupada por bloques y en los detalles
    ampliados. El orden definitivo se aplica luego en servicios.
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        where, params = _where_mediciones(filtros, incluir_anuladas)
        cur.execute(
            f'SELECT m.*, enf.orden AS enfermedad_orden, '
            'uc.nombre_completo AS creado_por_nombre, '
            'uc.username AS creado_por_username '
            'FROM public.vw_serologia_medicion m '
            'LEFT JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad '
            'LEFT JOIN public.usuarios uc ON uc.id = m.creado_por '
            f'WHERE {where} ORDER BY m.fecha DESC, m.id DESC',
            tuple(params),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def listar_reportes_activos(cur, excluir_id: int | None = None) -> list[dict]:
    """IDs de reporte de laboratorio ya usados en mediciones activas."""
    sql = """
        SELECT id, id_reporte_laboratorio, codigo_historia, fecha
        FROM public.serologia_medicion
        WHERE anulado_en IS NULL
          AND id_reporte_laboratorio IS NOT NULL
          AND btrim(id_reporte_laboratorio) <> ''
    """
    params: list[Any] = []
    if excluir_id is not None:
        sql += ' AND id <> %s'
        params.append(excluir_id)
    sql += ' ORDER BY id DESC'
    cur.execute(sql, tuple(params))
    return [dict(r) for r in cur.fetchall()]


# ---------------------------------------------------------------------------
# Análisis Enfermedad-Lote (hoja SEROLOGIAS-PRODUCCION)
# ---------------------------------------------------------------------------
def listar_enfermedades_analisis(cur=None) -> list[dict]:
    """Todas las enfermedades activas con su conteo de mediciones activas."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT e.id, e.codigo, e.nombre,
                   COUNT(m.id)::integer AS conteo_mediciones
            FROM public.serologia_enfermedad e
            LEFT JOIN public.serologia_medicion m
              ON m.id_enfermedad = e.id
             AND m.anulado_en IS NULL
            WHERE e.activo = TRUE
            GROUP BY e.id, e.codigo, e.nombre, e.orden
            ORDER BY e.orden, e.nombre, e.id
        """)
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_kits_analisis(enfermedad_id: int, cur=None) -> list[dict]:
    """Kits ELISA con mediciones activas para una enfermedad."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT k.id, k.nombre,
                   COUNT(m.id)::integer AS conteo_mediciones
            FROM public.serologia_kit k
            JOIN public.serologia_medicion m
              ON m.id_kit = k.id
             AND m.anulado_en IS NULL
             AND m.id_enfermedad = %s
            GROUP BY k.id, k.nombre, k.orden
            ORDER BY k.orden, k.nombre, k.id
        """, (enfermedad_id,))
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_lotes_analisis(
    enfermedad_id: int,
    kit_id: int | None = None,
    cur=None,
) -> list[dict]:
    """Lotes con mediciones activas para enfermedad y kit opcional.

    Incluye los metadatos que usa el selector de lotes del menú de filtros
    (estado, prefijo, fecha base y variedad) para reutilizarlo en el análisis.
    """
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT l.id, l.lote AS nombre,
                   l.variedad,
                   l.fecha_recepcion, l.fecha_encasetamiento,
                   COALESCE(le.estado, 'ACTIVO') AS estado,
                   COUNT(m.id)::integer AS conteo_mediciones,
                   MIN(m.semana)::integer AS semana_min,
                   MAX(m.semana)::integer AS semana_max
            FROM public.serologia_medicion m
            JOIN public.cabecera_lotes l ON l.id = m.id_lote
            LEFT JOIN public.vw_lote_estado le ON le.id = l.id
            WHERE m.anulado_en IS NULL
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [enfermedad_id]
        if kit_id is not None:
            sql += ' AND m.id_kit = %s'
            params.append(kit_id)
        sql += """
            GROUP BY l.id, l.lote, l.variedad, l.fecha_recepcion,
                     l.fecha_encasetamiento, le.estado
            ORDER BY MAX(m.fecha) DESC, l.lote DESC, l.id DESC
        """
        cur.execute(sql, tuple(params))
        salida = []
        for fila in cur.fetchall():
            d = dict(fila)
            d['nombre'] = str(d.get('nombre') or '')
            d['estado'] = str(d.get('estado') or 'ACTIVO')
            d['variedad'] = str(d.get('variedad') or '')
            d['fecha_recepcion'] = _fecha_iso(d.get('fecha_recepcion'))
            d['fecha_encasetamiento'] = _fecha_iso(d.get('fecha_encasetamiento'))
            d['fecha_base'] = d['fecha_recepcion'] or d['fecha_encasetamiento'] or ''
            d['prefijo'] = _prefijo_lote(d.get('nombre'))
            salida.append(d)
        return salida
    finally:
        if propio:
            cur.close()
            conn.close()


def obtener_referencias_analisis(
    enfermedad_id: int,
    kit_id: int | None = None,
    cur=None,
) -> dict:
    """Promedios históricos en vivo de Min, MediaG y Max (ignora NULL)."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT ROUND(AVG(m.minimo)::numeric, 1) AS ref_min,
                   ROUND(AVG(m.media_g)::numeric, 1) AS ref_prom_pg,
                   ROUND(AVG(m.maximo)::numeric, 1) AS ref_max,
                   COUNT(*) FILTER (
                       WHERE m.minimo IS NOT NULL
                          OR m.media_g IS NOT NULL
                          OR m.maximo IS NOT NULL
                   )::integer AS total_mediciones_ref,
                   COUNT(DISTINCT m.id_lote) FILTER (
                       WHERE m.minimo IS NOT NULL
                          OR m.media_g IS NOT NULL
                          OR m.maximo IS NOT NULL
                   )::integer AS total_lotes_ref,
                   COUNT(DISTINCT m.id_kit) FILTER (
                       WHERE m.minimo IS NOT NULL
                          OR m.media_g IS NOT NULL
                          OR m.maximo IS NOT NULL
                   )::integer AS kits_count
            FROM public.serologia_medicion m
            WHERE m.anulado_en IS NULL
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [enfermedad_id]
        if kit_id is not None:
            sql += ' AND m.id_kit = %s'
            params.append(kit_id)
        cur.execute(sql, tuple(params))
        fila = cur.fetchone()
        return dict(fila) if fila else {}
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_puntos_analisis(
    lote_id: int,
    enfermedad_id: int,
    kit_id: int | None = None,
    cur=None,
) -> list[dict]:
    """Mediciones del lote agrupadas por semana (promedios y conteo)."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT m.semana,
                   ROUND(AVG(m.media_g)::numeric, 2) AS media_g,
                   COUNT(*)::integer AS conteo_semana,
                   ROUND(AVG(m.cv_pct)::numeric, 2) AS cv_pct,
                   ROUND(AVG(m.minimo)::numeric, 2) AS minimo,
                   ROUND(AVG(m.maximo)::numeric, 2) AS maximo,
                   (array_agg(m.fecha ORDER BY m.fecha DESC, m.id DESC))[1] AS fecha,
                   (array_agg(m.codigo_historia ORDER BY m.fecha DESC, m.id DESC))[1] AS codigo_historia,
                   string_agg(DISTINCT k.nombre, ', ') AS kit_nombre,
                   CAST((array_agg(m.id ORDER BY m.fecha DESC, m.id DESC))[1] AS integer) AS medicion_id
            FROM public.serologia_medicion m
            JOIN public.serologia_kit k ON k.id = m.id_kit
            WHERE m.anulado_en IS NULL
              AND m.id_lote = %s
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [lote_id, enfermedad_id]
        if kit_id is not None:
            sql += ' AND m.id_kit = %s'
            params.append(kit_id)
        sql += ' GROUP BY m.semana ORDER BY m.semana ASC'
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_puntos_analisis_lotes(
    lote_ids: list[int],
    enfermedad_id: int,
    kit_id: int | None = None,
    cur=None,
) -> list[dict]:
    """Mediciones agrupadas por lote y semana para comparar varios lotes."""
    if not lote_ids:
        return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT m.id_lote,
                   m.semana,
                   ROUND(AVG(m.media_g)::numeric, 2) AS media_g,
                   COUNT(*)::integer AS conteo_semana,
                   ROUND(AVG(m.cv_pct)::numeric, 2) AS cv_pct,
                   ROUND(AVG(m.minimo)::numeric, 2) AS minimo,
                   ROUND(AVG(m.maximo)::numeric, 2) AS maximo,
                   (array_agg(m.fecha ORDER BY m.fecha DESC, m.id DESC))[1] AS fecha,
                   (array_agg(m.codigo_historia ORDER BY m.fecha DESC, m.id DESC))[1] AS codigo_historia,
                   string_agg(DISTINCT k.nombre, ', ') AS kit_nombre,
                   CAST((array_agg(m.id ORDER BY m.fecha DESC, m.id DESC))[1] AS integer) AS medicion_id
            FROM public.serologia_medicion m
            JOIN public.serologia_kit k ON k.id = m.id_kit
            WHERE m.anulado_en IS NULL
              AND m.id_lote = ANY(%s)
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [list(lote_ids), enfermedad_id]
        if kit_id is not None:
            sql += ' AND m.id_kit = %s'
            params.append(kit_id)
        sql += ' GROUP BY m.id_lote, m.semana ORDER BY m.id_lote ASC, m.semana ASC'
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_mediciones_por_ids(ids: list[int], cur=None) -> list[dict]:
    """Filas de la vista de mediciones para los IDs indicados."""
    if not ids:
        return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(
            'SELECT * FROM public.vw_serologia_medicion WHERE id = ANY(%s)',
            (list(ids),),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()
