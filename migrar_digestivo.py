# migrar_digestivo.py
"""Importa el historico de evaluacion del sistema digestivo (formato LE-F 22).

Modos:
    python migrar_digestivo.py diagnostico --excel RUTA
    python migrar_digestivo.py exportar --excel RUTA --json SALIDA.json
    python migrar_digestivo.py simular --json SALIDA.json
    python migrar_digestivo.py aplicar --json SALIDA.json

Reglas:
- Solo se importa LE-F 22 (SEMANA 6 y SEMANA 12). El Consolidado L+P se usa
  para detectar duplicados; sus bloques ya estan en LE-F 22.
- Los campos faltantes quedan NULL. No se inventan ceros.
- Se deduplica por (lote, semana) y por ave/valores dentro de cada bloque.
- Es idempotente: si ya existe una evaluacion del lote/semana, se omite.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

RUTA_LEF22 = Path(
    r'Z:\LEVANTE\FORMATOS ACTUALIZADOS LEVANTE'
    r'\LE-F 22 EVALUACIÓN SISTEMA DIGESTIVO.xlsx'
)
RUTA_CONSOLIDADO = Path(
    r'\\SANPROD-SERVER\Compartida2023\DEPARTAMENTO TÉCNICO'
    r'\1-PRODUCCIÓN AVÍCOLA SAN MARTÍN\LOTES CONCLUIDOS\Consolidados'
    r'\Consolidado L+P (Con Macros).xlsm'
)

# Mapeo Excel -> cabecera_lotes. Se apoya en el alias usado por
# migrar_necropsias.py y se completa con variedad, fecha y peso.
ALIAS_LOTE = {
    '62': '62-14',
    '64-1': '64-13',
    '64-2': '64-11',
    '65-1': '65-7',
    '65-2': '65-10',
    '66-1': '66-12',
    '66-2': '66-14',
    '67-2': '67-2',
    '68-1': '68-13',
    '68-2': '68-11',
    '69-1': '69-10',
    '69-2': '69-7',
    '70-1': '70-14',
    '70-2': '70-12',
    '71-2': '71-2',
    '72-1': '72-13',
    '72-2': '72-11',
    '73-1': '73-7',
    '73-2': '73-10',
}

CORRECCIONES_BLOQUE = {
    ('73-1', 12, 1): '73-2',
}

CAMPOS_MEDIDA = (
    'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm', 'peso_bolsa_g',
    'tamano_bolsa', 'peso_bazo_g', 'longitud_intestino_cm', 'peso_molleja_g',
)

# Rangos del formato LE-F 22 para la carga historica. Un valor fuera de estos
# limites se excluye del campo (NULL) para que no distorsione promedios.
RANGOS_HISTORICO = {
    'peso_ave_g': (1.0, 10000.0),
    'longitud_ave_cm': (1.0, 1000.0),
    'longitud_patas_cm': (1.0, 1000.0),
    'peso_bolsa_g': (0.01, 10000.0),
    'tamano_bolsa': (1, 8),
    'peso_bazo_g': (0.01, 10000.0),
    'longitud_intestino_cm': (1.0, 500.0),
    'peso_molleja_g': (0.01, 10000.0),
}
RANGO_RATIO_INTESTINO = (2.00, 5.50)
RANGO_PORC_MOLLEJA = (2.00, 5.50)

PATRON_LOTE = re.compile(r'LOTE\s+([0-9]+(?:-[0-9]+)?)', re.IGNORECASE)
PATRON_AVE = re.compile(r'^\s*(\d+)')


def numero(valor):
    if valor is None or valor == '' or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    try:
        return float(str(valor).strip().replace(',', '.'))
    except ValueError:
        return None


def fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor or '').strip()
    for formato in ('%d/%m/%Y', '%d/%m/%y', '%Y-%m-%d', '%d-%m-%Y'):
        try:
            return datetime.strptime(texto[:10], formato).date()
        except ValueError:
            continue
    return None


def redondear(valor, decimales=2):
    if valor is None:
        return None
    exponente = Decimal(1).scaleb(-decimales)
    return float(Decimal(str(valor)).quantize(exponente, rounding=ROUND_HALF_UP))


def derivados(ave):
    peso = numero(ave.get('peso_ave_g'))
    bolsa = numero(ave.get('peso_bolsa_g'))
    molleja = numero(ave.get('peso_molleja_g'))
    intestino = numero(ave.get('longitud_intestino_cm'))
    largo = numero(ave.get('longitud_ave_cm'))
    return {
        'indice_bursal': redondear(bolsa / peso * 1000, 4) if bolsa and peso else None,
        'porc_molleja': redondear(molleja / peso * 100, 4) if molleja and peso else None,
        'ratio_intestino': redondear(intestino / largo, 4) if intestino and largo else None,
    }


def textoSeguro(valor):
    return str(valor or '').strip()


def leer_bloques(ruta, hoja, semana, col_observacion):
    wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    ws = wb[hoja]
    bloques = []
    actual = None
    fecha_actual = None

    for indice, fila in enumerate(ws.iter_rows(min_row=1, values_only=True), start=1):
        datos = list(fila) + [None] * 30
        a, b, c = datos[0], datos[1], datos[2]
        d, e, f, g, h, i, j, k, l = datos[3:12]
        observacion = datos[col_observacion] if len(datos) > col_observacion else None
        b_txt = textoSeguro(b)

        if b_txt.upper().startswith('PROMEDIOS'):
            actual = None
            continue

        coincidencia = PATRON_LOTE.search(b_txt)
        if coincidencia:
            leida = fecha(a)
            if leida:
                fecha_actual = leida
            actual = {
                'lote': coincidencia.group(1),
                'etiqueta': ' '.join(b_txt.split()),
                'semana': semana,
                'hoja': hoja,
                'fila': indice,
                'fecha_excel': leida or fecha_actual,
                'fecha_explicita': leida is not None,
                'aves': [],
            }
            bloques.append(actual)

        if actual is None:
            continue

        ave_match = PATRON_AVE.match(textoSeguro(c))
        if not ave_match:
            continue

        valores = {
            'peso_ave_g': d,
            'longitud_ave_cm': e,
            'longitud_patas_cm': f,
            'peso_bolsa_g': g,
            'tamano_bolsa': i,
            'peso_bazo_g': j,
            'longitud_intestino_cm': k,
            'peso_molleja_g': l,
        }
        ave = {
            'numero_original': int(ave_match.group(1)),
            'observacion': textoSeguro(observacion) or None,
            'fila': indice,
        }
        for campo, valor in valores.items():
            ave[campo] = numero(valor)
            ave[campo + '_raw'] = valor
        actual['aves'].append(ave)

    wb.close()
    return bloques


def leer_claves_consolidado(ruta):
    claves = set()
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True, keep_vba=False)
    except Exception:
        return claves
    for hoja, semana in (
        ('EVALUACION SISTEMA DIGESTIVO 6', 6),
        ('EVALUACION SISTEMA DIGESTIVO 12', 12),
    ):
        if hoja not in wb.sheetnames:
            continue
        ws = wb[hoja]
        for fila in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 20)):
            for celda in fila:
                texto = textoSeguro(celda.value) if isinstance(celda.value, str) else ''
                if not texto:
                    continue
                coincidencia = PATRON_LOTE.search(texto)
                if coincidencia:
                    claves.add((coincidencia.group(1), semana))
    wb.close()
    return claves


def categoria_motivo(motivo):
    if motivo.startswith('vacío'):
        return 'vacío'
    if motivo.startswith('texto inválido'):
        return 'texto inválido'
    if motivo.startswith('no entero'):
        return 'no entero'
    if motivo.startswith('fuera de escala'):
        return 'fuera de escala'
    if motivo.startswith('mayoritariamente'):
        return 'ave mayoritariamente errada'
    if motivo.startswith('ave duplicada'):
        return 'ave duplicada'
    if motivo.startswith('más de 8'):
        return 'excedente de aves'
    if motivo.startswith('fila vacía'):
        return 'fila vacía'
    return motivo


def fila_vacia(ave):
    """True si la fila no trae ningun valor medible (fila de relleno)."""
    for campo in CAMPOS_MEDIDA:
        raw = ave.get(campo + '_raw')
        if raw is not None and not (
            isinstance(raw, str) and raw.strip() in ('', '-', '—')
        ):
            return False
    return True


def validar_campo(campo, ave):
    """Devuelve (valor_limpio, motivo). motivo None si el valor es valido."""
    raw = ave.get(campo + '_raw')
    if raw is None or (isinstance(raw, str) and raw.strip() in ('', '-', '—')):
        return None, 'vacío'
    valor = ave.get(campo)
    if valor is None:
        return None, 'texto inválido'
    minimo, maximo = RANGOS_HISTORICO[campo]
    if campo == 'tamano_bolsa':
        if not float(valor).is_integer():
            return None, f'no entero ({valor:g})'
        entero = int(valor)
        if not (minimo <= entero <= maximo):
            return None, f'fuera de escala ({entero})'
        return entero, None
    if not (minimo <= valor <= maximo):
        return None, f'fuera de escala ({valor:g})'
    return valor, None


def limpiar_ave(ave, bloque, detalle_valores):
    """Limpia los campos de un ave y registra cada valor excluido."""
    limpia = {k: v for k, v in ave.items() if not k.endswith('_raw')}
    for campo in CAMPOS_MEDIDA:
        valor, motivo = validar_campo(campo, ave)
        limpia[campo] = valor
        if motivo:
            detalle_valores.append({
                'lote': bloque['lote'],
                'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'),
                'numero_ave': ave.get('numero_original'),
                'campo': campo,
                'valor': repr(ave.get(campo + '_raw')),
                'motivo': motivo,
                'categoria': categoria_motivo(motivo),
            })

    # Valores derivados: si el intestino o la molleja quedan fuera de la
    # escala del formato, se excluye ese campo puntual.
    if (limpia.get('longitud_intestino_cm') is not None
            and limpia.get('longitud_ave_cm') is not None):
        ratio = limpia['longitud_intestino_cm'] / limpia['longitud_ave_cm']
        if not (RANGO_RATIO_INTESTINO[0] <= ratio <= RANGO_RATIO_INTESTINO[1]):
            detalle_valores.append({
                'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'), 'numero_ave': ave.get('numero_original'),
                'campo': 'longitud_intestino_cm',
                'valor': limpia['longitud_intestino_cm'],
                'motivo': f'fuera de escala (intestino 4 y 5x={ratio:.2f})',
                'categoria': 'fuera de escala',
            })
            limpia['longitud_intestino_cm'] = None

    if (limpia.get('peso_molleja_g') is not None
            and limpia.get('peso_ave_g') is not None):
        porc = limpia['peso_molleja_g'] / limpia['peso_ave_g'] * 100
        if not (RANGO_PORC_MOLLEJA[0] <= porc <= RANGO_PORC_MOLLEJA[1]):
            detalle_valores.append({
                'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'), 'numero_ave': ave.get('numero_original'),
                'campo': 'peso_molleja_g',
                'valor': limpia['peso_molleja_g'],
                'motivo': f'fuera de escala (% molleja={porc:.2f})',
                'categoria': 'fuera de escala',
            })
            limpia['peso_molleja_g'] = None

    limpia['_validos'] = sum(
        1 for campo in CAMPOS_MEDIDA if limpia.get(campo) is not None
    )
    return limpia


def limpiar_aves(aves, bloque, detalle_valores, detalle_aves):
    """Limpia, deduplica y renumera las aves validas de un bloque."""
    vistas = set()
    limpias = []
    duplicadas = 0
    reales = 0
    for ave in aves:
        if fila_vacia(ave):
            detalle_aves.append({
                'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'), 'numero_ave': ave.get('numero_original'),
                'motivo': 'fila vacía',
                'categoria': 'fila vacía',
            })
            continue
        reales += 1
        limpia = limpiar_ave(ave, bloque, detalle_valores)
        if limpia['_validos'] < 4:
            detalle_aves.append({
                'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'), 'numero_ave': ave.get('numero_original'),
                'motivo': f"mayoritariamente errado ({limpia['_validos']}/8 válidos)",
                'categoria': 'ave mayoritariamente errada',
            })
            continue
        clave = tuple(limpia.get(campo) for campo in CAMPOS_MEDIDA)
        if clave in vistas:
            duplicadas += 1
            detalle_aves.append({
                'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
                'semana': bloque['semana'],
                'fila': ave.get('fila'), 'numero_ave': ave.get('numero_original'),
                'motivo': 'ave duplicada por valores',
                'categoria': 'ave duplicada',
            })
            continue
        vistas.add(clave)
        limpias.append(limpia)

    repetidas_numero = 0
    numeros = [a['numero_original'] for a in limpias]
    if len(numeros) != len(set(numeros)):
        repetidas_numero = len(numeros) - len(set(numeros))

    for posicion, ave in enumerate(limpias, start=1):
        ave['numero_ave'] = posicion
        ave.update(derivados(ave))

    sobrantes = max(0, len(limpias) - 8)
    for ave in limpias[8:]:
        detalle_aves.append({
            'lote': bloque['lote'], 'lote_destino': bloque.get('lote_destino'),
            'semana': bloque['semana'],
            'fila': ave.get('fila'), 'numero_ave': ave.get('numero_ave'),
            'motivo': 'más de 8 aves; se omite el excedente',
            'categoria': 'excedente de aves',
        })

    conservadas = limpias[:8]
    omitidas = reales - len(conservadas)
    return conservadas, duplicadas, repetidas_numero, sobrantes, omitidas


def construir_plan(bloques6, bloques12, claves_consolidado):
    bloques = [dict(b, semana=6) for b in bloques6] + [dict(b, semana=12) for b in bloques12]
    avisos = []
    correcciones = []

    por_clave = defaultdict(list)
    for bloque in bloques:
        por_clave[(bloque['lote'], bloque['semana'])].append(bloque)

    for (lote, semana), lista in list(por_clave.items()):
        for indice, bloque in enumerate(lista):
            destino = CORRECCIONES_BLOQUE.get((lote, semana, indice))
            if destino:
                correcciones.append({
                    'lote_original': lote, 'semana': semana, 'fila': bloque['fila'],
                    'lote_corregido': destino,
                    'motivo': 'Etiqueta duplicada; el lote hermano no tenia bloque esa semana.',
                })
                bloque['lote'] = destino
                avisos.append(
                    f"Semana {semana}, fila {bloque['fila']}: etiqueta {lote} "
                    f"corregida a {destino}."
                )

    vistos = set()
    unicos = []
    omitidos = []
    duplicados_bloque = []
    detalle_valores = []
    detalle_aves = []
    detalle_evaluaciones = []

    for bloque in bloques:
        clave = (bloque['lote'], bloque['semana'])
        if clave in vistos:
            registro = {
                'lote': bloque['lote'], 'semana': bloque['semana'],
                'fila': bloque['fila'], 'motivo': 'Duplicado de lote/semana',
            }
            duplicados_bloque.append(registro)
            omitidos.append(registro)
            continue
        vistos.add(clave)
        unicos.append(bloque)

    evaluaciones = []
    total_aves_dup = 0
    total_aves_renumeradas = 0
    total_aves_sobrantes = 0
    sin_aves = 0
    for bloque in unicos:
        bloque['lote_destino'] = ALIAS_LOTE.get(bloque['lote'], bloque['lote'])
        limpias, duplicadas, renumeradas, sobrantes, omitidas_aves = limpiar_aves(
            bloque['aves'], bloque, detalle_valores, detalle_aves
        )
        total_aves_dup += duplicadas
        total_aves_renumeradas += renumeradas
        total_aves_sobrantes += sobrantes
        if not limpias:
            sin_aves += 1
            registro = {
                'lote': bloque['lote'], 'lote_destino': bloque['lote_destino'],
                'semana': bloque['semana'],
                'fila': bloque['fila'], 'motivo': 'Sin aves validas',
            }
            detalle_evaluaciones.append(registro)
            omitidos.append(registro)
            continue
        if omitidas_aves > len(bloque['aves']) / 2:
            registro = {
                'lote': bloque['lote'], 'lote_destino': bloque['lote_destino'],
                'semana': bloque['semana'],
                'fila': bloque['fila'],
                'motivo': (
                    f'Mayoria de aves excluidas ({omitidas_aves} de '
                    f'{len(bloque["aves"])})'
                ),
            }
            detalle_evaluaciones.append(registro)
            omitidos.append(registro)
            continue

        lote_destino = bloque['lote_destino']
        pesos = [
            a['peso_ave_g'] for a in limpias
            if a.get('peso_ave_g') is not None
        ]
        if not pesos:
            registro = {
                'lote': bloque['lote'], 'lote_destino': bloque['lote_destino'],
                'semana': bloque['semana'],
                'fila': bloque['fila'], 'motivo': 'Sin peso de ave valido',
            }
            detalle_evaluaciones.append(registro)
            omitidos.append(registro)
            continue

        evaluaciones.append({
            'lote_excel': bloque['lote'],
            'lote_destino': lote_destino,
            'etiqueta': bloque['etiqueta'],
            'semana': bloque['semana'],
            'hoja': bloque['hoja'],
            'fila': bloque['fila'],
            'fecha_excel': bloque['fecha_excel'].isoformat() if bloque['fecha_excel'] else None,
            'fecha_explicita': bloque['fecha_explicita'],
            'peso_prom_g': redondear(sum(pesos) / len(pesos), 2),
            'n_aves': len(limpias),
            'aves': limpias,
        })

    claves_lef = {(e['lote_excel'], e['semana']) for e in evaluaciones}
    consolidado_duplicados = sorted(claves_consolidado & claves_lef)
    consolidado_solo = sorted(claves_consolidado - claves_lef)

    cargados_por_semana = {}
    for semana in (6, 12):
        evaluaciones_semana = [e for e in evaluaciones if e['semana'] == semana]
        cargados_por_semana[semana] = {
            'evaluaciones': len(evaluaciones_semana),
            'aves': sum(e['n_aves'] for e in evaluaciones_semana),
        }

    por_campo = Counter(item['campo'] for item in detalle_valores)
    por_categoria = Counter(item['categoria'] for item in detalle_valores)
    aves_por_categoria = Counter(item['categoria'] for item in detalle_aves)

    auditoria = {
        'cargados': {
            'evaluaciones': len(evaluaciones),
            'aves': sum(e['n_aves'] for e in evaluaciones),
            'por_semana': cargados_por_semana,
        },
        'excluidos': {
            'valores': len(detalle_valores),
            'por_campo': dict(por_campo),
            'por_categoria': dict(por_categoria),
            'aves': len(detalle_aves),
            'aves_por_categoria': dict(aves_por_categoria),
            'evaluaciones': len(detalle_evaluaciones),
            'detalle_valores': detalle_valores,
            'detalle_aves': detalle_aves,
            'detalle_evaluaciones': detalle_evaluaciones,
        },
        'duplicados': {
            'bloques_lote_semana': len(duplicados_bloque),
            'aves_por_valores': total_aves_dup,
            'aves_renumeradas': total_aves_renumeradas,
            'aves_excedentes': total_aves_sobrantes,
            'consolidado_bloques': len(consolidado_duplicados),
        },
    }

    resumen = {
        'bloques_leidos': len(bloques),
        'evaluaciones': len(evaluaciones),
        'aves_validas': sum(e['n_aves'] for e in evaluaciones),
        'semana_6': cargados_por_semana[6]['evaluaciones'],
        'semana_12': cargados_por_semana[12]['evaluaciones'],
        'aves_semana_6': cargados_por_semana[6]['aves'],
        'aves_semana_12': cargados_por_semana[12]['aves'],
        'duplicados_lote_semana_omitidos': len(duplicados_bloque),
        'aves_duplicadas_omitidas': total_aves_dup,
        'aves_renumeradas': total_aves_renumeradas,
        'aves_sobrantes_omitidas': total_aves_sobrantes,
        'bloques_sin_aves': sin_aves,
        'valores_excluidos': len(detalle_valores),
        'aves_omitidas': len(detalle_aves),
        'evaluaciones_omitidas': len(detalle_evaluaciones),
        'consolidado_bloques': len(claves_consolidado),
        'consolidado_duplicados': len(consolidado_duplicados),
        'consolidado_solo': len(consolidado_solo),
        'correcciones_etiqueta': len(correcciones),
    }

    return {
        'evaluaciones': evaluaciones,
        'omitidos': omitidos,
        'correcciones': correcciones,
        'avisos': avisos,
        'consolidado_duplicados': [list(c) for c in consolidado_duplicados],
        'consolidado_solo': [list(c) for c in consolidado_solo],
        'resumen': resumen,
        'auditoria': auditoria,
    }


def plan_desde_excel(ruta_lef22, ruta_consolidado=None):
    bloques6 = leer_bloques(ruta_lef22, 'SEMANA 6', 6, 16)
    bloques12 = leer_bloques(ruta_lef22, 'SEMANA 12', 12, 14)
    claves = leer_claves_consolidado(ruta_consolidado) if ruta_consolidado else set()
    return construir_plan(bloques6, bloques12, claves)


def conectar():
    from models.base import get_db_connection
    return get_db_connection()


def verificar_esquema(cursor):
    cursor.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'digestivo_evaluaciones'
          AND column_name = 'es_historico'
    """)
    if cursor.fetchone() is None:
        raise RuntimeError(
            'Falta la columna es_historico. Aplique la migracion '
            'migraciones/2026_12_04_digestivo_historicos.sql o reinicie la app.'
        )


