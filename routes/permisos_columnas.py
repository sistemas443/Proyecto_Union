"""Permisos por columna para las tablas de Producción.

Las columnas correspondientes a valores de tabla/TB (encabezados que dicen
TAB o TB) solo pueden ser modificadas por el rol Superadmin. Los demás roles
pueden seguir editando el resto de columnas, pero no estas.
"""
from flask import session

MENSAJE_TAB_TB_SUPERADMIN = 'Solo el rol Superadmin puede modificar las columnas TAB/TB.'

# Columnas resaltadas en verde (.celda-tabla) de /semanal cuyo nombre no
# contiene literalmente "tab" ni "tb".
COLUMNAS_SOLO_SUPERADMIN_EXTRA = {
    'suma_saldo_aves',
}


def es_columna_tab_tb(columna):
    """True si la columna corresponde a un valor TAB/TB o a una celda verde de /semanal."""
    nombre = str(columna or '').strip().lower()
    return ('tab' in nombre) or ('tb' in nombre) or (nombre in COLUMNAS_SOLO_SUPERADMIN_EXTRA)


def puede_editar_columna_tab_tb(columna):
    """True si el rol actual puede modificar la columna indicada."""
    if not es_columna_tab_tb(columna):
        return True
    return session.get('user_rol') == 'Superadmin'
