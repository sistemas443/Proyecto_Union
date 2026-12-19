# -*- coding: utf-8 -*-
"""Migra la hoja de vida de equipos de Gestion Ambiental a tablas consolidadas.

Fuente:
- Tablas existentes de AppSheet "Hoja de vida" por area:
  general_equipos_* / general_crear_* / general_mantenimiento_*.

El libro AppSheet `HOJA_VIDA_EQUIPOS.xlsx` corresponde a Produccion y no se
incluye en este modulo de Gestion Ambiental (no pertenece a la misma area).

El script es idempotente: recrea las tablas consolidadas y vuelve a cargar
toda la informacion existente, conservando las fotos subidas al modulo.
"""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from models.base import get_ga_connection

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
    if isinstance(valor, datetime):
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
        print('  Equipos=%d | Mantenimientos=%d' % (total_eq, total_mt))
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
