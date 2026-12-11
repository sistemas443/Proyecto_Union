# sincronizar_ga_sheets.py
"""Sincroniza las tablas de Gestión Ambiental desde los libros de Google Sheets.

Uso:
    python sincronizar_ga_sheets.py            # simulación (no escribe)
    python sincronizar_ga_sheets.py --aplicar  # crea respaldo e importa

Reglas:
  - Solo se consideran filas con algún dato real (las hojas traen muchos
    registros vacíos creados por AppSheet).
  - Si el ID no existe en la base, se inserta.
  - Si ya existe, solo se rellenan columnas que estén NULL en la base.
    Nunca se sobrescribe un valor existente.
"""
import argparse
import re
import sys
import unicodedata
from datetime import date, datetime, time, timedelta

import pandas as pd

sys.path.insert(0, r'C:\Users\Lider sistemas\Documents\Proyecto_Union')
from models.base import get_ga_connection

URL_LOURDES = ('https://docs.google.com/spreadsheets/d/'
               '1EFwzyTYz5i_1CusAHoY2EMyKLbDQC3EEfpfLNXx-0ZI'
               '/export?format=xlsx')
RUTA_LOURDES = r'C:\Users\Lider sistemas\AppData\Local\Temp\opencode\ga_lourdes.xlsx'

TABLAS = {
    'consumo_agua_lourdes': {
        'tabla': 'lourdes_consumo_agua',
        'id_hoja': 'ID_Consumos_Agua',
        'id_bd': 'lourdes_consumo_agua_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
        'excluir': ['mes', 'consumo_litro_salida_ptap', 'consumo_real',
                    'promedio_consu_ave_mes', 'consumo_domestico_diario',
                    'promedio_domestico_mensual'],
    },
    'analisis_agua_laboratorio_lourd': {
        'tabla': 'lourdes_analisis_agua_laboratorio',
        'id_hoja': 'Analisis id agua',
        'id_bd': 'analisis_id_agua',
        'fecha_hoja': 'Fecha toma',
        'fecha_bd': 'fecha_toma',
    },
    'analisis_agua_residual_lourdes': {
        'tabla': 'lourdes_analisis_agua_residual',
        'id_hoja': 'Analisis_agua_id',
        'id_bd': 'lourdes_analisis_residual_id',
        'fecha_hoja': 'Fecha_toma',
        'fecha_bd': 'fecha_toma',
    },
    'analisis_pollinaza_laboratorio': {
        'tabla': 'lourdes_analisis_pollinaza_laboratorio',
        'id_hoja': 'Analisis pollinaza lab id',
        'id_bd': 'analisis_pollinaza_lab_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
    },
    'Consu_combustible': {
        'tabla': 'lourdes_consu_combustible',
        'id_hoja': 'Consu combustible id',
        'id_bd': 'lourdes_combustible_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
        'excluir': ['consu_glp_kw'],
    },
    'mediciones_in_situ_agua': {
        'tabla': 'lourdes_mediciones_in_situ_agua',
        'id_hoja': 'Mediciones in situ agua id',
        'id_bd': 'lourdes_mediciones_in_situ_agua_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'alias': {'peroxido_gr': 'peroxido_lt'},
        'excluir': ['promedio_toma_final_ph', 'promedio_cloro_inicial',
                    'promedio_cloro_final', 'promedio_cloro_total'],
    },
    'Residuos_solidos': {
        'tabla': 'lourdes_residuos_solidos',
        'id_hoja': 'Residuos solidos id ',
        'id_bd': 'lourdes_residuos_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
        'excluir': ['total_residuos_generados', 'total_residuos_aprovechados',
                    'porcentaje_aprovechamiento_residuos', 'ind_residuos_ordinarios',
                    'ind_residuos_peligrosos', 'ind_residuos_reciclables',
                    'ind_mortalidad', 'kg_mortalidad', 'cantidad_residuos_compostados'],
    },
    'Parametros_Pollinaza': {
        'tabla': 'lourdes_parametros_pollinaza',
        'id_hoja': 'id_para_pollinaza',
        'id_bd': 'lourdes_para_pollinaza_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
        'alias': {
            'toma_1_temperatura_c_am_galpon_1': 'toma_1_temp_am_galpon_1',
            'toma_2_temperatura_c_am_galpon_1': 'toma_2_temp_am_galpon_1',
            'toma_1_temperatura_c_am_galpon_2': 'toma_1_temp_am_galpon_2',
            'toma_2_temperatura_c_am_galpon_2': 'toma_2_temp_am_galpon_2',
            'toma_1_temperatura_c_pm_galpon_1': 'toma_1_temp_pm_galpon_1',
            'toma_2_temperatura_c_pm_galpon_1': 'toma_2_temp_pm_galpon_1',
            'toma_1_temperatura_c_pm_galpon_2': 'toma_1_temp_pm_galpon_2',
            'toma_2_temperatura_c_pm_galpon_2': 'toma_2_temp_pm_galpon_2',
            'de_humedad_estacion_inicial': 'porcentaje_humedad_estacion_inicial',
            'de_humedad_estacion_final': 'porcentaje_humedad_estacion_final',
        },
        'excluir': ['promedio_temperatura_c_am_galpon_1', 'promedio_temperatura_c_am_galpon_2',
                    'promedio_temperatura_c_pm_galpon_1', 'promedio_temperatura_c_pm_galpon_2'],
    },
}


