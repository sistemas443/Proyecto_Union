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

from models.digestivo.schemas import RANGOS_AVE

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


CAMPOS_GEOMEAN = (
    'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm', 'peso_bolsa_g',
    'indice_bursal', 'tamano_bolsa', 'peso_bazo_g', 'longitud_intestino_cm',
    'peso_molleja_g', 'porc_molleja', 'ratio_intestino',
)
RANGOS_PROMEDIO = {
    'peso_ave_g': RANGOS_AVE['peso_ave_g'],
    'longitud_ave_cm': RANGOS_AVE['longitud_ave_cm'],
    'longitud_patas_cm': RANGOS_AVE['longitud_patas_cm'],
    'peso_bolsa_g': RANGOS_AVE['peso_bolsa_g'],
    'indice_bursal': (Decimal('0.01'), Decimal('30')),
    'tamano_bolsa': (Decimal('1'), Decimal('8')),
    'peso_bazo_g': RANGOS_AVE['peso_bazo_g'],
    'longitud_intestino_cm': RANGOS_AVE['longitud_intestino_cm'],
    'peso_molleja_g': RANGOS_AVE['peso_molleja_g'],
    'porc_molleja': (Decimal('2.00'), Decimal('5.50')),
    'ratio_intestino': (Decimal('2.00'), Decimal('5.50')),
}
RANGOS_GEOMEAN = {campo: RANGOS_PROMEDIO[campo] for campo in CAMPOS_GEOMEAN}
RANGO_PORC_MOLLEJA_GEOMEAN = RANGOS_PROMEDIO['porc_molleja']
RANGO_RATIO_INTESTINO_GEOMEAN = RANGOS_PROMEDIO['ratio_intestino']


CAMPOS_INCOMPLETOS = (
    ('peso_ave_g', 'Peso ave'),
    ('indice_bursal', 'Índice bursal'),
    ('porc_molleja', '% Molleja'),
    ('ratio_intestino', 'Intestino 4 y 5x'),
)


def evaluacion_incompleta(aves):
    """Devuelve si alguna ave tiene un dato principal omitido o en cero.

    Solo se revisan peso, índice bursal, % molleja e intestino 4 y 5x.
    La longitud con patas y las demás mediciones no marcan la evaluación
    como incompleta ni la excluyen de los promedios geométricos.
    """
    faltantes = []
    for ave in aves or []:
        for campo, etiqueta in CAMPOS_INCOMPLETOS:
            valor = a_decimal(ave.get(campo))
            if valor is None or valor <= 0:
                faltantes.append({
                    'numero_ave': ave.get('numero_ave'),
                    'campo': campo,
                    'etiqueta': etiqueta,
                })
    return bool(faltantes), faltantes


def evaluacion_apta_geomean(aves):
    """Indica si una evaluacion aporta algun dato valido a los promedios.

    Los datos vacios, los ceros y los valores fuera de escala se omiten de
    forma puntual. Solo se excluye la evaluacion completa cuando no aporta
    ningun valor valido a las variables del geomean (por ejemplo, un registro
    historico completamente en cero, vacio o fuera de escala).
    """
    if not aves:
        return False, ['sin aves']

    validos = 0
    for ave in aves:
        for campo in CAMPOS_GEOMEAN:
            valor = a_decimal(ave.get(campo))
            if valor is None or valor <= 0:
                continue
            minimo, maximo = RANGOS_PROMEDIO[campo]
            if minimo <= valor <= maximo:
                validos += 1

    if validos == 0:
        return False, ['sin datos válidos']
    return True, []


def promedio(valores, campo=None):
    """Promedio aritmetico de datos validos mayores que cero.

    Si se indica ``campo``, tambien se descartan los valores fuera del rango
    biologico/logico definido para ese parametro. El divisor es siempre la
    cantidad de datos que realmente pasaron el filtro.
    """
    rango = RANGOS_PROMEDIO.get(campo) if campo else None
    limpios = []
    for valor in valores:
        numero = a_decimal(valor)
        if numero is None or numero <= 0:
            continue
        if rango and not (rango[0] <= numero <= rango[1]):
            continue
        limpios.append(numero)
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
    resultado = {col: promedio([a.get(col) for a in aves], col) for col in columnas}

    # El Excel recalcula estos dos desde los promedios, no promediando los %.
    porc = porc_molleja(resultado.get('peso_molleja_g'), resultado.get('peso_ave_g'))
    rango_porc = RANGOS_PROMEDIO['porc_molleja']
    resultado['porc_molleja'] = (
        porc if porc is not None and rango_porc[0] <= porc <= rango_porc[1] else None
    )
    ratio = ratio_intestino(resultado.get('longitud_intestino_cm'), resultado.get('longitud_ave_cm'))
    rango_ratio = RANGOS_PROMEDIO['ratio_intestino']
    resultado['ratio_intestino'] = (
        ratio if ratio is not None and rango_ratio[0] <= ratio <= rango_ratio[1] else None
    )
    resultado['n_aves'] = len(aves)
    return resultado


def media_geometrica(valores, rango=None):
    """Media geometrica de valores positivos, opcionalmente dentro de rango."""
    limpios = []
    minimo = float(rango[0]) if rango else None
    maximo = float(rango[1]) if rango else None
    for valor in valores:
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            continue
        if numero <= 0:
            continue
        if rango and not (minimo <= numero <= maximo):
            continue
        limpios.append(numero)
    if not limpios:
        return None
    producto = 1.0
    for valor in limpios:
        producto *= valor
    return producto ** (1.0 / len(limpios))


def historico_geometrico(promedios_por_evaluacion):
    """Geomean por variable a partir de los promedios de cada evaluacion."""
    claves = CAMPOS_GEOMEAN
    resultado = {}
    for clave in claves:
        rango = RANGOS_PROMEDIO.get(clave)
        valores = [p.get(clave) for p in promedios_por_evaluacion]
        resultado[clave] = (
            media_geometrica(valores, rango) if valores else None
        )
    resultado['n_evaluaciones'] = len(promedios_por_evaluacion)
    return resultado
