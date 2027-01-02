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


SIN_ESPECIFICAR_FILTRO = 'sin_especificar'


def _es_sin_especificar(valor) -> bool:
    """True cuando el filtro solicita registros con catálogo NULL."""
    return str(valor or '').strip().lower() in ('sin_especificar', 'sin-especificar')


def _agregar_filtro_catalogo(
    sql: str,
    params: list[Any],
    columna: str,
    valor,
) -> tuple[str, list[Any]]:
    """Agrega el filtro de catálogo permitiendo el valor especial Sin especificar."""
    if valor is None:
        return sql, params
    if _es_sin_especificar(valor):
        return sql + f' AND {columna} IS NULL', params
    return sql + f' AND {columna} = %s', params + [int(valor)]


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
        # Una sola consulta (un solo viaje a la base) para los cuatro catálogos.
        partes = []
        for clave, (tabla, _etiqueta) in TABLAS_CATALOGO.items():
            filtro = '' if incluir_inactivos else ' WHERE activo = TRUE'
            partes.append(
                f"SELECT '{clave}'::text AS tipo, id, codigo, nombre, activo, orden "
                f'FROM public.{tabla}{filtro}'
            )
        cur.execute(
            ' UNION ALL '.join(partes) +
            ' ORDER BY tipo ASC, orden ASC, nombre ASC, id ASC'
        )
        salida = {clave: [] for clave in TABLAS_CATALOGO}
        for fila in cur.fetchall():
            item = dict(fila)
            tipo = item.pop('tipo')
            salida.setdefault(tipo, []).append(item)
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


def buscar_catalogo_duplicado(
    cur,
    tipo: str,
    codigo: str,
    nombre: str,
    excluir_id: int | None = None,
) -> dict | None:
    """Busca duplicados normalizados (código o nombre) en el catálogo rápido."""
    datos = CATALOGOS_RAPIDOS.get(tipo)
    if not datos:
        return None
    tabla = datos[0]
    sql = (
        f'SELECT id, codigo, nombre, activo FROM public.{tabla} '
        'WHERE (upper(btrim(codigo)) = upper(btrim(%s)) '
        '    OR lower(btrim(nombre)) = lower(btrim(%s))) '
    )
    params: list[Any] = [codigo, nombre]
    if excluir_id is not None:
        sql += 'AND id <> %s '
        params.append(int(excluir_id))
    sql += 'LIMIT 1'
    cur.execute(sql, tuple(params))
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


# Columna de serologia_medicion que referencia cada catálogo gestionable.
COLUMNA_MEDICION_CATALOGO_RAPIDO = {
    'enfermedad': 'id_enfermedad',
    'kit': 'id_kit',
    'laboratorio': 'id_laboratorio',
}


def _tabla_catalogo_rapido(tipo: str) -> tuple[str, str]:
    datos = CATALOGOS_RAPIDOS.get(tipo)
    columna = COLUMNA_MEDICION_CATALOGO_RAPIDO.get(tipo)
    if not datos or not columna:
        raise ValueError('Tipo de catálogo no válido.')
    return datos[0], columna


def listar_catalogo_rapido_admin(cur, tipo: str) -> list[dict]:
    """Lista todos los registros del catálogo con el conteo real de mediciones asociadas."""
    tabla, columna = _tabla_catalogo_rapido(tipo)
    cur.execute(
        f"""
        SELECT c.id, c.codigo, c.nombre, c.activo, c.orden,
               COUNT(m.id)::integer AS total_mediciones
        FROM public.{tabla} c
        LEFT JOIN public.serologia_medicion m
               ON m.{columna} = c.id
        GROUP BY c.id, c.codigo, c.nombre, c.activo, c.orden
        ORDER BY c.orden ASC, c.id ASC
        """
    )
    return [dict(r) for r in cur.fetchall()]


