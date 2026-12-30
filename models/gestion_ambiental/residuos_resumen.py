# models/gestion_ambiental/residuos_resumen.py
"""Tablas de resumen anual de residuos (hoja RESIDUOS del Excel).

Replica la estructura de la hoja RESIDUOS de `INDICADORES 2026 VARGAS.xlsx`
con los datos reales capturados en `vargas_residuos_solidos` y
`lourdes_residuos_solidos`: tabla mensual, totales/promedios, resumen anual,
indicadores de ordinarios por persona/dia y linea base.
"""
import calendar
from datetime import date

from models.base import get_ga_connection

MESES = (
    'ENERO', 'FEBRERO', 'MARZO', 'ABRIL', 'MAYO', 'JUNIO',
    'JULIO', 'AGOSTO', 'SEPTIEMBRE', 'OCTUBRE', 'NOVIEMBRE', 'DICIEMBRE',
)

LINEA_BASE = (
    {'linea_base': 2018, 'anio_ejecucion': 2021, 'meta': 0.10,
     'mercado': 193.244, 'recuperar': 19.3244},
    {'linea_base': 2019, 'anio_ejecucion': 2022, 'meta': 0.12,
     'mercado': 173.11366, 'recuperar': 20.7736394},
    {'linea_base': 2020, 'anio_ejecucion': 2023, 'meta': 0.14,
     'mercado': 189.11, 'recuperar': 26.4754},
    {'linea_base': 2021, 'anio_ejecucion': 2024, 'meta': 0.16,
     'mercado': 256.413, 'recuperar': 41.02608},
)

META_ORDINARIOS_PD = 0.76
MEDIA_ORDINARIOS_PD = 0.75

MODULOS = {
    'residuos-produccion': {
        'tabla': 'vargas_residuos_solidos',
        'clasificadora': True,
        'gallinaza': True,
    },
    'residuos-levante': {
        'tabla': 'lourdes_residuos_solidos',
        'clasificadora': False,
        'gallinaza': False,
    },
}


def _float(valor):
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _fmt(valor, decimales=2):
    if valor is None:
        return '—'
    return ('{:,.%df}' % decimales).format(valor)


def _fmt_personas(valor):
    if valor is None:
        return '—'
    if abs(valor - round(valor)) < 0.05:
        return '{:,.0f}'.format(round(valor))
    return '{:,.1f}'.format(valor)


def _fmt_libre(valor):
    texto = ('{:,.10f}'.format(valor)).rstrip('0').rstrip('.')
    return texto


