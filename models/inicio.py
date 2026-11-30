"""Resumen de la pantalla de inicio según el rol.

Cada rol ve indicadores de su área. El cálculo se hace al entrar y se guarda
en memoria durante `TTL_SEGUNDOS` para no repetir consultas en cada visita.
Si un área no tiene datos, su tarjeta se omite (la bienvenida nunca falla).
"""
from datetime import date
from decimal import Decimal
import time

from models.base import get_db_connection, get_ga_connection
from models.lotes import clasificacion as lotes_clasificacion

TTL_SEGUNDOS = 300
_CACHE = {}

# Rol -> área del resumen.
AREA_POR_ROL = {
    'PRODUCCION': 'produccion',
    'Director de Planta': 'planta',
    'Gestion Ambiental': 'ambiental',
    'Talento humano': 'talento',
    'Líder de proceso': 'talento',
    'Superadmin': 'global',
}

ETIQUETA_AREA = {
    'produccion': 'Producción',
    'planta': 'Planta de Alimentos',
    'ambiental': 'Gestión Ambiental',
    'talento': 'Talento Humano',
    'global': 'Resumen general',
}


# ---------------------------------------------------------------------------
# Formato y gráficas
# ---------------------------------------------------------------------------
def _num(valor, decimales=0):
    if valor is None:
        return '—'
    texto = f'{valor:,.{decimales}f}'
    return texto.replace(',', 'X').replace('.', ',').replace('X', '.')


def _variacion(actual, anterior, decimales=1):
    if actual is None or anterior in (None, 0):
        return ''
    cambio = (actual - anterior) / abs(anterior) * 100
    signo = '+' if cambio >= 0 else '−'
    return f'{signo}{_num(abs(cambio), decimales)} % vs semana anterior'


def _linea(valores, ancho=220, alto=64, margen=7):
    """Puntos y área para una sparkline SVG."""
    limpios = [float(v) for v in valores if isinstance(v, (int, float, Decimal))]
    if len(limpios) < 2:
        return None
    minimo, maximo = min(limpios), max(limpios)
    rango = (maximo - minimo) or 1
    paso = ancho / (len(limpios) - 1)
    puntos = []
    for i, valor in enumerate(limpios):
        x = round(i * paso, 1)
        y = round(alto - margen - (valor - minimo) / rango * (alto - 2 * margen), 1)
        puntos.append((x, y))
    return {
        'tipo': 'linea',
        'puntos': ' '.join(f'{x},{y}' for x, y in puntos),
        'area': 'M' + f'{puntos[0][0]},{alto} ' +
                ' '.join(f'L{x},{y}' for x, y in puntos) +
                f' L{puntos[-1][0]},{alto} Z',
        'ultimo': list(puntos[-1]),
    }


def _barras(valores, ancho=220, alto=64):
    """Rectángulos para una sparkline de barras."""
    limpios = [float(v) for v in valores if isinstance(v, (int, float, Decimal))]
    if len(limpios) < 2:
        return None
    maximo = max(limpios) or 1
    hueco = 8
    ancho_barra = min(28, (ancho - hueco * (len(limpios) - 1)) / len(limpios))
    total = len(limpios) * ancho_barra + (len(limpios) - 1) * hueco
    inicio = (ancho - total) / 2
    barras = []
    for i, valor in enumerate(limpios):
        h = max(3, round(valor / maximo * (alto - 8), 1))
        x = round(inicio + i * (ancho_barra + hueco), 1)
        barras.append({
            'x': x,
            'y': round(alto - h, 1),
            'h': h,
            'ancho': round(ancho_barra, 1),
            'ultima': i == len(limpios) - 1,
        })
    return {'tipo': 'barra', 'barras': barras}


def _estado(valor, minimo=None, maximo=None):
    if valor is None:
        return 'sin'
    if minimo is not None and valor < minimo:
        return 'alerta'
    if maximo is not None and valor > maximo:
        return 'alerta'
    return 'ok'


def _fecha_corta(fecha):
    """'2026-11-26' -> '26 nov'."""
    meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
             'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
    try:
        anio, mes, dia = str(fecha)[:10].split('-')
        return f'{int(dia)} {meses[int(mes) - 1]}'
    except Exception:
        return str(fecha)


# ---------------------------------------------------------------------------
# Datos por área
# ---------------------------------------------------------------------------
def _lotes_activos():
    estados = lotes_clasificacion.fetch_clasificacion_lotes()
    return sorted(n for n, v in estados.items() if v.get('estado') == 'ACTIVO')