def obtener_catalogo_item_bloqueo(cur, tipo: str, item_id: int) -> dict | None:
    """Lee y bloquea un registro del catálogo para editarlo o eliminarlo con seguridad."""
    tabla, _columna = _tabla_catalogo_rapido(tipo)
    cur.execute(
        f'SELECT id, codigo, nombre, activo, orden '
        f'FROM public.{tabla} WHERE id = %s FOR UPDATE',
        (int(item_id),),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def contar_mediciones_catalogo(cur, tipo: str, item_id: int) -> int:
    """Cuenta todas las mediciones asociadas, incluidas históricas y anuladas."""
    _tabla, columna = _tabla_catalogo_rapido(tipo)
    cur.execute(
        f'SELECT COUNT(*)::integer AS total '
        f'FROM public.serologia_medicion WHERE {columna} = %s',
        (int(item_id),),
    )
    fila = cur.fetchone()
    return int(fila['total']) if fila else 0


def actualizar_catalogo_rapido(
    cur,
    tipo: str,
    item_id: int,
    codigo: str,
    nombre: str,
    activo: bool,
) -> dict | None:
    """Actualiza código, nombre y estado de un registro del catálogo rápido."""
    tabla, _columna = _tabla_catalogo_rapido(tipo)
    cur.execute(
        f'UPDATE public.{tabla} '
        'SET codigo = %s, nombre = %s, activo = %s '
        'WHERE id = %s '
        'RETURNING id, codigo, nombre, activo, orden',
        (codigo, nombre, bool(activo), int(item_id)),
    )
    fila = cur.fetchone()
    return dict(fila) if fila else None


def eliminar_catalogo_rapido(cur, tipo: str, item_id: int) -> bool:
    """Elimina físicamente un registro del catálogo rápido."""
    tabla, _columna = _tabla_catalogo_rapido(tipo)
    cur.execute(
        f'DELETE FROM public.{tabla} WHERE id = %s',
        (int(item_id),),
    )
    return bool(cur.rowcount)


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
    """Busca una medición activa que choque con la llave lógica.

    La llave de unicidad es (id_lote, semana, id_enfermedad,
    código/historia normalizado). No incluye sububicación ni kit ELISA.
    """
    sql = """
        SELECT m.id, m.fecha, m.creado_en, m.semana, m.codigo_historia,
               m.id_lote, m.id_enfermedad, m.id_kit, m.id_laboratorio,
               l.lote, enf.codigo AS enfermedad_codigo,
               enf.nombre AS enfermedad_nombre, kit.nombre AS kit_nombre
        FROM public.serologia_medicion m
        JOIN public.cabecera_lotes l ON l.id = m.id_lote
        JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad
        LEFT JOIN public.serologia_kit kit ON kit.id = m.id_kit
        WHERE m.anulado_en IS NULL
          AND m.id_lote = %s
          AND m.semana = %s
          AND m.id_enfermedad = %s
          AND upper(btrim(coalesce(m.codigo_historia, ''))) =
              upper(btrim(coalesce(%s, '')))
    """
    params: list[Any] = [
        datos['id_lote'], datos['semana'], datos['id_enfermedad'],
        datos.get('codigo_historia') or '',
    ]
    if excluir_id is not None:
        sql += ' AND m.id <> %s'
        params.append(excluir_id)
    sql += ' ORDER BY m.fecha DESC NULLS LAST, m.creado_en DESC, m.id DESC LIMIT 1'
    cur.execute(sql, tuple(params))
    fila = cur.fetchone()
    if not fila:
        return None
    d = dict(fila)
    d['fecha'] = _fecha_iso(d.get('fecha'))
    d['codigo_historia'] = str(d.get('codigo_historia') or '')
    return d


def listar_historico_reciente_lote(
    id_lote: int,
    limite: int = 10,
    cur=None,
) -> dict:
    """Últimas mediciones activas de un lote y total de mediciones activas.

    Devuelve las últimas ``limite`` filas ordenadas por fecha descendente
    (NULL al final), creación descendente e id descendente. El total cuenta
    todas las mediciones activas del lote, no solo las mostradas.
    """
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        try:
            id_lote_int = int(id_lote)
        except (TypeError, ValueError):
            return {'total': 0, 'mediciones': []}
        limite_int = max(1, min(100, int(limite or 10)))
        cur.execute("""
            WITH base AS (
                SELECT m.id AS id_medicion, m.fecha, m.semana, m.id_lote,
                       m.id_enfermedad, l.lote AS lote_codigo,
                       enf.codigo AS enfermedad_codigo,
                       enf.nombre AS enfermedad_nombre,
                       COALESCE(m.codigo_historia, '') AS codigo_historia,
                       m.media_g, m.creado_en,
                       COUNT(*) OVER()::integer AS total_activas
                FROM public.serologia_medicion m
                JOIN public.cabecera_lotes l ON l.id = m.id_lote
                JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad
                WHERE m.anulado_en IS NULL
                  AND m.id_lote = %s
            )
            SELECT * FROM base
            ORDER BY fecha DESC NULLS LAST, creado_en DESC, id_medicion DESC
            LIMIT %s
        """, (id_lote_int, limite_int))
        filas = [dict(r) for r in cur.fetchall()]
        total = int(filas[0].get('total_activas') or 0) if filas else 0
        return {'total': total, 'mediciones': filas}
    finally:
        if propio:
            cur.close()
            conn.close()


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
    if filtros.get('id_laboratorio') is not None and str(filtros.get('id_laboratorio')).strip() != '':
        if _es_sin_especificar(filtros['id_laboratorio']):
            condiciones.append('m.id_laboratorio IS NULL')
        else:
            condiciones.append('m.id_laboratorio = %s')
            params.append(int(filtros['id_laboratorio']))
    if filtros.get('id_kit') is not None and str(filtros.get('id_kit')).strip() != '':
        if _es_sin_especificar(filtros['id_kit']):
            condiciones.append('m.id_kit IS NULL')
        else:
            condiciones.append('m.id_kit = %s')
            params.append(int(filtros['id_kit']))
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

    where_lotes, params_lotes = _where_excluyendo('lotes')
    where_enf, params_enf = _where_excluyendo('id_enfermedad')
    where_kit, params_kit = _where_excluyendo('id_kit')
    where_lab, params_lab = _where_excluyendo('id_laboratorio')
    where_semana, params_semana = _where_excluyendo('semana')
    where_fecha, params_fecha = _where_excluyendo('fecha')
    where_codigo, params_codigo = _where_excluyendo('codigo')
    params = (
        list(params_lotes) + list(params_enf) + list(params_kit) +
        list(params_lab) + list(params_semana) + list(params_fecha) +
        list(params_codigo)
    )

    # Una sola pasada a la vista base (CTE materializada) y una sola consulta
    # que devuelve todas las opciones en cascada. Antes se ejecutaban 7
    # consultas independientes sobre vw_serologia_medicion más las consultas
    # de catálogos y lotes.
    sql = f"""
        WITH base AS MATERIALIZED (
            SELECT m.id_lote, m.semana, m.fecha, m.codigo_historia,
                   m.id_enfermedad, m.id_kit, m.id_laboratorio, m.anulado_en
            FROM public.serologia_medicion m
            WHERE m.anulado_en IS NULL
        )
        SELECT jsonb_build_object(
            'lotes', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                    'id', x.id, 'lote', x.lote,
                    'variedad', COALESCE(x.variedad, ''),
                    'granja_prod', COALESCE(x.granja_prod, ''),
                    'granja_lev', COALESCE(x.granja_lev, ''),
                    'tipo_galpon', COALESCE(x.tipo_galpon, ''),
                    'marca_galpon', COALESCE(x.marca_galpon, ''),
                    'fecha_recepcion', x.fecha_recepcion,
                    'fecha_encasetamiento', x.fecha_encasetamiento,
                    'empresa', COALESCE(x.empresa, ''),
                    'estado', COALESCE(x.estado, 'ACTIVO')
                ) ORDER BY x.lote), '[]'::jsonb)
                FROM (
                    SELECT DISTINCT ON (lm.id_lote)
                           lm.id_lote AS id, c.lote, c.variedad,
                           c.granja_prod, c.granja_lev, c.tipo_galpon,
                           c.marca_galpon, c.fecha_recepcion,
                           c.fecha_encasetamiento, e.nombre AS empresa,
                           le.estado
                    FROM (
                        SELECT DISTINCT m.id_lote
                        FROM base m
                        WHERE {where_lotes}
                    ) lm
                    JOIN public.cabecera_lotes c ON c.id = lm.id_lote
                    LEFT JOIN public.empresas e ON e.id = c.empresa_id
                    LEFT JOIN public.vw_lote_estado le ON le.id = c.id
                    WHERE c.lote IS NOT NULL AND btrim(c.lote) <> ''
                    ORDER BY lm.id_lote, c.lote
                ) x
            ),
            'enfermedades', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                    'id', x.id, 'codigo', x.codigo, 'nombre', x.nombre,
                    'activo', x.activo, 'orden', x.orden
                ) ORDER BY CASE UPPER(BTRIM(x.codigo))
                               WHEN 'IBV' THEN 1
                               WHEN 'ILT' THEN 2
                               WHEN 'NDV' THEN 3
                               ELSE 4 END,
                           x.codigo ASC, x.nombre ASC, x.id ASC), '[]'::jsonb)
                FROM (
                    SELECT e.id, e.codigo, e.nombre, e.activo, e.orden
                    FROM (
                        SELECT DISTINCT m.id_enfermedad
                        FROM base m
                        WHERE {where_enf}
                    ) em
                    JOIN public.serologia_enfermedad e ON e.id = em.id_enfermedad
                ) x
            ),
            'kits', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                    'id', x.id, 'codigo', x.codigo, 'nombre', x.nombre,
                    'activo', x.activo, 'orden', x.orden
                ) ORDER BY x.nombre ASC, x.id ASC), '[]'::jsonb)
                FROM (
                    SELECT k.id, k.codigo, k.nombre, k.activo, k.orden
                    FROM (
                        SELECT DISTINCT m.id_kit
                        FROM base m
                        WHERE {where_kit}
                    ) km
                    LEFT JOIN public.serologia_kit k ON k.id = km.id_kit
                ) x
            ),
            'laboratorios', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                    'id', x.id, 'codigo', x.codigo, 'nombre', x.nombre,
                    'activo', x.activo, 'orden', x.orden
                ) ORDER BY x.nombre ASC, x.id ASC), '[]'::jsonb)
                FROM (
                    SELECT l.id, l.codigo, l.nombre, l.activo, l.orden
                    FROM (
                        SELECT DISTINCT m.id_laboratorio
                        FROM base m
                        WHERE {where_lab}
                    ) lm
                    LEFT JOIN public.serologia_laboratorio l ON l.id = lm.id_laboratorio
                ) x
            ),
            'semanas', (
                SELECT COALESCE(jsonb_agg(x.semana ORDER BY x.semana ASC), '[]'::jsonb)
                FROM (
                    SELECT DISTINCT m.semana
                    FROM base m
                    WHERE {where_semana} AND m.semana IS NOT NULL
                ) x
            ),
            'fechas', (
                SELECT COALESCE(jsonb_agg(jsonb_build_object(
                    'fecha', x.fecha, 'total', x.total
                ) ORDER BY x.fecha ASC), '[]'::jsonb)
                FROM (
                    SELECT m.fecha::text AS fecha, COUNT(*)::integer AS total
                    FROM base m
                    WHERE {where_fecha} AND m.fecha IS NOT NULL
                    GROUP BY m.fecha
                ) x
            ),
            'codigos', (
                SELECT COALESCE(jsonb_agg(x.codigo_historia ORDER BY x.codigo_historia ASC), '[]'::jsonb)
                FROM (
                    SELECT DISTINCT m.codigo_historia
                    FROM base m
                    WHERE {where_codigo}
                      AND m.codigo_historia IS NOT NULL
                      AND btrim(m.codigo_historia) <> ''
                    ORDER BY m.codigo_historia ASC
                    LIMIT 1500
                ) x
            )
        ) AS opciones
    """

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute(sql, tuple(params))
        fila = cur.fetchone()
        datos = (fila or {}).get('opciones') or {}
        lotes = [
            {
                'id': int(item.get('id') or 0),
                'lote': str(item.get('lote') or ''),
                'variedad': str(item.get('variedad') or ''),
                'granja_prod': str(item.get('granja_prod') or ''),
                'granja_lev': str(item.get('granja_lev') or ''),
                'tipo_galpon': str(item.get('tipo_galpon') or ''),
                'marca_galpon': str(item.get('marca_galpon') or ''),
                'fecha_recepcion': item.get('fecha_recepcion'),
                'fecha_encasetamiento': item.get('fecha_encasetamiento'),
                'empresa': str(item.get('empresa') or ''),
                'estado': str(item.get('estado') or 'ACTIVO'),
            }
            for item in (datos.get('lotes') or [])
            if int(item.get('id') or 0) > 0
        ]
        enfermedades = [
            {
                'id': int(item.get('id') or 0),
                'codigo': str(item.get('codigo') or ''),
                'nombre': str(item.get('nombre') or ''),
                'activo': bool(item.get('activo')),
                'orden': int(item.get('orden') or 0),
            }
            for item in (datos.get('enfermedades') or [])
            if int(item.get('id') or 0) > 0
        ]
        kits = [
            {
                'id': int(item.get('id') or 0),
                'codigo': str(item.get('codigo') or ''),
                'nombre': str(item.get('nombre') or ''),
                'activo': bool(item.get('activo')),
                'orden': int(item.get('orden') or 0),
            }
            for item in (datos.get('kits') or [])
            if int(item.get('id') or 0) > 0
        ]
        laboratorios = [
            {
                'id': int(item.get('id') or 0),
                'codigo': str(item.get('codigo') or ''),
                'nombre': str(item.get('nombre') or ''),
                'activo': bool(item.get('activo')),
                'orden': int(item.get('orden') or 0),
            }
            for item in (datos.get('laboratorios') or [])
            if int(item.get('id') or 0) > 0
        ]
        semanas = [int(v) for v in (datos.get('semanas') or []) if v is not None]
        fechas = [
            {'fecha': str(item.get('fecha') or '')[:10], 'total': int(item.get('total') or 0)}
            for item in (datos.get('fechas') or [])
            if item.get('fecha')
        ]
        codigos = [str(v or '') for v in (datos.get('codigos') or []) if v]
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
        # Columnas estrictamente necesarias para el listado agrupado, los
        # gráficos y los modales de lote/bloque. El detalle individual completo
        # se consulta aparte mediante el endpoint /detalle.
        columnas_g = ', '.join(f'm.{g}' for g in G_FIELDS)
        cur.execute(
            'SELECT m.id, m.fecha, m.codigo_historia, m.id_lote, m.lote, '
            'm.sububicacion_galpon, m.semana, '
            'm.id_enfermedad, m.enfermedad_codigo, m.enfermedad_nombre, '
            'm.id_laboratorio, m.laboratorio_nombre, '
            'm.id_kit, m.kit_nombre, '
            'm.media_g, m.cv_pct, m.minimo, m.maximo, '
            f'{columnas_g}, '
            'm.observaciones, m.anulado_en, m.motivo_anulacion, '
            'm.pg_resaltado, m.min_resaltado, m.max_resaltado, '
            'm.id_adjunto, m.adjunto_nombre, '
            'm.granja_prod, m.granja_lev, m.variedad, '
            'enf.orden AS enfermedad_orden '
            'FROM public.vw_serologia_medicion m '
            'LEFT JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad '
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
# SEROLOGIAS-PRODUCCION (hoja SEROLOGIAS-PRODUCCION)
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
            ORDER BY CASE UPPER(BTRIM(e.codigo))
                         WHEN 'IBV' THEN 1
                         WHEN 'ILT' THEN 2
                         WHEN 'NDV' THEN 3
                         ELSE 4 END,
                     e.codigo ASC, e.nombre ASC, e.id ASC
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
            WITH kits AS (
                SELECT k.id, k.nombre, k.orden,
                       COUNT(m.id)::integer AS conteo_mediciones
                FROM public.serologia_kit k
                JOIN public.serologia_medicion m
                  ON m.id_kit = k.id
                 AND m.anulado_en IS NULL
                 AND m.id_enfermedad = %s
                GROUP BY k.id, k.nombre, k.orden
                HAVING COUNT(m.id) > 0
            )
            SELECT
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', k.id, 'nombre', k.nombre,
                        'conteo_mediciones', k.conteo_mediciones
                    ) ORDER BY k.orden, k.nombre, k.id)
                    FROM kits k
                ), '[]'::jsonb) AS kits,
                (SELECT COUNT(*)::integer FROM public.serologia_medicion m
                  WHERE m.anulado_en IS NULL
                    AND m.id_enfermedad = %s
                    AND m.id_kit IS NULL) AS total_nulos
        """, (enfermedad_id, enfermedad_id))
        fila = cur.fetchone() or {}
        salida = [
            {
                'id': int(k.get('id') or 0),
                'nombre': str(k.get('nombre') or ''),
                'conteo_mediciones': int(k.get('conteo_mediciones') or 0),
            }
            for k in (fila.get('kits') or [])
            if int(k.get('id') or 0) > 0
        ]
        total_nulos = int(fila.get('total_nulos') or 0)
        if total_nulos:
            salida.append({
                'id': SIN_ESPECIFICAR_FILTRO,
                'nombre': 'Sin especificar',
                'conteo_mediciones': total_nulos,
            })
        return salida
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
                   l.variedad, l.marca_galpon,
                   string_agg(DISTINCT NULLIF(BTRIM(m.sububicacion_galpon), ''), ' / ') AS sububicacion_galpon,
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
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
        sql += """
            GROUP BY l.id, l.lote, l.variedad, l.marca_galpon, l.fecha_recepcion,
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
            d['marca_galpon'] = str(d.get('marca_galpon') or '').strip()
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


