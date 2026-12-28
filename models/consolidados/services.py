"""Lógica de Consolidados L+P: cálculos sobre datos de producción."""
import functools
from collections import Counter
from datetime import date, datetime
from models.consolidados import model
from models.consolidados import guias
from models.lotes import clasificacion as lotes_clasificacion


# Lotes que pertenecen a otra empresa y nunca estuvieron en produccion en
# San Martin. No deben aparecer en las tablas de Consolidados.
LOTES_EXCLUIDOS = {'67-2', '71-2'}


def _lote_excluido(nombre) -> bool:
    """True si el lote debe omitirse de las vistas de Consolidados."""
    normalizado = str(nombre or '').strip().replace(' ', '').upper()
    return normalizado in LOTES_EXCLUIDOS


def _clase_variedad(variedad) -> str:
    """Clase CSS segun la variedad del lote (para pintar el encabezado).

    LOHMANN -> naranja, HY LINE -> azul, cualquier otra -> sin clase.
    """
    v = (variedad or '').upper()
    if 'LOHMANN' in v:
        return 'lote-lohmann'
    if 'HY LINE' in v:
        return 'lote-hyline'
    return ''


def _aplicar_aves_enc_semana17(filas: list) -> list:
    """Reemplaza aves_enc en cada fila con el saldo_aves de data_diario semana 17.

    El encabezado AVES ENC de todas las vistas de consolidados debe mostrar
    el saldo de aves de la semana 17 (sem = '17') de la tabla DIARIO.
    """
    if not filas:
        return filas
    lotes = [f['lote'] for f in filas if f.get('lote')]
    if not lotes:
        return filas
    aves_enc_map = model.fetch_aves_enc_semana17(lotes)
    for f in filas:
        if f.get('lote') in aves_enc_map:
            f['aves_enc'] = aves_enc_map[f['lote']]
    return filas


def _a_num(valor):
    """Normaliza a float aceptando numeric, texto con coma o punto, o None."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    try:
        return float(str(valor).strip().replace(',', '.'))
    except (ValueError, AttributeError):
        return None


def _aves_enc_haa(filas: list) -> dict:
    """Base de aves encasetadas para H12, H16 y H17.

    Prioridad:
    1. no_aves_encasetadas de la ficha del lote (el AVES ENC editable).
    2. saldo de aves de la semana 17 en data_diario.
    3. no_pollitas_recibidas de la ficha.
    """
    if not filas:
        return {}
    lotes = [f['lote'] for f in filas if f.get('lote')]
    if not lotes:
        return {}
    aves17 = model.fetch_aves_enc_semana17(lotes)
    mapa = {}
    for f in filas:
        lote = f.get('lote')
        if not lote or lote in mapa:
            continue
        base = _a_num(f.get('aves_enc_lote'))
        if not base:
            base = _a_num(aves17.get(lote))
        if not base:
            base = _a_num(f.get('aves_enc'))
        mapa[lote] = base
    return mapa


def _a_fecha(valor):
    """Normaliza a date aceptando date, datetime o texto 'YYYY-MM-DD'."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        anio, mes, dia = map(int, str(valor).strip()[:10].split('-'))
        return date(anio, mes, dia)
    except (ValueError, AttributeError):
        return None


# ---------------------------------------------------------------------------
# Depuración común de las matrices de consolidados
# ---------------------------------------------------------------------------

def _meta_todos_los_lotes() -> dict:
    """Metadata de todos los lotes visibles en consolidados.

    Solo se incluyen lotes de SAN MARTIN o externos con levante externo = SI,
    igual que la regla de visibilidad de /lotes.
    """
    estados = lotes_clasificacion.fetch_clasificacion_lotes()
    meta = {}
    for f in model.fetch_todos_los_lotes():
        if _lote_excluido(f['lote']):
            continue
        info = estados.get(f['lote'], {})
        empresa = (info.get('empresa') or '').strip().upper()
        if empresa != 'SAN MARTIN' and not info.get('levante_externo'):
            continue
        fecha = f['fecha_recepcion']
        fecha_iso = fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else '')
        meta[f['lote']] = {
            'nombre': f['lote'],
            'fecha_enc': fecha_iso,
            'fecha': fecha_iso,
            'aves_enc': f['aves_enc'],
            'estado': info.get('estado', 'ACTIVO'),
            'variedad': info.get('variedad') or '',
            'marca': info.get('marca_galpon') or '',
        }
    return meta


def _cortes_produccion() -> dict:
    """{lote: última semana con producción real} para recortar las series."""
    return {f['lote']: f['sem'] for f in model.fetch_ultima_semana_por_lote()}


def _limpiar_matriz(matriz: dict, nombres: list, cortes: dict) -> None:
    """Pone en blanco los ceros y corta después de la última fila con datos.

    Las celdas pueden ser un valor simple (vistas de una columna por lote) o un
    diccionario {categoría: valor} (vistas de clasificación con 12 columnas por
    lote). En el segundo caso se limpia cada categoría por separado.
    """
    for clave, fila in matriz.items():
        for nombre in nombres:
            if nombre not in fila:
                continue
            valor = fila[nombre]
            if valor is None:
                continue
            corte = cortes.get(nombre)
            if isinstance(valor, dict):
                for categoria in list(valor):
                    v = valor[categoria]
                    if v is None:
                        continue
                    if v == 0:
                        valor[categoria] = None
                    elif corte is not None and isinstance(clave, (int, float)) and clave > corte:
                        valor[categoria] = None
                continue
            if valor == 0:
                fila[nombre] = None
                continue
            if corte is not None and isinstance(clave, (int, float)) and clave > corte:
                fila[nombre] = None


