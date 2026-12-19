# -*- coding: utf-8 -*-
"""Migra los historicos de Excel al modulo de hisopados de superficies.

Uso:
    python migrar_hisopados_excel.py            # solo lectura y resumen
    python migrar_hisopados_excel.py --aplicar  # inserta en la base

Fuentes:
    HISTORICO HISOPADOS 2026.xlsx (LOURDES y VARGAS)
    Tabla de resultados anaconda y clasificadora.xlsx
"""
import argparse
import math
import re
import sys
import unicodedata
from collections import Counter, OrderedDict
from datetime import date, datetime
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

RUTA_GALPONES = (
    r'\\sanprod-server\Compartida2023\DEPARTAMENTO TÉCNICO'
    r'\1-PRODUCCIÓN AVÍCOLA SAN MARTÍN\RESULTADOS DE LABORATORIO'
    r'\HISOPADO DE SUPERFCIES\HISTORICO HISOPADOS 2026.xlsx'
)
RUTA_ZONAS = (
    r'\\sanprod-server\Compartida2023\DEPARTAMENTO TÉCNICO'
    r'\1-PRODUCCIÓN AVÍCOLA SAN MARTÍN\RESULTADOS DE LABORATORIO'
    r'\HISOPADO DE SUPERFCIES\Tabla de resultados anaconda y clasificadora.xlsx'
)

PROCESOS_GALPONES = {
    'A': 'A · Antes de lavado',
    'B': 'B · Después de lavado',
    'C': 'C · Después de desinfección',
}

TOMAS_CANONICAS = {
    'comederos': 'Comederos',
    'jaulas': 'Jaulas',
    'niples y tuberias': 'Niples y tuberías',
    'bebederos': 'Bebederos',
    'banda de gallinaza': 'Banda de gallinaza',
}

CAMPOS_LAB = (
    'salmonella_deteccion', 'salmonella_recuento',
    'escherichia_deteccion', 'escherichia_recuento',
    'coliformes_deteccion', 'coliformes_recuento',
    'pseudomonas_deteccion', 'pseudomonas_cultivo',
    'mohos_deteccion', 'mohos_recuento', 'hongos',
)

TODOS_CAMPOS_MUESTRA = ('lugar', 'punto') + CAMPOS_LAB + ('observaciones',)


def sin_acentos(texto):
    normal = unicodedata.normalize('NFD', str(texto))
    return ''.join(c for c in normal if unicodedata.category(c) != 'Mn')


def limpiar(valor):
    if valor is None:
        return None
    if isinstance(valor, float) and math.isnan(valor):
        return None
    if isinstance(valor, (datetime, date)):
        return valor
    texto = str(valor).replace('\xa0', ' ').replace('\n', ' ')
    texto = ' '.join(texto.split())
    if not texto or texto.lower() in ('nan', 'none', 'nat'):
        return None
    return texto