def listar_lotes_x_enfermedad(cur=None) -> list[dict]:
    """Todos los lotes con mediciones activas, del más reciente al más antiguo."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT l.id, l.lote AS nombre,
                   l.variedad, l.marca_galpon,
                   string_agg(DISTINCT NULLIF(BTRIM(m.sububicacion_galpon), ''), ' / ') AS sububicacion_galpon,
                   l.fecha_recepcion, l.fecha_encasetamiento,
                   COALESCE(le.estado, 'ACTIVO') AS estado,
                   COUNT(m.id)::integer AS conteo_mediciones,
                   MIN(m.semana)::integer AS semana_min,
                   MAX(m.semana)::integer AS semana_max,
                   MAX(m.fecha) AS fecha_max
            FROM public.serologia_medicion m
            JOIN public.cabecera_lotes l ON l.id = m.id_lote
            LEFT JOIN public.vw_lote_estado le ON le.id = l.id
            WHERE m.anulado_en IS NULL
            GROUP BY l.id, l.lote, l.variedad, l.marca_galpon, l.fecha_recepcion,
                     l.fecha_encasetamiento, le.estado
            ORDER BY MAX(m.fecha) DESC, l.lote DESC, l.id DESC
        """)
        salida = []
        for fila in cur.fetchall():
            d = dict(fila)
            d['nombre'] = str(d.get('nombre') or '')
            d['estado'] = str(d.get('estado') or 'ACTIVO')
            d['variedad'] = str(d.get('variedad') or '')
            d['marca_galpon'] = str(d.get('marca_galpon') or '').strip()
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