def _depurar(datos: dict, cortes: dict = None, eje: str = 'semanas') -> dict:
    """Deja las matrices de consolidados listas para mostrar.

    - Agrega todos los lotes registrados, aunque no tengan datos cargados.
    - Un 0 significa "sin dato": se muestra vacío.
    - Recorta cada lote en su última semana (o día) con datos reales, para que
      no se repitan los valores que quedaron arrastrados en el Excel.
    - Recalcula los totales y ajusta las guías a las filas que quedan.
    """
    if not isinstance(datos, dict) or 'lotes' not in datos:
        return datos

    cortes = cortes or {}

    # 1. Todos los lotes (con estado, variedad y fecha para el panel de selección)
    meta_cabecera = _meta_todos_los_lotes()
    meta = {}
    for lote in datos['lotes']:
        nombre = lote['nombre']
        if nombre not in meta_cabecera:
            continue
        base = dict(meta_cabecera.get(nombre, {}))
        base.update({k: v for k, v in lote.items() if v is not None})
        meta[nombre] = base
    for nombre, info in meta_cabecera.items():
        meta.setdefault(nombre, info)

    def _orden_lote(nombre):
        return (meta[nombre].get('fecha') or '', nombre)

    # Del lote más viejo al más nuevo (columnas: viejos a la izquierda).
    nombres = sorted(meta.keys(), key=_orden_lote)
    datos['lotes'] = [meta[n] for n in nombres]
    datos['lotes_meta'] = {
        n: {
            'variedad': meta[n].get('variedad') or '',
            'marca': meta[n].get('marca') or '',
        }
        for n in nombres
    }

    # 2. Matrices: la principal y las anidadas de primera semana
    matrices = []
    if isinstance(datos.get('matriz'), dict):
        matrices.append(datos['matriz'])
    for clave in ('peso', 'unif', 'consumo', 'mort'):
        bloque = datos.get(clave)
        if isinstance(bloque, dict) and isinstance(bloque.get('matriz'), dict):
            matrices.append(bloque['matriz'])
    for matriz in matrices:
        _limpiar_matriz(matriz, nombres, cortes)

    # 3. Se recortan las filas del final. Si hay corte de producción se usa ese
    #    límite (así todas las vistas muestran el mismo rango de semanas); si no,
    #    se corta en la última fila con datos de la propia vista.
    claves = datos.get(eje)
    if isinstance(claves, list) and matrices:
        if cortes:
            limite = max(cortes.values())
            datos[eje] = [c for c in claves
                          if not isinstance(c, (int, float)) or c <= limite]
        else:
            principal = matrices[0]
            ultima = None
            for clave in claves:
                fila = principal.get(clave) or {}
                if any(fila.get(n) is not None for n in nombres):
                    ultima = clave
            datos[eje] = [c for c in claves if ultima is not None and c <= ultima] if ultima is not None else []

    # 4. Guías y totales alineados a las filas que quedan
    claves = datos.get(eje) or []
    if isinstance(datos.get('tabla'), dict):
        datos['tabla'] = {c: datos['tabla'].get(c) for c in claves}
    for clave in ('peso', 'unif', 'consumo', 'mort'):
        bloque = datos.get(clave)
        if isinstance(bloque, dict) and isinstance(bloque.get('tabla'), dict):
            bloque['tabla'] = {c: bloque['tabla'].get(c) for c in claves}

    if isinstance(datos.get('totales'), dict) and matrices:
        principal = matrices[0]
        totales = {}
        for clave in claves:
            fila = principal.get(clave) or {}
            valores = [fila.get(n) for n in nombres if fila.get(n) is not None]
            totales[clave] = sum(valores) if valores else None
        datos['totales'] = totales

    return datos


def _depurar_vista(eje: str = 'semanas', con_cortes: bool = True):
    """Decorador que aplica `_depurar` al resultado de una vista."""
    def decorador(func):
        @functools.wraps(func)
        def envoltura(*args, **kwargs):
            datos = func(*args, **kwargs)
            cortes = _cortes_produccion() if con_cortes else {}
            return _depurar(datos, cortes=cortes, eje=eje)
        return envoltura
    return decorador


