"""Datos consolidados de Evaluacion del Sistema Digestivo (Semana 6 y 12)."""
from decimal import Decimal

from models.digestivo import model as digestivo_model
from models.digestivo import services
from models.digestivo.schemas import color_regla

SEMANAS = (6, 12)

# Misma precision que la tarjeta "Promedios geometricos" de la evaluacion.
DECIMALES_GEOMEAN = 2

# Las 11 variables del PBIX, en el orden de la vista.
# Los colores son para encabezados/filtros, sin naranja ni azul de genetica.
VARIABLES = (
    {'clave': 'peso_ave_g', 'titulo': 'Peso ave', 'unidad': 'g',
     'decimales': 0, 'color': '#2e7d32'},
    {'clave': 'longitud_ave_cm', 'titulo': 'Longitud ave', 'unidad': 'cm',
     'decimales': 1, 'color': '#6a1b9a'},
    {'clave': 'longitud_patas_cm', 'titulo': 'Longitud ave con patas', 'unidad': 'cm',
     'decimales': 1, 'color': '#f9a825'},
    {'clave': 'peso_bolsa_g', 'titulo': 'Peso bolsa', 'unidad': 'g',
     'decimales': 2, 'color': '#ad1457'},
    {'clave': 'indice_bursal', 'titulo': 'Índice bursal', 'unidad': '',
     'decimales': 4, 'color': '#00838f'},
    {'clave': 'tamano_bolsa', 'titulo': 'Tamaño bolsa', 'unidad': '1-8',
     'decimales': 0, 'color': '#4e342e'},
    {'clave': 'peso_bazo_g', 'titulo': 'Peso bazo', 'unidad': 'g',
     'decimales': 2, 'color': '#37474f'},
    {'clave': 'longitud_intestino_cm', 'titulo': 'Longitud intestino', 'unidad': 'cm',
     'decimales': 1, 'color': '#c2185b'},
    {'clave': 'peso_molleja_g', 'titulo': 'Peso molleja', 'unidad': 'g',
     'decimales': 2, 'color': '#827717'},
    {'clave': 'porc_molleja', 'titulo': '% Molleja', 'unidad': '%',
     'decimales': 2, 'color': '#00695c'},
    {'clave': 'ratio_intestino', 'titulo': 'Intestino 4-5x', 'unidad': '',
     'decimales': 2, 'color': '#7b1fa2'},
)


def _num(valor):
    """Convierte Decimal/str a float para JSON."""
    if valor is None:
        return None
    if isinstance(valor, Decimal):
        return float(valor)
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _fecha(valor):
    """Fecha ISO corta o cadena vacia."""
    if not valor:
        return ''
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()[:10]
    return str(valor)[:10]


def _variedad(valor):
    """Normaliza la variedad para agruparla por genetica."""
    texto = (valor or '').strip().upper()
    if 'HY LINE' in texto or 'HY-LINE' in texto:
        return 'HY LINE BROWN'
    if 'LOHMANN' in texto:
        return 'LOHMANN BROWN'
    return texto


def _promedios(datos):
    """Solo las variables de la vista, con colores condicionales."""
    if not datos:
        return {}
    salida = {var['clave']: _num(datos.get(var['clave'])) for var in VARIABLES}
    for clave in ('color_molleja', 'color_intestino'):
        if datos.get(clave):
            salida[clave] = datos[clave]
    return salida


def _fila_ave(ave):
    """Valores de una ave para la tabla horizontal."""
    fila = {'numero_ave': ave.get('numero_ave')}
    for var in VARIABLES:
        fila[var['clave']] = _num(ave.get(var['clave']))
    fila['color_molleja'] = color_regla(ave.get('porc_molleja'))
    fila['color_intestino'] = color_regla(ave.get('ratio_intestino'))
    return fila


def _geomean(datos):
    """Promedios geometricos generales y conteos de inclusion."""
    salida = {var['clave']: _num(datos.get(var['clave'])) for var in VARIABLES}
    for clave in ('color_molleja', 'color_intestino',
                  'evaluaciones_incluidas', 'evaluaciones_excluidas'):
        salida[clave] = datos.get(clave)
    return salida


def get_digestivo_semana(semana):
    """Payload independiente de una semana (6 o 12).

    Carga evaluaciones, aves y fechas semanales una sola vez y reutiliza
    esos datos en memoria para el listado y para el promedio geometrico.
    """
    if semana not in SEMANAS:
        semana = 6

    # Vista consolidada: sin filtro de empresa ni de estado.
    # Deben aparecer todos los lotes de la semana y la seleccion manda.
    lotes = services.listar_lotes(semana)
    evaluaciones_raw = digestivo_model.listar_evaluaciones(semana)
    aves_por_evaluacion = digestivo_model.aves_de_evaluaciones(
        [e['id'] for e in evaluaciones_raw])
    referencias = digestivo_model.fechas_semanales(semana)
    evaluaciones = services.listar_evaluaciones(
        semana,
        evaluaciones=evaluaciones_raw,
        aves_por_evaluacion=aves_por_evaluacion,
        referencias=referencias,
    )
    geomean = services.historico_semana(
        semana,
        evaluaciones=evaluaciones_raw,
        aves_por_evaluacion=aves_por_evaluacion,
        referencias=referencias,
    )
    por_lote = {e['lote']: e for e in evaluaciones}

    filas = []
    for lote in lotes:
        evaluacion = por_lote.get(lote['lote'])
        aves_evaluacion = aves_por_evaluacion.get(evaluacion['id'], []) if evaluacion else []
        filas.append({
            'lote': lote['lote'],
            'variedad': _variedad(lote.get('variedad')),
            'marca_galpon': (lote.get('marca_galpon') or '').strip(),
            'estado': lote.get('estado') or 'ACTIVO',
            'fecha': evaluacion['fecha'] if evaluacion else '',
            'n_aves': evaluacion['n_aves'] if evaluacion else None,
            'promedios': _promedios(evaluacion['promedios']) if evaluacion else {},
            'aves': [_fila_ave(a) for a in aves_evaluacion],
            'incompleta': bool(evaluacion.get('incompleta')) if evaluacion else None,
            'desfasada': bool(evaluacion.get('desfasada')) if evaluacion else None,
            'id_evaluacion': evaluacion['id'] if evaluacion else None,
            'ya_evaluado': bool(evaluacion),
        })

    panel = [{
        'nombre': lote['lote'],
        'estado': lote.get('estado') or 'ACTIVO',
        'variedad': _variedad(lote.get('variedad')),
        'marca_galpon': (lote.get('marca_galpon') or '').strip(),
        'fecha': _fecha(lote.get('fecha_recepcion')),
        'fecha_enc': _fecha(lote.get('fecha_encasetamiento')),
    } for lote in lotes]

    geneticas = sorted({f['variedad'] for f in filas if f['variedad']})

    return {
        'semana': semana,
        'decimales_geomean': DECIMALES_GEOMEAN,
        'variables': list(VARIABLES),
        'geomean': _geomean(geomean),
        'filas': filas,
        'lotes': panel,
        'geneticas': geneticas,
        'total_lotes': len(filas),
    }