def listar_kits_x_enfermedad(
    enfermedad_ids: list[int],
    lote_ids: list[int],
    cur=None,
) -> list[dict]:
    """Kits ELISA con mediciones activas dentro de las enfermedades/lotes elegidos."""
    if not enfermedad_ids or not lote_ids:
        return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT k.id, k.nombre, COUNT(m.id)::integer AS conteo_mediciones
            FROM public.serologia_kit k
            LEFT JOIN public.serologia_medicion m
              ON m.id_kit = k.id
             AND m.anulado_en IS NULL
             AND m.id_enfermedad = ANY(%s)
             AND m.id_lote = ANY(%s)
            GROUP BY k.id, k.nombre, k.orden
            HAVING COUNT(m.id) > 0
            ORDER BY k.orden, k.nombre, k.id
        """, (list(enfermedad_ids), list(lote_ids)))
        salida = [dict(r) for r in cur.fetchall()]
        cur.execute("""
            SELECT COUNT(*)::integer AS total
            FROM public.serologia_medicion m
            WHERE m.anulado_en IS NULL
              AND m.id_enfermedad = ANY(%s)
              AND m.id_lote = ANY(%s)
              AND m.id_kit IS NULL
        """, (list(enfermedad_ids), list(lote_ids)))
        fila_nulos = cur.fetchone()
        total_nulos = int((fila_nulos or {}).get('total') or 0)
        if total_nulos:
            salida.append({
                'id': SIN_ESPECIFICAR_FILTRO,
                'nombre': 'Sin especificar',
                'conteo_mediciones': total_nulos,
            })
        return salida
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_series_x_enfermedad(
    enfermedad_ids: list[int],
    lote_ids: list[int],
    kit_id: int | None = None,
    cur=None,
) -> list[dict]:
    """Puntos por enfermedad/lote/semana con promedio real de MediaG (redondeado a 1)."""
    if not enfermedad_ids or not lote_ids:
        return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT m.id_enfermedad,
                   m.id_lote,
                   m.semana,
                   ROUND(AVG(m.media_g)::numeric, 1) AS media_g,
                   COUNT(*)::integer AS conteo_semana,
                   ROUND(AVG(m.cv_pct)::numeric, 2) AS cv_pct,
                   ROUND(AVG(m.minimo)::numeric, 2) AS minimo,
                   ROUND(AVG(m.maximo)::numeric, 2) AS maximo,
                   (array_agg(m.fecha ORDER BY m.fecha DESC, m.id DESC))[1] AS fecha,
                   (array_agg(m.codigo_historia ORDER BY m.fecha DESC, m.id DESC))[1] AS codigo_historia,
                   string_agg(DISTINCT COALESCE(NULLIF(BTRIM(k.nombre), ''), 'Sin especificar'), ', ') AS kit_nombre,
                   CAST((array_agg(m.id ORDER BY m.fecha DESC, m.id DESC))[1] AS integer) AS medicion_id
            FROM public.serologia_medicion m
            LEFT JOIN public.serologia_kit k ON k.id = m.id_kit
            WHERE m.anulado_en IS NULL
              AND m.id_enfermedad = ANY(%s)
              AND m.id_lote = ANY(%s)
        """
        params: list[Any] = [list(enfermedad_ids), list(lote_ids)]
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
        sql += """
            GROUP BY m.id_enfermedad, m.id_lote, m.semana
            ORDER BY m.id_enfermedad ASC, m.id_lote ASC, m.semana ASC
        """
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]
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
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
        cur.execute(sql, tuple(params))
        fila = cur.fetchone()
        return dict(fila) if fila else {}
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_valores_referencias_analisis(
    enfermedad_id: int,
    kit_id: int | None = None,
    lote_ids=None,
    cur=None,
    semana_desde: int | None = None,
    semana_hasta: int | None = None,
) -> list[dict]:
    """Valores activos de minimo, media_g y maximo para las referencias filtradas."""
    if lote_ids is not None:
        ids_lotes = [int(x) for x in lote_ids if x is not None]
        if not ids_lotes:
            return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        sql = """
            SELECT m.id, m.id_lote, m.id_kit, m.minimo, m.media_g, m.maximo
            FROM public.serologia_medicion m
            WHERE m.anulado_en IS NULL
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [enfermedad_id]
        if lote_ids is not None:
            sql += ' AND m.id_lote = ANY(%s)'
            params.append(ids_lotes)
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
        if semana_desde is not None:
            sql += ' AND m.semana >= %s'
            params.append(int(semana_desde))
        if semana_hasta is not None:
            sql += ' AND m.semana <= %s'
            params.append(int(semana_hasta))
        sql += ' ORDER BY m.id ASC'
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]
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
                   string_agg(DISTINCT COALESCE(NULLIF(BTRIM(k.nombre), ''), 'Sin especificar'), ', ') AS kit_nombre,
                   CAST((array_agg(m.id ORDER BY m.fecha DESC, m.id DESC))[1] AS integer) AS medicion_id
            FROM public.serologia_medicion m
            LEFT JOIN public.serologia_kit k ON k.id = m.id_kit
            WHERE m.anulado_en IS NULL
              AND m.id_lote = %s
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [lote_id, enfermedad_id]
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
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
    semana_desde: int | None = None,
    semana_hasta: int | None = None,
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
                   string_agg(DISTINCT COALESCE(NULLIF(BTRIM(k.nombre), ''), 'Sin especificar'), ', ') AS kit_nombre,
                   CAST((array_agg(m.id ORDER BY m.fecha DESC, m.id DESC))[1] AS integer) AS medicion_id
            FROM public.serologia_medicion m
            LEFT JOIN public.serologia_kit k ON k.id = m.id_kit
            WHERE m.anulado_en IS NULL
              AND m.id_lote = ANY(%s)
              AND m.id_enfermedad = %s
        """
        params: list[Any] = [list(lote_ids), enfermedad_id]
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                sql += ' AND m.id_kit IS NULL'
            else:
                sql += ' AND m.id_kit = %s'
                params.append(int(kit_id))
        if semana_desde is not None:
            sql += ' AND m.semana >= %s'
            params.append(int(semana_desde))
        if semana_hasta is not None:
            sql += ' AND m.semana <= %s'
            params.append(int(semana_hasta))
        sql += ' GROUP BY m.id_lote, m.semana ORDER BY m.id_lote ASC, m.semana ASC'
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]
    finally:
        if propio:
            cur.close()
            conn.close()