def get_distribucion_primer_huevo() -> dict:
    """Calcula la distribución de edad (en semanas de vida) al primer huevo.

    semana = floor(días desde recepción / 7) + 1.
    Devuelve distribución + total + lotes excluidos (sin datos suficientes).
    """
    filas = model.fetch_primer_huevo_por_lote()

    edades = []
    excluidos = []
    for f in filas:
        if _lote_excluido(f['lote']):
            continue
        fecha_huevo = _a_fecha(f['fecha_primer_huevo'])
        fecha_base = _a_fecha(f['fecha_recepcion'])
        if fecha_huevo is None or fecha_base is None:
            excluidos.append(f['lote'])
            continue
        edad_dias = (fecha_huevo - fecha_base).days
        if edad_dias < 0:
            excluidos.append(f['lote'])
            continue
        edades.append((f['lote'], edad_dias // 7 + 1))

    conteo = Counter(semana for _, semana in edades)
    total = sum(conteo.values())
    distribucion = [
        {
            'edad_semana': semana,
            'frecuencia': freq,
            'porcentaje': round(freq / total * 100, 1) if total else 0.0,
        }
        for semana, freq in sorted(conteo.items())
    ]

    return {
        'distribucion': distribucion,
        'total_lotes': total,
        'excluidos': sorted(excluidos),
    }


def get_matriz_primer_huevo() -> dict:
    """Arma la matriz Semana/Dia x Lote para la vista Primer Huevo.

    Rango dinamico de dias: [min_primer - 7, max_primer + 21].
    Celda con valor = produccion/saldo_aves (6 decimales) o None.
    Celda con es_primer = dia de primer huevo del lote.
    Incluye los 4 indicadores por lote (ultimo dato valido).
    """
    primeros = model.fetch_primer_dia_por_lote()
    dia_primer = {
        p['lote']: p['dia_primer']
        for p in primeros
        if p['dia_primer'] is not None and not _lote_excluido(p['lote'])
    }
    if not dia_primer:
        return {'lotes': [], 'indicadores': [], 'filas': [], 'rango': None}

    dia_min = min(dia_primer.values()) - 7
    dia_max = max(dia_primer.values()) + 21
    # Asegurar que el rango llegue al menos hasta el dia 201
    if dia_max < 201:
        dia_max = 201

    filas_db = model.fetch_matriz_dias(dia_min, dia_max)

    por_dia = {}
    for f in filas_db:
        clave = (f['sem'], f['dias'])
        celda = por_dia.setdefault(f['dias'], {'semana': f['sem'], 'dia': f['dias'], 'celdas': {}})
        if f['produccion'] and f['saldo_aves']:
            try:
                celda['celdas'][f['lote']] = {
                    'valor': round(float(f['produccion']) / float(f['saldo_aves']), 6),
                    'es_primer': f['dias'] == dia_primer.get(f['lote']),
                }
            except (TypeError, ValueError, ZeroDivisionError):
                celda['celdas'][f['lote']] = {'valor': None, 'es_primer': False}
        else:
            celda['celdas'][f['lote']] = {
                'valor': None,
                'es_primer': f['dias'] == dia_primer.get(f['lote']),
            }

    # Rellenar dias faltantes en el rango [dia_min, dia_max] para que la tabla
    # muestre todos los dias aunque no haya datos en data_diario
    for d in range(dia_min, dia_max + 1):
        if d not in por_dia:
            por_dia[d] = {'semana': '', 'dia': d, 'celdas': {}}

    indicadores_db = {r['lote']: r for r in model.fetch_ultimos_indicadores_por_lote()}
    lotes = sorted(dia_primer.keys())
    def col_ind(clave):
        return {l: (indicadores_db.get(l) or {}).get(clave) for l in lotes}
    indicadores = [
        {'nombre': 'HAA', 'sufijo': '', 'valores': col_ind('haa_real')},
        {'nombre': 'G/Huevo', 'sufijo': '', 'valores': col_ind('gr_por_huevo')},
        {'nombre': 'G/Ave', 'sufijo': '', 'valores': col_ind('gr_ave_dia_graf')},
        {'nombre': 'Mortalidad', 'sufijo': '%', 'valores': col_ind('porcentaje_mort_acum_graf')},
    ]

    filas_raw = [por_dia[d] for d in sorted(por_dia.keys())]

    # Agrupar por semana para calcular rowspan y numero de semana
    from collections import OrderedDict
    semanas_ordenadas = OrderedDict()
    for f in filas_raw:
        # Extraer numero de semana entero de "14 + 5/7" -> 14
        sem_str = str(f['semana']) if f['semana'] else ''
        sem_num = int(sem_str.split(' ')[0]) if ' ' in sem_str else (int(sem_str) if sem_str.isdigit() else 0)
        f['sem_num'] = sem_num
        semanas_ordenadas.setdefault(sem_num, []).append(f)

    # Asignar span_sem (rowspan) a la primera fila de cada bloque
    for sem_num, filas_sem in semanas_ordenadas.items():
        filas_sem[0]['span_sem'] = len(filas_sem)

    # Clase de color por variedad (para pintar el nombre del lote)
    variedades = model.fetch_variedades_por_lote(lotes)
    clases = {l: _clase_variedad(variedades.get(l)) for l in lotes}

    # Reglas de color por porcentaje objetivo (fracción).
    CLASE_1 = 'celda-cerca-1pct'    # amarillo
    CLASE_5 = 'celda-cerca-5pct'    # rosa
    CLASE_20 = 'celda-cerca-20pct'  # azul claro
    CLASE_50 = 'celda-cerca-50pct'  # azul oscuro
    CLASE_90 = 'celda-cerca-90pct'  # verde claro
    METAS_MENORES = [(0.20, CLASE_20), (0.05, CLASE_5), (0.01, CLASE_1)]
    # Un 90% real no debería saltar muy por encima de 100%. Los picos de
    # 120%-180% son acumulaciones de 2 días y no se pintan como 90%.
    META_90_MAX = 1.10

    # Inicializar clase de color vacía en cada celda
    for f in filas_raw:
        for lote in lotes:
            celda = f['celdas'].get(lote)
            if celda:
                celda['color_clase'] = ''

    # El 90% solo se pinta si el lote ya había alcanzado el 50% en un día
    # anterior. Así una acumulación de 2 días que dispara el porcentaje no
    # produce un verde falso antes del azul del 50%.
    for lote in lotes:
        celda_50 = None
        for f in filas_raw:
            celda = f['celdas'].get(lote)
            if (celda and celda.get('valor') is not None and
                    0.50 <= celda['valor'] < 0.90):
                celda_50 = f
                break

        if celda_50 is not None:
            celda_50['celdas'][lote]['color_clase'] = CLASE_50
            dia_50 = celda_50['dia']

            # El 90% debe ser posterior al 50%.
            for f in filas_raw:
                celda = f['celdas'].get(lote)
                if (celda and celda.get('valor') is not None and
                        f['dia'] > dia_50 and
                        0.90 <= celda['valor'] <= META_90_MAX and
                        celda.get('color_clase') == ''):
                    celda['color_clase'] = CLASE_90
                    break

            # Las metas menores se pintan antes del 50%.
            for target, clase in METAS_MENORES:
                for f in filas_raw:
                    celda = f['celdas'].get(lote)
                    if (celda and celda.get('valor') is not None and
                            f['dia'] < dia_50 and
                            celda.get('color_clase') == '' and
                            celda['valor'] >= target):
                        celda['color_clase'] = clase
                        break
        else:
            # Sin un 50% sostenido no se pinta el 90%; las metas menores
            # mantienen su primer día alcanzado.
            for target, clase in METAS_MENORES:
                for f in filas_raw:
                    celda = f['celdas'].get(lote)
                    if (celda and celda.get('valor') is not None and
                            celda.get('color_clase') == '' and
                            celda['valor'] >= target):
                        celda['color_clase'] = clase
                        break

    return {
        'lotes': lotes,
        'indicadores': indicadores,
        'filas': filas_raw,
        'rango': {'min': dia_min, 'max': dia_max},
        'clases': clases,
    }


def get_huevos_semanal() -> dict:
    """Arma la matriz Semana x Lote de huevos semanales.

    Devuelve lotes ordenados, semanas ordenadas y matriz anidada
    {semana: {lote: valor o None}}.
    """
    filas = model.fetch_huevos_semanal()

    lotes = sorted({f['lote'] for f in filas if f['lote'] and not _lote_excluido(f['lote'])})
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = f['prod_huevo_sem']

    return {'lotes': lotes, 'semanas': semanas, 'matriz': matriz}


def get_huevos_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote con metadata y totales por semana.

    Devuelve lotes (con fecha_enc y aves_enc), semanas, matriz anidada
    y totales (suma de lotes con dato, sin None).
    """
    filas = model.fetch_huevos_semanal_detalle()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = f['prod_huevo_sem']

    totales = {}
    for s in semanas:
        vals = [matriz[s].get(l) for l in lotes]
        vals = [v for v in vals if v is not None]
        totales[s] = sum(vals) if vals else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'totales': totales,
    }


def get_kilos_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote de kilos semanales (kg_sem).

    Misma estructura que huevos: metadata, matriz, totales y NRO
    (lotes incluidos con kilos > 0, calculado en el template por JS).
    """
    filas = model.fetch_kilos_semanal_detalle()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = f['kg_sem']

    totales = {}
    for s in semanas:
        vals = [matriz[s].get(l) for l in lotes]
        vals = [v for v in vals if v is not None]
        totales[s] = sum(vals) if vals else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'totales': totales,
    }


def get_mortalidad_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote de mortalidad semanal (mort_sem).

    Misma estructura que huevos/kilos: metadata, matriz, totales y NRO
    (lotes incluidos con bajas > 0, calculado en el template por JS).
    """
    filas = model.fetch_mortalidad_semanal_detalle()

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = f['mort_sem']

    totales = {}
    for s in semanas:
        vals = [matriz[s].get(l) for l in lotes]
        vals = [v for v in vals if v is not None]
        totales[s] = sum(vals) if vals else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'totales': totales,
    }


def get_peso_aves_detalle() -> dict:
    """Arma la matriz Semana x Lote de peso de aves (peso_ave_real).

    Incluye la columna TABLA (peso_ave_tab, guia de la estirpe por semana).
    El PROM se calcula en el template (promedio de incluidos con valor > 0).
    """
    filas = model.fetch_peso_aves()

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _a_num(f['peso_ave_real'])

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_PESO_AVE.get(s) for s in semanas},
    }


def get_consumo_agua_detalle() -> dict:
    """Arma la matriz Semana x Lote de consumo de agua por ave (Excel H7).

    H7 = INDEX(DIARIO!N:N, dia + 7): toma el consumo de agua del ultimo dia
    de la semana (dia = semana * 7), lo divide entre el saldo de aves y lo
    multiplica por 1000, igual que la columna N del DIARIO.
    La columna TABLA esta vacia en el Excel y PROM es el promedio de los
    lotes incluidos con valor > 0 (calculado por JS).
    """
    filas = model.fetch_masa_semanal()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}

    # Consumo por ave del ultimo dia de cada semana (dia = semana x 7)
    for f in model.fetch_masa_semanal_agua(lotes):
        semana = f['dias'] // 7
        consumo = _a_num(f['consumo_agua'])
        saldo = _a_num(f['saldo_aves'])
        if not consumo or not saldo:
            continue
        if semana in matriz and f['lote'] in meta:
            matriz[semana][f['lote']] = round(consumo * 1000.0 / saldo, 4)

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {},
    }


def get_saldo_aves_detalle() -> dict:
    """Arma la matriz Semana x Lote de saldo de aves (saldo_ave).

    Misma estructura que huevos/kilos/mortalidad: metadata, matriz,
    totales y NRO (lotes incluidos con saldo > 0, calculado por JS).
    """
    filas = model.fetch_saldo_aves()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _a_num(f['saldo_ave'])

    totales = {}
    for s in semanas:
        vals = [matriz[s].get(l) for l in lotes]
        vals = [v for v in vals if v is not None]
        totales[s] = sum(vals) if vals else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'totales': totales,
    }


# Guia externa de % produccion por semana: ver guias.GUIA_PORC_PROD.


def get_porc_produccion_detalle() -> dict:
    """Arma la matriz Semana x Lote de % produccion (fracciones 0-1).

    Celda = porcentaje_prod_real / 100. PROM = media geometrica de los
    incluidos con valor > 0 (calculada por JS). TABLA = guia estatica.
    """
    filas = model.fetch_porc_produccion()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        v = _a_num(f['porcentaje_prod_real'])
        matriz[f['sem_prod']][f['lote']] = (v / 100.0) if v is not None else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_PORC_PROD.get(s) for s in semanas},
    }


# Guia externa de % mortalidad: ver guias.GUIA_MORT_ACUM.


def get_mort_acumulada_detalle() -> dict:
    """Arma la matriz Semana x Lote de % mortalidad acumulada.

    El valor se toma tal cual de `bd_vargas.percent_mort_acum`, que es el
    registro que se edita y se muestra en el módulo Semanal producción. No se
    cambia de base ni se aplica p/(1-p): la tabla debe coincidir exactamente
    con el Semanal por lote y semana. PROM = promedio aritmetico de incluidos
    (calculado por JS). TABLA = guia estatica.
    """
    filas = model.fetch_mort_acumulada()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        v = _a_num(f['percent_mort_acum'])
        if v is None:
            matriz[f['sem_prod']][f['lote']] = None
        else:
            # Valor identico al registro del Semanal producción (porcentaje).
            matriz[f['sem_prod']][f['lote']] = v / 100.0

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_MORT_ACUM.get(s) for s in semanas},
    }


# Serie de referencia de H10: ver guias.GUIA_MORT_SEM.


def get_mort_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote de % mortalidad semanal.

    Celda = fraccion de mortalidad de la semana con la misma base del
    Consolidado L+P: muertes de la semana / aves vivas (aves encasetadas -
    muertes acumuladas). Las aves vivas se reconstruyen con la base de la
    cabecera y el % de mortalidad acumulada de `bd_vargas`.
    PROM = promedio aritmetico de incluidos (calculado por JS). TABLA = serie estatica.
    """
    filas = model.fetch_mort_semanal()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue

        mort = _a_num(f.get('mort_sem'))
        acum = _a_num(f.get('percent_mort_acum'))
        aves = _a_num(f.get('aves_enc'))
        if mort is not None and aves and acum is not None and acum < 100.0:
            base_viva = aves * (1.0 - (acum / 100.0))
            matriz[f['sem_prod']][f['lote']] = (mort / base_viva) if base_viva > 0 else None
            continue

        # Sin los datos para reconstruir la base, se conserva la semanal guardada.
        v = _a_num(f['percent_mort_sem'])
        matriz[f['sem_prod']][f['lote']] = (v / 100.0) if v is not None else None

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_MORT_SEM.get(s) for s in semanas},
    }


