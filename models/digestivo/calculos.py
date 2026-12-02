# models/digestivo/calculos.py
"""Calculos de la evaluacion de sistema digestivo.

Replica las formulas de la hoja SEMANA 6 del formato LE-F 22:
- Indice bursal = peso bolsa / peso ave * 1000
- % Molleja = peso molleja / peso ave * 100
- Intestino 4 y 5x = longitud intestino / longitud ave
- Promedio por columna = AVERAGE
- % molleja e intestino del promedio se recalculan con los promedios,
  igual que el Excel (no promediando los porcentajes individuales)
- Historico = GEOMEAN de los promedios de cada evaluacion
"""
from decimal import Decimal, ROUND_HALF_UP

DECIMAL_CERO = Decimal('0')


def a_decimal(valor):
    """Convierte un valor numerico a Decimal sin perder precision."""
    if valor is None or valor == '':
        return None
    if isinstance(valor, Decimal):
        return valor
    return Decimal(str(valor))


def redondear(valor, decimales=2):
    """Redondea con el criterio comercial (mitad hacia arriba)."""
    if valor is None:
        return None
    exponente = Decimal(1).scaleb(-decimales)
    return a_decimal(valor).quantize(exponente, rounding=ROUND_HALF_UP)


def indice_bursal(peso_bolsa_g, peso_ave_g):
    """Indice bursal en milesimas, como el Excel."""
    peso_bolsa = a_decimal(peso_bolsa_g)
    peso_ave = a_decimal(peso_ave_g)
    if not peso_bolsa or not peso_ave:
        return None
    return redondear(peso_bolsa / peso_ave * Decimal('1000'), 4)


def porc_molleja(peso_molleja_g, peso_ave_g):
    """Porcentaje de molleja respecto al peso del ave."""
    peso_molleja = a_decimal(peso_molleja_g)
    peso_ave = a_decimal(peso_ave_g)
    if not peso_molleja or not peso_ave:
        return None
    return redondear(peso_molleja / peso_ave * Decimal('100'), 4)


def ratio_intestino(longitud_intestino_cm, longitud_ave_cm):
    """Relacion longitud intestino / longitud ave (4 y 5x)."""
    intestino = a_decimal(longitud_intestino_cm)
    ave = a_decimal(longitud_ave_cm)
    if not intestino or not ave:
        return None
    return redondear(intestino / ave, 4)


def derivados(ave):
    """Agrega los tres valores calculados a un diccionario de ave."""
    resultado = dict(ave)
    resultado['indice_bursal'] = indice_bursal(ave.get('peso_bolsa_g'), ave.get('peso_ave_g'))
    resultado['porc_molleja'] = porc_molleja(ave.get('peso_molleja_g'), ave.get('peso_ave_g'))
    resultado['ratio_intestino'] = ratio_intestino(
        ave.get('longitud_intestino_cm'), ave.get('longitud_ave_cm')
    )
    return resultado


def promedio(valores):
    """Promedio aritmetico de una lista de numeros, ignorando vacios."""
    limpios = [a_decimal(v) for v in valores if v is not None and v != '']
    if not limpios:
        return None
    return sum(limpios, DECIMAL_CERO) / len(limpios)


def promedios_aves(aves):
    """Calcula los promedios de una evaluacion tal como el Excel."""
    if not aves:
        return {}

    columnas = (
        'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm', 'peso_bolsa_g',
        'indice_bursal', 'tamano_bolsa', 'peso_bazo_g', 'longitud_intestino_cm',
        'peso_molleja_g',
    )
    resultado = {col: promedio([a.get(col) for a in aves]) for col in columnas}

    # El Excel recalcula estos dos desde los promedios, no promediando los %.
    resultado['porc_molleja'] = porc_molleja(
        resultado.get('peso_molleja_g'), resultado.get('peso_ave_g')
    )
    resultado['ratio_intestino'] = ratio_intestino(
        resultado.get('longitud_intestino_cm'), resultado.get('longitud_ave_cm')
    )
    resultado['n_aves'] = len(aves)
    return resultado


def media_geometrica(valores):
    """Media geometrica de una lista de valores positivos."""
    limpios = [float(v) for v in valores if v is not None and float(v) > 0]
    if not limpios:
        return None
    producto = 1.0
    for valor in limpios:
        producto *= valor
    return producto ** (1.0 / len(limpios))


def historico_geometrico(promedios_por_evaluacion):
    """Geomean por variable a partir de los promedios de cada evaluacion."""
    claves = (
        'peso_ave_g', 'indice_bursal', 'tamano_bolsa', 'peso_bazo_g',
        'porc_molleja', 'ratio_intestino',
    )
    resultado = {}
    for clave in claves:
        valores = [p.get(clave) for p in promedios_por_evaluacion]
        resultado[clave] = redondear(media_geometrica(valores), 4) if valores else None
    resultado['n_evaluaciones'] = len(promedios_por_evaluacion)
    return resultado