def _mortalidad_desde_json(filas_json) -> dict[int, dict[int, dict]]:
    """Convierte filas JSON de bd_vargas al mapa lote -> semana -> porcentajes."""
    salida: dict[int, dict[int, dict]] = {}
    for fila in (filas_json or []):
        try:
            id_lote = int(fila.get('id_lote') or 0)
            semana = int(fila.get('sem_prod') or 0)
        except (TypeError, ValueError):
            continue
        if not id_lote or semana <= 0:
            continue

        def _pct(bruto):
            texto = str(bruto if bruto is not None else '').strip().replace(',', '.')
            if not texto:
                return None
            try:
                numero = float(texto)
            except ValueError:
                return None
            if numero != numero or numero in (float('inf'), float('-inf')):
                return None
            return numero

        salida.setdefault(id_lote, {})[semana] = {
            'semanal': _pct(fila.get('percent_mort_sem')),
            'acumulada': _pct(fila.get('percent_mort_acum')),
        }
    return salida


def _normalizar_lote_analisis_json(item: dict) -> dict:
    """Normaliza un lote de análisis recibido como JSON de PostgreSQL."""
    d = dict(item or {})
    d['nombre'] = str(d.get('nombre') or '')
    d['estado'] = str(d.get('estado') or 'ACTIVO')
    d['variedad'] = str(d.get('variedad') or '')
    d['marca_galpon'] = str(d.get('marca_galpon') or '').strip()
    d['fecha_recepcion'] = _fecha_iso(d.get('fecha_recepcion'))
    d['fecha_encasetamiento'] = _fecha_iso(d.get('fecha_encasetamiento'))
    d['fecha_base'] = d['fecha_recepcion'] or d['fecha_encasetamiento'] or ''
    d['prefijo'] = _prefijo_lote(d.get('nombre'))
    return d