def get_mort_general_detalle(anio: int = None) -> dict:
    """Serie semanal de % mortalidad general (hoja PORCENTAJE MORTALIDAD GENERAL).

    Agrupa los lotes visibles por fecha de cierre de semana, igual que el Excel:
      - muertes   = suma de mort_sem de los lotes con datos esa semana
      - saldo     = suma de saldo_ave de esos lotes
      - pct       = muertes / saldo  (fraccion; el template la muestra en %)
      - suma_sem  = suma de sem_prod de esos lotes
    El PROM es el promedio aritmetico de los porcentajes semanales validos.
    Por defecto se muestra el ultimo anio con datos; `anio` permite elegir otro.
    """
    meta = _meta_todos_los_lotes()
    filas = [f for f in model.fetch_mort_general() if f['lote'] in meta]

    def _clave_lote(nombre):
        partes = str(nombre).split('-')
        pref = int(partes[0]) if partes and partes[0].isdigit() else 0
        cons = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() else 0
        return (pref, cons, str(nombre))

    semanas = {}
    for f in filas:
        fecha = str(f['fecha_fin_sem']).strip()[:10]
        if not fecha:
            continue
        fila = semanas.setdefault(fecha, {
            'fecha': fecha,
            'anio': int(fecha[:4]) if fecha[:4].isdigit() else None,
            'muertes': 0.0,
            'saldo': 0.0,
            'suma_sem': 0.0,
            'lotes_nombres': set(),
            'lotes_muertes': {},
        })
        mort = _a_num(f.get('mort_sem'))
        saldo = _a_num(f.get('saldo_ave'))
        fila['muertes'] += mort or 0.0
        fila['saldo'] += saldo or 0.0
        fila['suma_sem'] += _a_num(f.get('sem_prod')) or 0.0
        # Solo se listan los lotes que realmente aportan a la mortalidad o al
        # saldo de la semana; se excluyen filas vacías y lotes en cero.
        if f['lote'] and ((mort is not None and mort > 0) or (saldo is not None and saldo > 0)):
            fila['lotes_nombres'].add(f['lote'])
            fila['lotes_muertes'][f['lote']] = (
                fila['lotes_muertes'].get(f['lote'], 0.0) + (mort or 0.0)
            )

    resultado = []
    hoy = date.today().isoformat()
    for fecha in sorted(semanas):
        if fecha > hoy:
            # Semanas que todavía no cierran (la BD las deja creadas con ceros).
            continue
        fila = semanas[fecha]
        if not fila['muertes'] and not fila['saldo']:
            continue
        fila['pct'] = (fila['muertes'] / fila['saldo']) if fila['saldo'] else None
        fila['lotes'] = len(fila['lotes_nombres'])
        lotes_ordenados = sorted(fila['lotes_nombres'], key=_clave_lote)
        fila['lotes_lista'] = lotes_ordenados
        fila['lotes_detalle'] = [
            {
                'lote': lote,
                'muertes': int(round(fila['lotes_muertes'].get(lote, 0.0))),
            }
            for lote in lotes_ordenados
        ]
        resultado.append(fila)

    anios = sorted({f['anio'] for f in resultado if f['anio']}, reverse=True)
    if anio is None:
        anio = anios[0] if anios else None
    filas_anio = [f for f in resultado if f['anio'] == anio] if anio else resultado

    porcentajes = [f['pct'] for f in filas_anio if f['pct'] is not None]
    prom = (sum(porcentajes) / len(porcentajes)) if porcentajes else None

    lotes_anio = set()
    for f in filas_anio:
        lotes_anio |= f['lotes_nombres']
    for f in resultado:
        f.pop('lotes_nombres', None)
        f.pop('lotes_muertes', None)

    return {
        'filas': filas_anio,
        'anio': anio,
        'anios': anios,
        'prom': prom,
        'total_muertes': sum(f['muertes'] for f in filas_anio),
        'semanas': len(filas_anio),
        'lotes': len(lotes_anio),
    }


