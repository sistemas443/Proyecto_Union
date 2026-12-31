# models/talento_humano/texto.py
"""Utilidades de normalización de opciones seleccionables (Talento Humano).

Todas las opciones de listas se guardan en MAYÚSCULAS y sin tildes para que
los indicadores y filtros de búsqueda no se dividan por variantes de texto.
"""
import unicodedata


def normalizar_opcion(valor):
    """Devuelve el texto en MAYÚSCULAS y sin diacríticos (tildes, diéresis, ñ→N)."""
    if valor is None:
        return None
    s = str(valor).strip()
    if not s:
        return s
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return s.upper()


def normalizar_lista_opciones(valor):
    """Normaliza una lista separada por comas (p. ej. 'Física, Múltiple')."""
    if valor is None:
        return None
    partes = [p.strip() for p in str(valor).split(',') if p.strip()]
    if not partes:
        return None
    return ', '.join(normalizar_opcion(p) for p in partes)