def listar_contexto_analisis(cur=None) -> dict:
    """Enfermedades activas con sus kits y mediciones en una sola consulta."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            WITH enfermedades_base AS (
                SELECT e.id, e.codigo, e.nombre, e.orden,
                       COUNT(m.id)::integer AS conteo_mediciones
                FROM public.serologia_enfermedad e
                LEFT JOIN public.serologia_medicion m
                  ON m.id_enfermedad = e.id AND m.anulado_en IS NULL
                WHERE e.activo = TRUE
                GROUP BY e.id, e.codigo, e.nombre, e.orden
            ),
            kits_base AS (
                SELECT k.id, k.nombre, k.orden, m.id_enfermedad,
                       COUNT(m.id)::integer AS conteo_mediciones
                FROM public.serologia_kit k
                JOIN public.serologia_medicion m
                  ON m.id_kit = k.id
                 AND m.anulado_en IS NULL
                GROUP BY k.id, k.nombre, k.orden, m.id_enfermedad
                HAVING COUNT(m.id) > 0
            ),
            nulos AS (
                SELECT m.id_enfermedad, COUNT(*)::integer AS total_kit_nulos
                FROM public.serologia_medicion m
                WHERE m.anulado_en IS NULL AND m.id_kit IS NULL
                GROUP BY m.id_enfermedad
            )
            SELECT COALESCE(jsonb_agg(jsonb_build_object(
                'id', e.id, 'codigo', e.codigo, 'nombre', e.nombre,
                'conteo_mediciones', e.conteo_mediciones,
                'total_kit_nulos', COALESCE(n.total_kit_nulos, 0),
                'kits', COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', k.id, 'nombre', k.nombre,
                        'conteo_mediciones', k.conteo_mediciones
                    ) ORDER BY k.orden, k.nombre, k.id)
                    FROM kits_base k
                    WHERE k.id_enfermedad = e.id
                ), '[]'::jsonb)
            ) ORDER BY CASE UPPER(BTRIM(e.codigo))
                           WHEN 'IBV' THEN 1 WHEN 'ILT' THEN 2
                           WHEN 'NDV' THEN 3 ELSE 4 END,
                       e.codigo ASC, e.nombre ASC, e.id ASC), '[]'::jsonb) AS enfermedades
            FROM enfermedades_base e
            LEFT JOIN nulos n ON n.id_enfermedad = e.id
        """)
        fila = cur.fetchone() or {}
        enfermedades = []
        for e in (fila.get('enfermedades') or []):
            item_id = int(e.get('id') or 0)
            if not item_id:
                continue
            disease = {
                'id': item_id,
                'codigo': str(e.get('codigo') or ''),
                'nombre': str(e.get('nombre') or ''),
                'conteo_mediciones': int(e.get('conteo_mediciones') or 0),
                'kits': [
                    {
                        'id': int(k.get('id') or 0),
                        'nombre': str(k.get('nombre') or ''),
                        'conteo_mediciones': int(k.get('conteo_mediciones') or 0),
                    }
                    for k in (e.get('kits') or [])
                    if int(k.get('id') or 0) > 0
                ],
            }
            total_nulos = int(e.get('total_kit_nulos') or 0)
            if total_nulos:
                disease['kits'].append({
                    'id': SIN_ESPECIFICAR_FILTRO,
                    'nombre': 'Sin especificar',
                    'conteo_mediciones': total_nulos,
                })
            enfermedades.append(disease)
        return {'enfermedades': enfermedades}
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_contexto_x_enfermedad(cur=None) -> dict:
    """Enfermedades activas y lotes con mediciones activas en una sola consulta."""
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            WITH enfermedades_base AS (
                SELECT e.id, e.codigo, e.nombre, e.orden,
                       COUNT(m.id)::integer AS conteo_mediciones
                FROM public.serologia_enfermedad e
                LEFT JOIN public.serologia_medicion m
                  ON m.id_enfermedad = e.id AND m.anulado_en IS NULL
                WHERE e.activo = TRUE
                GROUP BY e.id, e.codigo, e.nombre, e.orden
            ),
            lotes_base AS (
                SELECT l.id, l.lote AS nombre, l.variedad, l.marca_galpon,
                       string_agg(DISTINCT NULLIF(BTRIM(m.sububicacion_galpon), ''), ' / ') AS sububicacion_galpon,
                       l.fecha_recepcion, l.fecha_encasetamiento,
                       COALESCE(le.estado, 'ACTIVO') AS estado,
                       COUNT(m.id)::integer AS conteo_mediciones,
                       MIN(m.semana)::integer AS semana_min,
                       MAX(m.semana)::integer AS semana_max,
                       MAX(m.fecha) AS fecha_max
                FROM public.serologia_medicion m
                JOIN public.cabecera_lotes l ON l.id = m.id_lote
                LEFT JOIN public.vw_lote_estado le ON le.id = l.id
                WHERE m.anulado_en IS NULL
                GROUP BY l.id, l.lote, l.variedad, l.marca_galpon, l.fecha_recepcion,
                         l.fecha_encasetamiento, le.estado
            )
            SELECT
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', e.id, 'codigo', e.codigo, 'nombre', e.nombre,
                        'conteo_mediciones', e.conteo_mediciones
                    ) ORDER BY CASE UPPER(BTRIM(e.codigo))
                                   WHEN 'IBV' THEN 1 WHEN 'ILT' THEN 2
                                   WHEN 'NDV' THEN 3 ELSE 4 END,
                               e.codigo ASC, e.nombre ASC, e.id ASC)
                    FROM enfermedades_base e
                ), '[]'::jsonb) AS enfermedades,
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', x.id, 'nombre', x.nombre, 'variedad', x.variedad,
                        'marca_galpon', x.marca_galpon,
                        'sububicacion_galpon', x.sububicacion_galpon,
                        'fecha_recepcion', x.fecha_recepcion,
                        'fecha_encasetamiento', x.fecha_encasetamiento,
                        'estado', x.estado, 'conteo_mediciones', x.conteo_mediciones,
                        'semana_min', x.semana_min, 'semana_max', x.semana_max
                    ) ORDER BY x.fecha_max DESC, x.nombre DESC, x.id DESC)
                    FROM lotes_base x
                ), '[]'::jsonb) AS lotes
        """)
        fila = cur.fetchone() or {}
        enfermedades = [
            {
                'id': int(e.get('id') or 0),
                'codigo': str(e.get('codigo') or ''),
                'nombre': str(e.get('nombre') or ''),
                'conteo_mediciones': int(e.get('conteo_mediciones') or 0),
            }
            for e in (fila.get('enfermedades') or [])
            if int(e.get('id') or 0) > 0
        ]
        lotes = [
            _normalizar_lote_analisis_json(item)
            for item in (fila.get('lotes') or [])
            if int(item.get('id') or 0) > 0
        ]
        return {'enfermedades': enfermedades, 'lotes': lotes}
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_datos_analisis_lotes(
    lote_ids: list[int],
    enfermedad_id: int,
    kit_id: int | None = None,
    cur=None,
    semana_desde: int | None = None,
    semana_hasta: int | None = None,
) -> dict:
    """Valores de referencia, puntos agrupados y mortalidad en una consulta."""
    if not lote_ids:
        return {'valores': [], 'puntos': [], 'mortalidad': {}}
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        filtros = []
        params: list[Any] = [list(lote_ids), enfermedad_id]
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                filtros.append('AND m.id_kit IS NULL')
            else:
                filtros.append('AND m.id_kit = %s')
                params.append(int(kit_id))
        if semana_desde is not None:
            filtros.append('AND m.semana >= %s')
            params.append(int(semana_desde))
        if semana_hasta is not None:
            filtros.append('AND m.semana <= %s')
            params.append(int(semana_hasta))
        extra = ' '.join(filtros)
        sql = f"""
            WITH base AS (
                SELECT m.id, m.id_lote, m.id_kit, m.semana, m.media_g, m.minimo,
                       m.maximo, m.cv_pct, m.fecha, m.codigo_historia,
                       k.nombre AS kit_nombre
                FROM public.serologia_medicion m
                LEFT JOIN public.serologia_kit k ON k.id = m.id_kit
                WHERE m.anulado_en IS NULL
                  AND m.id_lote = ANY(%s)
                  AND m.id_enfermedad = %s
                  {extra}
            ),
            pares AS (SELECT DISTINCT id_lote, semana FROM base)
            SELECT
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', b.id, 'id_lote', b.id_lote, 'id_kit', b.id_kit,
                        'minimo', b.minimo, 'media_g', b.media_g, 'maximo', b.maximo
                    ) ORDER BY b.id)
                    FROM base b
                ), '[]'::jsonb) AS valores,
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id_lote', x.id_lote, 'semana', x.semana,
                        'media_g', x.media_g, 'conteo_semana', x.conteo_semana,
                        'cv_pct', x.cv_pct, 'minimo', x.minimo, 'maximo', x.maximo,
                        'fecha', x.fecha, 'codigo_historia', x.codigo_historia,
                        'kit_nombre', x.kit_nombre, 'medicion_id', x.medicion_id
                    ) ORDER BY x.id_lote ASC, x.semana ASC)
                    FROM (
                        SELECT b.id_lote, b.semana,
                               ROUND(AVG(b.media_g)::numeric, 2) AS media_g,
                               COUNT(*)::integer AS conteo_semana,
                               ROUND(AVG(b.cv_pct)::numeric, 2) AS cv_pct,
                               ROUND(AVG(b.minimo)::numeric, 2) AS minimo,
                               ROUND(AVG(b.maximo)::numeric, 2) AS maximo,
                               (array_agg(b.fecha ORDER BY b.fecha DESC, b.id DESC))[1] AS fecha,
                               (array_agg(b.codigo_historia ORDER BY b.fecha DESC, b.id DESC))[1] AS codigo_historia,
                               string_agg(DISTINCT COALESCE(NULLIF(BTRIM(b.kit_nombre), ''), 'Sin especificar'), ', ') AS kit_nombre,
                               CAST((array_agg(b.id ORDER BY b.fecha DESC, b.id DESC))[1] AS integer) AS medicion_id
                        FROM base b
                        GROUP BY b.id_lote, b.semana
                    ) x
                ), '[]'::jsonb) AS puntos,
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id_lote', v.id_lote, 'sem_prod', v.sem_prod,
                        'percent_mort_sem', v.percent_mort_sem,
                        'percent_mort_acum', v.percent_mort_acum
                    ) ORDER BY v.id_lote ASC, v.sem_prod ASC)
                    FROM public.bd_vargas v
                    JOIN pares p ON p.id_lote = v.id_lote AND p.semana = v.sem_prod
                ), '[]'::jsonb) AS mortalidad
        """
        cur.execute(sql, tuple(params))
        fila = cur.fetchone() or {}
        return {
            'valores': list(fila.get('valores') or []),
            'puntos': list(fila.get('puntos') or []),
            'mortalidad': _mortalidad_desde_json(fila.get('mortalidad') or []),
        }
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_kits_x_enfermedad_completo(enfermedad_ids: list[int], lote_ids: list[int], cur=None) -> list[dict]:
    """Kits con conteo y opción Sin especificar en una sola consulta."""
    if not enfermedad_ids or not lote_ids:
        return []
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            WITH base AS (
                SELECT m.id_kit
                FROM public.serologia_medicion m
                WHERE m.anulado_en IS NULL
                  AND m.id_enfermedad = ANY(%s)
                  AND m.id_lote = ANY(%s)
            ),
            kits AS (
                SELECT k.id, k.nombre, k.orden,
                       COUNT(b.id_kit)::integer AS conteo_mediciones
                FROM public.serologia_kit k
                JOIN base b ON b.id_kit = k.id
                GROUP BY k.id, k.nombre, k.orden
                HAVING COUNT(b.id_kit) > 0
            )
            SELECT
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', k.id, 'nombre', k.nombre,
                        'conteo_mediciones', k.conteo_mediciones
                    ) ORDER BY k.orden, k.nombre, k.id)
                    FROM kits k
                ), '[]'::jsonb) AS kits,
                (SELECT COUNT(*)::integer FROM base WHERE id_kit IS NULL) AS total_nulos
        """, (list(enfermedad_ids), list(lote_ids)))
        fila = cur.fetchone() or {}
        salida = [
            {
                'id': _id_catalogo_json(k.get('id')),
                'nombre': str(k.get('nombre') or ''),
                'conteo_mediciones': int(k.get('conteo_mediciones') or 0),
            }
            for k in (fila.get('kits') or [])
            if int(k.get('id') or 0) > 0
        ]
        total_nulos = int(fila.get('total_nulos') or 0)
        if total_nulos:
            salida.append({
                'id': SIN_ESPECIFICAR_FILTRO,
                'nombre': 'Sin especificar',
                'conteo_mediciones': total_nulos,
            })
        return salida
    finally:
        if propio:
            cur.close()
            conn.close()