def cargar_lotes(cursor):
    cursor.execute("SELECT id, lote FROM cabecera_lotes")
    return {str(lote).strip(): int(id_lote) for id_lote, lote in cursor.fetchall()}


def fechas_semanales(cursor):
    cursor.execute("""
        SELECT id_lote, sem, fecha_fin_sem
        FROM semanal_levante
        WHERE sem IN (6, 12)
        ORDER BY id DESC
    """)
    salida = {}
    for id_lote, sem, texto in cursor.fetchall():
        if id_lote is None or not texto:
            continue
        try:
            salida.setdefault((int(id_lote), int(sem)), date.fromisoformat(str(texto)[:10]))
        except ValueError:
            continue
    return salida


def crear_lote_historico(cursor, lote, variedad, fecha_recepcion):
    # La base local de pruebas usa un esquema reducido de cabecera_lotes.
    # Se insertan solo las columnas que existan en el entorno actual.
    cursor.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (lote,))
    existente = cursor.fetchone()
    if existente:
        return int(existente[0])
    cursor.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'cabecera_lotes'
    """)
    disponibles = {fila[0] for fila in cursor.fetchall()}
    valores = {
        'lote': lote,
        'fecha_recepcion': fecha_recepcion,
        'variedad': variedad,
        'estado_manual': 'CONCLUIDO',
    }
    if 'granja_prod' in disponibles:
        valores['granja_prod'] = 'VARGAS'
    if 'granja_lev' in disponibles:
        valores['granja_lev'] = 'LOURDES'
    if 'tipo_lote' in disponibles:
        valores['tipo_lote'] = 'PROPIO'
    if 'validacion' in disponibles:
        valores['validacion'] = True
    columnas = list(valores)
    marcadores = ', '.join(['%s'] * len(columnas))
    cursor.execute(
        f"INSERT INTO cabecera_lotes ({', '.join(columnas)}) "
        f"VALUES ({marcadores})",
        [valores[columna] for columna in columnas],
    )
    cursor.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (lote,))
    return int(cursor.fetchone()[0])


def variedad_desde_etiqueta(etiqueta):
    texto = etiqueta.upper()
    if 'LOHMANN' in texto:
        return 'LOHMANN BROWN'
    if 'HY LINE' in texto or 'HY-LINE' in texto:
        return 'HY LINE BROWN'
    return None


def ejecutar_plan(plan, aplicar):
    conn = conectar()
    cur = conn.cursor()
    resultado = {
        'insertadas': [], 'omitidas': [], 'lotes_creados': [],
        'fechas_corregidas': [], 'errores': [],
    }
    try:
        verificar_esquema(cur)
        lotes = cargar_lotes(cur)
        fechas = fechas_semanales(cur)
        existentes = set()
        cur.execute("""
            SELECT id_lote, semana, id, es_historico, eliminado_en
            FROM digestivo_evaluaciones
        """)
        for id_lote, semana, id_eval, historico, eliminado in cur.fetchall():
            existentes.add((int(id_lote), int(semana)))
            resultado.setdefault('existentes', []).append({
                'id': id_eval, 'id_lote': id_lote, 'semana': semana,
                'es_historico': bool(historico),
                'eliminado': eliminado is not None,
            })

        recepciones = {}
        for evaluacion in plan['evaluaciones']:
            fecha_eval = fecha(evaluacion.get('fecha_excel'))
            if not fecha_eval:
                continue
            dias = 42 if evaluacion['semana'] == 6 else 84
            sugerida = fecha_eval - timedelta(days=dias)
            clave = evaluacion['lote_destino']
            if clave not in recepciones or sugerida < recepciones[clave]:
                recepciones[clave] = sugerida

        for evaluacion in plan['evaluaciones']:
            lote_destino = evaluacion['lote_destino']
            id_lote = lotes.get(lote_destino)
            if id_lote is None:
                variedad = variedad_desde_etiqueta(evaluacion.get('etiqueta', ''))
                id_lote = crear_lote_historico(
                    cur, lote_destino, variedad, recepciones.get(lote_destino)
                )
                lotes[lote_destino] = id_lote
                resultado['lotes_creados'].append({
                    'lote': lote_destino,
                    'id': id_lote,
                    'fecha_recepcion': str(recepciones.get(lote_destino) or ''),
                })

            clave = (id_lote, evaluacion['semana'])
            if clave in existentes:
                resultado['omitidas'].append({
                    'lote': lote_destino, 'semana': evaluacion['semana'],
                    'motivo': 'Ya existe una evaluacion para el lote/semana',
                })
                continue

            fecha_excel = fecha(evaluacion.get('fecha_excel'))
            fecha_final = fecha_excel
            fecha_sem = fechas.get((id_lote, evaluacion['semana']))
            if fecha_sem and (fecha_excel is None or abs((fecha_sem - fecha_excel).days) > 21):
                fecha_final = fecha_sem
                resultado['fechas_corregidas'].append({
                    'lote': lote_destino, 'semana': evaluacion['semana'],
                    'fecha_excel': str(fecha_excel or ''), 'fecha_usada': str(fecha_sem),
                })

            if fecha_final is None:
                resultado['omitidas'].append({
                    'lote': lote_destino, 'semana': evaluacion['semana'],
                    'motivo': 'Sin fecha válida',
                })
                continue

            cur.execute("""
                INSERT INTO digestivo_evaluaciones
                    (id_lote, lote, semana, fecha, peso_prom_g, peso_prom_origen,
                     peso_prom_fecha, n_aves, observaciones, creado_por, es_historico)
                VALUES (%s, %s, %s, %s, %s, 'importado', NULL, %s, NULL, NULL, true)
                RETURNING id
            """, (
                id_lote, lote_destino, evaluacion['semana'], fecha_final,
                evaluacion['peso_prom_g'], evaluacion['n_aves'],
            ))
            id_evaluacion = cur.fetchone()[0]

            for ave in evaluacion['aves']:
                cur.execute("""
                    INSERT INTO digestivo_aves
                        (id_evaluacion, numero_ave, peso_ave_g, longitud_ave_cm,
                         longitud_patas_cm, peso_bolsa_g, tamano_bolsa, peso_bazo_g,
                         longitud_intestino_cm, peso_molleja_g, indice_bursal,
                         porc_molleja, ratio_intestino, observacion)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    id_evaluacion, ave['numero_ave'], ave.get('peso_ave_g'),
                    ave.get('longitud_ave_cm'), ave.get('longitud_patas_cm'),
                    ave.get('peso_bolsa_g'), ave.get('tamano_bolsa'),
                    ave.get('peso_bazo_g'), ave.get('longitud_intestino_cm'),
                    ave.get('peso_molleja_g'), ave.get('indice_bursal'),
                    ave.get('porc_molleja'), ave.get('ratio_intestino'),
                    ave.get('observacion'),
                ))

            existentes.add(clave)
            resultado['insertadas'].append({
                'id': id_evaluacion, 'lote': lote_destino,
                'lote_excel': evaluacion['lote_excel'],
                'semana': evaluacion['semana'], 'fecha': str(fecha_final),
                'n_aves': evaluacion['n_aves'],
            })

        if aplicar:
            conn.commit()
            resultado['confirmado'] = True
        else:
            conn.rollback()
            resultado['confirmado'] = False
    except Exception as error:
        conn.rollback()
        resultado['errores'].append(f'{type(error).__name__}: {error}')
        raise
    finally:
        cur.close()
        conn.close()
    return resultado