def _produccion_semanal(activos, limite=8):
    if not activos:
        return []
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT b.fecha_fin_sem,
                   COALESCE(sum(b.prod_huevo_sem), 0) AS huevos,
                   COALESCE(sum(b.mort_sem), 0) AS muertes,
                   COALESCE(avg(NULLIF(b.percent_mort_sem, '')::numeric), 0) AS mort_pct,
                   COALESCE(avg(b.porcentaje_prod_real), 0) AS postura,
                   count(DISTINCT c.lote) AS lotes
              FROM bd_vargas b
              JOIN cabecera_lotes c ON c.id = b.id_lote
             WHERE c.lote = ANY(%s)
               AND b.fecha_fin_sem <= %s
               AND (b.prod_huevo_sem > 0 OR b.mort_sem > 0)
             GROUP BY b.fecha_fin_sem
             ORDER BY b.fecha_fin_sem DESC
             LIMIT %s
            """,
            (activos, date.today().isoformat(), limite),
        )
        filas = cur.fetchall()
    finally:
        cur.close()
        conn.close()
    return list(reversed(filas))


def _resumen_produccion():
    activos = _lotes_activos()
    filas = _produccion_semanal(activos)
    if not filas:
        return {'area': 'produccion', 'tarjetas': [], 'nota': 'Sin datos de producción.'}

    ult = filas[-1]
    prev = filas[-2] if len(filas) > 1 else None
    fecha, huevos, muertes, mort_pct, postura, lotes = ult

    tarjetas = [
        {
            'titulo': 'Huevos semanales',
            'valor': _num(huevos),
            'unidad': '',
            'nota': _variacion(huevos, prev[1] if prev else None) or f'{lotes} lotes en producción',
            'estado': 'neutral',
            'grafica': _barras([f[1] for f in filas]),
        },
        {
            'titulo': 'Mortalidad semanal',
            'valor': _num(muertes),
            'unidad': 'aves',
            'nota': f'{_num(mort_pct, 2)} % de las aves' if mort_pct else f'{lotes} lotes',
            'estado': 'alerta' if mort_pct and mort_pct > 0.5 else 'neutral',
            'grafica': _barras([f[2] for f in filas]),
        },
        {
            'titulo': 'Postura semanal',
            'valor': _num(postura, 1),
            'unidad': '%',
            'nota': (f'{postura - prev[4]:+.1f} pts vs semana anterior'.replace('.', ',')
                     if prev else f'{lotes} lotes en producción'),
            'estado': 'ok' if postura >= 80 else 'alerta',
            'grafica': _linea([f[4] for f in filas]),
        },
    ]

    return {
        'area': 'produccion',
        'tarjetas': tarjetas,
        'nota': f'Semana del {_fecha_corta(fecha)} · {lotes} lotes en producción',
    }


def _resumen_planta():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT date_trunc('month', fecha) AS mes,
                   sum(toneladas) AS ton,
                   count(DISTINCT item_id) AS dietas
              FROM formula_produccion_diaria
             WHERE fecha <= current_date
             GROUP BY 1
             ORDER BY 1 DESC
             LIMIT 3
            """
        )
        filas = cur.fetchall()
        cur.execute(
            """
            SELECT count(*) FROM formula_ensayos
             WHERE eliminado_en IS NULL AND finalizado_en IS NULL
            """
        )
        ensayos = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM materias_primas")
        materias = cur.fetchone()[0]
    finally:
        cur.close()
        conn.close()

    if not filas:
        return {'area': 'planta', 'tarjetas': [], 'nota': 'Sin producción de alimento registrada.'}

    filas = list(reversed(filas))
    mes, ton, dietas = filas[-1]
    etiqueta_mes = mes.strftime('%b %Y') if hasattr(mes, 'strftime') else str(mes)

    tarjetas = [
        {
            'titulo': 'Toneladas producidas',
            'valor': _num(ton, 0),
            'unidad': 't',
            'nota': f'{etiqueta_mes} · {dietas} dietas',
            'estado': 'neutral',
            'grafica': _barras([float(f[1] or 0) for f in filas]),
        },
        {
            'titulo': 'Dietas en producción',
            'valor': _num(dietas),
            'unidad': '',
            'nota': 'Este mes',
            'estado': 'neutral',
            'grafica': None,
        },
        {
            'titulo': 'Ensayos activos',
            'valor': _num(ensayos),
            'unidad': '',
            'nota': f'{materias} materias primas en catálogo',
            'estado': 'neutral',
            'grafica': None,
        },
    ]
    return {
        'area': 'planta',
        'tarjetas': tarjetas,
        'nota': f'Producción de alimento · {etiqueta_mes}',
    }


