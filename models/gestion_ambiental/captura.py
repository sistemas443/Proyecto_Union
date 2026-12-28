# models/gestion_ambiental/captura.py
"""Captura de datos de Gestión Ambiental.

Escribe en las tablas que ya existen en master_ga (las mismas que usa el
aplicativo de AppSheet). Por ahora solo Consumo de agua.
"""
import base64
import os
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from models import archivos
from models.base import get_ga_connection

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
         'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

SEDES = {
    'lourdes': {
        'nombre': 'Lourdes',
        'tabla': 'lourdes_consumo_agua',
        'id': 'lourdes_consumo_agua_id',
        'fecha': 'fecha',
        'aves_col': 'numero_aves_final',
        'contadores': [
            ('ptap', 'lectura_contador_agua_salida_ptap', 'Salida PTAP', True),
            ('galpon_1', 'lectura_galpon_1', 'Galpón 1', True),
            ('galpon_2', 'lectura_galpon_2', 'Galpón 2', True),
            ('lavanderia', 'lectura_lavanderia_lourdes', 'Contador doméstico', True),
        ],
    },
    'vargas': {
        'nombre': 'Vargas',
        'tabla': 'vargas_consumo_agua',
        'id': 'vargas_id',
        'fecha': 'fecha_registro',
        'aves_col': 'num_aves_final',
        'contadores': [
            ('contador_aves', 'lectura_contador_aves', 'Contador aves', True),
            ('domestico', 'contador_agua_domestico_oficinas', 'Doméstico / oficinas', True),
            ('mortalidad', 'contador_mortalidad', 'Mortalidad', False),
            ('lavanderia', 'lectura_contador_lavanderia', 'Lavandería', False),
        ],
    },
}


# Columnas que se muestran en la tabla histórica, en el orden en que AppSheet
# las presenta: cada contador va seguido de su consumo en m3 y en litros.
# 'calc' indica que la columna se calcula por diferencia de lecturas:
# (columna base, factor). 'num4' muestra cuatro decimales.
#
# Ojo con la dirección de la diferencia: en la hoja original el consumo de
# aves se calcula contra la lectura del día SIGUIENTE (fila D: D+1 - D),
# mientras que mortalidad, doméstico, lavandería y todos los contadores de
# Lourdes se calculan contra la lectura ANTERIOR (D - D-1). Se replica tal
# cual con 'dir': 'siguiente'; sin esa clave se usa la lectura anterior.
COLUMNAS_HISTORICO = {
    'lourdes': [
        {'clave': 'fecha', 'titulo': 'Fecha', 'tipo': 'fecha'},
        {'clave': 'mes', 'titulo': 'Mes', 'tipo': 'texto'},
        {'clave': 'lectura_contador_agua_salida_ptap',
         'titulo': 'Lectura contador salida PTAP', 'tipo': 'num4'},
        {'clave': 'consumo_m3_ptap', 'titulo': 'Consumo m³ PTAP', 'tipo': 'num4',
         'calc': ('lectura_contador_agua_salida_ptap', 1)},
        {'clave': 'consumo_l_ptap', 'titulo': 'Consumo litros PTAP', 'tipo': 'num',
         'calc': ('lectura_contador_agua_salida_ptap', 1000)},
        {'clave': 'lectura_galpon_1', 'titulo': 'Lectura galpón 1', 'tipo': 'num4'},
        {'clave': 'consumo_m3_galpon_1', 'titulo': 'Consumo m³ galpón 1', 'tipo': 'num4',
         'calc': ('lectura_galpon_1', 1)},
        {'clave': 'consumo_l_galpon_1', 'titulo': 'Consumo litros galpón 1', 'tipo': 'num',
         'calc': ('lectura_galpon_1', 1000)},
        {'clave': 'lectura_galpon_2', 'titulo': 'Lectura galpón 2', 'tipo': 'num4'},
        {'clave': 'consumo_m3_galpon_2', 'titulo': 'Consumo m³ galpón 2', 'tipo': 'num4',
         'calc': ('lectura_galpon_2', 1)},
        {'clave': 'consumo_l_galpon_2', 'titulo': 'Consumo litros galpón 2', 'tipo': 'num',
         'calc': ('lectura_galpon_2', 1000)},
        {'clave': 'lectura_lavanderia_lourdes', 'titulo': 'Lectura contador doméstico', 'tipo': 'num4'},
        {'clave': 'consumo_m3_lavanderia', 'titulo': 'Consumo m³ contador doméstico', 'tipo': 'num4',
         'calc': ('lectura_lavanderia_lourdes', 1)},
        {'clave': 'consumo_l_lavanderia', 'titulo': 'Consumo litros contador doméstico', 'tipo': 'num',
         'calc': ('lectura_lavanderia_lourdes', 1000)},
        {'clave': 'cantidad_ganado', 'titulo': 'Cantidad ganado', 'tipo': 'entero'},
        {'clave': 'numero_aves_final', 'titulo': 'Número de aves final', 'tipo': 'entero'},
        {'clave': 'numero_de_personas', 'titulo': 'Número de personas', 'tipo': 'entero'},
        {'clave': 'consumo_real', 'titulo': 'Consumo real', 'tipo': 'num4'},
        {'clave': 'promedio_consu_ave_mes', 'titulo': 'Prom. L/ave mes', 'tipo': 'num'},
        {'clave': 'consumo_domestico_diario', 'titulo': 'Doméstico diario', 'tipo': 'num'},
        {'clave': 'firma', 'titulo': 'Firma', 'tipo': 'firma'},
        {'clave': 'observacion', 'titulo': 'Observación', 'tipo': 'texto'},
    ],
    'vargas': [
        {'clave': 'fecha_registro', 'titulo': 'Fecha registro', 'tipo': 'fecha'},
        {'clave': 'lectura_contador_aves', 'titulo': 'Lectura contador aves', 'tipo': 'num4'},
        {'clave': 'consumo_m3_aves', 'titulo': 'Consumo m³ aves', 'tipo': 'num4',
         'calc': ('lectura_contador_aves', 1), 'dir': 'siguiente'},
        {'clave': 'consumo_l_aves', 'titulo': 'Consumo litros aves', 'tipo': 'num',
         'calc': ('lectura_contador_aves', 1000), 'dir': 'siguiente'},
        {'clave': 'contador_mortalidad', 'titulo': 'Contador mortalidad', 'tipo': 'num4'},
        {'clave': 'consumo_m3_mortalidad', 'titulo': 'Consumo m³ mortalidad', 'tipo': 'num4',
         'calc': ('contador_mortalidad', 1)},
        {'clave': 'consumo_l_mortalidad', 'titulo': 'Consumo litros mortalidad', 'tipo': 'num',
         'calc': ('contador_mortalidad', 1000)},
        {'clave': 'contador_agua_domestico_oficinas',
         'titulo': 'Contador agua doméstico', 'tipo': 'num4'},
        {'clave': 'consumo_m3_domestico', 'titulo': 'Consumo m³ doméstico', 'tipo': 'num4',
         'calc': ('contador_agua_domestico_oficinas', 1)},
        {'clave': 'consumo_l_domestico', 'titulo': 'Consumo litros doméstico', 'tipo': 'num',
         'calc': ('contador_agua_domestico_oficinas', 1000)},
        {'clave': 'lectura_contador_lavanderia',
         'titulo': 'Lectura contador lavandería', 'tipo': 'num4'},
        {'clave': 'consumo_m3_lavanderia', 'titulo': 'Consumo m³ lavandería', 'tipo': 'num4',
         'calc': ('lectura_contador_lavanderia', 1)},
        {'clave': 'consumo_l_lavanderia', 'titulo': 'Consumo litros lavandería', 'tipo': 'num',
         'calc': ('lectura_contador_lavanderia', 1000)},
        {'clave': 'num_aves_final', 'titulo': 'Número de aves final', 'tipo': 'entero'},
        {'clave': 'ind_consu_agua_gremio', 'titulo': 'Ind. consumo agua gremio', 'tipo': 'num4'},
        {'clave': 'ind_consu_agua', 'titulo': 'Ind. consumo agua', 'tipo': 'num4'},
        {'clave': 'firma', 'titulo': 'Firma', 'tipo': 'firma'},
        {'clave': 'observacion', 'titulo': 'Observación', 'tipo': 'texto'},
    ],
}


