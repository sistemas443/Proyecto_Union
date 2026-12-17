# models/digestivo/schemas.py
"""Constantes y validacion de la evaluacion de sistema digestivo."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import UUID

PATRON_NUMERO = re.compile(r'^\d+(?:[.,]\d+)?$')
MAX_OBSERVACION = 400
DECIMAL_BASE = Decimal('0.01')

# Antes de esta fecha los catalogos de cabecera no eran obligatorios.
FECHA_CORTE_CATALOGOS = date(2026, 12, 1)

# Semanas habilitadas para registro y consulta.
SEMANAS_HABILITADAS = {6, 12}
SEMANA_ETIQUETA = {6: 'Semana 6', 12: 'Semana 12'}

# Reglas de color continuas (sin huecos decimales):
# rojo [2.00, 3.50), amarillo [3.50, 4.00), verde [4.00, 5.50].
# Las claves coinciden con las clases CSS dg-val-red / dg-val-yellow / dg-val-green.
REGLAS_COLOR = (
    (Decimal('2.00'), Decimal('3.50'), 'red', False),
    (Decimal('3.50'), Decimal('4.00'), 'yellow', False),
    (Decimal('4.00'), Decimal('5.50'), 'green', True),
)

ITEMS_FOTO = ('bolsa', 'bazo', 'molleja', 'intestino')
MAX_FOTOS_POR_ITEM = 3
MAX_FOTO_BYTES = 5 * 1024 * 1024
MIMES_PERMITIDOS = {'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp'}

# Rangos del parametro Intestino (formato LE-F 22).
# La longitud es una medida en cm; la relacion 4 y 5x es el parametro que
# lleva color (2.00-3.49 rojo, 3.50-3.99 amarillo, 4.00-5.50 verde).
RANGO_INTESTINO_CM = (Decimal('1'), Decimal('300'))
RANGO_RATIO_INTESTINO = (Decimal('2.00'), Decimal('5.50'))

# Porcentaje de molleja: misma regla de color del formato (2.00-5.50).
RANGO_PORC_MOLLEJA = (Decimal('2.00'), Decimal('5.50'))

ROLES_EDICION = {'Superadmin', 'PRODUCCION', 'Director de Planta'}
ROLES_ELIMINACION = {'Superadmin'}

# Rangos numericos realistas por variable. El cero se mantiene permitido como
# "dato omitido" (igual que antes); cualquier valor positivo debe caer dentro
# del rango. Los limites tambien se usan para validar en el frontend.
RANGOS_AVE = {
    'peso_ave_g': (Decimal('1'), Decimal('5000')),
    'longitud_ave_cm': (Decimal('1'), Decimal('100')),
    'longitud_patas_cm': (Decimal('1'), Decimal('100')),
    'peso_bolsa_g': (Decimal('0.01'), Decimal('100')),
    'peso_bazo_g': (Decimal('0.01'), Decimal('100')),
    'longitud_intestino_cm': (Decimal('1'), Decimal('300')),
    'peso_molleja_g': (Decimal('0.01'), Decimal('500')),
}

# Campos numericos obligatorios de cada ave y su limite superior razonable.
CAMPOS_AVE = {campo: rango[1] for campo, rango in RANGOS_AVE.items()}

ETIQUETAS_CAMPO = {
    'peso_ave_g': 'peso del ave',
    'longitud_ave_cm': 'longitud del ave',
    'longitud_patas_cm': 'longitud con patas',
    'peso_bolsa_g': 'peso de la bolsa',
    'tamano_bolsa': 'tamaño de la bolsa',
    'peso_bazo_g': 'peso del bazo',
    'longitud_intestino_cm': 'longitud del intestino',
    'peso_molleja_g': 'peso de la molleja',
}


class ErrorValidacion(ValueError):
    """Error de datos que se muestra al usuario tal cual."""

    def __init__(self, mensaje, campo=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campo = campo


class ErrorConflicto(ValueError):
    """Conflicto de unicidad (lote y semana ya evaluados)."""

    def __init__(self, mensaje, id_existente=None):
        super().__init__(mensaje)
        self.id_existente = id_existente


def normalizar_uuid(valor, campo='id_cliente'):
    """Valida y normaliza un UUID; devuelve None si viene vacio."""
    if valor is None or valor == '':
        return None
    if isinstance(valor, UUID):
        return str(valor)
    if not isinstance(valor, str):
        raise ErrorValidacion('El identificador de cliente no es válido.', campo)
    texto = valor.strip()
    if not texto:
        return None
    try:
        return str(UUID(texto))
    except (ValueError, AttributeError, TypeError):
        raise ErrorValidacion('El identificador de cliente no es válido.', campo)


def color_regla(valor):
    """Devuelve rojo/amarillo/verde aplicando rangos continuos."""
    if valor is None or valor == '':
        return None
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return None
    for minimo, maximo, color, incluye_maximo in REGLAS_COLOR:
        if numero < minimo:
            continue
        if numero < maximo or (incluye_maximo and numero == maximo):
            return color
    return None


def _limite_texto(valor):
    """Formatea un limite sin ceros decimales sobrantes (1, 0.01, 5000)."""
    texto = format(valor, 'f')
    if '.' in texto:
        texto = texto.rstrip('0').rstrip('.')
    return texto


def _observacion_limpia(texto):
    """Quita caracteres de control y recorta espacios externos."""
    limpio = str(texto).replace('\r\n', '\n').replace('\r', '\n')
    limpio = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', limpio)
    return limpio.strip()


def _numero(datos, campo, etiqueta_ave):
    if campo not in datos or datos[campo] in (None, ''):
        raise ErrorValidacion(f'Falta {ETIQUETAS_CAMPO[campo]} en {etiqueta_ave}.', campo)
    etiqueta = ETIQUETAS_CAMPO[campo]
    bruto = str(datos[campo]).strip()
    if not PATRON_NUMERO.match(bruto):
        raise ErrorValidacion(f'{etiqueta.capitalize()} no es un número válido en {etiqueta_ave}.', campo)
    try:
        valor = Decimal(bruto.replace(',', '.')).quantize(
            DECIMAL_BASE, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ErrorValidacion(f'{etiqueta.capitalize()} no es un número válido en {etiqueta_ave}.', campo)
    minimo, maximo = RANGOS_AVE[campo]
    if valor != 0 and valor < minimo:
        raise ErrorValidacion(
            f'{etiqueta.capitalize()} debe ser al menos {_limite_texto(minimo)} en '
            f'{etiqueta_ave} (o 0 para omitirlo).', campo)
    if valor > maximo:
        raise ErrorValidacion(
            f'{etiqueta.capitalize()} excede el máximo permitido de '
            f'{_limite_texto(maximo)} en {etiqueta_ave}.', campo)
    return valor


def normalizar_aves(aves):
    """Valida y normaliza las aves recibidas del formulario."""
    if not isinstance(aves, list) or not aves:
        raise ErrorValidacion('Debes registrar al menos un ave.')
    if len(aves) > 8:
        raise ErrorValidacion('El máximo es de 8 aves por evaluación.')

    numeros = []
    normalizadas = []
    for indice, ave in enumerate(aves, start=1):
        if not isinstance(ave, dict):
            raise ErrorValidacion('Formato de ave inválido.')
        try:
            numero = int(ave.get('numero_ave') or indice)
        except (TypeError, ValueError):
            raise ErrorValidacion('Número de ave inválido.')
        if numero < 1 or numero > 8:
            raise ErrorValidacion('El número de ave debe estar entre 1 y 8.')
        if numero in numeros:
            raise ErrorValidacion(f'El ave {numero} está repetida.')
        numeros.append(numero)

        etiqueta = f'el ave {numero}'
        limpia = {'numero_ave': numero}
        for campo in CAMPOS_AVE:
            limpia[campo] = _numero(ave, campo, etiqueta)

        minimo, maximo = RANGO_INTESTINO_CM
        if limpia['longitud_intestino_cm'] != 0 and not (minimo <= limpia['longitud_intestino_cm'] <= maximo):
            raise ErrorValidacion(
                f'La longitud del intestino debe estar entre {minimo:.0f} y '
                f'{maximo:.0f} cm en {etiqueta}.',
                'longitud_intestino_cm',
            )

        # Los ceros representan datos omitidos; no se validan contra el rango
        # de negocio ni se envían a la base de datos.
        similar_min, similar_max = RANGO_RATIO_INTESTINO
        if limpia['longitud_intestino_cm'] and limpia['longitud_ave_cm']:
            ratio = limpia['longitud_intestino_cm'] / limpia['longitud_ave_cm']
            if not (similar_min <= ratio <= similar_max):
                raise ErrorValidacion(
                    f'La relación intestino 4 y 5x del ave {numero} es '
                    f'{ratio:.2f} y debe estar entre {similar_min:.2f} y '
                    f'{similar_max:.2f}. Revisa la longitud del intestino o del ave.',
                    'longitud_intestino_cm',
                )

        molleja_min, molleja_max = RANGO_PORC_MOLLEJA
        if limpia['peso_molleja_g'] and limpia['peso_ave_g']:
            porc = limpia['peso_molleja_g'] / limpia['peso_ave_g'] * Decimal('100')
            if not (molleja_min <= porc <= molleja_max):
                raise ErrorValidacion(
                    f'El % de molleja del ave {numero} es {porc:.2f} y debe estar '
                    f'entre {molleja_min:.2f} y {molleja_max:.2f}. Revisa el peso '
                    'de la molleja o del ave.',
                    'peso_molleja_g',
                )

        tamano_bruto = ave.get('tamano_bolsa')
        if tamano_bruto in (None, ''):
            raise ErrorValidacion(f'Falta tamaño de la bolsa en {etiqueta}.', 'tamano_bolsa')
        texto_tamano = str(tamano_bruto).strip()
        if not PATRON_NUMERO.match(texto_tamano):
            raise ErrorValidacion(
                f'El tamaño de la bolsa debe ser un número entero entre 1 y 8 en {etiqueta} '
                'o ser 0 para omitirlo.', 'tamano_bolsa')
        try:
            tamano_decimal = Decimal(texto_tamano.replace(',', '.'))
        except (InvalidOperation, TypeError, ValueError):
            raise ErrorValidacion(f'Falta tamaño de la bolsa en {etiqueta}.', 'tamano_bolsa')
        if tamano_decimal != tamano_decimal.to_integral_value():
            raise ErrorValidacion(
                f'El tamaño de la bolsa debe ser un número entero entre 1 y 8 en {etiqueta} '
                'o ser 0 para omitirlo.',
                'tamano_bolsa',
            )
        tamano = int(tamano_decimal)
        if tamano != 0 and (tamano < 1 or tamano > 8):
            raise ErrorValidacion(f'El tamaño de la bolsa debe estar entre 1 y 8 en {etiqueta} o ser 0 para omitirlo.', 'tamano_bolsa')

        # Normalizar los ceros a NULL: son datos omitidos y no deben entrar
        # en los promedios ni en las restricciones de la base.
        for campo in CAMPOS_AVE:
            if limpia[campo] == 0:
                limpia[campo] = None
        limpia['tamano_bolsa'] = None if tamano == 0 else tamano

        observacion_bruta = ave.get('observacion')
        if observacion_bruta is None:
            observacion_bruta = ''
        elif not isinstance(observacion_bruta, str):
            observacion_bruta = str(observacion_bruta)
        observacion = _observacion_limpia(observacion_bruta)
        if len(observacion) > MAX_OBSERVACION:
            raise ErrorValidacion(
                f'La observación del ave {numero} supera el máximo de '
                f'{MAX_OBSERVACION} caracteres.', 'observacion')
        limpia['observacion'] = observacion or None
        id_cliente_ave = normalizar_uuid(ave.get('id_cliente'), 'id_cliente')
        if id_cliente_ave:
            limpia['id_cliente'] = id_cliente_ave
        normalizadas.append(limpia)

    normalizadas.sort(key=lambda a: a['numero_ave'])
    return normalizadas


def aves_a_json(aves):
    """Convierte Decimals a float para responder JSON."""
    salida = []
    for ave in aves:
        fila = dict(ave)
        for clave, valor in fila.items():
            if isinstance(valor, Decimal):
                fila[clave] = float(valor)
        salida.append(fila)
    return salida