def _ultimo_ambiental(linea, tema, id_indicador, sede, conn):
    """Último valor válido de un indicador de Gestión Ambiental para una sede.

    Usa la misma conexión (master_ga) para todas las celdas y replica las
    reglas del módulo: sin fechas futuras y sin ceros (salvo criterio 'cero').
    """
    from models.gestion_ambiental import general
    from models.gestion_ambiental import indicadores as catalogo

    ind = next((x for x in general.indicadores_general(linea, tema)
                if x['id'] == id_indicador), None)
    if not ind:
        return None

    try:
        uno = catalogo.indicador_para_sede(dict(ind), sede)
    except Exception:
        return None

    fuente = uno.get('fuente_unica')
    if fuente:
        vista = fuente
        col_valor = uno.get('col_valor')
        col_fecha = uno.get('col_fecha')
    else:
        vistas = uno.get('vistas') or {}
        if sede not in vistas:
            return None
        vista, col_valor, col_fecha = vistas[sede]

    if not (vista and col_valor and col_fecha):
        return None

    condiciones = [
        f'{col_valor} IS NOT NULL',
        f'{col_fecha} <= CURRENT_DATE',
    ]
    if uno.get('criterio') != 'cero':
        condiciones.append(f'{col_valor} <> 0')

    sql = (f'SELECT {col_valor}, {col_fecha} FROM {vista} '
           f'WHERE {" AND ".join(condiciones)} '
           f'ORDER BY {col_fecha} DESC LIMIT 1')

    cur = conn.cursor()
    try:
        cur.execute(sql)
        fila = cur.fetchone()
    except Exception as e:
        conn.rollback()
        print(f'[INICIO] No se pudo leer {id_indicador}/{sede}: {e}')
        return None
    finally:
        cur.close()

    if not fila:
        return None

    valor, fecha = fila
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        return None

    return {
        'ultimo': valor,
        'estado': _estado(valor, uno.get('limite_min'), uno.get('limite_max')),
        'fecha_txt': _fecha_corta(fecha),
    }


def _celda(kpi, decimales=2, sufijo=''):
    if not kpi or kpi.get('ultimo') is None:
        return {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''}
    return {
        'texto': _num(kpi['ultimo'], decimales),
        'unidad': sufijo,
        'estado': kpi.get('estado') or 'neutral',
        'fecha': kpi.get('fecha_txt') or '',
    }


def _resumen_ambiental():
    conn = get_ga_connection()
    try:
        filas = []

        # Lourdes (levante): pH, cloro, hierro de laboratorio. Agua y energía sin dato.
        filas.append({
            'sede': 'Lourdes',
            'valores': [
                {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''},
                _celda(_ultimo_ambiental('produccion', 'agua', 'prom_ph_diario', 'lourdes', conn), 2, ''),
                _celda(_ultimo_ambiental('produccion', 'agua', 'prom_cloro_diario', 'lourdes', conn), 2, 'mg/L'),
                _celda(_ultimo_ambiental('produccion', 'agua', 'hierro', 'lourdes', conn), 2, 'mg/L'),
                {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''},
            ],
        })

        agua = _ultimo_ambiental('produccion', 'agua', 'g_consumo_agua_ave_prod', 'vargas', conn)
        agua_celda = {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''}
        if agua and agua.get('ultimo') is not None:
            agua_celda = {
                'texto': _num(agua['ultimo'] / 1_000_000, 1),
                'unidad': 'M mL/mes',
                'estado': 'ok',
                'fecha': agua.get('fecha_txt') or '',
            }

        filas.append({
            'sede': 'Vargas',
            'valores': [
                agua_celda,
                _celda(_ultimo_ambiental('produccion', 'agua', 'prom_ph_diario', 'vargas', conn), 2, ''),
                _celda(_ultimo_ambiental('produccion', 'agua', 'prom_cloro_diario', 'vargas', conn), 2, 'mg/L'),
                _celda(_ultimo_ambiental('produccion', 'agua', 'hierro_ptap', 'vargas', conn), 2, 'mg/L'),
                {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''},
            ],
        })
    finally:
        conn.close()

    return {
        'area': 'ambiental',
        'tabla': {
            'columnas': ['Sede', 'Agua', 'pH', 'Cloro', 'Hierro', 'Energía'],
            'filas': filas,
        },
        'nota': 'Última medición por indicador · energía y agua de Lourdes sin datos cargados',
    }