def imprimir_plan(plan):
    resumen = plan['resumen']
    print('=' * 78)
    print('PLAN DE IMPORTACION — EVALUACION SISTEMA DIGESTIVO')
    print('=' * 78)
    for clave in (
        'bloques_leidos', 'evaluaciones', 'aves_validas',
        'semana_6', 'semana_12', 'aves_semana_6', 'aves_semana_12',
        'duplicados_lote_semana_omitidos', 'aves_duplicadas_omitidas',
        'aves_renumeradas', 'aves_sobrantes_omitidas', 'bloques_sin_aves',
        'valores_excluidos', 'aves_omitidas', 'evaluaciones_omitidas',
        'consolidado_bloques', 'consolidado_duplicados', 'consolidado_solo',
        'correcciones_etiqueta',
    ):
        print(f'  {clave:34s} {resumen.get(clave, 0)}')

    auditoria = plan.get('auditoria') or {}
    excluidos = auditoria.get('excluidos') or {}
    if excluidos:
        print('\nRESUMEN DE LIMPIEZA:')
        print(f"  valores excluidos        : {excluidos.get('valores', 0)}")
        print(f"  por campo                : {excluidos.get('por_campo', {})}")
        print(f"  por categoria            : {excluidos.get('por_categoria', {})}")
        print(f"  aves omitidas            : {excluidos.get('aves', 0)}")
        print(f"  aves por categoria       : {excluidos.get('aves_por_categoria', {})}")
        print(f"  evaluaciones omitidas    : {excluidos.get('evaluaciones', 0)}")
        for item in (excluidos.get('detalle_valores') or [])[:10]:
            print(f"    - lote {item['lote']} sem {item['semana']} "
                  f"ave {item.get('numero_ave')} {item['campo']}={item['valor']}: "
                  f"{item['motivo']}")
        for item in (excluidos.get('detalle_aves') or [])[:10]:
            print(f"    - lote {item['lote']} sem {item['semana']} "
                  f"ave {item.get('numero_ave')}: {item['motivo']}")
        for item in (excluidos.get('detalle_evaluaciones') or [])[:10]:
            print(f"    - lote {item['lote']} sem {item['semana']}: {item['motivo']}")
        print('  (el detalle completo queda en el log de auditoria)')

    if plan['correcciones']:
        print('\nCORRECCIONES DE ETIQUETA:')
        for c in plan['correcciones']:
            print(f"  lote {c['lote_original']} semana {c['semana']} fila {c['fila']} "
                  f"-> {c['lote_corregido']} ({c['motivo']})")

    if plan['omitidos']:
        print('\nOMITIDOS EN EL ARCHIVO:')
        for o in plan['omitidos']:
            print(f"  lote {o['lote']} semana {o['semana']} fila {o['fila']}: {o['motivo']}")

    print('\nDETALLE POR EVALUACION:')
    for e in plan['evaluaciones']:
        print(f"  {e['lote_excel']:6} -> {e['lote_destino']:6} sem {e['semana']:2} "
              f"fecha {str(e['fecha_excel']):10} aves {e['n_aves']:2} "
              f"peso {e['peso_prom_g']}")


