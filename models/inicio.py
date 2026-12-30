"""Resumen de la pantalla de inicio según el rol.

Cada rol ve indicadores de su área. El cálculo se hace al entrar y se guarda
en memoria durante `TTL_SEGUNDOS` para no repetir consultas en cada visita.
Si un área no tiene datos, su tarjeta se omite (la bienvenida nunca falla).
"""
from datetime import date, timedelta
from decimal import Decimal
import time

from models.base import get_db_connection, get_ga_connection
from models.lotes import clasificacion as lotes_clasificacion

TTL_SEGUNDOS = 300
_CACHE = {}

# Rol -> área del resumen.
AREA_POR_ROL = {
    'PRODUCCION': 'produccion',
    'Veterinario': 'produccion',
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


def _linea(valores, etiquetas=None, ancho=220, alto=64, margen=7,
           minimo=None, maximo=None, meta=None):
    """Puntos y área para una sparkline, con escala y meta opcional."""
    limpios = [float(v) for v in valores if isinstance(v, (int, float, Decimal))]
    if len(limpios) < 2:
        return None
    lo = min(limpios) if minimo is None else float(minimo)
    hi = max(limpios) if maximo is None else float(maximo)
    rango = (hi - lo) or 1
    paso = ancho / (len(limpios) - 1)
    puntos = []
    for i, valor in enumerate(limpios):
        x = round(i * paso, 1)
        y = round(alto - margen - (valor - lo) / rango * (alto - 2 * margen), 1)
        puntos.append((x, y))
    meta_y = None
    if meta is not None:
        meta_y = round(alto - margen - (float(meta) - lo) / rango * (alto - 2 * margen), 1)
    return {
        'tipo': 'linea',
        'puntos': ' '.join(f'{x},{y}' for x, y in puntos),
        'area': 'M' + f'{puntos[0][0]},{alto} ' +
                ' '.join(f'L{x},{y}' for x, y in puntos) +
                f' L{puntos[-1][0]},{alto} Z',
        'ultimo': list(puntos[-1]),
        'meta_y': meta_y,
        'meta': meta,
        'minimo': lo,
        'maximo': hi,
        'etiquetas': list(etiquetas or []),
    }


def _barras(valores, etiquetas=None, ancho=220, alto=64, minimo=None, maximo=None,
            maximo_txt='', minimo_txt=''):
    """Barras con escala mínimo-máximo para que la variación sea visible."""
    limpios = [float(v) for v in valores if isinstance(v, (int, float, Decimal))]
    if len(limpios) < 2:
        return None
    lo = min(limpios) if minimo is None else float(minimo)
    hi = max(limpios) if maximo is None else float(maximo)
    rango = (hi - lo) or 1
    hueco = 8
    ancho_barra = min(28, (ancho - hueco * (len(limpios) - 1)) / len(limpios))
    total = len(limpios) * ancho_barra + (len(limpios) - 1) * hueco
    inicio = (ancho - total) / 2
    alto_util = alto - 8
    barras = []
    for i, valor in enumerate(limpios):
        h = max(4, round((valor - lo) / rango * alto_util, 1))
        x = round(inicio + i * (ancho_barra + hueco), 1)
        barras.append({
            'x': x,
            'y': round(alto - h, 1),
            'h': h,
            'ancho': round(ancho_barra, 1),
            'ultima': i == len(limpios) - 1,
        })
    promedio = sum(limpios) / len(limpios)
    return {
        'tipo': 'barras',
        'barras': barras,
        'minimo': lo,
        'maximo': hi,
        'minimo_txt': minimo_txt,
        'maximo_txt': maximo_txt,
        'prom_y': round(alto - (promedio - lo) / rango * alto_util, 1),
        'etiquetas': list(etiquetas or []),
    }


def _semana_iso(fecha):
    """'2026-11-26' -> 'S48'."""
    try:
        if isinstance(fecha, str):
            anio, mes, dia = fecha[:10].split('-')
            f = date(int(anio), int(mes), int(dia))
        else:
            f = fecha
        return f'S{f.isocalendar()[1]}'
    except Exception:
        return ''


def _delta(actual, anterior, decimales=1, mejor='up', detalle='vs semana anterior'):
    """Chip de variación. `mejor` indica si subir (up) o bajar (down) es bueno."""
    if actual is None or anterior in (None, 0):
        return None
    cambio = (actual - anterior) / abs(anterior) * 100
    signo = '+' if cambio >= 0 else '−'
    sube = cambio >= 0
    tono = 'ok' if sube == (mejor == 'up') else 'alerta'
    return {
        'texto': f'{signo}{_num(abs(cambio), decimales)} %',
        'tono': tono,
        'detalle': detalle,
    }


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


def _lotes_destacados(activos):
    """Mejor HAA y mayor producción entre los lotes activos en su última semana con datos."""
    if not activos:
        return []
    hoy = date.today().isoformat()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT max(fecha_fin_sem)
              FROM bd_vargas
             WHERE lote = ANY(%s) AND fecha_fin_sem <= %s
               AND (haa_real IS NOT NULL OR COALESCE(prod_huevo_sem, 0) > 0)
            """,
            (activos, hoy),
        )
        semana_fin = cur.fetchone()[0]
        if not semana_fin:
            return []
        cur.execute(
            """
            SELECT lote, sem_prod, haa_real, haa_tab, prod_huevo_sem, saldo_ave
              FROM bd_vargas
             WHERE lote = ANY(%s) AND fecha_fin_sem = %s
            """,
            (activos, semana_fin),
        )
        filas = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    if not filas:
        return []

    con_haa = [f for f in filas if f[2] is not None]
    con_prod = [f for f in filas if f[4] is not None and float(f[4]) > 0]
    total_prod = sum(float(f[4]) for f in con_prod) or 0
    cierre_txt = _fecha_corta(semana_fin)

    tarjetas = []
    if con_haa:
        lote, sem, haa_real, haa_tab, _, aves = max(con_haa, key=lambda f: float(f[2]))
        partes = [f'Semana {sem}'] if sem else []
        if haa_tab and float(haa_tab) > 0:
            pct_guia = float(haa_real) / float(haa_tab) * 100
            partes.append(f'{_num(pct_guia, 1)} % de la guía ({_num(haa_tab, 1)})')
        if aves:
            partes.append(f'{_num(aves)} aves')
        tarjetas.append({
            'titulo': 'Mejor HAA',
            'icono': 'bx-trending-up',
            'lote': lote,
            'valor': _num(haa_real, 1),
            'unidad': 'huevos/ave alojada',
            'nota': ' · '.join(partes),
            'semana': sem,
            'fecha_fin_txt': cierre_txt,
        })
    if con_prod:
        lote, sem, _, _, prod_sem, aves = max(con_prod, key=lambda f: float(f[4]))
        partes = [f'Semana {sem}'] if sem else []
        if total_prod:
            partes.append(f'{_num(float(prod_sem) / total_prod * 100, 1)} % del total semanal')
        if aves:
            partes.append(f'{_num(aves)} aves')
        tarjetas.append({
            'titulo': 'Mayor producción',
            'icono': 'bx-bar-chart-alt-2',
            'lote': lote,
            'valor': _num(prod_sem),
            'unidad': 'huevos',
            'nota': ' · '.join(partes),
            'semana': sem,
            'fecha_fin_txt': cierre_txt,
        })
    return tarjetas


def _observaciones_semana(activos):
    """Observaciones del registro Diario de la semana actual (lunes a domingo)."""
    hoy = date.today()
    lunes = hoy - timedelta(days=hoy.weekday())
    domingo = lunes + timedelta(days=6)
    rango = f'{_fecha_corta(lunes)} – {_fecha_corta(domingo)}'

    if not activos:
        return [], rango

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT lote, fecha_dia, observaciones
              FROM data_diario
             WHERE lote = ANY(%s)
               AND fecha_dia >= %s AND fecha_dia <= %s
               AND NULLIF(BTRIM(COALESCE(observaciones, '')), '') IS NOT NULL
             ORDER BY fecha_dia DESC, lote ASC
            """,
            (activos, lunes.isoformat(), domingo.isoformat()),
        )
        filas = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    # Agrupa textos repetidos en la semana (p. ej. el mismo producto varios días)
    # para que el cuadro quede corto sin perder las fechas en que se reportó.
    grupos = {}
    for lote, fecha_dia, texto in filas:
        limpio = ' '.join(str(texto or '').split())
        if not limpio:
            continue
        clave = (lote, limpio)
        grupo = grupos.setdefault(clave, {'lote': lote, 'texto': limpio, 'fechas': []})
        fecha = str(fecha_dia)[:10]
        if fecha not in grupo['fechas']:
            grupo['fechas'].append(fecha)

    observaciones = []
    for grupo in grupos.values():
        fechas = sorted(grupo['fechas'])
        observaciones.append({
            'lote': grupo['lote'],
            'fecha': _fecha_corta(fechas[-1]),
            'fecha_iso': fechas[-1],
            'fechas_txt': ', '.join(_fecha_corta(f) for f in fechas),
            'dias': len(fechas),
            'texto': grupo['texto'],
        })
    observaciones.sort(key=lambda o: o['lote'])
    observaciones.sort(key=lambda o: o['fecha_iso'], reverse=True)
    return observaciones, rango