def get_haa_detalle() -> dict:
    """Arma la matriz Semana x Lote de huevos ave alojada (Excel H12).

    - Semana 18: huevos de la semana 18 / aves encasetadas.
    - Semana 19 en adelante: si los huevos de la semana son 0 queda vacio;
      si no, huevos acumulados desde la semana 18 / aves encasetadas.

    Las aves encasetadas son el AVES ENC de la ficha del lote y, si está
    vacío, el saldo de aves de la semana 17. TABLA = guia de la estirpe.
    PROM = promedio aritmetico de incluidos (calculado por JS).
    """
    filas = model.fetch_haa()
    aves_enc = _aves_enc_haa(filas)

    meta = {}
    for f in filas:
        if not f['lote'] or f['lote'] in meta:
            continue
        fecha = f['fecha_recepcion']
        meta[f['lote']] = {
            'nombre': f['lote'],
            'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
            'aves_enc': aves_enc.get(f['lote']),
        }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})

    # Huevos producidos por lote y semana
    huevos_por_lote = {}
    for f in filas:
        if f['lote'] and f['sem_prod'] is not None:
            huevos_por_lote.setdefault(f['lote'], {})[f['sem_prod']] = _a_num(f['huevos']) or 0.0

    matriz = {s: {} for s in semanas}

    for lote in lotes:
        base = aves_enc.get(lote) or 0
        acum_huevos = 0.0
        for sem in sorted(huevos_por_lote.get(lote, {})):
            huevos = huevos_por_lote[lote][sem]
            acum_huevos += huevos

            if not base:
                valor = None
            elif sem == 18:
                # Semana 18: solo los huevos de esa semana
                valor = huevos / base
            elif huevos == 0:
                # Semana sin produccion: la celda queda vacia
                valor = None
            else:
                # Semana 19 en adelante: acumulado desde la semana 18
                valor = acum_huevos / base

            matriz[sem][lote] = valor

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_HAA_TAB.get(s) for s in semanas},
    }


def _gramos_ave_dia(kg_sem, saldo_ave):
    """Gramos por ave por dia: (kg_sem / 7) / saldo_ave * 1000, a 1 decimal. None si no se puede calcular."""
    kg = _a_num(kg_sem)
    saldo = _a_num(saldo_ave)
    if kg is None or not saldo:
        return None
    return round((kg / 7.0) / saldo * 1000.0, 1)


def get_gramos_aves_detalle() -> dict:
    """Arma la matriz Semana x Lote de gramos/ave/dia.

    Celda = (kg_sem / 7) / saldo_ave * 1000 (misma formula de la hoja H13 del Excel).
    Si falta kg_sem o saldo_ave, o el saldo es 0, la celda queda vacia.
    PROM = promedio aritmetico de incluidos (calculado por JS).
    TABLA = guia estatica externa.
    """
    filas = model.fetch_gramos_aves()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _gramos_ave_dia(f['kg_sem'], f['saldo_ave'])

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_GRAMOS_AVES.get(s) for s in semanas},
    }


def _guia_conv_a_kg(valor):
    """H14/H15 del Excel: gramos por decena; las vistas usan kg por decena."""
    return valor / 1000.0 if valor is not None else None