def resumen_anual(clave, anio, desde=None, hasta=None):
    """Devuelve las tablas de residuos del año o rango indicado.

    Si se reciben `desde` y/o `hasta`, las tablas, totales, promedios,
    resumen e indicadores se calculan solo con los registros del rango.
    Sin rango se conserva la vista anual completa del año indicado.
    """
    config = MODULOS.get(clave)
    if not config:
        return None
    tabla = config['tabla']
    try:
        anio = int(anio)
    except (TypeError, ValueError):
        anio = date.today().year

    inicio = desde or date(anio, 1, 1)
    fin = hasta or date(anio, 12, 31)
    if fin < inicio:
        inicio, fin = fin, inicio

    meses_rango = []
    cursor_y, cursor_m = inicio.year, inicio.month
    while (cursor_y, cursor_m) <= (fin.year, fin.month):
        meses_rango.append((cursor_y, cursor_m))
        cursor_m += 1
        if cursor_m > 12:
            cursor_m = 1
            cursor_y += 1

    campos = [
        'SUM(cant_residuos_ordinarios)',
        'SUM(cant_residuos_reciclables)',
        'SUM(cant_residuos_organicos_comedor)',
        ('SUM(cant_residuos_organicos_clasificadora)'
         if config['clasificadora'] else 'NULL::numeric'),
        'SUM(cant_residuos_peligrosos)',
        ('AVG(CASE WHEN num_empleados > 0 THEN num_empleados END)'),
    ]
    sql = (
        'SELECT EXTRACT(YEAR FROM fecha)::int AS anio, '
        'EXTRACT(MONTH FROM fecha)::int AS mes, '
        + ', '.join(campos) +
        f' FROM {tabla} WHERE fecha >= %s AND fecha <= %s '
        'GROUP BY 1, 2'
    )

    conn = get_ga_connection()
    cur = conn.cursor()
    por_mes = {}
    personas_rango = None
    gallinaza = {}
    try:
        cur.execute(sql, (inicio, fin))
        for fila in cur.fetchall():
            por_mes[(int(fila[0]), int(fila[1]))] = fila[2:]
        cur.execute(
            'SELECT AVG(CASE WHEN num_empleados > 0 THEN num_empleados END) '
            f'FROM {tabla} WHERE fecha >= %s AND fecha <= %s',
            (inicio, fin))
        personas_rango = _float((cur.fetchone() or (None,))[0])
        if config['gallinaza']:
            try:
                cur.execute(
                    'SELECT EXTRACT(YEAR FROM fecha)::int, '
                    'EXTRACT(MONTH FROM fecha)::int, '
                    'SUM(cantidad_producida_kg) FROM gallinaza_ave '
                    'WHERE fecha >= %s AND fecha <= %s GROUP BY 1, 2',
                    (inicio, fin))
                for y, mes, total in cur.fetchall():
                    gallinaza[(int(y), int(mes))] = _float(total)
            except Exception:
                conn.rollback()
    finally:
        cur.close()
        conn.close()

    columnas = [
        ('ordinarios', 'ORDINARIOS KG'),
        ('reciclable', 'RECICLABLE KG'),
        ('organicos', 'ORGÁNICOS KG'),
    ]
    if config['clasificadora']:
        columnas.append(('clasificadora', 'CLASIFICADORA KG'))
    if config['gallinaza']:
        columnas.append(('gallinaza', 'GALLINAZA GENERADA kg'))
    columnas.extend([
        ('peligrosos', 'PELIGROSOS KG'),
        ('personas', 'Nº PERSONAS PROM'),
        ('kg_d', 'Kg/d'),
        ('kg_p_d', 'Kg/p/d'),
    ])

    filas = []
    totales = {c[0]: None for c in columnas}
    valores_mes = {c[0]: [] for c in columnas}
    anios_varios = len({y for y, _ in meses_rango}) > 1
    for y, numero in meses_rango:
        datos = por_mes.get((y, numero))
        dias = calendar.monthrange(y, numero)[1]
        if datos:
            ordinarios = _float(datos[0])
            reciclable = _float(datos[1])
            organicos = _float(datos[2])
            clasificadora = _float(datos[3]) if config['clasificadora'] else None
            peligrosos = _float(datos[4])
            personas = _float(datos[5])
        else:
            ordinarios = reciclable = organicos = None
            clasificadora = peligrosos = personas = None
        gall = gallinaza.get((y, numero)) if config['gallinaza'] else None
        kg_d = (ordinarios / dias) if (ordinarios is not None and dias) else None
        kg_p_d = ((kg_d / personas)
                  if (kg_d is not None and personas) else None)

        crudos = {
            'ordinarios': ordinarios,
            'reciclable': reciclable,
            'organicos': organicos,
            'clasificadora': clasificadora,
            'gallinaza': gall,
            'peligrosos': peligrosos,
            'personas': personas,
            'kg_d': kg_d,
            'kg_p_d': kg_p_d,
        }
        for clave_col, valores in valores_mes.items():
            if crudos.get(clave_col) is not None:
                valores.append(crudos[clave_col])

        mostrados = {
            'ordinarios': _fmt(ordinarios, 2),
            'reciclable': _fmt(reciclable, 2),
            'organicos': _fmt(organicos, 2),
            'clasificadora': _fmt(clasificadora, 2),
            'gallinaza': _fmt(gall, 2),
            'peligrosos': _fmt(peligrosos, 2),
            'personas': _fmt_personas(personas),
            'kg_d': _fmt(kg_d, 2),
            'kg_p_d': _fmt(kg_p_d, 4),
        }
        etiqueta = MESES[numero - 1]
        if anios_varios:
            etiqueta = '%s %d' % (etiqueta, y)
        filas.append({'mes': etiqueta, 'valores': mostrados})

    for clave_col in totales:
        if clave_col in ('personas', 'kg_d', 'kg_p_d'):
            continue
        vals = [v for v in valores_mes[clave_col] if v is not None]
        totales[clave_col] = (sum(vals) if vals else None)

    total_mostrado = {}
    promedio_mostrado = {}
    for clave_col, _titulo in columnas:
        if clave_col in ('personas', 'kg_d', 'kg_p_d'):
            total_mostrado[clave_col] = '—'
            if clave_col == 'personas':
                promedio_mostrado[clave_col] = _fmt_personas(personas_rango)
            else:
                promedio_mostrado[clave_col] = '—'
            continue
        total_mostrado[clave_col] = _fmt(totales.get(clave_col), 2)
        vals = valores_mes[clave_col]
        promedio_mostrado[clave_col] = (
            _fmt(sum(vals) / float(len(vals)), 2) if vals else '—')

    def _total(clave_col):
        return totales.get(clave_col) or 0.0

    total_anual = sum(_total(c) for c in (
        'ordinarios', 'reciclable', 'organicos', 'clasificadora',
        'gallinaza', 'peligrosos'))
    aprovechables = sum(_total(c) for c in (
        'reciclable', 'organicos', 'clasificadora', 'gallinaza'))
    no_aprovechables = _total('ordinarios') + _total('peligrosos')
    porcentaje = ((aprovechables / total_anual) * 100.0
                  if total_anual > 0 else None)

    resumen = [
        {'label': 'TOTAL RESIDUOS GENERADOS AL AÑO',
         'valor': _fmt(total_anual, 2) + ' kg', 'clase': ''},
        {'label': 'APROVECHABLES',
         'valor': _fmt(aprovechables, 2) + ' kg', 'clase': 'is-ok'},
        {'label': 'NO APROVECHABLES',
         'valor': _fmt(no_aprovechables, 2) + ' kg', 'clase': ''},
        {'label': '% APROVECHAMIENTO',
         'valor': (_fmt(porcentaje, 2) + ' %'
                   if porcentaje is not None else '—'),
         'clase': 'is-porcentaje'},
    ]

    valores_ord = valores_mes['ordinarios']
    promedio_ord = ((sum(valores_ord) / float(len(valores_ord)))
                    if valores_ord else None)
    kg_d_global = (promedio_ord / 30.0) if promedio_ord is not None else None
    kg_p_d_global = ((kg_d_global / personas_rango)
                     if (kg_d_global is not None and personas_rango)
                     else None)
    diferencia = ((kg_p_d_global - META_ORDINARIOS_PD)
                  if kg_p_d_global is not None else None)
    indicadores = [
        {'label': 'Media', 'valor': _fmt(MEDIA_ORDINARIOS_PD, 3),
         'clase': ''},
        {'label': 'Ordinarios / día (promedio)',
         'valor': _fmt(kg_d_global, 3) + ' kg/d' if kg_d_global is not None else '—',
         'clase': ''},
        {'label': 'Ordinarios/p/d',
         'valor': _fmt(kg_p_d_global, 3), 'clase': ''},
        {'label': 'Ordinarios/p/d (referencia)',
         'valor': _fmt(META_ORDINARIOS_PD, 3), 'clase': ''},
        {'label': 'Diferencia',
         'valor': _fmt(diferencia, 3), 'clase': ''},
    ]

    linea_base = [
        {
            'linea_base': fila['linea_base'],
            'anio_ejecucion': fila['anio_ejecucion'],
            'meta': '{:.0f}%'.format(fila['meta'] * 100),
            'mercado': _fmt_libre(fila['mercado']),
            'recuperar': _fmt_libre(fila['recuperar']),
        }
        for fila in LINEA_BASE
    ]

    return {
        'anio': anio,
        'columnas': [{'clave': c[0], 'titulo': c[1]} for c in columnas],
        'filas': filas,
        'total': total_mostrado,
        'promedio': promedio_mostrado,
        'resumen': resumen,
        'indicadores': indicadores,
        'linea_base': linea_base,
        'hay_datos': any(
            any(v is not None for v in vals)
            for vals in valores_mes.values()
        ),
    }