def listar_datos_x_enfermedad(
    enfermedad_ids: list[int],
    lote_ids: list[int],
    kit_id: int | None = None,
    cur=None,
) -> dict:
    """Series agrupadas y mortalidad de bd_vargas en una sola consulta."""
    if not enfermedad_ids or not lote_ids:
        return {'filas': [], 'mortalidad': {}}
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        extra = ''
        params: list[Any] = [list(enfermedad_ids), list(lote_ids)]
        if kit_id is not None:
            if _es_sin_especificar(kit_id):
                extra = 'AND m.id_kit IS NULL'
            else:
                extra = 'AND m.id_kit = %s'
                params.append(int(kit_id))
        sql = f"""
            WITH base AS (
                SELECT m.id, m.id_enfermedad, m.id_lote, m.id_kit, m.semana,
                       m.media_g, m.cv_pct, m.minimo, m.maximo, m.fecha,
                       m.codigo_historia, k.nombre AS kit_nombre
                FROM public.serologia_medicion m
                LEFT JOIN public.serologia_kit k ON k.id = m.id_kit
                WHERE m.anulado_en IS NULL
                  AND m.id_enfermedad = ANY(%s)
                  AND m.id_lote = ANY(%s)
                  {extra}
            ),
            pares AS (SELECT DISTINCT id_lote, semana FROM base)
            SELECT
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id_enfermedad', x.id_enfermedad, 'id_lote', x.id_lote,
                        'semana', x.semana, 'media_g', x.media_g,
                        'conteo_semana', x.conteo_semana, 'cv_pct', x.cv_pct,
                        'minimo', x.minimo, 'maximo', x.maximo, 'fecha', x.fecha,
                        'codigo_historia', x.codigo_historia,
                        'kit_nombre', x.kit_nombre, 'medicion_id', x.medicion_id
                    ) ORDER BY x.id_enfermedad ASC, x.id_lote ASC, x.semana ASC)
                    FROM (
                        SELECT b.id_enfermedad, b.id_lote, b.semana,
                               ROUND(AVG(b.media_g)::numeric, 1) AS media_g,
                               COUNT(*)::integer AS conteo_semana,
                               ROUND(AVG(b.cv_pct)::numeric, 2) AS cv_pct,
                               ROUND(AVG(b.minimo)::numeric, 2) AS minimo,
                               ROUND(AVG(b.maximo)::numeric, 2) AS maximo,
                               (array_agg(b.fecha ORDER BY b.fecha DESC, b.id DESC))[1] AS fecha,
                               (array_agg(b.codigo_historia ORDER BY b.fecha DESC, b.id DESC))[1] AS codigo_historia,
                               string_agg(DISTINCT COALESCE(NULLIF(BTRIM(b.kit_nombre), ''), 'Sin especificar'), ', ') AS kit_nombre,
                               CAST((array_agg(b.id ORDER BY b.fecha DESC, b.id DESC))[1] AS integer) AS medicion_id
                        FROM base b
                        GROUP BY b.id_enfermedad, b.id_lote, b.semana
                    ) x
                ), '[]'::jsonb) AS filas,
                COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id_lote', v.id_lote, 'sem_prod', v.sem_prod,
                        'percent_mort_sem', v.percent_mort_sem,
                        'percent_mort_acum', v.percent_mort_acum
                    ) ORDER BY v.id_lote ASC, v.sem_prod ASC)
                    FROM public.bd_vargas v
                    JOIN pares p ON p.id_lote = v.id_lote AND p.semana = v.sem_prod
                ), '[]'::jsonb) AS mortalidad
        """
        cur.execute(sql, tuple(params))
        fila = cur.fetchone() or {}
        return {
            'filas': list(fila.get('filas') or []),
            'mortalidad': _mortalidad_desde_json(fila.get('mortalidad') or []),
        }
    finally:
        if propio:
            cur.close()
            conn.close()