# Configuración del balance hídrico por sede.
# Vargas (BALANCE HÍDRICO PROD):
#   5 m3 x 0 + 10 m3 x 1 + 20 m3 x 17 = 350 m3.
# Lourdes (BALANCE HÍDRICO LEVANT):
#   1 m3 x 2 + 20 m3 x 4 = 82 m3; vivientes: 3 + 0.15 = 3.15 m3 (E12+F12).
BALANCE_HIDRICO_CONFIG = {
    'vargas': {
        'tanques': [
            {'capacidad_m3': 5, 'cantidad': 0},
            {'capacidad_m3': 10, 'cantidad': 1},
            {'capacidad_m3': 20, 'cantidad': 17},
        ],
        'etiquetas': {
            'entrada_sub': 'Aves + Doméstico',
            'salida_sub': 'Aves + Doméstico + Lavandería',
            'diferencia_sub': 'Salida − Entrada',
            'total_salidas_nota': 'Salidas del año + almacenamiento',
            'perdidas_desc': 'Salidas - entradas',
            'porcentaje_desc': 'Pérdidas / total entrada',
        },
    },
    'lourdes': {
        'tanques': [
            {'capacidad_m3': 1, 'cantidad': 2},
            {'capacidad_m3': 20, 'cantidad': 4},
        ],
        'vivientes': {'personas': 3, 'm3_dia': 0.15},
        'detalle_salidas': True,
        'etiquetas': {
            'entrada_sub': 'Aves + Doméstico',
            'salida_sub': 'Aves + Doméstico',
            'diferencia_sub': 'Entrada − Salida',
            'total_salidas_nota': 'Salidas del año + almacenamiento + vivientes',
            'perdidas_desc': 'Entrada - total salidas',
            'porcentaje_desc': 'Pérdidas / total entrada',
        },
    },
}


