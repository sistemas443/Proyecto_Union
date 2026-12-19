# -*- coding: utf-8 -*-
"""Migra la hoja de vida de equipos a tablas consolidadas en master_ga.

Fuentes:
- Tablas existentes de AppSheet "Hoja de vida" por área:
  general_equipos_* / general_crear_* / general_mantenimiento_*.
- Libro AppSheet "CONTROL EQUIPOS DE SISTEMAS":
  respaldos/appsheet_necropsias/HOJA_VIDA_EQUIPOS.xlsx
  (hojas HOJA_DE_VIDA_EQUIPOS, CREAR_PRODUCTO y MANTENIMIENTOS).

El script es idempotente: recrea las tablas consolidadas y vuelve a cargar
toda la información existente.
"""
import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal

import pandas as pd

from models.base import get_ga_connection

BASE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(BASE, 'respaldos', 'appsheet_necropsias',
                    'HOJA_VIDA_EQUIPOS.xlsx')

TABLAS_DDL = [
    """
    DROP TABLE IF EXISTS general_hoja_vida_equipos CASCADE;
    CREATE TABLE general_hoja_vida_equipos (
        id TEXT PRIMARY KEY,
        origen TEXT NOT NULL,
        area TEXT,
        id_origen TEXT,
        id_producto TEXT,
        codigo_identificacion TEXT,
        nombre_equipo TEXT,
        marca TEXT,
        referencia TEXT,
        serie_modelo TEXT,
        capacidad TEXT,
        voltaje TEXT,
        amperaje TEXT,
        fase TEXT,
        rpm_entrada_salida TEXT,
        localizacion TEXT,
        proveedor TEXT,
        detalles_funcion TEXT,
        especificaciones TEXT,
        repuestos_lubricantes TEXT,
        fallas_comunes TEXT,
        disponibilidad_manuales TEXT,
        garantia_compra TEXT,
        precio NUMERIC,
        fecha_adquisicion DATE,
        fecha_registro DATE,
        imagen TEXT,
        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    DROP TABLE IF EXISTS general_hoja_vida_mantenimientos CASCADE;
    CREATE TABLE general_hoja_vida_mantenimientos (
        id TEXT PRIMARY KEY,
        origen TEXT NOT NULL,
        area TEXT,
        id_equipo TEXT,
        fecha DATE,
        persona_que_realiza TEXT,
        tipo_mantenimiento TEXT,
        componente_reparado TEXT,
        garantia TEXT,
        proximo_mantenimiento TEXT,
        observaciones TEXT,
        repuestos_usados TEXT,
        costo_reparacion NUMERIC,
        foto_evidencia TEXT,
        firma TEXT,
        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """,
    "CREATE INDEX idx_hoja_vida_equipos_area ON general_hoja_vida_equipos(area);",
    "CREATE INDEX idx_hoja_vida_mantenimientos_equipo "
    "ON general_hoja_vida_mantenimientos(id_equipo);",
]

AREAS_LEGACY = [
    {
        'area': 'Oficina',
        'equipos': 'general_equipos_de_oficina',
        'crear': 'general_crear_equipo_oficina',
        'mtto': 'general_mantenimiento_oficina',
        'id_equipo': 'id_equipo_oficina',
        'id_crear': 'id_equipo_oficina_creado',
        'id_mtto': 'id_mantenimientos_oficina',
    },
    {
        'area': 'Laboratorio',
        'equipos': 'general_equipos_laboratorio',
        'crear': 'general_crear_equipo_laboratorios',
        'mtto': 'general_mantenimiento_laboratorio',
        'id_equipo': 'id_equipo_laboratorio',
        'id_crear': 'id_equipo_laboratorio_creado',
        'id_mtto': 'id_mantenimientos_laboratorio',
    },
    {
        'area': 'PTAP',
        'equipos': 'general_equipos_ptap',
        'crear': 'general_crear_equipos_ptap',
        'mtto': 'general_mantenimiento_ptap',
        'id_equipo': 'id_equipo_ptap',
        'id_crear': 'id_equipo_ptap_creado',
        'id_mtto': 'id_mantenimientos_ptap',
    },
    {
        'area': 'Mortalidad',
        'equipos': 'general_equipos_mortalidad',
        'crear': 'general_crear_equipos_mortalidad',
        'mtto': 'general_mantenimiento_mortalidad',
        'id_equipo': 'id_equipo_mortalidad',
        'id_crear': 'id_equipo_mortalidad_creado',
        'id_mtto': 'id_mantenimientos_mortalidad',
    },
    {
        'area': 'Jardinería',
        'equipos': 'general_equipos_jardineria',
        'crear': 'general_crear_equipos_jardineria',
        'mtto': 'general_mantenimiento_jardineria',
        'id_equipo': 'id_equipo_jardineria',
        'id_crear': 'id_equipo_jardineria_creado',
        'id_mtto': 'id_mantenimientos_jardineria',
    },
    {
        'area': 'Invernadero',
        'equipos': 'general_equipos_invernadero',
        'crear': 'general_crear_equipos_invernadero',
        'mtto': 'general_mantenimiento_invernadero',
        'id_equipo': 'id_equipo_invernadero',
        'id_crear': 'id_equipo_invernadero_creado',
        'id_mtto': 'id_mantenimientos_invernadero',
    },
]


