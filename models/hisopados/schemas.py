# models/hisopados/schemas.py
"""Constantes y validaciones del modulo de hisopados de arrastre."""

RESULTADOS = {
    'positivo': 'Positivo',
    'negativo': 'Negativo',
    'pendiente': 'Pendiente',
}

ROLES_LECTURA = {
    'Superadmin', 'Editor', 'Lector', 'PRODUCCION', 'Director de Planta',
}
ROLES_EDICION = ROLES_LECTURA - {'Lector'}
ROLES_ELIMINACION = {'Superadmin'}

MAX_FOTO_BYTES = 5 * 1024 * 1024
MIMES_PERMITIDOS = {
    'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp',
}
MAX_FOTOS_POR_MUESTRA = 5
TIPO_MUESTRA_DEFECTO = 'Hisopado de arrastre'


class ErrorValidacion(ValueError):
    """Error de datos que se muestra al usuario tal cual."""

    def __init__(self, mensaje, campo=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campo = campo