def imprimir_resultado(resultado, aplicar):
    print('\n' + '=' * 78)
    print('APLICADO' if aplicar else 'SIMULACION (rollback, sin cambios)')
    print('=' * 78)
    print(f"  insertadas      : {len(resultado['insertadas'])}")
    print(f"  omitidas        : {len(resultado['omitidas'])}")
    print(f"  lotes creados   : {len(resultado['lotes_creados'])}")
    print(f"  fechas corregidas: {len(resultado['fechas_corregidas'])}")

    auditoria = resultado.get('auditoria') or {}
    if auditoria:
        cargados = auditoria.get('cargados') or {}
        excluidos = auditoria.get('excluidos') or {}
        print(f"  validas cargadas: {cargados.get('evaluaciones', 0)} evaluaciones / "
              f"{cargados.get('aves', 0)} aves")
        print(f"  valores excluidos: {excluidos.get('valores', 0)}")
        print(f"  aves omitidas    : {excluidos.get('aves', 0)}")
        print(f"  evaluaciones omitidas: {excluidos.get('evaluaciones', 0)}")
    for lote in resultado['lotes_creados']:
        print(f"    + lote {lote['lote']} (id {lote['id']}, recepcion {lote['fecha_recepcion']})")
    for f in resultado['fechas_corregidas']:
        print(f"    ~ lote {f['lote']} sem {f['semana']}: {f['fecha_excel']} -> {f['fecha_usada']}")
    for o in resultado['omitidas']:
        print(f"    - lote {o['lote']} sem {o['semana']}: {o['motivo']}")
    for e in resultado['insertadas']:
        print(f"    OK lote {e['lote']} (Excel {e['lote_excel']}) sem {e['semana']} "
              f"fecha {e['fecha']} aves {e['n_aves']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'modo', choices=('diagnostico', 'exportar', 'simular', 'aplicar'),
    )
    parser.add_argument('--excel', type=Path, default=RUTA_LEF22)
    parser.add_argument('--consolidado', type=Path, default=RUTA_CONSOLIDADO)
    parser.add_argument('--json', type=Path)
    parser.add_argument('--log', type=Path)
    args = parser.parse_args()

    if args.modo in ('diagnostico', 'exportar'):
        if not args.excel.is_file():
            raise SystemExit(f'No existe el archivo: {args.excel}')
        plan = plan_desde_excel(
            args.excel,
            args.consolidado if args.consolidado.is_file() else None,
        )
        plan['origen'] = str(args.excel)
        plan['generado'] = datetime.now().isoformat(timespec='seconds')
        imprimir_plan(plan)
        salida = args.json or Path('digestivo_historico.json')
        if args.modo == 'exportar':
            salida.write_text(json.dumps(plan, ensure_ascii=False, indent=2),
                              encoding='utf-8')
            print(f'\nJSON: {salida}')
        log_path = args.log or salida.with_name(salida.stem + '_auditoria.json')
        log_path.write_text(
            json.dumps(plan.get('auditoria', {}), ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        print(f'\nLog de auditoria: {log_path}')
        return 0

    if not args.json or not args.json.is_file():
        raise SystemExit('Indique un archivo --json valido.')
    plan = json.loads(args.json.read_text(encoding='utf-8'))
    imprimir_plan(plan)

    aplicar = args.modo == 'aplicar'
    resultado = ejecutar_plan(plan, aplicar)
    resultado['auditoria'] = plan.get('auditoria', {})
    imprimir_resultado(resultado, aplicar)

    reporte = args.json.with_name(args.json.stem + '_resultado.json')
    reporte.write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=str),
                       encoding='utf-8')
    log_path = args.log or args.json.with_name(args.json.stem + '_auditoria.json')
    log_path.write_text(json.dumps({
        'plan': plan.get('auditoria', {}),
        'aplicacion': resultado,
    }, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(f'\nReporte: {reporte}')
    print(f'Log de auditoria: {log_path}')
    return 0 if not resultado['errores'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
