# models/permisos_roles.py
"""Utilidades centrales de permisos por rol.

El rol Lector y el rol Veterinario son de solo lectura. El rol Veterinario
ademas tiene acceso a los modulos de Produccion (ver rutas/routes.py y nav).
"""
import unicodedata

ROLES_SOLO_LECTURA = {'lector', 'veterinario'}


def normalizar_rol(rol):
    """Normaliza mayusculas, tildes y espacios para comparar nombres de rol."""
    texto = unicodedata.normalize('NFKD', str(rol or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return ' '.join(texto.lower().split())


def es_lector(rol=None):
    if rol is None:
        from flask import session
        rol = session.get('user_rol')
    return normalizar_rol(rol) == 'lector'


def es_veterinario(rol=None):
    if rol is None:
        from flask import session
        rol = session.get('user_rol')
    return normalizar_rol(rol).startswith('veterinario')


def es_rol_solo_lectura(rol=None):
    """True para roles de solo lectura (Lector y Veterinario)."""
    if rol is None:
        from flask import session
        rol = session.get('user_rol')
    return normalizar_rol(rol) in ROLES_SOLO_LECTURA or es_veterinario(rol)
