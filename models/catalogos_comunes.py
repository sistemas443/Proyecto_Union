# models/catalogos_comunes.py
"""Normalizacion y validacion de los catalogos compartidos."""
import re

CATALOGOS = {
    'cuidador': {
        'tabla': 'cuidador_aves',
        'etiqueta': 'el cuidador de aves',
        'duplicado': 'Ya existe un cuidador de aves con ese nombre (activo o inactivo).',
    },
    'responsable': {
        'tabla': 'catalogo_responsables',
        'etiqueta': 'el responsable',
        'duplicado': 'Ya existe un responsable con ese nombre (activo o inactivo).',
    },
    'quien_diligencia': {
        'tabla': 'catalogo_quien_diligencia',
        'etiqueta': 'la opción de quién diligencia',
        'duplicado': (
            'Ya existe una opción de quién diligencia con ese nombre '
            '(activa o inactiva).'
        ),
    },
}


def normalizar_texto(valor, limite=150, obligatorio=True, campo='nombre'):
    """Limpia extremos y colapsa espacios internos repetidos."""
    if valor is None:
        texto = ''
    elif isinstance(valor, str):
        texto = valor
    else:
        texto = str(valor)
    limpio = re.sub(r'\s+', ' ', texto).strip()
    if not limpio:
        if obligatorio:
            raise ValueError(f'El {campo} es obligatorio.')
        return None
    if len(limpio) > limite:
        raise ValueError(f'El {campo} no puede superar {limite} caracteres.')
    return limpio


def normalizar_nombre_catalogo(valor, limite=150):
    """Normaliza el nombre obligatorio de un catalogo compartido."""
    return normalizar_texto(valor, limite=limite, obligatorio=True, campo='nombre')


def normalizar_detalle_catalogo(valor, limite=120, campo='detalle'):
    """Normaliza un detalle opcional (galpon, cargo, etc.)."""
    return normalizar_texto(valor, limite=limite, obligatorio=False, campo=campo)


def mensaje_duplicado(tipo):
    datos = CATALOGOS.get(tipo)
    if not datos:
        return 'Ya existe un registro con ese nombre.'
    return datos['duplicado']


def validar_nombre_disponible(cursor, tipo, nombre, excluir_id=None):
    """Bloquea nombres repetidos en todos los registros, activos o inactivos."""
    datos = CATALOGOS.get(tipo)
    if not datos:
        raise ValueError('Tipo de catálogo no válido.')
    sql = (
        f"SELECT id FROM {datos['tabla']} "
        "WHERE LOWER(TRIM(nombre)) = LOWER(TRIM(%s))"
    )
    parametros = [nombre]
    if excluir_id is not None:
        sql += ' AND id <> %s'
        parametros.append(excluir_id)
    sql += ' LIMIT 1'
    cursor.execute(sql, tuple(parametros))
    if cursor.fetchone():
        raise ValueError(datos['duplicado'])


def mensaje_registro_en_uso(tipo, usos):
    """Mensaje claro cuando se intenta eliminar un registro referenciado."""
    datos = CATALOGOS.get(tipo) or {}
    etiqueta = datos.get('etiqueta', 'el registro')
    return (
        f'No se puede eliminar {etiqueta} porque está referenciado en {usos} '
        'registro(s) existentes. Recomendación: inactívelo para conservar el historial.'
    )