URL_VARGAS = ('https://docs.google.com/spreadsheets/d/'
              '1HEYbcRzHGeXuq1vezbCo37l4CpLWv6xIvXD5u7uVzaA'
              '/export?format=xlsx')
RUTA_VARGAS = r'C:\Users\Lider sistemas\AppData\Local\Temp\opencode\ga_vargas.xlsx'

TABLAS_VARGAS = {
    'consumo_agua': {
        'tabla': 'vargas_consumo_agua',
        'id_hoja': 'Vargas_ID',
        'id_bd': 'vargas_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'excluir': ['ind_consu_agua_gremio', 'ind_consu_agua'],
    },
    'analisis_agua_laboratorio': {
        'tabla': 'vargas_analisis_agua_laboratorio',
        'id_hoja': 'Analisis agua id',
        'id_bd': 'analisis_agua_id',
        'fecha_hoja': 'Fecha toma',
        'fecha_bd': 'fecha_toma',
    },
    'analisis_agua_residual': {
        'tabla': 'vargas_analisis_agua_residual',
        'id_hoja': 'Analisis_agua_id',
        'id_bd': 'analisis_agua_id',
        'fecha_hoja': 'Fecha_toma',
        'fecha_bd': 'fecha_toma',
        'alias': {
            'solidos_suspendidos_simbolo': 's_lidos_suspendidos_simbolo',
            'solidos_suspendidos_numerico': 's_lidos_suspendidos_numerico',
        },
    },
    'analisis_laboratorio_abono': {
        'tabla': 'vargas_analisis_laboratorio_abono',
        'id_hoja': 'analisis_abono_lab_id',
        'id_bd': 'analisis_abono_lab_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'alias': {
            'carbono_organico_oxidable_total': 'carbono_org_nico_oxidable_total',
            'fosforo': 'f_sforo',
            'nitrogeno_organico_total': 'nitrogeno_org_nico_total',
            'relacion_c_n': 'relaci_n_c_n',
            'mesofilos': 'm_sofilos',
            'termofilos': 'term_filos',
            'arsenico': 'ars_nico',
        },
    },
    'Consumo_combustible': {
        'tabla': 'vargas_consumo_combustible',
        'id_hoja': 'Consu_combustible_id',
        'id_bd': 'consu_combustible_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'excluir': ['galones_consumidos_en_gasolina', 'galones_consumidos_acpm',
                    'consu_acpm_kw', 'consu_gasolina_kw'],
    },
    'mediciones_in_situ_agua': {
        'tabla': 'vargas_mediciones_in_situ_agua',
        'id_hoja': 'Mediciones in situ agua id',
        'id_bd': 'mediciones_in_situ_agua_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'excluir': ['promedio_inicial_am', 'promedio_inicial_pm',
                    'promedio_medio_am', 'promedio_medio_pm',
                    'promedio_final_am', 'promedio_final_pm'],
    },
    'Residuos_solidos': {
        'tabla': 'vargas_residuos_solidos',
        'id_hoja': 'Residuos_solidos_id',
        'id_bd': 'residuos_solidos_id',
        'fecha_hoja': 'Fecha',
        'fecha_bd': 'fecha',
        'excluir': ['total_residuos_generados', 'total_residuos_aprovechados',
                    'porcentaje_aprovechamiento_residuos', 'ind_residuos_ordinarios',
                    'ind_residuos_peligrosos', 'ind_residuos_reciclables',
                    'ind_residuos_organicos_comedor', 'ind_abono_generado',
                    'ind_mortalidad', 'kg_mortalidad', 'cantidad_residuos_compostados'],
    },
    'Parametros_gallinaza': {
        'tabla': 'vargas_parametros_gallinaza',
        'id_hoja': 'Parametros_gallinaza_id',
        'id_bd': 'parametros_gallinaza_id',
        'fecha_hoja': 'Fecha registro',
        'fecha_bd': 'fecha_registro',
        'excluir': ['peso_inicial_estacion_inicial', 'peso_inicial_estacion_final',
                    'humedad_gallinaza_estacion_inicial',
                    'humedad_gallinaza_estacion_final', 'humedad',
                    'valor_cualitativo'],
    },
}