def _resumen_produccion():
    activos = _lotes_activos()
    filas = _produccion_semanal(activos)
    lotes_destacados = _lotes_destacados(activos)
    observaciones, rango_obs = _observaciones_semana(activos)
    if not filas:
        return {
            'area': 'produccion',
            'tarjetas': [],
            'lotes': lotes_destacados,
            'observaciones': observaciones,
            'obs_rango': rango_obs,
            'nota': 'Sin datos de producción.',
        }

    ult = filas[-1]
    prev = filas[-2] if len(filas) > 1 else None
    fecha, huevos, muertes, mort_pct, postura, lotes = ult
    etiquetas = [_semana_iso(f[0]) for f in filas]

    delta_huevos = _delta(huevos, prev[1] if prev else None, 1, 'up')
    en_limite = not mort_pct or mort_pct <= 0.5
    chip_mort = {
        'texto': 'Dentro del límite' if en_limite else 'Sobre el límite',
        'tono': 'ok' if en_limite else 'alerta',
        'detalle': 'límite 0,50 %',
    }

    chip_postura = None
    if prev:
        dif = postura - prev[4]
        chip_postura = {
            'texto': f'{dif:+.1f} pts'.replace('.', ','),
            'tono': 'ok' if dif >= 0 else 'alerta',
            'detalle': 'vs semana anterior',
        }

    tarjetas = [
        {
            'titulo': 'Huevos semanales',
            'valor': _num(huevos),
            'unidad': '',
            'nota': _variacion(huevos, prev[1] if prev else None) or f'{lotes} lotes en producción',
            'estado': 'neutral',
            'chip': delta_huevos,
            'grafica': _barras(
                [f[1] for f in filas], etiquetas,
                maximo_txt=f'{_num(max(f[1] for f in filas) / 1_000_000, 2)} M',
                minimo_txt=f'{_num(min(f[1] for f in filas) / 1_000_000, 2)} M',
            ),
        },
        {
            'titulo': 'Mortalidad semanal',
            'valor': _num(muertes),
            'unidad': 'aves',
            'nota': f'{_num(mort_pct, 2)} % de las aves' if mort_pct else f'{lotes} lotes',
            'estado': 'alerta' if not en_limite else 'neutral',
            'chip': chip_mort,
            'grafica': {
                'tipo': 'bullet',
                'pct': round(min(100.0, float(mort_pct or 0) / 0.6 * 100), 1),
                'limite_pct': round(0.5 / 0.6 * 100, 1),
                'limite_txt': _num(0.5, 2),
                'maximo_txt': _num(0.6, 2),
            },
        },
        {
            'titulo': 'Postura semanal',
            'valor': _num(postura, 1),
            'unidad': '%',
            'nota': f'Meta 80 % · {lotes} lotes en producción',
            'estado': 'ok' if postura >= 80 else 'alerta',
            'chip': chip_postura,
            'grafica': _linea([f[4] for f in filas], etiquetas,
                              minimo=0, maximo=100, meta=80),
        },
    ]

    return {
        'area': 'produccion',
        'tarjetas': tarjetas,
        'lotes': lotes_destacados,
        'observaciones': observaciones,
        'obs_rango': rango_obs,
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

    valores = [float(f[1] or 0) for f in filas]
    etiquetas = [
        (f[0].strftime('%b').lower() if hasattr(f[0], 'strftime') else str(f[0])[:3])
        for f in filas
    ]
    ton_prev = valores[-2] if len(valores) > 1 else None
    chip_ton = _delta(float(ton or 0), ton_prev, 1, 'up', detalle='vs mes anterior')

    tarjetas = [
        {
            'titulo': 'Toneladas producidas',
            'valor': _num(ton, 0),
            'unidad': 't',
            'nota': f'{etiqueta_mes} · {dietas} dietas',
            'estado': 'neutral',
            'chip': chip_ton,
            'grafica': _barras(
                valores, etiquetas,
                maximo_txt=f'{_num(max(valores), 0)} t',
                minimo_txt=f'{_num(min(valores), 0)} t',
            ),
        },
        {
            'titulo': 'Dietas en producción',
            'valor': _num(dietas),
            'unidad': '',
            'nota': 'Este mes',
            'estado': 'neutral',
            'grafica': {
                'tipo': 'stat',
                'icono': 'bx bx-restaurant',
                'linea1': f'{_num(dietas)} dietas activas',
                'linea2': 'En la formulación del mes',
            },
        },
        {
            'titulo': 'Ensayos activos',
            'valor': _num(ensayos),
            'unidad': '',
            'nota': f'{materias} materias primas en catálogo',
            'estado': 'neutral',
            'grafica': {
                'tipo': 'stat',
                'icono': 'bx bx-test-tube',
                'linea1': f'{_num(ensayos)} ensayos en curso',
                'linea2': 'Sin finalizar',
            },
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
        'limite_min': uno.get('limite_min'),
        'limite_max': uno.get('limite_max'),
    }


def _celda(kpi, decimales=2, sufijo=''):
    if not kpi or kpi.get('ultimo') is None:
        return {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': '', 'pct': None}
    celda = {
        'texto': _num(kpi['ultimo'], decimales),
        'unidad': sufijo,
        'estado': kpi.get('estado') or 'neutral',
        'fecha': kpi.get('fecha_txt') or '',
        'pct': None,
    }
    lo, hi = kpi.get('limite_min'), kpi.get('limite_max')
    try:
        if lo is not None and hi is not None and float(hi) > float(lo):
            pct = (kpi['ultimo'] - float(lo)) / (float(hi) - float(lo)) * 100
            celda['pct'] = round(max(0.0, min(100.0, pct)), 1)
            celda['minimo'] = float(lo)
            celda['maximo'] = float(hi)
            celda['rango_txt'] = f'{_num(lo, 2)}–{_num(hi, 2)}'
    except (TypeError, ValueError):
        pass
    return celda


def _promedio_positivo(valores):
    """Promedio de lecturas validas (> 0) de una toma."""
    limpios = []
    for valor in valores:
        if valor is None:
            continue
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            continue
        if numero > 0:
            limpios.append(numero)
    if not limpios:
        return None
    return sum(limpios) / len(limpios)


def _texto_galpon(valor):
    if valor is None:
        return ''
    try:
        numero = float(valor)
        if numero.is_integer():
            return str(int(numero))
    except (TypeError, ValueError):
        pass
    return str(valor).strip()


def _ultimo_par(conn, tabla, columnas_inicial, columnas_final, extras=()):
    """Ultima fecha con medicion inicial y final; devuelve sus promedios."""
    columnas = list(columnas_inicial) + list(columnas_final)
    condiciones = ' OR '.join(f'{col} IS NOT NULL' for col in columnas)
    seleccion = columnas + list(extras)
    sql = (
        f'SELECT fecha_registro, {", ".join(seleccion)} '
        f'FROM {tabla} '
        f'WHERE fecha_registro <= CURRENT_DATE AND ({condiciones}) '
        f'ORDER BY fecha_registro DESC LIMIT 150'
    )
    cur = conn.cursor()
    try:
        cur.execute(sql)
        filas = cur.fetchall()
    except Exception as e:
        conn.rollback()
        print(f'[INICIO] No se pudo leer inicial/final de {tabla}: {e}')
        return None
    finally:
        cur.close()

    n_ini = len(columnas_inicial)
    n_fin = len(columnas_final)
    for fila in filas:
        inicial = _promedio_positivo(fila[1:1 + n_ini])
        final = _promedio_positivo(fila[1 + n_ini:1 + n_ini + n_fin])
        if inicial is not None and final is not None:
            resultado = {'inicial': inicial, 'final': final, 'fecha': fila[0]}
            inicio_extras = 1 + n_ini + n_fin
            for indice, nombre in enumerate(extras):
                resultado[nombre] = fila[inicio_extras + indice]
            return resultado
    return None


def _celda_par(par, minimo, maximo, decimales=2, sufijo='', etiquetas=None,
               galpones=None):
    """Celda con dos mediciones (Inicial y Final) del mismo registro."""
    if not par:
        return {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': '',
                'pct': None, 'pares': []}

    if etiquetas:
        etiqueta_inicial, etiqueta_final = etiquetas
    else:
        etiqueta_inicial, etiqueta_final = 'Inicial', 'Final'
    galpon_inicial, galpon_final = (galpones if galpones else (None, None))

    def _item(valor, etiqueta, galpon=None):
        estado = _estado(valor, minimo, maximo)
        item = {
            'etiqueta': etiqueta,
            'galpon': galpon,
            'texto': _num(valor, decimales),
            'unidad': sufijo,
            'estado': estado,
            'pct': None,
        }
        try:
            if minimo is not None and maximo is not None and float(maximo) > float(minimo):
                pct = ((valor - float(minimo)) / (float(maximo) - float(minimo))) * 100
                item['pct'] = round(max(0.0, min(100.0, pct)), 1)
        except (TypeError, ValueError):
            pass
        return item

    pares = [
        _item(par['inicial'], etiqueta_inicial, galpon_inicial),
        _item(par['final'], etiqueta_final, galpon_final),
    ]
    estado = ('alerta' if any(p['estado'] == 'alerta' for p in pares)
              else 'ok')
    celda = {
        'texto': f'{pares[0]["texto"]} / {pares[1]["texto"]}',
        'unidad': sufijo,
        'estado': estado,
        'fecha': _fecha_corta(par.get('fecha')) if par.get('fecha') else '',
        'pct': pares[1].get('pct'),
        'pares': pares,
    }
    if minimo is not None and maximo is not None:
        celda['minimo'] = float(minimo)
        celda['maximo'] = float(maximo)
    return celda


def _consumo_agua_sede(sede, conn):
    """Consumo promedio total del mes en curso para una sede.

    Usa la misma serie 'Todos' de la grafica de consumo promedio por mes:
    suma de los promedios diarios de todos los contadores de la sede, hasta
    el registro mas reciente disponible.
    """
    from models.gestion_ambiental import captura

    try:
        datos = captura.promedios_mensuales(sede)
    except Exception as e:
        print(f'[INICIO] No se pudo calcular consumo de agua de {sede}: {e}')
        return None
    if not datos:
        return None
    contadores = datos.get('contadores') or []
    meses = datos.get('meses') or []
    if not contadores or not meses:
        return None
    valores = (contadores[0] or {}).get('m3') or []
    indice = None
    for i in range(len(valores) - 1, -1, -1):
        if valores[i] is not None:
            indice = i
            break
    if indice is None:
        return None
    valor = float(valores[indice])

    if sede == 'lourdes':
        sql = (
            "SELECT MAX(fecha) FROM lourdes_consumo_agua "
            "WHERE fecha <= CURRENT_DATE AND ("
            "lectura_contador_agua_salida_ptap IS NOT NULL OR "
            "lectura_galpon_1 IS NOT NULL OR lectura_galpon_2 IS NOT NULL OR "
            "lectura_lavanderia_lourdes IS NOT NULL)"
        )
    else:
        sql = (
            "SELECT MAX(fecha_registro) FROM vargas_consumo_agua "
            "WHERE fecha_registro <= CURRENT_DATE AND ("
            "lectura_contador_aves IS NOT NULL OR "
            "contador_agua_domestico_oficinas IS NOT NULL OR "
            "contador_mortalidad IS NOT NULL OR "
            "lectura_contador_lavanderia IS NOT NULL)"
        )
    fecha = None
    cur = conn.cursor()
    try:
        cur.execute(sql)
        fila = cur.fetchone()
        fecha = fila[0] if fila else None
    except Exception as e:
        conn.rollback()
        print(f'[INICIO] No se pudo leer fecha de consumo de {sede}: {e}')
    finally:
        cur.close()

    return {
        'texto': _num(valor, 2),
        'unidad': 'm³/d',
        'estado': 'ok',
        'fecha': _fecha_corta(fecha) if fecha else '',
        'pct': None,
    }


def _resumen_ambiental():
    conn = get_ga_connection()
    try:
        filas = []

        # Lourdes (levante): pH y cloro inicial/final de tomas 1 y 2.
        # No se mide hierro por el momento; energia sin dato.
        agua_lourdes = _consumo_agua_sede('lourdes', conn) or {
            'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''}
        ph_lourdes = _celda_par(
            _ultimo_par(
                conn, 'lourdes_mediciones_in_situ_agua',
                ('toma_1_ph_galpon_inicial', 'toma_2_ph_galpon_inicial'),
                ('toma_1_ph_galpon_final', 'toma_2_ph_galpon_final'),
            ), 5.0, 5.5, 2, '')
        cloro_lourdes = _celda_par(
            _ultimo_par(
                conn, 'lourdes_mediciones_in_situ_agua',
                ('toma_1_cloro_galpon_inicial', 'toma_2_cloro_galpon_inicial'),
                ('toma_1_cloro_galpon_final', 'toma_2_cloro_galpon_final'),
            ), 1.0, 2.5, 2, 'mg/L')
        filas.append({
            'sede': 'Lourdes',
            'valores': [
                agua_lourdes,
                ph_lourdes,
                cloro_lourdes,
                {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''},
                {'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''},
            ],
        })

        agua_vargas = _consumo_agua_sede('vargas', conn) or {
            'texto': '—', 'unidad': '', 'estado': 'sin', 'fecha': ''}

        # Vargas (produccion): pH inicial/final de galpon y cloro PTAP
        # inicial / galpon final; hierro se mantiene como ultimo valor.
        # Los galpones pueden variar segun el que tenga aves al momento.
        par_ph_vargas = _ultimo_par(
            conn, 'vargas_mediciones_in_situ_agua',
            ('toma_1_ph_galpon_inicial_am', 'toma_2_ph_galpon_inicial_am',
             'toma_1_ph_galpon_inicial_pm', 'toma_2_ph_galpon_inicial_pm'),
            ('toma_1_ph_galpon_final_am', 'toma_2_ph_galpon_final_am',
             'toma_1_ph_galpon_final_pm', 'toma_2_ph_galpon_final_pm'),
            extras=('galpon_inicial', 'galpon_final'),
        )
        galpon_ini_ph = _texto_galpon((par_ph_vargas or {}).get('galpon_inicial'))
        galpon_fin_ph = _texto_galpon((par_ph_vargas or {}).get('galpon_final'))
        ph_vargas = _celda_par(
            par_ph_vargas, 5.0, 5.5, 2, '',
            etiquetas=('Inicial', 'Final'),
            galpones=(
                f'Galpón {galpon_ini_ph}' if galpon_ini_ph else None,
                f'Galpón {galpon_fin_ph}' if galpon_fin_ph else None,
            ))

        par_cloro_vargas = _ultimo_par(
            conn, 'vargas_mediciones_in_situ_agua',
            ('cloro_ptap_inicial',),
            ('cloro_galpon_final',),
            extras=('galpon_final',),
        )
        galpon_fin_cloro = _texto_galpon(
            (par_cloro_vargas or {}).get('galpon_final'))
        cloro_vargas = _celda_par(
            par_cloro_vargas, 1.0, 2.5, 2, 'mg/L',
            etiquetas=('Inicial', 'Final'),
            galpones=(
                'PTAP',
                f'Galpón {galpon_fin_cloro}' if galpon_fin_cloro else None,
            ))
        filas.append({
            'sede': 'Vargas',
            'valores': [
                agua_vargas,
                ph_vargas,
                cloro_vargas,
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
            'filas': sorted(filas, key=lambda f: f['sede'] != 'Vargas'),
        },
        'nota': 'Últimas mediciones inicial / final · Agua: consumo promedio total del mes · Lourdes no mide hierro',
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

    evaluaciones = int(evaluaciones or 0)
    aprobadas = int(aprobadas or 0)
    no_aprobadas = max(0, evaluaciones - aprobadas)
    pct_aprob = round(aprobadas / evaluaciones * 100, 1) if evaluaciones else 0.0
    bajo_meta = promedio is not None and promedio < 70

    tarjetas = [
        {
            'titulo': 'Colaboradores activos',
            'valor': _num(colaboradores),
            'unidad': '',
            'nota': f'{_num(capacitaciones)} capacitaciones registradas',
            'estado': 'neutral',
            'grafica': {
                'tipo': 'stat',
                'icono': 'bx bx-group',
                'linea1': f'{_num(colaboradores)} personas',
                'linea2': 'Activas en nómina',
            },
        },
        {
            'titulo': 'Evaluaciones del año',
            'valor': _num(evaluaciones),
            'unidad': '',
            'nota': f'{_num(aprobadas)} aprobadas · {_num(no_aprobadas)} no aprobadas',
            'estado': 'neutral',
            'chip': {
                'texto': f'{_num(pct_aprob, 0)} % aprobadas',
                'tono': 'ok' if pct_aprob >= 70 else 'alerta',
            },
            'grafica': {
                'tipo': 'stack',
                'pct': pct_aprob,
                'aprobadas': _num(aprobadas),
                'no_aprobadas': _num(no_aprobadas),
            },
        },
        {
            'titulo': 'Promedio de desempeño',
            'valor': _num(promedio, 1),
            'unidad': '%',
            'nota': 'Mínimo aprobatorio 70 %',
            'estado': 'alerta' if bajo_meta else 'ok',
            'chip': {
                'texto': 'Bajo el mínimo' if bajo_meta else 'Sobre el mínimo',
                'tono': 'alerta' if bajo_meta else 'ok',
            },
            'grafica': {
                'tipo': 'gauge',
                'pct': round(float(promedio or 0), 1),
                'meta_pct': 70,
                'minimo_txt': '0 %',
                'maximo_txt': '100 %',
                'nota': 'La marca debe quedar dentro de la banda verde.',
            },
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
        en_rango = ph_vargas.get('estado') == 'ok'
        minimo = ph_vargas.get('minimo')
        maximo = ph_vargas.get('maximo')
        tarjetas.append({
            'titulo': 'Ambiental · pH',
            'valor': ph_vargas['texto'],
            'unidad': ph_vargas['unidad'],
            'nota': (f'Vargas · última medición · {ph_vargas["fecha"]}'
                     if ph_vargas.get('fecha') else 'Vargas · última medición'),
            'estado': ph_vargas.get('estado'),
            'chip': {
                'texto': 'En rango' if en_rango else 'Fuera de rango',
                'tono': 'ok' if en_rango else 'alerta',
            },
            'grafica': {
                'tipo': 'gauge',
                'pct': ph_vargas.get('pct') or 0,
                'minimo_txt': f'{_num(minimo, 2)} mín' if minimo is not None else '',
                'maximo_txt': f'{_num(maximo, 2)} máx' if maximo is not None else '',
                'nota': 'Banda = rango de control de la planta',
            },
        })

    talento = _datos_area('talento')
    if talento.get('tarjetas') and len(talento['tarjetas']) >= 3:
        colab = talento['tarjetas'][0]
        eval_c = talento['tarjetas'][1]
        prom_c = talento['tarjetas'][2]
        tarjetas.append({
            'titulo': 'Talento · TH',
            'valor': colab['valor'],
            'unidad': colab.get('unidad', ''),
            'nota': colab.get('nota', ''),
            'estado': prom_c.get('estado'),
            'chip': {
                'texto': 'Bajo meta' if prom_c.get('estado') == 'alerta' else 'En meta',
                'tono': 'alerta' if prom_c.get('estado') == 'alerta' else 'ok',
            },
            'grafica': {
                'tipo': 'minikpis',
                'kpis': [
                    {'label': 'Evaluaciones', 'valor': eval_c['valor']},
                    {'label': 'Promedio', 'valor': f"{prom_c['valor']} %",
                     'tono': prom_c.get('estado')},
                ],
            },
        })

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