def txt(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def numero(valor):
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return valor
    texto = str(valor).strip().replace('$', '').replace(' ', '')
    if not texto or texto in ('N/A', '-', '—'):
        return None
    texto = re.sub(r'[^0-9,.\-]', '', texto)
    if not texto:
        return None
    if ',' in texto and '.' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    else:
        texto = texto.replace(',', '.')
    try:
        return Decimal(texto)
    except Exception:
        return None


def fecha(valor):
    if valor is None:
        return None
    if isinstance(valor, (datetime, pd.Timestamp)):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if not texto or texto.lower() in ('nan', 'nat', 'none'):
        return None
    if re.fullmatch(r'\d{5}(\.0+)?', texto):
        try:
            return date(1899, 12, 30) + timedelta(days=int(float(texto)))
        except Exception:
            return None
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', texto)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    for formato in ('%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(texto[:10], formato).date()
        except Exception:
            pass
    return None


def leer_tabla(cur, tabla):
    cur.execute(f'SELECT * FROM {tabla}')
    nombres = [d[0] for d in cur.description]
    return [dict(zip(nombres, fila)) for fila in cur.fetchall()]


def insertar_equipo(cur, registro):
    columnas = list(registro.keys())
    marcadores = ', '.join(['%s'] * len(columnas))
    cur.execute(
        f"INSERT INTO general_hoja_vida_equipos ({', '.join(columnas)}) "
        f"VALUES ({marcadores})",
        [registro[c] for c in columnas],
    )


def insertar_mantenimiento(cur, registro):
    columnas = list(registro.keys())
    marcadores = ', '.join(['%s'] * len(columnas))
    cur.execute(
        f"INSERT INTO general_hoja_vida_mantenimientos "
        f"({', '.join(columnas)}) VALUES ({marcadores})",
        [registro[c] for c in columnas],
    )


def migrar_legacy(cur):
    total_eq = total_mt = 0
    for cfg in AREAS_LEGACY:
        area = cfg['area']
        try:
            crear = leer_tabla(cur, cfg['crear'])
            equipos = leer_tabla(cur, cfg['equipos'])
            mtto = leer_tabla(cur, cfg['mtto'])
        except Exception as error:
            print('  [omitiendo %s] %s' % (area, error))
            continue
        by_crear = {}
        for reg in crear:
            by_crear[txt(reg.get(cfg['id_crear']))] = reg
        for reg in equipos:
            id_eq = txt(reg.get(cfg['id_equipo']))
            if not id_eq:
                continue
            ref = by_crear.get(txt(reg.get('id_nombre')), {})
            nombre = txt(reg.get('nombre_equipo')) or txt(ref.get('nombre_equipo'))
            insertar_equipo(cur, {
                'id': id_eq,
                'origen': 'AppSheet Hoja de Vida (por área)',
                'area': area,
                'id_origen': id_eq,
                'id_producto': txt(reg.get('id_nombre')),
                'codigo_identificacion': txt(reg.get('codigo_verificacion')),
                'nombre_equipo': nombre,
                'marca': txt(reg.get('marca')) or txt(ref.get('marca')),
                'referencia': txt(reg.get('referencia')) or txt(ref.get('referencia')),
                'serie_modelo': txt(reg.get('serie')) or txt(ref.get('serie')),
                'capacidad': txt(ref.get('capacidad')),
                'voltaje': txt(ref.get('voltaje')),
                'amperaje': txt(ref.get('amperaje')),
                'fase': txt(ref.get('fase')),
                'rpm_entrada_salida': txt(ref.get('rpm_de_entrada_y_salida')),
                'localizacion': None,
                'proveedor': txt(reg.get('proveedor')) or txt(ref.get('proveedor')),
                'detalles_funcion': txt(ref.get('detalles_y_funcion_del_equipo')),
                'especificaciones': txt(ref.get('especificaciones')),
                'repuestos_lubricantes': None,
                'fallas_comunes': txt(reg.get('fallas_comunes_de_este_equipo')),
                'disponibilidad_manuales': None,
                'garantia_compra': txt(ref.get('garantia_compra')),
                'precio': numero(ref.get('precio')),
                'fecha_adquisicion': fecha(ref.get('fecha_de_compra')),
                'fecha_registro': fecha(reg.get('fecha_registro')),
                'imagen': txt(reg.get('imagen')),
            })
            total_eq += 1
        for reg in mtto:
            id_mt = txt(reg.get(cfg['id_mtto']))
            if not id_mt:
                continue
            insertar_mantenimiento(cur, {
                'id': id_mt,
                'origen': 'AppSheet Hoja de Vida (por área)',
                'area': area,
                'id_equipo': txt(reg.get('rela')),
                'fecha': fecha(reg.get('fecha')),
                'persona_que_realiza': txt(reg.get('persona_que_realiza')),
                'tipo_mantenimiento': txt(reg.get('tipo_mantenimiento')),
                'componente_reparado': txt(reg.get('parte_o_componente_del_equipo_que_se_repara')),
                'garantia': txt(reg.get('garantia')),
                'proximo_mantenimiento': txt(reg.get('proximo_mantenimiento')),
                'observaciones': txt(reg.get('observaciones')),
                'repuestos_usados': txt(reg.get('repuestos_usados')),
                'costo_reparacion': numero(reg.get('costo_reparacion')),
                'foto_evidencia': txt(reg.get('foto_evidencia')),
                'firma': txt(reg.get('firma')),
            })
            total_mt += 1
    return total_eq, total_mt


def col(row, *nombres):
    mapa = {str(k).strip().lower(): v for k, v in row.items()}
    for nombre in nombres:
        if nombre.strip().lower() in mapa:
            return mapa[nombre.strip().lower()]
    return None


def migrar_xlsx(cur):
    if not os.path.exists(XLSX):
        print('  No existe el libro AppSheet:', XLSX)
        return 0, 0
    libro = pd.read_excel(XLSX, sheet_name=None, header=0, dtype=str,
                          keep_default_na=False)
    productos_df = libro.get('CREAR_PRODUCTO')
    if productos_df is not None:
        productos_df.columns = [str(c).strip() for c in productos_df.columns]
    productos = {}
    if productos_df is not None:
        for _, row in productos_df.iterrows():
            pid = txt(col(row, 'ID_PRODUCTO'))
            if pid:
                productos[pid] = row

    equipos_df = libro.get('HOJA_DE_VIDA_EQUIPOS')
    total_eq = 0
    if equipos_df is not None:
        equipos_df.columns = [str(c).strip() for c in equipos_df.columns]
        for idx, row in equipos_df.iterrows():
            id_eq = txt(col(row, 'Id-REGISTRO', 'Id_REGISTRO'))
            if not id_eq:
                id_eq = 'ID-REGISTRO-%d' % (idx + 1)
            id_prod = txt(col(row, 'ID-EQUIPO'))
            prod = productos.get(id_prod)
            if prod is None:
                prod = {}
            nombre = (txt(col(row, 'NOMBRE_EQUIPO')) or
                      txt(col(prod, 'NOMBRE_PRODUCTO')))
            fecha_adq = (fecha(col(row, 'FECHA_DE_ADQUISICION')) or
                         fecha(col(row, 'Fecha de adquisicion')))
            precio = numero(col(row, 'PRECIO'))
            if precio is None:
                precio = numero(col(prod, 'PRECIO'))
            insertar_equipo(cur, {
                'id': id_eq,
                'origen': 'AppSheet HOJA_DE_VIDA_EQUIPOS',
                'area': 'Producción',
                'id_origen': id_eq,
                'id_producto': id_prod,
                'codigo_identificacion': txt(col(row, 'CODIGO IDENTIFICACION')),
                'nombre_equipo': nombre,
                'marca': txt(col(row, 'MARCA')) or txt(col(prod, 'MARCA')),
                'referencia': None,
                'serie_modelo': txt(col(row, 'N° SERIE/MODELO')),
                'capacidad': txt(col(row, 'CAPACIDAD')),
                'voltaje': txt(col(row, 'VOLTAJE')),
                'amperaje': txt(col(row, 'AMPERAJE')),
                'fase': txt(col(row, 'FASE')),
                'rpm_entrada_salida': (txt(col(row, 'RPM ENTRADA Y SALIDA')) or
                                       txt(col(prod, 'RPM ENTRADA Y SALIDA'))),
                'localizacion': txt(col(row, 'Localizacion')),
                'proveedor': None,
                'detalles_funcion': (txt(col(row, 'DETALLES Y FUNCION DEL EQUIPO')) or
                                     txt(col(prod, 'DETALLES Y FUNCION DEL EQUIPO'))),
                'especificaciones': None,
                'repuestos_lubricantes': txt(col(prod, 'REPUESTOS Y LUBRICANTES NECESARIOS')),
                'fallas_comunes': txt(col(prod, 'FALLAS COMUNES DE ESTE EQUIPO')),
                'disponibilidad_manuales': txt(col(prod, 'DISPONIBILIDAD DE MANUALES')),
                'garantia_compra': txt(col(prod, 'GARANTIA')),
                'precio': precio,
                'fecha_adquisicion': fecha_adq,
                'fecha_registro': None,
                'imagen': txt(col(row, 'IMAGEN')),
            })
            total_eq += 1

    total_mt = 0
    mtto_df = libro.get('MANTENIMIENTOS')
    if mtto_df is not None and len(mtto_df):
        mtto_df.columns = [str(c).strip() for c in mtto_df.columns]
        for idx, row in mtto_df.iterrows():
            id_mt = txt(col(row, 'ID-MANTENIMIENTOS'))
            if not id_mt:
                id_mt = 'MANTENIMIENTO-APP-%d' % (idx + 1)
            insertar_mantenimiento(cur, {
                'id': id_mt,
                'origen': 'AppSheet HOJA_DE_VIDA_EQUIPOS',
                'area': 'Producción',
                'id_equipo': txt(col(row, 'RELA')),
                'fecha': fecha(col(row, 'FECHA')),
                'persona_que_realiza': txt(col(row, 'PERSONA_QUE_REALIZA')),
                'tipo_mantenimiento': txt(col(row, 'TIPO_DE_MANTENIMIENTO')),
                'componente_reparado': txt(col(row, 'PARTE O COMPONENTE DEL EQUIPO QUE SE REPARA')),
                'garantia': txt(col(row, 'GARANTIA')),
                'proximo_mantenimiento': txt(col(row, 'PROXIMO_MANTENIMIENTO')),
                'observaciones': txt(col(row, 'OBSERVACIONES')),
                'repuestos_usados': txt(col(row, 'REPUESTOS USADOS')),
                'costo_reparacion': numero(col(row, 'COSTO_REPARACION')),
                'foto_evidencia': txt(col(row, 'FOTO')),
                'firma': txt(col(row, 'FIRMA')),
            })
            total_mt += 1
    return total_eq, total_mt


def leer_fotos_locales(cur):
    """Conserva las fotos subidas al modulo antes de reconstruir las tablas."""
    cur.execute(
        "SELECT to_regclass('public.general_hoja_vida_equipos')")
    if not cur.fetchone()[0]:
        return {}
    cur.execute(
        """
        SELECT id, imagen FROM general_hoja_vida_equipos
        WHERE imagen LIKE 'uploads/ga/equipos/%%'
        """
    )
    return {fila[0]: fila[1] for fila in cur.fetchall()}


def main():
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        fotos_locales = leer_fotos_locales(cur)
        for ddl in TABLAS_DDL:
            cur.execute(ddl)
        eq_old, mt_old = migrar_legacy(cur)
        eq_new, mt_new = migrar_xlsx(cur)
        for id_equipo, ruta_foto in fotos_locales.items():
            cur.execute(
                """
                UPDATE general_hoja_vida_equipos SET imagen = %s
                WHERE id = %s
                """,
                (ruta_foto, id_equipo),
            )
        cur.execute('SELECT COUNT(*) FROM general_hoja_vida_equipos')
        total_eq = cur.fetchone()[0]
        cur.execute('SELECT COUNT(*) FROM general_hoja_vida_mantenimientos')
        total_mt = cur.fetchone()[0]
        cur.execute("""
            SELECT COUNT(*) FROM general_hoja_vida_mantenimientos m
            LEFT JOIN general_hoja_vida_equipos e ON e.id = m.id_equipo
            WHERE e.id IS NULL
        """)
        huerfanos = cur.fetchone()[0]
        conn.commit()
        print('Migración hoja de vida equipos completada:')
        print('  Equipos legacy=%d | AppSheet=%d | total=%d' % (eq_old, eq_new, total_eq))
        print('  Mantenimientos legacy=%d | AppSheet=%d | total=%d' % (mt_old, mt_new, total_mt))
        print('  Mantenimientos sin equipo relacionado:', huerfanos)
    except Exception as error:
        conn.rollback()
        print('ERROR en migración:', error)
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == '__main__':
    main()