def _num(valor):
    """Convierte '1.234,56', '1234.56' o '' en float/None."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    texto = str(valor).strip().replace(' ', '')
    if not texto:
        return None
    if ',' in texto and '.' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    else:
        texto = texto.replace(',', '.')
    try:
        return float(texto)
    except ValueError:
        return None


def _entero(valor):
    numero = _num(valor)
    return None if numero is None else int(round(numero))


def _fecha(valor):
    if not valor:
        return date.today()
    if isinstance(valor, date):
        return valor
    try:
        return datetime.strptime(str(valor)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def ultima(sede, antes_de=None):
    """Última lectura registrada (antes de una fecha, si se indica)."""
    conf = SEDES.get(sede)
    if not conf:
        return None
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        campos = ', '.join(c for _, c, _, _ in conf['contadores'])
        primer_contador = conf['contadores'][0][1]
        sql = (f"SELECT {conf['fecha']}, {campos}, {conf['aves_col']} "
               f"FROM {conf['tabla']} WHERE {conf['fecha']} IS NOT NULL "
               f"AND {primer_contador} IS NOT NULL")
        parametros = []
        if antes_de:
            sql += f" AND {conf['fecha']} < %s"
            parametros.append(antes_de)
        sql += f" ORDER BY {conf['fecha']} DESC LIMIT 1"
        cur.execute(sql, parametros)
        fila = cur.fetchone()
        if not fila:
            return None
        return {
            'fecha': fila[0].isoformat() if fila[0] else None,
            'valores': {clave: (float(fila[i + 1]) if fila[i + 1] is not None else None)
                        for i, (clave, _, _, _) in enumerate(conf['contadores'])},
            'aves': fila[-1],
        }
    finally:
        cur.close()
        conn.close()


def listar(sede, limite=6):
    conf = SEDES.get(sede)
    if not conf:
        return []
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        campos = ', '.join(c for _, c, _, _ in conf['contadores'])
        cur.execute(
            f"SELECT {conf['id']}, {conf['fecha']}, {campos}, {conf['aves_col']}, "
            f"firma, observacion FROM {conf['tabla']} "
            f"WHERE {conf['fecha']} IS NOT NULL AND " +
            ' AND '.join(f"{c} IS NOT NULL" for _, c, _, _ in conf['contadores']) +
            f" ORDER BY {conf['fecha']} DESC LIMIT %s",
            (limite,))
        salida = []
        for fila in cur.fetchall():
            salida.append({
                'id': fila[0],
                'fecha': fila[1].isoformat() if fila[1] else None,
                'valores': {clave: (float(fila[i + 2]) if fila[i + 2] is not None else None)
                            for i, (clave, _, _, _) in enumerate(conf['contadores'])},
                'aves': fila[-3],
                'firma': fila[-2],
                'observacion': fila[-1],
            })
        return salida
    finally:
        cur.close()
        conn.close()


def _formato_numero(valor, decimales=2):
    """Número con separador de miles y decimales al estilo colombiano."""
    if valor is None:
        return '\u2014'
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return '\u2014'
    texto = f'{numero:,.{decimales}f}'
    return texto.replace(',', 'X').replace('.', ',').replace('X', '.')


def _url_firma(sede, ruta):
    """Devuelve la URL relativa de una firma, local o histórica de AppSheet."""
    if not ruta:
        return None
    ruta = str(ruta)
    if ruta.startswith('uploads/'):
        # Algunas firmas capturadas desde la web pueden faltar en disco.
        if archivos.existe_bd(ruta):
            return ruta
        return None
    nombre = os.path.basename(ruta)
    candidato = f'uploads/ga/firmas/appsheet/{sede}/{nombre}'
    if archivos.existe_bd(candidato):
        return candidato
    return None


def _formato_historico(valor, tipo):
    if tipo == 'fecha':
        return valor.strftime('%d/%m/%Y') if valor else '\u2014'
    if tipo == 'texto':
        texto = '' if valor is None else str(valor).strip()
        return texto or '\u2014'
    if tipo == 'entero':
        return _formato_numero(valor, 0)
    if tipo == 'num4':
        return _formato_numero(valor, 4)
    return _formato_numero(valor, 2)


def historico(sede, desde=None, hasta=None, solo_datos=True,
              pagina=1, por_pagina=50):
    """Tabla paginada con todo el histórico de una sede.

    Las columnas de consumo se calculan con la diferencia contra la lectura
    anterior, igual que las fórmulas de la hoja original. Devuelve las
    columnas, las filas ya formateadas y los datos de paginación.
    """
    conf = SEDES.get(sede)
    if not conf:
        return None
    columnas = COLUMNAS_HISTORICO[sede]
    fecha = conf['fecha']

    # La ventana LAG necesita ver todas las filas, así que se calcula en un
    # CTE antes de aplicar los filtros de fecha y de paginación.
    campos_base = [fecha, conf['id']]
    for col in columnas:
        if col['clave'] in (fecha, conf['id']):
            continue
        calc = col.get('calc')
        if calc:
            base, factor = calc
            ventana = f'OVER (ORDER BY {fecha}, {conf["id"]})'
            if col.get('dir') == 'siguiente':
                # Consumo de aves en la hoja original: lectura siguiente - actual.
                expr = f'(LEAD({base}) {ventana} - {base})'
            else:
                # Resto de contadores: lectura actual - lectura anterior.
                expr = f'({base} - LAG({base}) {ventana})'
            if factor != 1:
                expr = f'(({expr}) * {factor})'
            campos_base.append(f'{expr} AS {col["clave"]}')
        else:
            campos_base.append(col['clave'])
    cte = (f'WITH base AS (SELECT {", ".join(campos_base)} '
           f'FROM {conf["tabla"]} WHERE {fecha} IS NOT NULL)')
    campos = ', '.join(col['clave'] for col in columnas)

    filtros = []
    parametros = []
    if desde:
        filtros.append(f'{fecha} >= %s')
        parametros.append(desde)
    if hasta:
        filtros.append(f'{fecha} <= %s')
        parametros.append(hasta)
    if solo_datos:
        filtros.append(
            '(' + ' OR '.join(f'{c} IS NOT NULL'
                              for _, c, _, _ in conf['contadores']) + ')')
    donde = ' AND '.join(filtros) if filtros else 'TRUE'

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f'{cte} SELECT COUNT(*) FROM base WHERE {donde}', parametros)
        total = cur.fetchone()[0]
        paginas = max(1, (total + por_pagina - 1) // por_pagina)
        pagina = min(max(1, pagina), paginas)
        desplazamiento = (pagina - 1) * por_pagina

        cur.execute(
            f'{cte} SELECT {campos}, {conf["id"]} FROM base WHERE {donde} '
            f'ORDER BY {fecha} DESC, {conf["id"]} DESC '
            f'LIMIT %s OFFSET %s',
            parametros + [por_pagina, desplazamiento])

        filas = []
        nombres_columnas = [col['clave'] for col in columnas]
        idx_fecha = next(
            (i for i, col in enumerate(columnas) if col['clave'] == fecha), 0)
        for registro in cur.fetchall():
            fila = {}
            raw_cols = dict(zip(nombres_columnas, registro[:len(columnas)]))
            fecha_raw = registro[idx_fecha]
            fila['fecha_iso'] = (fecha_raw.isoformat()
                                 if hasattr(fecha_raw, 'isoformat')
                                 else (str(fecha_raw) if fecha_raw else ''))
            for i, col in enumerate(columnas):
                valor = registro[i]
                if col['tipo'] == 'firma':
                    ruta = str(valor) if valor else ''
                    firma_url = _url_firma(sede, ruta)
                    if firma_url:
                        firma_texto = 'Ver'
                    elif ruta.startswith('uploads/'):
                        firma_texto = 'No disponible'
                    elif ruta:
                        firma_texto = 'AppSheet'
                    else:
                        firma_texto = '\u2014'
                    fila['firma_url'] = firma_url
                    fila['firma_texto'] = firma_texto
                    fila['firma_ruta'] = ruta or None
                else:
                    fila[col['clave']] = _formato_historico(valor, col['tipo'])
            def _edicion(valor):
                return float(valor) if isinstance(valor, Decimal) else valor
            fila['id'] = (registro[len(columnas)].isoformat()
                          if hasattr(registro[len(columnas)], 'isoformat')
                          else registro[len(columnas)])
            edicion = {'valores': {}}
            for clave_contador, col_bd, _titulo, _req in conf['contadores']:
                edicion['valores'][clave_contador] = _edicion(
                    raw_cols.get(col_bd))
            edicion['aves'] = _edicion(raw_cols.get(conf['aves_col']))
            edicion['observacion'] = raw_cols.get('observacion')
            if sede == 'lourdes':
                edicion['personas'] = _edicion(
                    raw_cols.get('numero_de_personas'))
                edicion['ganado'] = _edicion(
                    raw_cols.get('cantidad_ganado'))
            fila['edicion'] = edicion
            filas.append(fila)

        return {
            'columnas': columnas,
            'filas': filas,
            'total': total,
            'pagina': pagina,
            'paginas': paginas,
            'por_pagina': por_pagina,
        }
    finally:
        cur.close()
        conn.close()


def _mes_etiqueta(clave):
    """'2026-03' -> 'mar 2026'."""
    meses = ('ene', 'feb', 'mar', 'abr', 'may', 'jun',
             'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
    try:
        anio, mes = str(clave).split('-')
        return '%s %s' % (meses[int(mes) - 1], anio)
    except (ValueError, IndexError):
        return str(clave)


def _numero(valor, decimales=2):
    if valor is None:
        return None
    try:
        return round(float(valor), decimales)
    except (TypeError, ValueError):
        return None


def promedios_mensuales(sede, desde=None, hasta=None):
    """Consumo promedio por mes de cada contador, en m³ y en litros.

    Se usa la misma diferencia entre lecturas que la tabla histórica, de modo
    que las cifras de la gráfica coinciden con las de las filas.
    """
    conf = SEDES.get(sede)
    if not conf:
        return None
    columnas = COLUMNAS_HISTORICO[sede]
    fecha = conf['fecha']
    ventana = f'OVER (ORDER BY {fecha}, {conf["id"]})'

    campos = [fecha]
    for col in columnas:
        calc = col.get('calc')
        if not calc:
            continue
        base, factor = calc
        if col.get('dir') == 'siguiente':
            expr = f'(LEAD({base}) {ventana} - {base})'
        else:
            expr = f'({base} - LAG({base}) {ventana})'
        if factor != 1:
            expr = f'(({expr}) * {factor})'
        campos.append(f'{expr} AS {col["clave"]}')

    cte = (f'WITH base AS (SELECT {", ".join(campos)} '
           f'FROM {conf["tabla"]} WHERE {fecha} IS NOT NULL)')

    filtros = []
    parametros = []
    if desde:
        filtros.append(f'{fecha} >= %s')
        parametros.append(desde)
    if hasta:
        filtros.append(f'{fecha} <= %s')
        parametros.append(hasta)
    donde = ' AND '.join(filtros) if filtros else 'TRUE'

    # Nombre de las columnas de consumo: consumo_m3_<sufijo>. El sufijo no
    # siempre coincide con la clave del contador (p. ej. contador_aves -> aves).
    sufijo_por_columna = {}
    for col in columnas:
        calc = col.get('calc')
        if calc and col['clave'].startswith('consumo_m3_'):
            sufijo_por_columna[calc[0]] = col['clave'][len('consumo_m3_'):]

    contadores = []
    for clave, columna, titulo, _r in conf['contadores']:
        contadores.append((clave, titulo, sufijo_por_columna.get(columna, clave)))

    # Se trae la serie completa (m³) y se agrupa en Python para poder
    # descartar lecturas atípicas antes de promediar.
    seleccion = [fecha]
    for _clave, _titulo, sufijo in contadores:
        seleccion.append(f'consumo_m3_{sufijo}')

    conn = get_ga_connection()
    cur = conn.cursor()
    aves_por_mes = {}
    try:
        cur.execute(
            f'{cte} SELECT {", ".join(seleccion)} FROM base '
            f'ORDER BY {fecha}')
        filas = cur.fetchall()
        if sede == 'lourdes':
            cur.execute("""
                SELECT to_char(date_trunc('month', fecha), 'YYYY-MM') AS mes,
                       AVG(numero_aves_final) AS aves
                FROM lourdes_consumo_agua
                WHERE fecha IS NOT NULL
                  AND fecha <= CURRENT_DATE
                  AND numero_aves_final IS NOT NULL
                  AND numero_aves_final > 0
                GROUP BY 1
            """)
            for mes, aves in cur.fetchall():
                if aves is not None and float(aves) > 0:
                    aves_por_mes[mes] = float(aves)
    finally:
        cur.close()
        conn.close()

    # Mediana de cada contador (solo diferencias positivas): sirve de tope
    # para descartar picos absurdos de captura sin tocar los meses normales.
    medianas = {}
    for i, (clave, _titulo, _sufijo) in enumerate(contadores):
        valores = sorted(float(f[1 + i]) for f in filas
                         if f[1 + i] is not None and float(f[1 + i]) > 0)
        if valores:
            medio = len(valores) // 2
            medianas[clave] = (valores[medio] if len(valores) % 2
                               else (valores[medio - 1] + valores[medio]) / 2)
        else:
            medianas[clave] = None

    # Todos los meses, sin filtro de fechas: sirve para las referencias
    # historicas (promedio, maximo y minimo) de cada contador.
    grupos = {}
    for fila in filas:
        f = fila[0]
        mes = f.strftime('%Y-%m') if hasattr(f, 'strftime') else str(f)[:7]
        grupos.setdefault(mes, []).append(fila)

    def promedio_mes(filas_mes, indice, tope):
        validos = []
        for fila in filas_mes:
            valor = fila[1 + indice]
            if valor is None:
                continue
            valor = float(valor)
            if valor <= 0:
                continue
            if tope and valor > tope * 10:
                continue
            validos.append(valor)
        return round(sum(validos) / len(validos), 3) if validos else None

    valores_por_contador = {}
    for i, (clave, _titulo, _sufijo) in enumerate(contadores):
        valores_por_contador[clave] = [
            promedio_mes(grupos[mes], i, medianas[clave])
            for mes in sorted(grupos)
        ]

    meses_ordenados = sorted(grupos)
    todos_valores = []
    for idx in range(len(meses_ordenados)):
        presentes = [
            valores_por_contador[clave][idx]
            for clave, _titulo, _sufijo in contadores
            if valores_por_contador[clave][idx] is not None
        ]
        todos_valores.append(round(sum(presentes), 3) if presentes else None)

    def refs_de(valores):
        validos = [v for v in valores if v is not None]
        if validos:
            promedio = round(sum(validos) / len(validos), 3)
            maximo = round(max(validos), 3)
            minimo = round(min(validos), 3)
        else:
            promedio = maximo = minimo = None
        return {
            'm3': {'promedio': promedio, 'maximo': maximo, 'minimo': minimo},
            'l': {
                'promedio': round(promedio * 1000, 2) if promedio is not None else None,
                'maximo': round(maximo * 1000, 2) if maximo is not None else None,
                'minimo': round(minimo * 1000, 2) if minimo is not None else None,
            },
        }

    refs = {}
    for clave, _titulo, _sufijo in contadores:
        refs[clave] = refs_de(valores_por_contador[clave])
        # Referencia del indicador de agua de aves (60 millones de mL = 60 m3).
        if sede == 'vargas' and clave == 'contador_aves':
            refs[clave]['m3']['referencia'] = 60.0
            refs[clave]['l']['referencia'] = 60000.0
            refs[clave]['referencia_texto'] = 'Referencia 60 Millones mL'
    refs_todos = refs_de(todos_valores)

    # Consumo promedio diario de agua de aves por ave (mL/ave/día) en Levante:
    # (galpón 1 + galpón 2) / número promedio de aves del mes.
    ave_valores = []
    refs_ave = None
    if sede == 'lourdes':
        galpon_1 = valores_por_contador.get('galpon_1', [])
        galpon_2 = valores_por_contador.get('galpon_2', [])
        for idx, mes in enumerate(meses_ordenados):
            aves = aves_por_mes.get(mes)
            g1 = galpon_1[idx] if idx < len(galpon_1) else None
            g2 = galpon_2[idx] if idx < len(galpon_2) else None
            if not aves or (g1 is None and g2 is None):
                ave_valores.append(None)
                continue
            total_galpones = (g1 or 0.0) + (g2 or 0.0)
            ml_ave = total_galpones * 1000000.0 / aves
            ave_valores.append(round(ml_ave, 2) if ml_ave > 0 else None)
        # Descarta picos imposibles de captura (mismo criterio de mediana
        # que usan los contadores) para no distorsionar la escala.
        positivos = sorted(v for v in ave_valores if v is not None and v > 0)
        if positivos:
            medio = len(positivos) // 2
            mediana = (positivos[medio] if len(positivos) % 2
                       else (positivos[medio - 1] + positivos[medio]) / 2)
            ave_valores = [
                v if v is not None and v <= mediana * 10 else None
                for v in ave_valores
            ]
        refs_ave = refs_de(ave_valores)

    def mes_en_rango(mes):
        anio, numero = mes.split('-')
        inicio_mes = date(int(anio), int(numero), 1)
        siguiente = (date(int(anio) + 1, 1, 1) if numero == '12'
                     else date(int(anio), int(numero) + 1, 1))
        fin_mes = siguiente - timedelta(days=1)
        if desde and fin_mes < desde:
            return False
        if hasta and inicio_mes > hasta:
            return False
        return True

    series = {
        'todos': {
            'clave': 'todos',
            'titulo': 'Todos',
            'm3': [],
            'l': [],
            'refs': refs_todos,
        }
    }
    for clave, titulo, _sufijo in contadores:
        titulo_grafica = titulo
        if sede == 'vargas' and clave == 'contador_aves':
            titulo_grafica = 'Consumo agua ave'
        series[clave] = {'clave': clave, 'titulo': titulo_grafica,
                         'm3': [], 'l': [], 'refs': refs[clave]}
    if sede == 'lourdes':
        series['ave_dia'] = {
            'clave': 'ave_dia',
            'titulo': 'Agua ave/día',
            'unidad': 'mL/ave/día',
            'decimales': 2,
            'm3': [],
            'l': [],
            'refs': {'m3': refs_ave['m3']},
        }
    meses = []
    for idx, mes in enumerate(meses_ordenados):
        if not mes_en_rango(mes):
            continue
        meses.append({'clave': mes, 'etiqueta': _mes_etiqueta(mes)})
        for clave, _titulo, _sufijo in contadores:
            m3 = valores_por_contador[clave][idx]
            series[clave]['m3'].append(m3)
            series[clave]['l'].append(round(m3 * 1000, 2) if m3 is not None else None)
        total = todos_valores[idx]
        series['todos']['m3'].append(total)
        series['todos']['l'].append(round(total * 1000, 2) if total is not None else None)
        if sede == 'lourdes':
            series['ave_dia']['m3'].append(ave_valores[idx])

    salida = ([series['todos']] +
              [series[clave] for clave, _titulo, _sufijo in contadores])
    if sede == 'lourdes':
        salida.append(series['ave_dia'])
    return {
        'meses': meses,
        'contadores': salida,
    }


def _mediana_balance(valores):
    """Mediana de una lista de números (None si está vacía)."""
    valores = sorted(valores)
    if not valores:
        return None
    medio = len(valores) // 2
    if len(valores) % 2:
        return valores[medio]
    return (valores[medio - 1] + valores[medio]) / 2.0


def balance_hidrico(sede, anio):
    """Balance hídrico anual de consumo de agua con datos reales.

    Replica la lógica de las hojas de balance de cada sede:
    Vargas / Producción (BALANCE HÍDRICO PROD):
      - Entrada mensual = aves + doméstico (m3).
      - Salida mensual = aves + doméstico + lavandería (m3).
      - Total salidas = salidas del año + almacenamiento.
      - Pérdidas anuales = salidas del año - entradas del año.
    Lourdes / Levante (BALANCE HÍDRICO LEVANT):
      - Entrada mensual = salida PTAP (m3).
      - Salida mensual = aves (galpón 1 + galpón 2) + doméstico (contador doméstico) (m3).
      - Total salidas = salidas del año + almacenamiento + consumo vivientes.
      - Pérdidas anuales = total entradas - total salidas.
    Común a ambas sedes:
      - Almacenamiento = suma de capacidad x cantidad de los tanques (m3).
      - Pérdidas mensuales = pérdidas anuales / 12.
      - Pérdidas diarias = pérdidas anuales / 365.
      - Porcentaje de pérdidas = pérdidas anuales / total entradas * 100.

    Los consumos diarios se calculan con la misma diferencia entre lecturas
    que la tabla histórica. Siguiendo el criterio de la gráfica de promedios,
    se descartan diferencias negativas o atípicas (cambios o errores de
    contador) para que no distorsionen el balance.
    """
    conf = BALANCE_HIDRICO_CONFIG.get(sede)
    if not conf:
        return None
    try:
        anio = int(anio)
    except (TypeError, ValueError):
        anio = date.today().year

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        if sede == 'vargas':
            cur.execute("""
                WITH base AS (
                    SELECT fecha_registro,
                           (LEAD(lectura_contador_aves) OVER w
                            - lectura_contador_aves) AS aves,
                           (contador_agua_domestico_oficinas
                            - LAG(contador_agua_domestico_oficinas) OVER w
                           ) AS domestico,
                           (lectura_contador_lavanderia
                            - LAG(lectura_contador_lavanderia) OVER w
                           ) AS lavanderia
                    FROM vargas_consumo_agua
                    WHERE fecha_registro IS NOT NULL
                    WINDOW w AS (ORDER BY fecha_registro, vargas_id)
                )
                SELECT fecha_registro, aves, domestico, lavanderia
                FROM base
                ORDER BY fecha_registro
            """)
            claves = ('aves', 'domestico', 'lavanderia')
        elif sede == 'lourdes':
            cur.execute("""
                WITH base AS (
                    SELECT fecha,
                           (lectura_contador_agua_salida_ptap
                            - LAG(lectura_contador_agua_salida_ptap) OVER w
                           ) AS ptap,
                           (lectura_galpon_1
                            - LAG(lectura_galpon_1) OVER w
                           ) AS galpon_1,
                           (lectura_galpon_2
                            - LAG(lectura_galpon_2) OVER w
                           ) AS galpon_2,
                           (lectura_lavanderia_lourdes
                            - LAG(lectura_lavanderia_lourdes) OVER w
                           ) AS lavanderia
                    FROM lourdes_consumo_agua
                    WHERE fecha IS NOT NULL
                    WINDOW w AS (ORDER BY fecha, lourdes_consumo_agua_id)
                )
                SELECT fecha, ptap, galpon_1, galpon_2, lavanderia
                FROM base
                ORDER BY fecha
            """)
            claves = ('ptap', 'galpon_1', 'galpon_2', 'lavanderia')
        else:
            return None
        filas = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    topes = {}
    for indice, clave in enumerate(claves, start=1):
        positivos = [
            float(fila[indice]) for fila in filas
            if fila[indice] is not None and float(fila[indice]) > 0
        ]
        mediana = _mediana_balance(positivos)
        topes[clave] = mediana * 10 if mediana else None

    acumulado = {
        mes: {clave: 0.0 for clave in claves} for mes in range(1, 13)
    }
    for fila in filas:
        fecha = fila[0]
        if not fecha or fecha.year != anio:
            continue
        mes = fecha.month
        for indice, clave in enumerate(claves, start=1):
            valor = fila[indice]
            if valor is None:
                continue
            valor = float(valor)
            if valor <= 0:
                continue
            tope = topes[clave]
            if tope is not None and valor > tope:
                continue
            acumulado[mes][clave] += valor

    meses = []
    total_entrada = 0.0
    total_salidas_base = 0.0
    total_diferencia = 0.0
    total_aves_l = 0.0
    total_domestico_l = 0.0
    total_salida_l = 0.0
    for mes in range(1, 13):
        datos_mes = acumulado[mes]
        if sede == 'vargas':
            aves = datos_mes['aves']
            domestico = datos_mes['domestico']
            lavanderia = datos_mes['lavanderia']
            entrada = aves + domestico
            salida = entrada + lavanderia
            diferencia = salida - entrada
        else:
            aves = datos_mes['galpon_1'] + datos_mes['galpon_2']
            # En Levante el consumo doméstico se mide con el contador doméstico
            # (columna lectura_lavanderia_lourdes).
            domestico = datos_mes['lavanderia']
            lavanderia = 0.0
            entrada = datos_mes['ptap']
            salida = aves + domestico
            diferencia = entrada - salida
        aves_l = aves * 1000.0
        domestico_l = domestico * 1000.0
        salida_l = aves_l + domestico_l
        total_entrada += entrada
        total_salidas_base += salida
        total_diferencia += diferencia
        total_aves_l += aves_l
        total_domestico_l += domestico_l
        total_salida_l += salida_l
        meses.append({
            'mes': mes,
            'nombre': MESES[mes - 1].capitalize(),
            'aves': round(aves, 4),
            'domestico': round(domestico, 4),
            'lavanderia': round(lavanderia, 4),
            'entrada': round(entrada, 4),
            'salida': round(salida, 4),
            'diferencia': round(diferencia, 4),
            'entrada_txt': _formato_numero(entrada, 2),
            'salida_txt': _formato_numero(salida, 2),
            'diferencia_txt': _formato_numero(diferencia, 2),
            'aves_l_txt': _formato_numero(aves_l, 2),
            'domestico_l_txt': _formato_numero(domestico_l, 2),
            'salida_l_txt': _formato_numero(salida_l, 2),
        })

    tanques = []
    almacenamiento = 0.0
    for tanque in conf.get('tanques', []):
        capacidad = float(tanque.get('capacidad_m3') or 0)
        cantidad = float(tanque.get('cantidad') or 0)
        total = capacidad * cantidad
        almacenamiento += total
        tanques.append({
            'capacidad_m3': capacidad,
            'capacidad_txt': _formato_numero(
                capacidad, 0 if capacidad.is_integer() else 2),
            'cantidad': int(cantidad) if cantidad.is_integer() else cantidad,
            'cantidad_txt': _formato_numero(
                cantidad, 0 if cantidad.is_integer() else 2),
            'total': round(total, 4),
            'total_txt': _formato_numero(total, 2),
        })

    vivientes = None
    consumo_vivientes = 0.0
    if conf.get('vivientes'):
        datos_viv = conf['vivientes']
        personas = float(datos_viv.get('personas') or 0)
        m3_dia = float(datos_viv.get('m3_dia') or 0)
        # La hoja de Levante suma ambos valores: G12 = E12 + F12 = 3.15.
        consumo_vivientes = personas + m3_dia
        vivientes = {
            'personas_txt': _formato_numero(
                personas, 0 if personas.is_integer() else 2),
            'm3_dia_txt': _formato_numero(m3_dia, 2),
            'total_txt': _formato_numero(consumo_vivientes, 2),
        }

    total_salidas = (
        total_salidas_base + almacenamiento + consumo_vivientes)
    if sede == 'vargas':
        perdidas_anual = total_salidas_base - total_entrada
    else:
        perdidas_anual = total_entrada - total_salidas
    perdidas_mensuales = perdidas_anual / 12.0
    perdidas_diarias = perdidas_anual / 365.0
    porcentaje = (
        perdidas_anual / total_entrada * 100.0 if total_entrada else 0.0
    )
    etiquetas = conf.get('etiquetas') or {}

    return {
        'anio': anio,
        'meses': meses,
        'tanques': tanques,
        'vivientes': vivientes,
        'detalle_salidas': bool(conf.get('detalle_salidas')),
        'entrada_sub': etiquetas.get('entrada_sub', ''),
        'salida_sub': etiquetas.get('salida_sub', ''),
        'diferencia_sub': etiquetas.get('diferencia_sub', ''),
        'total_salidas_nota': etiquetas.get('total_salidas_nota', ''),
        'perdidas_desc': etiquetas.get('perdidas_desc', ''),
        'porcentaje_desc': etiquetas.get('porcentaje_desc', ''),
        'total_aves_l_txt': _formato_numero(total_aves_l, 2),
        'total_domestico_l_txt': _formato_numero(total_domestico_l, 2),
        'total_salida_l_txt': _formato_numero(total_salida_l, 2),
        'total_entrada': round(total_entrada, 4),
        'total_entrada_txt': _formato_numero(total_entrada, 2),
        'total_salidas_base': round(total_salidas_base, 4),
        'total_salidas_base_txt': _formato_numero(total_salidas_base, 2),
        'almacenamiento': round(almacenamiento, 4),
        'almacenamiento_txt': _formato_numero(almacenamiento, 2),
        'total_salidas': round(total_salidas, 4),
        'total_salidas_txt': _formato_numero(total_salidas, 2),
        'diferencia_total': round(total_diferencia, 4),
        'diferencia_total_txt': _formato_numero(total_diferencia, 2),
        'perdidas_anual': round(perdidas_anual, 4),
        'perdidas_anual_txt': _formato_numero(perdidas_anual, 2),
        'perdidas_mensuales': round(perdidas_mensuales, 4),
        'perdidas_mensuales_txt': _formato_numero(
            perdidas_mensuales, 2),
        'perdidas_diarias': round(perdidas_diarias, 4),
        'perdidas_diarias_txt': _formato_numero(perdidas_diarias, 2),
        'porcentaje_perdidas': round(porcentaje, 4),
        'porcentaje_perdidas_txt': _formato_numero(porcentaje, 2),
        'tiene_datos': total_entrada > 0 or total_salidas_base > 0,
    }

def obtener(sede, fecha):
    """Datos del registro existente para una fecha y la lectura anterior.

    Se usa en el formulario para revisar un día ya capturado antes de que el
    usuario intente guardarlo otra vez.
    """
    conf = SEDES.get(sede)
    if not conf or not fecha:
        return {'existe': False}

    extras = []
    if sede == 'lourdes':
        extras = [('personas', 'numero_de_personas'),
                  ('ganado', 'cantidad_ganado')]

    columnas = [conf['id'], conf['fecha']]
    columnas += [col for _, col, _, _ in conf['contadores']]
    columnas.append(conf['aves_col'])
    columnas += [col for _, col in extras]
    columnas += ['firma', 'observacion']

    anterior = ultima(sede, antes_de=fecha)
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT {', '.join(columnas)} FROM {conf['tabla']} "
            f"WHERE {conf['fecha']} = %s LIMIT 1", (fecha,))
        fila = cur.fetchone()
        if not fila:
            return {'existe': False, 'anterior': anterior}

        nombres = [d[0] for d in cur.description]
        reg = dict(zip(nombres, fila))
        datos = {
            'existe': True,
            'id': reg[conf['id']],
            'fecha': fecha.isoformat(),
            'valores': {
                clave: (float(reg[col]) if reg[col] is not None else None)
                for clave, col, _, _ in conf['contadores']
            },
            'aves': reg[conf['aves_col']],
            'firma': _url_firma(sede, reg['firma']),
            'firma_ruta': reg['firma'],
            'anterior': anterior,
            'observacion': reg['observacion'],
        }
        for clave, col in extras:
            datos[clave] = reg[col]

        # AppSheet deja filas con la fecha pero todas las lecturas en NULL.
        # No son registros capturados: se tratan como inexistentes.
        tiene_datos = any(v is not None for v in datos['valores'].values())
        tiene_datos = tiene_datos or datos['aves'] is not None
        for clave, _ in extras:
            tiene_datos = tiene_datos or datos[clave] is not None
        if not tiene_datos:
            return {'existe': False, 'anterior': anterior}
        return datos
    finally:
        cur.close()
        conn.close()


def _guardar_firma(data_url, uid):
    if not data_url or not isinstance(data_url, str):
        return None
    m = re.match(r'^data:image/(png|jpeg);base64,(.+)$', data_url, re.S)
    if not m:
        return None
    try:
        crudo = base64.b64decode(m.group(2))
    except Exception:
        return None
    ruta_abs = archivos.ruta_uploads('ga', 'firmas')
    archivos.asegurar(ruta_abs)
    nombre = f'{uid}.png'
    with open(os.path.join(ruta_abs, nombre), 'wb') as fh:
        fh.write(crudo)
    return f'uploads/ga/firmas/{nombre}'


def _guardar_foto(data_url, sede, uid):
    """Guarda una foto (data URL) en el almacenamiento central de GA."""
    if not data_url or not isinstance(data_url, str):
        return None
    m = re.match(r'^data:image/(png|jpeg|jpg|webp);base64,(.+)$', data_url, re.S)
    if not m:
        return None
    try:
        crudo = base64.b64decode(m.group(2))
    except Exception:
        return None
    ruta_abs = archivos.ruta_uploads('ga', 'fotos', sede)
    archivos.asegurar(ruta_abs)
    ext = 'jpg' if m.group(1) in ('jpeg', 'jpg') else m.group(1)
    nombre = f'{uid}.{ext}'
    with open(os.path.join(ruta_abs, nombre), 'wb') as fh:
        fh.write(crudo)
    return f'uploads/ga/fotos/{sede}/{nombre}'


def guardar(sede, datos, usuario_id=None, usuario_nombre=None):
    """Valida, calcula diferencias e inserta o actualiza el registro.

    Si la fecha ya tiene un registro con datos, solo se actualiza cuando el
    cliente envía ``actualizar = True`` (el formulario pide confirmación).
    Las filas vacías que deja AppSheet (todas las lecturas en NULL) se tratan
    como inexistentes y se completan.

    Devuelve (ok, mensaje, datos_extra).
    """
    conf = SEDES.get(sede)
    if not conf:
        return False, 'Sede no válida.', {}

    fecha = _fecha(datos.get('fecha'))
    if not fecha:
        return False, 'La fecha no es válida.', {}

    valores = {}
    for clave, columna, etiqueta, obligatorio in conf['contadores']:
        numero = _num(datos.get(clave))
        if obligatorio and numero is None:
            return False, f'Falta la lectura de {etiqueta}.', {}
        valores[clave] = numero

    aves = _entero(datos.get('aves'))
    if aves is None:
        return False, 'Indica el número de aves final.', {}

    actualizar = bool(datos.get('actualizar'))
    extras = []
    if sede == 'lourdes':
        extras = [('personas', 'numero_de_personas'),
                  ('ganado', 'cantidad_ganado')]

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        columnas = [conf['id']]
        columnas += [col for _, col, _, _ in conf['contadores']]
        columnas.append(conf['aves_col'])
        columnas += [col for _, col in extras]
        columnas.append('firma')
        cur.execute(
            f"SELECT {', '.join(columnas)} FROM {conf['tabla']} "
            f"WHERE {conf['fecha']} = %s LIMIT 1", (fecha,))
        fila = cur.fetchone()

        existente = None
        firma_anterior = None
        tiene_datos = False
        if fila:
            nombres = [d[0] for d in cur.description]
            reg = dict(zip(nombres, fila))
            tiene_datos = any(reg[col] is not None
                              for _, col, _, _ in conf['contadores'])
            tiene_datos = tiene_datos or reg[conf['aves_col']] is not None
            for _, col in extras:
                tiene_datos = tiene_datos or reg[col] is not None
            if tiene_datos and not actualizar:
                conn.rollback()
                return False, ('Ya existe un registro para esa fecha. '
                               'Confirma que deseas actualizarlo.'), {}
            existente = reg[conf['id']]
            firma_anterior = reg['firma']

        firma = _guardar_firma(datos.get('firma'), str(uuid.uuid4()))
        if not firma and not firma_anterior:
            conn.rollback()
            return False, 'La firma es obligatoria.', {}

        anterior = ultima(sede, antes_de=fecha)
        diferencias = {}
        if anterior:
            for clave, _, _, _ in conf['contadores']:
                actual = valores.get(clave)
                previo = anterior['valores'].get(clave)
                if actual is not None and previo is not None:
                    diferencias[clave] = round(actual - previo, 4)

        observacion = (datos.get('observacion') or '').strip() or None
        mes = MESES[fecha.month - 1]
        actualizado = bool(actualizar and fila and tiene_datos)

        if sede == 'lourdes':
            litros = diferencias.get('ptap')
            litros = round(litros * 1000, 2) if litros is not None else None
            if existente:
                cur.execute("""
                    UPDATE lourdes_consumo_agua SET
                        mes=%s,
                        lectura_contador_agua_salida_ptap=%s,
                        consumo_litro_salida_ptap=%s,
                        lectura_galpon_1=%s,
                        lectura_galpon_2=%s,
                        lectura_lavanderia_lourdes=%s,
                        cantidad_ganado=%s,
                        numero_aves_final=%s,
                        numero_de_personas=%s,
                        firma=COALESCE(%s, firma),
                        observacion=%s
                    WHERE lourdes_consumo_agua_id=%s
                """, (mes, valores.get('ptap'), litros,
                      valores.get('galpon_1'), valores.get('galpon_2'),
                      valores.get('lavanderia'),
                      _entero(datos.get('ganado')), aves,
                      _entero(datos.get('personas')), firma,
                      observacion, existente))
            else:
                existente = f'WEB-{uuid.uuid4()}'
                cur.execute("""
                    INSERT INTO lourdes_consumo_agua (
                        lourdes_consumo_agua_id, fecha, mes,
                        lectura_contador_agua_salida_ptap, consumo_litro_salida_ptap,
                        lectura_galpon_1, lectura_galpon_2, lectura_lavanderia_lourdes,
                        cantidad_ganado, numero_aves_final, numero_de_personas,
                        firma, observacion)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (existente, fecha, mes, valores.get('ptap'), litros,
                      valores.get('galpon_1'), valores.get('galpon_2'),
                      valores.get('lavanderia'),
                      _entero(datos.get('ganado')), aves,
                      _entero(datos.get('personas')), firma, observacion))
        else:
            if existente:
                cur.execute("""
                    UPDATE vargas_consumo_agua SET
                        lectura_contador_aves=%s,
                        contador_agua_domestico_oficinas=%s,
                        contador_mortalidad=%s,
                        lectura_contador_lavanderia=%s,
                        num_aves_final=%s,
                        firma=COALESCE(%s, firma),
                        observacion=%s
                    WHERE vargas_id=%s
                """, (valores.get('contador_aves'), valores.get('domestico'),
                      valores.get('mortalidad'), valores.get('lavanderia'),
                      aves, firma, observacion, existente))
            else:
                existente = f'WEB-{uuid.uuid4()}'
                cur.execute("""
                    INSERT INTO vargas_consumo_agua (
                        vargas_id, fecha_registro, lectura_contador_aves,
                        contador_agua_domestico_oficinas, contador_mortalidad,
                        lectura_contador_lavanderia, num_aves_final, firma, observacion)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (existente, fecha, valores.get('contador_aves'),
                      valores.get('domestico'), valores.get('mortalidad'),
                      valores.get('lavanderia'), aves, firma, observacion))

        conn.commit()
        return True, ('Registro actualizado.' if actualizado
                      else 'Registro guardado.'), {
            'id': existente,
            'actualizado': actualizado,
            'diferencias': diferencias,
            'anterior': anterior,
        }
    except Exception as e:
        conn.rollback()
        print(f'[GA CAPTURA] Error guardando consumo de agua: {e}')
        return False, 'No se pudo guardar el registro. Intente de nuevo.', {}
    finally:
        cur.close()
        conn.close()


def eliminar(sede, id_registro):
    """Elimina definitivamente un registro de consumo de agua."""
    conf = SEDES.get((sede or '').strip().lower())
    if not conf or id_registro is None or str(id_registro).strip() == '':
        return False, 'Datos no válidos.'
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"DELETE FROM {conf['tabla']} "
            f"WHERE CAST({conf['id']} AS TEXT) = %s",
            (str(id_registro).strip(),))
        if cur.rowcount == 0:
            conn.rollback()
            return False, 'El registro no existe o ya fue eliminado.'
        conn.commit()
        return True, 'Registro eliminado.'
    except Exception as e:
        conn.rollback()
        print(f'[GA CAPTURA] Error eliminando consumo de agua: {e}')
        return False, 'No se pudo eliminar el registro.'
    finally:
        cur.close()
        conn.close()