def get_conv_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote de conversion semanal.

    Celda = conv_sem_real. TABLA = guia de estirpe (guias.py) pasada a kg.
    PROM = promedio aritmetico de incluidos (calculado por JS).
    """
    filas = model.fetch_conv_semanal()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _a_num(f['conv_sem_real'])

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: _guia_conv_a_kg(guias.GUIA_CONV_SEM_TAB.get(s)) for s in semanas},
    }


def get_conv_acumulada_detalle() -> dict:
    """Arma la matriz Semana x Lote de conversion acumulada, igual que el Excel H15.

    - Semana 18: el mismo valor de la conversion semanal (hoja H14).
    - Semana 19 en adelante: si los kilos de esa semana son 0 queda vacio; si no,
      (kilos acumulados desde la semana 18) / (huevos acumulados) * 12.
    TABLA = guia de estirpe (guias.py). PROM = promedio de incluidos (JS).
    """
    filas = model.fetch_conversion_acumulada()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    por_lote = {}
    for f in filas:
        if not f['lote']:
            continue
        if f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }
        por_lote.setdefault(f['lote'], []).append(f)

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}

    for lote, lista in por_lote.items():
        lista = sorted(lista, key=lambda x: x['sem_prod'])
        acum_kg = 0.0
        acum_huevos = 0.0
        primera = True

        for f in lista:
            sem = f['sem_prod']
            if sem is None:
                continue

            kg = _a_num(f['kg_sem']) or 0.0
            huevos = _a_num(f['prod_huevo_sem']) or 0.0
            acum_kg += kg
            acum_huevos += huevos

            if primera:
                # La primera semana (18) es la conversion semanal
                valor = _a_num(f['conv_sem_real'])
                primera = False
            elif kg == 0 or acum_huevos <= 0:
                # Sin kilos en la semana, o sin huevos acumulados: queda vacio
                valor = None
            else:
                valor = round((acum_kg / acum_huevos) * 12, 3)

            matriz[sem][lote] = valor

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: _guia_conv_a_kg(guias.GUIA_CONV_ACUM_TAB.get(s)) for s in semanas},
    }


def get_masa_semanal_detalle() -> dict:
    """Arma la matriz Semana x Lote de masa de huevo semanal (Excel H16).

    - Semana 18: consumo de agua por ave de la semana x huevos por ave alojada
      de esa misma semana.
    - Semana 19 en adelante: si el consumo de agua de la semana es 0 queda vacío;
      si no, consumo de agua por ave x (huevos por ave alojada de la semana).

    El consumo de agua y los huevos por ave salen del día 7 de cada semana:
    agua del día / saldo de aves para el agua, y huevos acumulados desde la
    semana 18 entre el AVES ENC de la ficha del lote (o el saldo de aves de
    la semana 17 si está vacío). Si tampoco hay, se usa no_pollitas_recibidas.
    """
    filas = model.fetch_masa_semanal()
    aves_enc = _aves_enc_haa(filas)

    meta = {}
    for f in filas:
        if not f['lote'] or f['lote'] in meta:
            continue
        fecha = f['fecha_recepcion']
        meta[f['lote']] = {
            'nombre': f['lote'],
            'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
            'aves_enc': aves_enc.get(f['lote']),
        }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})

    # Consumo de agua por ave del último día de cada semana (día = semana x 7)
    agua = {}
    for f in model.fetch_masa_semanal_agua(lotes):
        semana = f['dias'] // 7
        consumo = _a_num(f['consumo_agua'])
        saldo = _a_num(f['saldo_aves'])
        if consumo and saldo:
            agua.setdefault(f['lote'], {})[semana] = round(consumo * 1000.0 / saldo, 4)

    # Huevos producidos por lote y semana
    huevos_por_lote = {}
    for f in filas:
        if f['lote'] and f['sem_prod'] is not None:
            huevos_por_lote.setdefault(f['lote'], {})[f['sem_prod']] = _a_num(f['huevos']) or 0.0

    matriz = {s: {} for s in semanas}

    for lote in lotes:
        total_aves = aves_enc.get(lote) or 0
        por_semana = huevos_por_lote.get(lote, {})
        acum_huevos = 0.0
        haa_anterior = None
        primera = True

        for sem in sorted(por_semana.keys()):
            acum_huevos += por_semana[sem]
            haa = (acum_huevos / total_aves) if total_aves else None
            h7 = agua.get(lote, {}).get(sem)

            if primera:
                masa = (h7 * haa) if (h7 is not None and haa is not None) else None
                primera = False
            elif h7 in (None, 0) or haa is None or haa_anterior is None:
                masa = None
            else:
                masa = h7 * (haa - haa_anterior)

            matriz[sem][lote] = masa
            haa_anterior = haa

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_MASA_SEM.get(s) for s in semanas},
    }


def get_masa_acumulada_detalle() -> dict:
    """Arma la matriz Semana x Lote de masa de huevo acumulada (Excel H17).

    Es la suma de la masa semanal desde la semana 18. Si la semana no tiene
    masa, la acumulada también queda vacía.
    """
    semanal = get_masa_semanal_detalle()
    lotes = semanal['lotes']
    semanas = semanal['semanas']
    nombres = [l['nombre'] for l in lotes]

    matriz = {}
    acumulados = {}
    for sem in semanas:
        matriz[sem] = {}
        for lote in nombres:
            valor = semanal['matriz'].get(sem, {}).get(lote)
            if valor is None:
                matriz[sem][lote] = None
                continue
            acumulados[lote] = acumulados.get(lote, 0.0) + valor
            matriz[sem][lote] = acumulados[lote]

    return {
        'lotes': lotes,
        'semanas': semanas,
        'matriz': matriz,
        'tabla': {s: guias.GUIA_MASA_ACUM.get(s) for s in semanas},
    }


def get_primera_semana_levante_detalle() -> dict:
    """Arma las 4 matrices Dia (0-7) x Lote de H18.

    peso (con TABLA viva), uniformidad, consumo (con guia estatica)
    y mortalidad diaria. PROM aritmetico por JS en las 4.
    """
    filas = model.fetch_primera_semana_levante()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    dias = sorted({f['dia'] for f in filas if f['dia'] is not None})

    def matriz_de(clave):
        m = {d: {} for d in dias}
        for f in filas:
            if f['dia'] is None or not f['lote']:
                continue
            m[f['dia']][f['lote']] = _a_num(f[clave])
        return m

    tabla_peso = {d: guias.GUIA_PESO_DIA.get(d) for d in dias}

    return {
        'lotes': [meta[l] for l in lotes],
        'dias': dias,
        'peso': {'matriz': matriz_de('peso_real'), 'tabla': tabla_peso},
        'unif': {'matriz': matriz_de('porc_uniformidad'), 'tabla': {}},
        'consumo': {'matriz': matriz_de('consumo_gr_a_d'), 'tabla': dict(guias.GUIA_CONSUMO_DIA)},
        'mort': {'matriz': matriz_de('mortalidad'), 'tabla': {}},
        # Compatibilidad con el template actual (usa matriz/tabla de peso)
        'matriz': matriz_de('peso_real'),
        'tabla': tabla_peso,
    }


def _sin_cero(valor):
    """Un 0 significa "sin dato": se devuelve None para que salga vacío."""
    if valor is None:
        return None
    try:
        return None if float(valor) == 0 else valor
    except (TypeError, ValueError):
        return valor


# Variables de la serie semanal de levante (hoja H19).
VARIABLES_LEVANTE = (
    {'id': 'grad', 'titulo': 'Gr.A.D.', 'clave': 'grad_real',
     'decimales': 1, 'tabla': guias.GUIA_LEV_GRAD_TAB},
    {'id': 'peso', 'titulo': 'Peso', 'clave': 'peso_real',
     'decimales': 1, 'tabla': guias.GUIA_LEV_PESO_TAB},
    {'id': 'unif', 'titulo': 'Uniformidad', 'clave': 'unif',
     'decimales': 2, 'tabla': {}},
    {'id': 'mort_acum', 'titulo': '% Mort. acumulada', 'clave': 'mort_acum',
     'decimales': 2, 'tabla': {}},
    {'id': 'mort_sem', 'titulo': 'Mortalidad semanal', 'clave': 'mort_sem',
     'decimales': 2, 'tabla': {}},
    {'id': 'aves', 'titulo': 'N.° aves', 'clave': 'aves',
     'decimales': 0, 'tabla': {}},
    {'id': 'cons_acum', 'titulo': 'Consumo Acumulado', 'clave': 'cons_acum',
     'decimales': 0, 'tabla': {}},
)


def get_datos_levante(variables_param=None, lotes_param=None) -> dict:
    """Arma la vista Datos de Levante con una matriz Semana x Lote por variable.

    variables_param: ids de las variables a mostrar (None = todas).
    lotes_param: lotes de la matriz de consumo (None = todos).
    La serie semanal siempre muestra todos los lotes como columnas.
    """
    meta_lotes = _meta_todos_los_lotes()
    permitidos = set(meta_lotes.keys())

    todos = [t for t in model.fetch_levante_lotes() if t['lote'] in permitidos]

    # Se agregan los lotes registrados que todavía no tienen datos de levante,
    # para que aparezcan como columnas aunque estén vacíos.
    existentes = {t['lote'] for t in todos}
    for nombre, meta in meta_lotes.items():
        if nombre not in existentes:
            todos.append({
                'lote': nombre,
                'fecha_recepcion': meta.get('fecha_enc'),
                'aves_enc': meta.get('aves_enc'),
            })
    todos.sort(key=lambda t: t['lote'])
    todos = _aplicar_aves_enc_semana17(todos)

    nombres = [t['lote'] for t in todos]

    # Serie semanal de cada lote por separado, sin consolidar
    filas_por_lote = {}
    for f in model.fetch_levante_por_lote(nombres):
        filas_por_lote.setdefault(f['lote'], []).append(f)

    # Fila del día 0 de cada lote (viene de primera_semana)
    dia0_por_lote = {f['lote']: f for f in model.fetch_primera_semana_dia0(nombres)}

    filas_lote = {}
    for nombre in nombres:
        filas = []

        # Día 0: día de recepción, tomado de la tabla primera_semana
        dia0 = dia0_por_lote.get(nombre)
        if dia0:
            filas.append({
                'sem': 0,
                'grad_real': None,
                'peso_real': _sin_cero(_a_num(dia0['peso_real'])),
                'unif': _sin_cero(_a_num(dia0['unif'])),
                'mort_acum': _sin_cero(_a_num(dia0['mort_acum'])),
                'mort_sem': None,
                'aves': _sin_cero(_a_num(dia0['saldo'])),
                'cons_acum': None,
            })

        # La mortalidad semanal sale de la diferencia del % acumulado:
        # la semana 1 repite el acumulado y de la 2 en adelante se resta la anterior.
        acum_anterior = None
        es_primera_semana = True

        for f in filas_por_lote.get(nombre, []):
            acum = _a_num(f['mort_acum'])

            if es_primera_semana:
                mort_sem = acum
            elif acum is not None and acum_anterior is not None:
                mort_sem = round(acum - acum_anterior, 2)
            else:
                mort_sem = None

            es_primera_semana = False
            if acum is not None:
                acum_anterior = acum

            filas.append({
                'sem': f['sem'],
                'grad_real': _sin_cero(_a_num(f['grad_real'])),
                'peso_real': _sin_cero(_a_num(f['peso_real'])),
                'unif': _sin_cero(_a_num(f['unif'])),
                'mort_acum': _sin_cero(acum),
                'mort_sem': _sin_cero(mort_sem),
                'aves': _sin_cero(_a_num(f['saldo'])),
                'cons_acum': _sin_cero(_a_num(f.get('cons_acum'))),
            })

        # Se recortan las semanas del final que quedaron sin ningún dato
        claves = ('grad_real', 'peso_real', 'unif', 'mort_acum', 'aves', 'cons_acum')
        ultima = None
        for i, fila in enumerate(filas):
            if any(fila[k] is not None for k in claves):
                ultima = i
        if ultima is not None:
            filas = filas[:ultima + 1]
        else:
            filas = []

        filas_lote[nombre] = filas

    semanas = sorted({fila['sem'] for filas in filas_lote.values() for fila in filas})

    # Variables seleccionadas (None = todas; lista vacía = ninguna)
    if variables_param is None:
        seleccion = [v['id'] for v in VARIABLES_LEVANTE]
    else:
        pedidas = set(variables_param)
        seleccion = [v['id'] for v in VARIABLES_LEVANTE if v['id'] in pedidas]

    variables = []
    for definicion in VARIABLES_LEVANTE:
        if definicion['id'] not in seleccion:
            continue
        matriz = {sem: {lote: None for lote in nombres} for sem in semanas}
        for lote in nombres:
            for fila in filas_lote.get(lote, []):
                matriz[fila['sem']][lote] = fila[definicion['clave']]
        variables.append({
            'id': definicion['id'],
            'titulo': definicion['titulo'],
            'decimales': definicion['decimales'],
            'matriz': matriz,
            'tabla': {sem: definicion['tabla'].get(sem) for sem in semanas},
        })

    # Consumo en granja: se conserva tal cual, con los lotes indicados o todos.
    lotes_consumo = [l for l in (lotes_param or nombres) if l in nombres]
    consumo_filas = model.fetch_levante_consumo(lotes_consumo)
    semanas_consumo = sorted({f['sem'] for f in consumo_filas if f['sem'] is not None})
    matriz_consumo = {s: {} for s in semanas_consumo}
    for f in consumo_filas:
        if f['sem'] is None or not f['lote']:
            continue
        matriz_consumo[f['sem']][f['lote']] = _sin_cero(_a_num(f['consumo']))

    lotes_meta = []
    for t in todos:
        fecha = t.get('fecha_recepcion')
        lotes_meta.append({
            'nombre': t['lote'],
            'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
            'aves_enc': t.get('aves_enc'),
        })

    # Estado, variedad y fecha para el panel de lotes (columnas: viejo a nuevo).
    estados = lotes_clasificacion.fetch_clasificacion_lotes(nombres)
    for lote in lotes_meta:
        info = estados.get(lote['nombre'], {})
        lote['estado'] = info.get('estado', 'ACTIVO')
        lote['variedad'] = info.get('variedad') or ''
        lote['marca'] = info.get('marca_galpon') or ''
        lote['fecha'] = lote['fecha_enc']
    lotes_meta.sort(key=lambda l: (l.get('fecha') or '', l['nombre']))

    return {
        'todas_variables': [
            {'id': v['id'], 'titulo': v['titulo'], 'activo': v['id'] in seleccion}
            for v in VARIABLES_LEVANTE
        ],
        'activas': seleccion,
        'variables': variables,
        'semanas': semanas,
        'lotes': lotes_meta,
        'lotes_meta': lotes_meta,
        'consumo': {'semanas': semanas_consumo, 'matriz': matriz_consumo},
    }


def get_peso_huevo_detalle() -> dict:
    """Arma la matriz Semana x Lote de peso de huevo (peso_huevo_real).

    Sin columna TABLA (la hoja no trae guia). PROM = promedio
    aritmetico de incluidos (calculado por JS).
    """
    filas = model.fetch_peso_huevo()
    filas = _aplicar_aves_enc_semana17(filas)

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _a_num(f['peso_huevo_real'])

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
    }


def _matriz_clasificacion(filas: list, categorias) -> dict:
    """Arma la matriz Semana x Lote con 12 categorías por lote.

    Cada celda de `matriz[semana][lote]` es un diccionario {clave: valor}.
    Una categoría puede combinar varias columnas (ROTURA = TOTIA/O + YEMA).
    """
    meta = {}
    for f in filas:
        lote = f.get('lote')
        if not lote or lote in meta:
            continue
        fecha = f['fecha_recepcion']
        meta[lote] = {
            'nombre': lote,
            'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
            'aves_enc': f['aves_enc'],
        }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    con_dato = set()

    for f in filas:
        if f['sem_prod'] is None or not f.get('lote'):
            continue
        valores = {}
        for clave, _titulo, columnas in categorias:
            partes = [_a_num(f.get(columna)) for columna in columnas]
            presentes = [p for p in partes if p is not None]
            if not presentes:
                valores[clave] = None
                continue
            valores[clave] = sum(presentes)
            con_dato.add(f['lote'])
        matriz[f['sem_prod']][f['lote']] = valores

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'categorias': [{'clave': c[0], 'titulo': c[1]} for c in categorias],
        'matriz': matriz,
        'con_dato': sorted(con_dato),
    }


# Estructura de la hoja "% SEMANAL ROTURA DE HUEVO": 10 categorías + ROTURA
# (TOTIA/O + YEMA) + SEGUNDAS + % H Grande (JUM + EXTRA + AA).
CATEGORIAS_ROTURA = (
    ('JUM', 'JUM', ('porc_sem_jum',)),
    ('EXTRA', 'EXTRA', ('porc_sem_extra',)),
    ('AA', 'A A', ('porc_sem_aa',)),
    ('A', 'A', ('porc_sem_a',)),
    ('B', 'B', ('porc_sem_b',)),
    ('C', 'C', ('porc_sem_c',)),
    ('SUCIO', 'SUCIO', ('porc_sem_sucio',)),
    ('TOTIAO', 'TOTIA/O', ('porc_sem_totiao',)),
    ('YEMA', 'YEMA', ('porc_sem_yema',)),
    ('ROTURA', 'ROTURA', ('porc_sem_totiao', 'porc_sem_yema')),
    ('SEGUNDAS', 'SEGUNDAS', ('porc_sem_segundas',)),
    ('H_GRANDE', '% H Grande', ('porc_sem_jum', 'porc_sem_extra', 'porc_sem_aa')),
)

# Estructura de la hoja "% ACOMULADOS CLASIFICACIÓN": las mismas categorías
# acumuladas y, en la última columna, el peso promedio del huevo.
CATEGORIAS_ACUMULADA = (
    ('JUM', 'JUM', ('porc_acu_jum',)),
    ('EXTRA', 'EXTRA', ('porc_acu_extra',)),
    ('AA', 'A A', ('porc_acu_aa',)),
    ('A', 'A', ('porc_acu_a',)),
    ('B', 'B', ('porc_acu_b',)),
    ('C', 'C', ('porc_acu_c',)),
    ('SUCIO', 'SUCIO', ('porc_acu_sucio',)),
    ('TOTIAO', 'TOTIA/O', ('porc_acu_totiao',)),
    ('YEMA', 'YEMA', ('porc_acu_yema',)),
    ('ROTURA', 'ROTURA', ('porc_acu_totiao', 'porc_acu_yema')),
    ('SEGUNDAS', 'SEGUNDAS', ('porc_acu_segundas',)),
    ('PESO_H', 'Peso H. prom', ('peso_huevo_real',)),
)


def get_rotura_huevo_detalle() -> dict:
    """Clasificación semanal por lote (hoja "% SEMANAL ROTURA DE HUEVO").

    12 columnas por lote, igual que el Excel. ROTURA y % H Grande se calculan
    sumando sus componentes. Sin columna PROM (el Excel no la trae).
    """
    filas = _aplicar_aves_enc_semana17(model.fetch_rotura_huevo())
    return _matriz_clasificacion(filas, CATEGORIAS_ROTURA)


def get_acumulados_clasificadora_detalle(categoria: str = None) -> dict:
    """Clasificación acumulada por lote (hoja "% ACOMULADOS CLASIFICACIÓN").

    12 columnas por lote: las 11 categorías acumuladas y "Peso H. prom".
    El parámetro `categoria` se conserva por compatibilidad y no se usa.
    """
    filas = _aplicar_aves_enc_semana17(model.fetch_acumulados_clasificacion())
    return _matriz_clasificacion(filas, CATEGORIAS_ACUMULADA)


def matriz_grafico_clasificacion(datos: dict, clave: str = 'ROTURA') -> dict:
    """Matriz simple semana x lote de una categoría, para el gráfico histórico."""
    matriz = datos.get('matriz') or {}
    semanas = datos.get('semanas') or sorted(matriz)
    return {
        str(semana): {
            lote: (matriz.get(semana, {}).get(lote) or {}).get(clave)
            for lote in (matriz.get(semana) or {})
        }
        for semana in semanas
    }


def get_uniformidad_detalle() -> dict:
    """Arma la matriz Semana x Lote de % uniformidad (columna unif).

    Sin TABLA (la hoja no trae guia). PROM = promedio de incluidos.
    """
    filas = model.fetch_uniformidad()

    meta = {}
    for f in filas:
        if f['lote'] and f['lote'] not in meta:
            fecha = f['fecha_recepcion']
            meta[f['lote']] = {
                'nombre': f['lote'],
                'fecha_enc': fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else ''),
                'aves_enc': f['aves_enc'],
            }

    lotes = sorted(meta.keys())
    semanas = sorted({f['sem_prod'] for f in filas if f['sem_prod'] is not None})
    matriz = {s: {} for s in semanas}
    for f in filas:
        if f['sem_prod'] is None or not f['lote']:
            continue
        matriz[f['sem_prod']][f['lote']] = _a_num(f['unif'])

    return {
        'lotes': [meta[l] for l in lotes],
        'semanas': semanas,
        'matriz': matriz,
    }


# ---------------------------------------------------------------------------
# Se aplica la depuración común a todas las vistas de matriz.
# Así todas traen todos los lotes, dejan los ceros en blanco y no repiten
# los valores arrastrados hasta la última semana.
# ---------------------------------------------------------------------------
VISTAS_MATRIZ = (
    'get_huevos_semanal_detalle',
    'get_kilos_semanal_detalle',
    'get_mortalidad_semanal_detalle',
    'get_peso_aves_detalle',
    'get_consumo_agua_detalle',
    'get_saldo_aves_detalle',
    'get_porc_produccion_detalle',
    'get_mort_acumulada_detalle',
    'get_mort_semanal_detalle',
    'get_haa_detalle',
    'get_gramos_aves_detalle',
    'get_conv_semanal_detalle',
    'get_conv_acumulada_detalle',
    'get_masa_semanal_detalle',
    'get_masa_acumulada_detalle',
    'get_peso_huevo_detalle',
    'get_rotura_huevo_detalle',
    'get_uniformidad_detalle',
    'get_acumulados_clasificadora_detalle',
)

for _nombre_vista in VISTAS_MATRIZ:
    globals()[_nombre_vista] = _depurar_vista()(globals()[_nombre_vista])

# La primera semana se mide en días y no lleva recorte de semanas
_primera_semana_depurada = _depurar_vista(eje='dias', con_cortes=False)(
    get_primera_semana_levante_detalle
)


def get_primera_semana_levante_detalle():
    """Agrega el estado ACTIVO/CONCLUIDO a cada lote del panel."""
    datos = _primera_semana_depurada()
    nombres = [l['nombre'] for l in datos.get('lotes', [])]
    estados = lotes_clasificacion.fetch_clasificacion_lotes(nombres)
    for lote in datos.get('lotes', []):
        info = estados.get(lote['nombre'], {})
        lote['estado'] = info.get('estado', 'ACTIVO')
        lote['empresa'] = info.get('empresa')
        lote['levante_externo'] = info.get('levante_externo', False)
        lote['variedad'] = info.get('variedad')
    return datos

del _nombre_vista