def _id_catalogo_json(valor):
    """Convierte un id de catálogo a JSON conservando el valor especial."""
    if valor is None:
        return 0
    if isinstance(valor, str) and valor.strip().lower() in ('sin_especificar', 'sin-especificar'):
        return SIN_ESPECIFICAR_FILTRO
    try:
        return int(valor)
    except (TypeError, ValueError):
        return valor


def listar_mortalidad_bd_vargas(lote_ids, cur=None) -> dict[int, dict[int, dict]]:
    """Mortalidad semanal y acumulada (%) por lote/semana desde bd_vargas.

    Una sola consulta para todos los lotes seleccionados; no modifica datos.
    """
    ids = []
    for valor in (lote_ids or []):
        try:
            numero = int(valor)
        except (TypeError, ValueError):
            continue
        if numero > 0 and numero not in ids:
            ids.append(numero)
    if not ids:
        return {}
    propio = cur is None
    conn = None
    if propio:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""
            SELECT id_lote, sem_prod, percent_mort_sem, percent_mort_acum
            FROM public.bd_vargas
            WHERE id_lote = ANY(%s)
            ORDER BY id_lote ASC, sem_prod ASC
        """, (ids,))
        salida: dict[int, dict[int, dict]] = {}
        for fila in cur.fetchall():
            try:
                id_lote = int(fila.get('id_lote') or 0)
                semana = int(fila.get('sem_prod') or 0)
            except (TypeError, ValueError):
                continue
            if not id_lote or semana <= 0:
                continue

            def _porcentaje(bruto):
                texto = str(bruto if bruto is not None else '').strip().replace(',', '.')
                if not texto:
                    return None
                try:
                    numero = float(texto)
                except ValueError:
                    return None
                if numero != numero or numero in (float('inf'), float('-inf')):
                    return None
                return numero

            salida.setdefault(id_lote, {})[semana] = {
                'semanal': _porcentaje(fila.get('percent_mort_sem')),
                'acumulada': _porcentaje(fila.get('percent_mort_acum')),
            }
        return salida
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