# Tablas con un registro por fecha: si la fecha ya existe, no se inserta otro.
UNICO_POR_FECHA = {
    'lourdes_consumo_agua',
    'lourdes_consu_combustible',
    'lourdes_mediciones_in_situ_agua',
    'lourdes_residuos_solidos',
    'lourdes_parametros_pollinaza',
    'vargas_consumo_agua',
    'vargas_consumo_combustible',
    'vargas_mediciones_in_situ_agua',
    'vargas_residuos_solidos',
    'vargas_parametros_gallinaza',
}


def normalizar(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower().strip()
    texto = re.sub(r'[^a-z0-9]+', '_', texto)
    return re.sub(r'_+', '_', texto).strip('_')


def candidatos(nombre):
    yield nombre
    if nombre.endswith('_valor_numerico'):
        yield nombre[:-len('_valor_numerico')] + '_numerico'
    if nombre.startswith('simbolo_'):
        yield nombre[len('simbolo_'):] + '_simbolo'
    if nombre.endswith('_simbolo_'):
        yield nombre[:-1]


def mapa_columnas(df, db_cols, alias):
    db_norm = {normalizar(c): c for c in db_cols}
    mapa = {}
    ignoradas = []
    for h in df.columns:
        n = normalizar(h)
        destino = alias.get(n)
        if not destino:
            for cand in candidatos(n):
                if cand in db_norm:
                    destino = db_norm[cand]
                    break
        if destino and destino in db_cols:
            mapa[h] = destino
        else:
            ignoradas.append(h)
    return mapa, ignoradas


def parse_fecha(valor):
    texto = str(valor or '').strip()
    if not texto:
        return None
    if re.match(r'^\d{4}-\d{2}-\d{2}', texto):
        return texto[:10]
    if re.match(r'^\d{2}/\d{2}/\d{4}$', texto):
        d, m, y = texto.split('/')
        return '%s-%s-%s' % (y, m, d)
    try:
        return pd.to_datetime(texto, dayfirst=True).strftime('%Y-%m-%d')
    except Exception:
        return None


def parse_hora(valor):
    texto = str(valor or '').strip()
    if not texto:
        return None
    try:
        numero = float(texto)
        if numero == 0:
            return None
        if 0 <= numero < 1.5:
            segundos = int(round((numero % 1) * 86400))
            return str(timedelta(seconds=segundos))
    except ValueError:
        pass
    if re.match(r'^\d{1,2}:\d{2}(:\d{2})?$', texto):
        if texto in ('0:00', '00:00', '00:00:00'):
            return None
        return texto if texto.count(':') == 2 else texto + ':00'
    return None


def parse_numero(valor):
    texto = str(valor or '').strip()
    if not texto:
        return None
    if ',' in texto and '.' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    elif ',' in texto:
        texto = texto.replace(',', '.')
    try:
        return float(texto)
    except ValueError:
        return None


def parse_booleano(valor):
    texto = str(valor or '').strip().lower()
    if texto in ('true', '1', 'si', 'sí', 'x'):
        return True
    if texto in ('false', '0', 'no'):
        return False
    return None


def convertir(valor, tipo):
    tipo = (tipo or '').lower()
    if tipo in ('integer', 'bigint', 'smallint'):
        n = parse_numero(valor)
        return int(n) if n is not None else None
    if tipo in ('numeric', 'real', 'double precision'):
        return parse_numero(valor)
    if tipo == 'date':
        return parse_fecha(valor)
    if tipo.startswith('time'):
        return parse_hora(valor)
    if tipo == 'boolean':
        return parse_booleano(valor)
    texto = str(valor or '').strip()
    return texto or None


def significativo(valor):
    if valor is None:
        return False
    if isinstance(valor, str):
        return valor.strip() not in ('', '0', '0.0', '0.00')
    if isinstance(valor, (int, float)):
        return abs(float(valor)) > 0
    return True


def info_tabla(conn, tabla):
    cur = conn.cursor()
    try:
        cur.execute("""SELECT column_name, data_type FROM information_schema.columns
                       WHERE table_schema='public' AND table_name=%s
                       ORDER BY ordinal_position""", (tabla,))
        return dict(cur.fetchall())
    finally:
        cur.close()


def crear_backup(conn, tabla, sufijo):
    nombre = 'backup_ga_%s_%s' % (tabla, sufijo)
    cur = conn.cursor()
    try:
        cur.execute('DROP TABLE IF EXISTS %s' % nombre)
        cur.execute('CREATE TABLE %s AS SELECT * FROM %s' % (nombre, tabla))
        conn.commit()
        return nombre
    finally:
        cur.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--libro', choices=['lourdes', 'vargas'], default='lourdes')
    ap.add_argument('--archivo', default=None)
    args = ap.parse_args()

    if args.libro == 'vargas':
        tablas, archivo = TABLAS_VARGAS, RUTA_VARGAS
    else:
        tablas, archivo = TABLAS, RUTA_LOURDES
    if args.archivo:
        archivo = args.archivo

    print('Libro:', args.libro, '|', archivo)
    sufijo = datetime.now().strftime('%Y%m%d_%H%M%S')
    conn = get_ga_connection()
    resumen = []

    for hoja, conf in tablas.items():
        df = pd.read_excel(archivo, sheet_name=hoja, dtype=str, keep_default_na=False)
        tipos = info_tabla(conn, conf['tabla'])
        db_cols = list(tipos.keys())
        mapa, ignoradas = mapa_columnas(df, db_cols, conf.get('alias', {}))
        id_hoja = conf['id_hoja']
        fecha_hoja = conf['fecha_hoja']
        id_bd = conf['id_bd']
        fecha_bd = conf['fecha_bd']

        excluir = set(conf.get('excluir', []))
        columnas_datos = [h for h in mapa
                          if h not in (id_hoja, fecha_hoja)
                          and mapa[h] not in excluir]

        cur = conn.cursor()
        cur.execute('SELECT * FROM %s' % conf['tabla'])
        columnas_bd = [d[0] for d in cur.description]
        db = {str(r[columnas_bd.index(id_bd)]).strip(): dict(zip(columnas_bd, r))
              for r in cur.fetchall()}
        unico_fecha = conf['tabla'] in UNICO_POR_FECHA
        fechas_bd = {str(v.get(fecha_bd))[:10] for v in db.values() if v.get(fecha_bd)}
        cur.close()

        backup = crear_backup(conn, conf['tabla'], sufijo) if args.aplicar else None

        insertados = 0
        rellenados = 0
        sin_datos = 0
        sin_id = 0
        omitidos_fecha = 0
        cur = conn.cursor()
        try:
            for _, fila in df.iterrows():
                id_valor = str(fila.get(id_hoja, '') or '').strip()
                fecha_valor = parse_fecha(fila.get(fecha_hoja))
                if not id_valor or not fecha_valor:
                    sin_id += 1
                    continue

                valores = {col: convertir(fila.get(h), tipos.get(col))
                           for h, col in mapa.items()}
                valores[fecha_bd] = fecha_valor

                tiene_datos = any(
                    significativo(valores.get(mapa[h])) for h in columnas_datos)
                if not tiene_datos:
                    sin_datos += 1
                    continue

                if id_valor not in db:
                    if unico_fecha and fecha_valor in fechas_bd:
                        omitidos_fecha += 1
                        continue
                    columnas = [id_bd] + [c for c in valores if c != id_bd]
                    marcas = ','.join(['%s'] * len(columnas))
                    if args.aplicar:
                        cur.execute(
                            'INSERT INTO %s (%s) VALUES (%s)'
                            % (conf['tabla'], ','.join(columnas), marcas),
                            [id_valor] + [valores[c] for c in columnas if c != id_bd])
                    insertados += 1
                    db[id_valor] = valores
                    fechas_bd.add(fecha_valor)
                else:
                    actual = db[id_valor]
                    relleno = {}
                    for col, valor in valores.items():
                        if col == id_bd:
                            continue
                        if actual.get(col) is None and valor is not None:
                            if significativo(valor):
                                relleno[col] = valor
                    if relleno:
                        if args.aplicar:
                            sets = ', '.join('%s = %%s' % c for c in relleno)
                            cur.execute(
                                'UPDATE %s SET %s WHERE %s = %%s'
                                % (conf['tabla'], sets, id_bd),
                                list(relleno.values()) + [id_valor])
                        rellenados += 1
            if args.aplicar:
                conn.commit()
        except Exception as e:
            conn.rollback()
            print('ERROR en', conf['tabla'], ':', e)
            raise
        finally:
            cur.close()

        resumen.append((hoja, conf['tabla'], len(df), insertados, rellenados,
                        sin_datos, sin_id, omitidos_fecha, backup))
        print('\n== %s -> %s ==' % (hoja, conf['tabla']))
        print('  filas hoja: %d | insertar: %d | rellenar: %d | sin datos: %d | sin id: %d | fecha ya existe: %d'
              % (len(df), insertados, rellenados, sin_datos, sin_id, omitidos_fecha))
        if backup:
            print('  respaldo:', backup)

    conn.close()
    print('\n== RESUMEN ==')
    for r in resumen:
        print('%-34s filas=%-5d insertar=%-4d rellenar=%-4d vacias=%-5d omitidas=%-4d' %
              (r[0], r[2], r[3], r[4], r[5], r[7]))


if __name__ == '__main__':
    main()
