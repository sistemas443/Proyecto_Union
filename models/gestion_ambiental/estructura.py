"""
Estructura de navegacion del modulo de Gestion Ambiental.

Define el hub de tres tarjetas y los cinco consolidados de empresa que cuelgan
de General. La logica de calculo de cada consolidado se conectara en la
siguiente iteracion; aqui solo se declaran sus fuentes y bloques previstos.
"""

from models.gestion_ambiental.general import LINEAS_GENERAL

# Tarjetas del hub /ga. El orden es el que ve el usuario.
MODULOS_HUB = [
    {
        'clave': 'general',
        'nombre': 'General',
        'descripcion': (
            'Consolidados de toda la empresa: equipos, energía, Natuabono, '
            'residuos y combustibles.'
        ),
        'icono': 'bx-globe',
    },
    {
        'clave': 'produccion',
        'nombre': LINEAS_GENERAL['produccion']['nombre'],
        'descripcion': LINEAS_GENERAL['produccion']['descripcion'],
        'icono': LINEAS_GENERAL['produccion']['icono'],
    },
    {
        'clave': 'levante',
        'nombre': LINEAS_GENERAL['levante']['nombre'],
        'descripcion': LINEAS_GENERAL['levante']['descripcion'],
        'icono': LINEAS_GENERAL['levante']['icono'],
    },
]

# Consolidados de empresa que se muestran dentro de General.
# `estado` es informativo: sin_fuente (no hay origen de datos), parcial
# (algunas fuentes) o fuentes (origenes disponibles, calculo pendiente).
MODULOS_GENERAL = [
    {
        'clave': 'hoja-vida-equipos',
        'nombre': 'Hoja de vida equipos',
        'descripcion': 'Inventario, mantenimiento y estado de los equipos de la empresa.',
        'icono': 'bx-clipboard',
        'estado': 'sin_fuente',
        'fuentes': [],
        'bloques': [
            'Inventario de equipos',
            'Plan de mantenimiento',
            'Historial de intervenciones',
        ],
    },
    {
        'clave': 'energia-empresa',
        'nombre': 'Consumo total de energía empresa',
        'descripcion': 'Energía eléctrica consumida en Producción y Levante.',
        'icono': 'bx-bolt-circle',
        'estado': 'parcial',
        'fuentes': [
            {'linea': 'produccion', 'tema': 'energia'},
        ],
        'bloques': [
            'Consumo total kWh',
            'Consumo por huevo',
            'Comparativo por línea',
        ],
    },
    {
        'clave': 'lotes-natuabono',
        'nombre': 'Lotes Natuabono',
        'descripcion': 'Lotes de abono producidos y kilogramos generados.',
        'icono': 'bx-leaf',
        'estado': 'sin_fuente',
        'fuentes': [],
        'bloques': [
            'Lotes producidos',
            'Kilogramos de abono',
            'Destino y ventas',
        ],
    },
    {
        'clave': 'total-residuos',
        'nombre': 'Total de residuos',
        'descripcion': 'Residuos orgánicos, ordinarios, especiales y reciclables.',
        'icono': 'bx-recycle',
        'estado': 'fuentes',
        'fuentes': [
            {'linea': 'produccion', 'tema': 'residuos'},
            {'linea': 'levante', 'tema': 'residuos'},
        ],
        'bloques': [
            'Total generado',
            'Porcentaje de aprovechamiento',
            'Comparativo por línea',
        ],
    },
    {
        'clave': 'gasto-combustibles',
        'nombre': 'Gasto de combustibles',
        'descripcion': 'Gasolina, ACPM y GLP de toda la operación.',
        'icono': 'bx-gas-pump',
        'estado': 'fuentes',
        'fuentes': [
            {'linea': 'produccion', 'tema': 'combustibles'},
            {'linea': 'levante', 'tema': 'combustibles'},
        ],
        'bloques': [
            'Gasolina',
            'ACPM',
            'GLP (solo Levante)',
        ],
    },
]

MODULOS_GENERAL_POR_CLAVE = {m['clave']: m for m in MODULOS_GENERAL}


def modulo_general(clave):
    """Devuelve la definicion de un consolidado o None si no existe."""
    return MODULOS_GENERAL_POR_CLAVE.get((clave or '').strip().lower())
