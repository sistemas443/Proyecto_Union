# models/hisopados/schemas.py
"""Constantes y validaciones del modulo de hisopados de superficies."""

# Zonas / lugares generales donde se realizan los hisopados.
ZONAS = {
    'galpones': {
        'etiqueta': 'Galpones',
        'procesos': [
            'A · Antes de lavado',
            'B · Después de lavado',
            'C · Después de desinfección',
        ],
        'lugar_label': 'Galpón',
        'lugar_placeholder': 'Ej: Galpón 1',
        'punto_label': 'Toma de muestra',
        'punto_placeholder': 'Ej: Comederos, Jaulas, Bebederos',
        'puntos': ['Comederos', 'Jaulas', 'Niples y tuberías', 'Bebederos', 'Banda de gallinaza'],
        'punto_obligatorio': True,
    },
    'anaconda': {
        'etiqueta': 'Anaconda',
        'procesos': ['Después de lavado', '10 días después', '20 días después', '30 días después'],
        'lugar_label': 'Lugar / equipo',
        'lugar_placeholder': 'Ej: Anaconda 10, Banda de huevo 10',
        'punto_label': 'Punto (opcional)',
        'punto_placeholder': 'Opcional',
        'puntos': ['Anaconda', 'Banda de huevo'],
        'punto_obligatorio': False,
    },
    'clasificadora': {
        'etiqueta': 'Clasificadora',
        'procesos': ['Antes de lavado', 'Después de lavado'],
        'lugar_label': 'Lugar / determinación',
        'lugar_placeholder': 'Ej: Mesa acumuladora, Orientador, Transportador, Salida 1',
        'punto_label': 'Punto (opcional)',
        'punto_placeholder': 'Opcional',
        'puntos': ['Mesa acumuladora', 'Orientador', 'Transportador', 'Salida 1', 'Salida 8'],
        'punto_obligatorio': False,
    },
}

SEDES = {
    'LOURDES': 'Lourdes',
    'VARGAS': 'Vargas',
}

DETECCIONES = ('Se aisló', 'No se aisló')

# Indicadores disponibles para la comparativa del consolidado.
# (clave, etiqueta, tipo, unidad)
INDICADORES = (
    ('salmonella_recuento', 'Recuento de Salmonella en superficies', 'recuento', 'UFC'),
    ('escherichia_recuento', 'Recuento de Escherichia coli en superficies', 'recuento', 'UFC'),
    ('coliformes_recuento', 'Recuento de coliformes totales en superficies', 'recuento', 'UFC'),
    ('mohos_recuento', 'Recuento de Mohos y levaduras', 'recuento', 'UFC'),
    ('salmonella_pos', 'Detección de Salmonella (% positivas)', 'porcentaje', '%'),
    ('escherichia_pos', 'Detección de Escherichia coli (% positivas)', 'porcentaje', '%'),
    ('coliformes_pos', 'Detección de coliformes (% positivas)', 'porcentaje', '%'),
    ('pseudomonas_pos', 'Detección de Pseudomonas (% positivas)', 'porcentaje', '%'),
    ('mohos_pos', 'Detección de Mohos y levaduras (% positivas)', 'porcentaje', '%'),
)

AGRUPACIONES = {
    'zona': 'Zona',
    'lugar': 'Lugar / sitio',
    'sede': 'Sede',
    'proceso': 'Proceso / condición',
}

ROLES_LECTURA = {
    'Superadmin', 'Editor', 'Lector', 'PRODUCCION', 'Director de Planta',
    'Veterinario',
}
ROLES_EDICION = ROLES_LECTURA - {'Lector', 'Veterinario'}
ROLES_ELIMINACION = {'Superadmin'}

MAX_FOTO_BYTES = 5 * 1024 * 1024
MIMES_PERMITIDOS = {
    'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp',
}
MAX_FOTOS_POR_MUESTRA = 5


class ErrorValidacion(ValueError):
    """Error de datos que se muestra al usuario tal cual."""

    def __init__(self, mensaje, campo=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campo = campo