def _resumen_talento():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT count(*) FROM colaboradores WHERE eliminado_en IS NULL")
        colaboradores = cur.fetchone()[0]
        cur.execute(
            """
            SELECT count(*),
                   round(avg(resultado_final)::numeric, 1),
                   count(*) FILTER (WHERE aprobada)
              FROM evaluaciones_desempeno
             WHERE fecha_evaluacion >= date_trunc('year', current_date)
            """
        )
        evaluaciones, promedio, aprobadas = cur.fetchone()
        cur.execute("SELECT count(*) FROM colaborador_capacitaciones")
        capacitaciones = cur.fetchone()[0]
    finally:
        cur.close()
        conn.close()

    tarjetas = [
        {
            'titulo': 'Colaboradores activos',
            'valor': _num(colaboradores),
            'unidad': '',
            'nota': f'{_num(capacitaciones)} capacitaciones registradas',
            'estado': 'neutral',
            'grafica': None,
        },
        {
            'titulo': 'Evaluaciones del año',
            'valor': _num(evaluaciones),
            'unidad': '',
            'nota': f'{_num(aprobadas)} aprobadas',
            'estado': 'neutral',
            'grafica': None,
        },
        {
            'titulo': 'Promedio de desempeño',
            'valor': _num(promedio, 1),
            'unidad': '%',
            'nota': 'Mínimo aprobatorio 70 %',
            'estado': 'alerta' if promedio is not None and promedio < 70 else 'ok',
            'grafica': None,
        },
    ]
    return {'area': 'talento', 'tarjetas': tarjetas, 'nota': 'Año en curso'}


def _resumen_global():
    tarjetas = []

    produccion = _datos_area('produccion')
    if produccion.get('tarjetas'):
        t = dict(produccion['tarjetas'][0])
        t['titulo'] = 'Producción · huevos'
        tarjetas.append(t)

    planta = _datos_area('planta')
    if planta.get('tarjetas'):
        t = dict(planta['tarjetas'][0])
        t['titulo'] = 'Planta · toneladas'
        tarjetas.append(t)

    ambiental = _datos_area('ambiental')
    ph_vargas = None
    for fila in (ambiental.get('tabla') or {}).get('filas', []):
        if fila['sede'] == 'Vargas':
            ph_vargas = fila['valores'][1]
    if ph_vargas:
        tarjetas.append({
            'titulo': 'Ambiental · pH Vargas',
            'valor': ph_vargas['texto'],
            'unidad': ph_vargas['unidad'],
            'nota': 'Última medición',
            'estado': ph_vargas['estado'],
            'grafica': None,
        })

    talento = _datos_area('talento')
    if talento.get('tarjetas'):
        t = dict(talento['tarjetas'][0])
        t['titulo'] = 'Talento · colaboradores'
        tarjetas.append(t)

    return {'area': 'global', 'tarjetas': tarjetas, 'nota': 'Resumen de todas las áreas'}


_CONSTRUCTORES = {
    'produccion': _resumen_produccion,
    'planta': _resumen_planta,
    'ambiental': _resumen_ambiental,
    'talento': _resumen_talento,
    'global': _resumen_global,
}


def _datos_area(area):
    """Resumen de un área, con caché en memoria de `TTL_SEGUNDOS`."""
    clave = (area, date.today().isoformat())
    ahora = time.time()
    guardado = _CACHE.get(clave)
    if guardado and ahora - guardado[0] < TTL_SEGUNDOS:
        return guardado[1]

    try:
        datos = _CONSTRUCTORES[area]()
    except Exception as e:
        print(f'[INICIO] No se pudo construir el resumen de {area}: {e}')
        datos = {'area': area, 'tarjetas': [], 'nota': 'No se pudo cargar el resumen.'}

    datos['etiqueta'] = ETIQUETA_AREA.get(area, 'Resumen')
    _CACHE[clave] = (ahora, datos)
    return datos


def para_rol(rol):
    """Resumen del rol, con caché en memoria de `TTL_SEGUNDOS`."""
    area = AREA_POR_ROL.get(rol or '', 'produccion')
    return _datos_area(area)