def a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = limpiar(valor)
    if not texto:
        return None
    for formato in ('%Y-%m-%d', '%d/%m/%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(texto[:10], formato).date()
        except ValueError:
            pass
    return None


def agregar_nota(notas, texto):
    texto = limpiar(texto)
    if texto and texto not in notas:
        notas.append(texto)


def normalizar_deteccion(valor, notas=None, etiqueta=''):
    if valor is None:
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if isinstance(valor, float) and math.isnan(valor):
            return None
        return 'No se aisló' if float(valor) == 0 else 'Se aisló'
    texto = limpiar(valor)
    if not texto:
        return None
    low = sin_acentos(texto).lower()
    if low in ('0', '0.0'):
        return 'No se aisló'
    if ('no se' in low or low.startswith('no ') or 'negativ' in low
            or 'ausencia' in low or low == 'no'):
        return 'No se aisló'
    if ('se aisl' in low or 'se asil' in low or 'positiv' in low
            or 'presencia' in low or 'aislad' in low):
        return 'Se aisló'
    if notas is not None:
        agregar_nota(notas, f'{etiqueta}: {texto}' if etiqueta else texto)
    return None


def a_entero(valor, etiqueta, notas):
    if valor is None:
        return None
    if isinstance(valor, bool):
        return int(valor)
    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and math.isnan(valor):
            return None
        return int(round(valor))
    texto = limpiar(valor)
    if not texto:
        return None
    low = sin_acentos(texto).lower()
    if re.fullmatch(r'\d+', texto):
        return int(texto)
    if re.fullmatch(r'\d+[.,]\d+', texto):
        try:
            numero = float(texto.replace(',', '.'))
            return int(round(numero))
        except ValueError:
            pass
    agregar_nota(notas, f'{etiqueta}: {texto}')
    return None


def texto_libre(valor):
    if valor is None:
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if isinstance(valor, float) and math.isnan(valor):
            return None
        return str(int(valor)) if float(valor).is_integer() else str(valor)
    return limpiar(valor)


def normalizar_proceso_galpon(valor):
    texto = limpiar(valor)
    if not texto:
        return None
    clave = texto.strip().upper()[:1]
    return PROCESOS_GALPONES.get(clave, texto)


def normalizar_toma(valor):
    texto = limpiar(valor)
    if not texto:
        return None
    clave = sin_acentos(texto).lower()
    return TOMAS_CANONICAS.get(clave, texto)


def nuevo_sample(lugar, punto=None):
    muestra = {'lugar': lugar, 'punto': punto, 'observaciones': None}
    for campo in CAMPOS_LAB:
        muestra[campo] = None
    muestra['_notas'] = []
    return muestra


def tiene_datos(muestra):
    if muestra.get('_notas'):
        return True
    return any(muestra.get(c) is not None for c in CAMPOS_LAB)


def finalizar_sample(muestra):
    notas = muestra.pop('_notas', [])
    if notas:
        texto = ' · '.join(notas)
        muestra['observaciones'] = texto[:400]
    for campo in ('lugar', 'punto', 'pseudomonas_cultivo', 'hongos'):
        valor = muestra.get(campo)
        if isinstance(valor, str):
            limite = 160 if campo in ('lugar', 'punto') else (200 if campo == 'pseudomonas_cultivo' else 300)
            muestra[campo] = valor[:limite]
    return muestra


def crear_reporte(zona, sede, fecha, proceso):
    return {
        'zona': zona,
        'sede': sede,
        'fecha': fecha.isoformat() if isinstance(fecha, date) else str(fecha),
        'proceso': str(proceso)[:80],
        'muestras': [],
    }


# ---------------------------------------------------------------------------
# Galpones: LOURDES y VARGAS
# ---------------------------------------------------------------------------
def parsear_galpones(wb, avisos):
    reportes = OrderedDict()
    for nombre_hoja in wb.sheetnames:
        hoja_norm = sin_acentos(limpiar(nombre_hoja) or '').upper()
        if hoja_norm not in ('LOURDES', 'VARGAS'):
            continue
        sede = hoja_norm
        ws = wb[nombre_hoja]
        for fila in range(2, ws.max_row + 1):
            vals = [ws.cell(row=fila, column=c).value for c in range(1, 16)]
            if all(v is None or str(v).strip() == '' for v in vals):
                continue
            galpon = limpiar(vals[0])
            fecha = a_fecha(vals[1])
            proceso = normalizar_proceso_galpon(vals[2])
            toma = normalizar_toma(vals[3])
            if not galpon or not fecha or not proceso or not toma:
                avisos.append(f'{sede} fila {fila}: falta galpón, fecha, proceso o toma; se omite.')
                continue

            notas = []
            # Columnas reales:
            # E/F Salmonella, G/H Escherichia, I/J coliformes, K/L Pseudomonas,
            # M/N Mohos y levaduras, O hongos.
            sal_det = normalizar_deteccion(vals[4], notas, 'Detección Salmonella')
            sal_rec = a_entero(vals[5], 'Salmonella', notas)
            if sal_rec is None and isinstance(vals[4], (int, float)) and not isinstance(vals[4], bool) and vals[4] > 0:
                sal_rec = int(vals[4])

            esc_det = normalizar_deteccion(vals[6], notas, 'Escherichia coli')
            esc_rec = a_entero(vals[7], 'Recuento E. coli', notas)
            if esc_rec is None and isinstance(vals[6], (int, float)) and not isinstance(vals[6], bool) and vals[6] > 0:
                esc_rec = int(vals[6])

            col_det = normalizar_deteccion(vals[8], notas, 'Coliformes')
            col_rec = a_entero(vals[9], 'Recuento coliformes', notas)

            pse_det = normalizar_deteccion(vals[10], notas, 'Pseudomonas')
            pse_cult = texto_libre(vals[11])

            moh_det = normalizar_deteccion(vals[12], notas, 'Mohos y levaduras')
            moh_rec = a_entero(vals[13], 'Recuento Mohos y levaduras', notas)

            hongos = texto_libre(vals[14])

            muestra = {
                'lugar': galpon,
                'punto': toma,
                'salmonella_deteccion': sal_det,
                'salmonella_recuento': sal_rec,
                'escherichia_deteccion': esc_det,
                'escherichia_recuento': esc_rec,
                'coliformes_deteccion': col_det,
                'coliformes_recuento': col_rec,
                'pseudomonas_deteccion': pse_det,
                'pseudomonas_cultivo': pse_cult,
                'mohos_deteccion': moh_det,
                'mohos_recuento': moh_rec,
                'hongos': hongos,
                'observaciones': ' · '.join(notas)[:400] if notas else None,
            }
            clave = (sede, fecha.isoformat(), proceso)
            if clave not in reportes:
                reportes[clave] = crear_reporte('galpones', sede, fecha, proceso)
            reportes[clave]['muestras'].append(muestra)
    return list(reportes.values())


# ---------------------------------------------------------------------------
# Clasificadora
# ---------------------------------------------------------------------------
def normalizar_proceso_clasificadora(valor):
    texto = limpiar(valor) or ''
    low = sin_acentos(texto).lower()
    if 'antes' in low and 'lavado' in low:
        return 'Antes de lavado'
    if ('despues' in low or 'después' in low) and 'lavado' in low:
        return 'Después de lavado'
    return texto


def parsear_clasificadora(wb, avisos):
    reportes = OrderedDict()
    nombre_hoja = next((n for n in wb.sheetnames
                        if sin_acentos(limpiar(n) or '').lower().startswith('hisopados clasificadora')), None)
    if not nombre_hoja:
        avisos.append('No se encontró la hoja de Clasificadora.')
        return []
    ws = wb[nombre_hoja]
    cabeceras = {c: (limpiar(ws.cell(row=1, column=c).value) or '') for c in range(1, ws.max_column + 1)}

    for date_col in range(1, ws.max_column + 1):
        if sin_acentos(cabeceras.get(date_col, '')).lower() != 'fecha analisis':
            continue
        fecha = a_fecha(ws.cell(row=2, column=date_col).value)
        if not fecha:
            continue
        cond_col = date_col + 1
        res_col = date_col + 2
        proceso = normalizar_proceso_clasificadora(ws.cell(row=2, column=cond_col).value)
        if not proceso:
            proceso = 'Sin condición'

        # Ubicar filas de determinaciones (encabezados de bloque)
        bloques = []
        for r in range(3, ws.max_row + 1):
            loc = limpiar(ws.cell(row=r, column=cond_col).value)
            if loc:
                bloques.append((r, loc))
        for i, (r_loc, loc) in enumerate(bloques):
            fin = bloques[i + 1][0] - 1 if i + 1 < len(bloques) else ws.max_row
            muestra = nuevo_sample(loc)
            for r in range(r_loc + 1, fin + 1):
                parametro = limpiar(ws.cell(row=r, column=1).value)
                if not parametro:
                    continue
                valor = ws.cell(row=r, column=res_col).value
                p = sin_acentos(parametro).lower()
                if 'salmonella' in p:
                    muestra['salmonella_recuento'] = a_entero(valor, 'Recuento Salmonella', muestra['_notas'])
                elif 'escherichia' in p:
                    muestra['escherichia_recuento'] = a_entero(valor, 'Recuento E. coli', muestra['_notas'])
                elif 'coliformes' in p:
                    muestra['coliformes_recuento'] = a_entero(valor, 'Recuento coliformes', muestra['_notas'])
                elif 'mohos' in p:
                    muestra['mohos_recuento'] = a_entero(valor, 'Recuento Mohos y levaduras', muestra['_notas'])
                else:
                    agregar_nota(muestra['_notas'], f'{parametro}: {limpiar(valor)}')
            if tiene_datos(muestra):
                finalizar_sample(muestra)
                clave = (fecha.isoformat(), proceso)
                if clave not in reportes:
                    reportes[clave] = crear_reporte('clasificadora', None, fecha, proceso)
                reportes[clave]['muestras'].append(muestra)
    return list(reportes.values())


# ---------------------------------------------------------------------------
# Anaconda
# ---------------------------------------------------------------------------
def parsear_anaconda(wb, avisos):
    reportes = OrderedDict()
    for nombre_hoja in wb.sheetnames:
        hoja_norm = sin_acentos(limpiar(nombre_hoja) or '').lower()
        if not hoja_norm.startswith('hisopados anaconda'):
            continue
        ws = wb[nombre_hoja]
        cabeceras = {c: (limpiar(ws.cell(row=1, column=c).value) or '') for c in range(1, ws.max_column + 1)}
        date_cols = [c for c, h in cabeceras.items()
                     if sin_acentos(h).lower() == 'fecha analisis']
        result_cols = [c + 1 for c in date_cols]

        for date_col in date_cols:
            fecha = a_fecha(ws.cell(row=2, column=date_col).value)
            if not fecha:
                continue
            res_col = date_col + 1
            proceso = limpiar(ws.cell(row=2, column=res_col).value) or 'Después de lavado'
            proceso = proceso[:80]

            for r in range(3, ws.max_row + 1):
                a_val = limpiar(ws.cell(row=r, column=1).value)
                if a_val is not None:
                    continue
                # Fila de encabezado de lugar / bloque
                posible_loc = ws.cell(row=r, column=res_col).value
                if not isinstance(posible_loc, str):
                    continue
                loc = limpiar(posible_loc)
                if not loc:
                    continue
                muestra = nuevo_sample(loc)
                for rp in range(r + 1, ws.max_row + 1):
                    parametro = limpiar(ws.cell(row=rp, column=1).value)
                    if parametro is None:
                        break
                    valor = ws.cell(row=rp, column=res_col).value
                    p = sin_acentos(parametro).lower()
                    if 'salmonella' in p:
                        muestra['salmonella_recuento'] = a_entero(valor, 'Detección Salmonella', muestra['_notas'])
                    elif 'escherichia' in p:
                        muestra['escherichia_recuento'] = a_entero(valor, 'Recuento E. coli', muestra['_notas'])
                    elif 'coliformes' in p:
                        muestra['coliformes_recuento'] = a_entero(valor, 'Recuento coliformes', muestra['_notas'])
                    elif 'pseudomonas' in p:
                        texto = limpiar(valor)
                        if texto is None:
                            pass
                        else:
                            det = normalizar_deteccion(valor)
                            if det:
                                muestra['pseudomonas_deteccion'] = det
                            else:
                                muestra['pseudomonas_cultivo'] = texto
                    elif 'mohos' in p:
                        muestra['mohos_recuento'] = a_entero(valor, 'Recuento Mohos y levaduras', muestra['_notas'])
                    elif 'hongos' in p:
                        muestra['hongos'] = texto_libre(valor)
                    else:
                        agregar_nota(muestra['_notas'], f'{parametro}: {limpiar(valor)}')
                if tiene_datos(muestra):
                    finalizar_sample(muestra)
                    clave = (fecha.isoformat(), proceso)
                    if clave not in reportes:
                        reportes[clave] = crear_reporte('anaconda', None, fecha, proceso)
                    reportes[clave]['muestras'].append(muestra)
    return list(reportes.values())


def resumen(reportes, avisos):
    por_zona = Counter()
    muestras_zona = Counter()
    for rep in reportes:
        por_zona[rep['zona']] += 1
        muestras_zona[rep['zona']] += len(rep['muestras'])
    print('Reportes por zona:', dict(por_zona))
    print('Muestras por zona:', dict(muestras_zona))
    print('Total reportes:', len(reportes), '| Total muestras:',
          sum(len(r['muestras']) for r in reportes))
    for zona in ('galpones', 'anaconda', 'clasificadora'):
        for rep in reportes:
            if rep['zona'] != zona:
                continue
            if zona == 'galpones':
                print(f"  [galpones] {rep['sede']} {rep['fecha']} {rep['proceso']}: {len(rep['muestras'])} muestras")
            else:
                print(f"  [{zona}] {rep['fecha']} {rep['proceso']}: {len(rep['muestras'])} muestras")
    if avisos:
        print(f'Avisos ({len(avisos)}):')
        for aviso in avisos[:40]:
            print('  -', aviso)


def aplicar(reportes):
    from models.base import get_db_connection
    from models.hisopados import model

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1")
        fila = cur.fetchone()
        usuario_id = fila[0] if fila else None
        insertados = 0
        saltados = 0
        muestras_insertadas = 0
        for rep in reportes:
            cur.execute("""
                SELECT id FROM hisopados_reportes
                WHERE eliminado_en IS NULL AND zona = %s
                  AND COALESCE(sede, '') = COALESCE(%s, '')
                  AND fecha = %s AND proceso = %s
                LIMIT 1
            """, (rep['zona'], rep['sede'], rep['fecha'], rep['proceso']))
            existente = cur.fetchone()
            if existente:
                saltados += 1
                continue
            id_reporte = model.insertar_reporte(cur, {
                'zona': rep['zona'], 'sede': rep['sede'],
                'fecha': rep['fecha'], 'proceso': rep['proceso'],
                'usuario_id': usuario_id,
            })
            for orden, muestra in enumerate(rep['muestras'], start=1):
                model.insertar_muestra(cur, id_reporte, muestra, orden)
                muestras_insertadas += 1
            insertados += 1
        conn.commit()
        print(f'Aplicado: {insertados} reportes insertados, {saltados} ya existían, '
              f'{muestras_insertadas} muestras insertadas.')
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='Migrar hisopados historicos de Excel')
    parser.add_argument('--aplicar', action='store_true', help='Insertar en la base de datos')
    parser.add_argument('--galpones', default=RUTA_GALPONES)
    parser.add_argument('--zonas', default=RUTA_ZONAS)
    args = parser.parse_args()

    avisos = []
    print('Leyendo histórico de galpones...')
    wb1 = openpyxl.load_workbook(args.galpones, data_only=True)
    rep_galpones = parsear_galpones(wb1, avisos)

    print('Leyendo Anaconda y Clasificadora...')
    wb2 = openpyxl.load_workbook(args.zonas, data_only=True)
    rep_clasificadora = parsear_clasificadora(wb2, avisos)
    rep_anaconda = parsear_anaconda(wb2, avisos)

    # Unir por si dos fuentes comparten la misma jornada (no debería ocurrir)
    unidos = OrderedDict()
    for rep in rep_galpones + rep_clasificadora + rep_anaconda:
        clave = (rep['zona'], rep['sede'], rep['fecha'], rep['proceso'])
        if clave not in unidos:
            unidos[clave] = rep
        else:
            unidos[clave]['muestras'].extend(rep['muestras'])
    reportes = list(unidos.values())

    resumen(reportes, avisos)
    if args.aplicar:
        aplicar(reportes)
    else:
        print('\nModo lectura. Usa --aplicar para guardar en la base.')


if __name__ == '__main__':
    main()
