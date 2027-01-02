# -*- coding: utf-8 -*-
"""Lógica de negocio y validaciones del módulo Serologías (Fase 1)."""
from __future__ import annotations

import copy
import io
import math
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Mapping
from urllib.parse import urlencode

import psycopg2
import psycopg2.extras
from psycopg2 import errors as pg_errors

from models.auditoria.services import registrar_cambio
from models.base import get_db_connection
from models.catalogos_comunes import (
    mensaje_duplicado, normalizar_nombre_catalogo, validar_nombre_disponible,
)
from models.serologias import adjuntos, model, pdf_lectura
from models.serologias.schemas import (
    CATALOGO_PERSONAS,
    CATALOGOS_RAPIDOS,
    CODIGO_MAX,
    CUTOFF_SP_MAX,
    CV_MAX,
    DuplicadoError,
    ENFERMEDADES_ALERTA_POSITIVOS,
    ErrorValidacion,
    ETIQUETAS_CAMPO,
    FECHA_MINIMA,
    G_FIELDS,
    GRANJA_MAX,
    HISTOGRAM_BINS,
    KIT_TONOS_ESPECIALES,
    KIT_TONOS_PALETA,
    KIT_TONOS_TOTAL,
    LOTE_KIT_MAX,
    MOTIVO_MUESTREO_MAX,
    MOTIVO_ANULACION_MAX,
    MOTIVOS_MUESTREO,
    NUMERO_MAX,
    OBSERVACIONES_MAX,
    PG_RESALTADOS,
    REPORTE_LAB_MAX,
    RESALTADO_CAMPOS,
    RESALTADOS_VALIDOS,
    SEMANA_MAX,
    SEMANA_MIN,
    SMALLINT_MAX,
    SUBUBICACION_MAX,
    TABLAS_CATALOGO,
    TRATAMIENTO_MAX,
    VACUNA_VIA_MAX,
)

PATRON_FECHA = re.compile(r'^\d{4}-\d{2}-\d{2}$')
PATRON_NUMERO = re.compile(r'^\d+(?:[.,]\d+)?$')
CENTAVO = Decimal('0.01')
SIN_ESPECIFICAR = 'Sin especificar'
SIN_ESPECIFICAR_FILTRO = 'sin_especificar'

# Caché en memoria de las opciones de filtros del listado. Se invalida de
# forma exacta en cada alta/edición/anulación de medición y en cada cambio
# de catálogos de Serologías.
_CACHE_OPCIONES_FILTROS: dict[tuple, dict] = {}
_CACHE_OPCIONES_VERSION = 0


def invalidar_cache_opciones() -> None:
    """Vacía la caché de opciones cuando cambian datos que la alimentan."""
    global _CACHE_OPCIONES_VERSION
    _CACHE_OPCIONES_VERSION += 1
    _CACHE_OPCIONES_FILTROS.clear()


def _clave_cache_opciones(filtros: Mapping) -> tuple:
    def _norm(valor):
        if isinstance(valor, (list, tuple)):
            return tuple(str(item) for item in valor)
        if valor is None:
            return None
        return str(valor)

    claves = (
        'lotes', 'semana', 'fecha', 'id_enfermedad', 'id_laboratorio',
        'id_kit', 'codigo', 'incluir_anuladas',
    )
    datos = filtros or {}
    return (
        _CACHE_OPCIONES_VERSION,
        tuple((clave, _norm(datos.get(clave))) for clave in claves),
    )


def _es_sin_especificar(valor) -> bool:
    """True cuando el valor corresponde a la opción especial Sin especificar."""
    return str(valor or '').strip().lower() in (
        'sin_especificar', 'sin-especificar',
    )


def _texto_catalogo_sin_especificar(valor) -> str:
    """Devuelve el nombre del catálogo o Sin especificar cuando es NULL/vacío."""
    texto = str(valor or '').strip()
    return texto or SIN_ESPECIFICAR


def _id_catalogo_json(valor):
    """Conserva el centinela Sin especificar o convierte el id a entero."""
    if _es_sin_especificar(valor):
        return SIN_ESPECIFICAR_FILTRO
    return int(valor or 0)

# Regla "Sombra" clínica por (Lote, Enfermedad): la cantidad de columnas
# contiguas de g0..g18 depende de la enfermedad y se centra en el promedio
# ponderado de la concentración del grupo.
SOMBRA_ANCHOS_ENFERMEDAD = {
    'NDV': 9,
    'NEWCASTLE': 9,
    'IBV': 8,
    'BRONQUITIS INFECCIOSA AVIAR': 8,
    'ILT': 4,
    'LARINGOTRAQUEITIS AVIAR': 4,
    'MS': 4,
    'MYCOPLASMA SYNOVIAE': 4,
    'MG': 4,
    'MYCOPLASMA GALLISEPTICUM': 4,
    'AMPV': 4,
    'PNEUMOVIRUS AVIAR': 4,
    'IBD': 4,
    'GUMBORO': 4,
}
SOMBRA_ANCHO_ENFERMEDAD_DEFECTO = 9

ETIQUETA_CATALOGO = {
    'enfermedad': 'enfermedad',
    'laboratorio': 'laboratorio',
    'kit': 'kit ELISA',
}
MENSAJE_CATALOGO = {
    'enfermedad': 'Selecciona una enfermedad válida.',
    'laboratorio': 'Selecciona un laboratorio válido.',
    'kit': 'Selecciona un kit ELISA válido.',
}


# ---------------------------------------------------------------------------
# Utilidades de conversión y formato
# ---------------------------------------------------------------------------
def _fecha_iso(valor) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor).strip()
    return texto[:10] if texto else None


def _fecha_display(valor) -> str:
    if isinstance(valor, datetime):
        valor = valor.date()
    if isinstance(valor, date):
        return valor.strftime('%d/%m/%Y')
    texto = str(valor or '')[:10]
    if len(texto) == 10 and texto[4] == '-' and texto[7] == '-':
        return f'{texto[8:10]}/{texto[5:7]}/{texto[0:4]}'
    return texto or '—'


def _fecha_hora_display(valor) -> str:
    if isinstance(valor, datetime):
        return valor.strftime('%d/%m/%Y %H:%M')
    if isinstance(valor, date):
        return valor.strftime('%d/%m/%Y')
    return str(valor or '') or '—'


def _decimal_texto(valor) -> str:
    if valor is None or str(valor).strip() == '':
        return ''
    try:
        numero = Decimal(str(valor)).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return str(valor)
    return f'{numero:.2f}'


def _formato_miles(valor) -> str:
    """Formato de métricas de títulos con separador de miles (ej. 15,230)."""
    if valor is None or str(valor).strip() == '':
        return ''
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return str(valor)
    if not numero.is_finite():
        return str(valor)
    if numero == numero.to_integral_value():
        return f'{int(numero):,}'
    return f'{numero.quantize(CENTAVO, rounding=ROUND_HALF_UP):,.2f}'


def _formato_cv(valor) -> str:
    """Formato de % CV con un decimal fijo (ej. 28.7)."""
    if valor is None or str(valor).strip() == '':
        return ''
    try:
        numero = Decimal(str(valor)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return str(valor)
    return f'{numero:.1f}'


def _numero_json(valor):
    if valor is None or str(valor).strip() == '':
        return None
    try:
        return float(Decimal(str(valor)))
    except (InvalidOperation, ValueError):
        return None


def _clave_orden_natural(texto: str) -> tuple:
    """Orden natural para etiquetas de lote: 53, 56, 57-7, 57-10, 64-11."""
    partes = re.split(r'(\d+)', str(texto or '').strip().upper())
    return tuple(
        (0, int(parte)) if parte.isdigit() else (1, parte)
        for parte in partes if parte != ''
    )


def _tono_kit(nombre, id_kit=None) -> int:
    """Asigna un índice determinista de color legible para cada kit ELISA."""
    texto = _limpiar_espacios(str(nombre or '')).lower()
    if texto in KIT_TONOS_ESPECIALES:
        return int(KIT_TONOS_ESPECIALES[texto])
    semilla = f"{texto}|{id_kit if id_kit is not None else ''}"
    total = sum((indice + 1) * ord(caracter) for indice, caracter in enumerate(semilla))
    return total % KIT_TONOS_TOTAL


def _normalizar_clave_sombra(valor) -> str:
    """Normaliza código o nombre de enfermedad para resolver el ancho de sombra."""
    texto = unicodedata.normalize('NFKD', str(valor or ''))
    texto = ''.join(
        caracter for caracter in texto if not unicodedata.combining(caracter)
    )
    return ' '.join(texto.upper().split())


def _ancho_sombra_enfermedad(
    enfermedad_codigo: str = '',
    enfermedad_nombre: str = '',
) -> int:
    """Devuelve el ancho de columnas contiguas de la sombra según la enfermedad."""
    for valor in (enfermedad_codigo, enfermedad_nombre):
        clave = _normalizar_clave_sombra(valor)
        if clave in SOMBRA_ANCHOS_ENFERMEDAD:
            return SOMBRA_ANCHOS_ENFERMEDAD[clave]
    return SOMBRA_ANCHO_ENFERMEDAD_DEFECTO


def _meta_lote_galpon_variedad(
    variedad,
    sububicacion_galpon=None,
    marca_galpon=None,
) -> dict:
    """Metadatos públicos por lote; incluye marca de galpón y omite vacíos."""
    meta: dict[str, str] = {}
    var = str(variedad or '').strip()
    if var:
        meta['variedad'] = var
    galpon = str(sububicacion_galpon or '').strip()
    if galpon:
        meta['galpon'] = galpon
        meta['sububicacion_galpon'] = galpon
    meta['marca_galpon'] = str(marca_galpon or '').strip()
    return meta


def _clave_cronologica_lote(item: Mapping) -> tuple:
    """Ordena lotes de más antiguo a más nuevo.

    Usa la fecha real de inicio del lote en cabecera_lotes
    (fecha_encasetamiento y, si falta, fecha_recepcion). El orden natural
    numérico del código de lote actúa como desempate o respaldo.
    """
    if not isinstance(item, Mapping):
        item = {'nombre': item}
    fecha = str(
        item.get('fecha_encasetamiento')
        or item.get('fecha_recepcion')
        or item.get('fecha_base')
        or ''
    ).strip()[:10]
    nombre = item.get('nombre') or item.get('lote') or ''
    natural = _clave_orden_natural(str(nombre))
    id_lote = int(item.get('id') or item.get('lote_id') or 0)
    if fecha:
        return (0, fecha, natural, id_lote)
    return (1, '', natural, id_lote)


def _sombra_bloque(
    sumas_g: list[int],
    enfermedad_codigo: str = '',
    enfermedad_nombre: str = '',
) -> tuple[int | None, int | None, str]:
    """Calcula la ventana dinámica de columnas para el bloque según la enfermedad.

    Regla:
    - total = suma de sueros de g0..g18.
    - Si total == 0 no se sombrea (None, None, '').
    - promedio ponderado = sum(i * suma_g[i]) / total.
    - centro = round(promedio ponderado).
    - ancho según enfermedad (NDV 9, IBV 8, ILT/MS/MG/AMPV/IBD 4, resto 9).
    - mitad_izq = (ancho - 1) // 2.
    - inicio = max(0, min(19 - ancho, centro - mitad_izq)); fin = inicio + ancho - 1.
    """
    valores = [int(valor or 0) for valor in (sumas_g or [])]
    if len(valores) < len(G_FIELDS):
        valores.extend([0] * (len(G_FIELDS) - len(valores)))
    valores = valores[:len(G_FIELDS)]
    total = sum(valores)
    if total <= 0:
        return None, None, ''
    promedio_grupo = sum(indice * valor for indice, valor in enumerate(valores)) / total
    centro = int(Decimal(str(promedio_grupo)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    ancho = _ancho_sombra_enfermedad(enfermedad_codigo, enfermedad_nombre)
    mitad_izq = (ancho - 1) // 2
    inicio = max(0, min(19 - ancho, centro - mitad_izq))
    fin = inicio + ancho - 1
    return inicio, fin, 'salmon'


def _leer_fecha(valor) -> date:
    """Convierte una fecha ISO estricta YYYY-MM-DD."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if not isinstance(valor, str):
        raise ValueError('La fecha es obligatoria.')
    texto = valor.strip()
    if not PATRON_FECHA.match(texto):
        raise ValueError('La fecha debe tener el formato YYYY-MM-DD.')
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise ValueError('La fecha no es válida.') from exc


def _fecha_objeto(valor) -> date | None:
    """Devuelve un date a partir de date/datetime/texto ISO o None."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()[:10]
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _valor_auditoria(valor) -> str:
    if valor is None:
        return ''
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return _decimal_texto(valor)
    return str(valor)


def _leer_entero(valor, minimo: int, maximo: int, etiqueta: str) -> int:
    """Convierte a entero estricto dentro de un rango."""
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f'{etiqueta} es obligatorio.')
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, float) and valor.is_integer():
        numero = int(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            raise ValueError(f'{etiqueta} es obligatorio.')
        if not re.fullmatch(r'[+-]?\d+', texto):
            raise ValueError(f'{etiqueta} debe ser un número entero.')
        numero = int(texto)
    else:
        raise ValueError(f'{etiqueta} debe ser un número entero.')
    if numero < minimo or numero > maximo:
        raise ValueError(f'{etiqueta} debe estar entre {minimo} y {maximo}.')
    return numero


def _leer_decimal(valor, etiqueta: str, maximo: Decimal) -> Decimal:
    """Convierte a decimal no negativo con dos decimales."""
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f'{etiqueta} es obligatorio.')
    if isinstance(valor, (int, float, Decimal)):
        texto = str(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
    else:
        raise ValueError(f'{etiqueta} debe ser un número válido.')
    if not texto:
        raise ValueError(f'{etiqueta} es obligatorio.')
    if texto.startswith('-'):
        raise ValueError(f'{etiqueta} no puede ser negativo.')
    if not PATRON_NUMERO.match(texto):
        raise ValueError(f'{etiqueta} debe ser un número mayor o igual a 0.')
    try:
        numero = Decimal(texto.replace(',', '.')).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f'{etiqueta} debe ser un número válido.') from exc
    if not numero.is_finite():
        raise ValueError(f'{etiqueta} debe ser un número válido.')
    if numero < 0:
        raise ValueError(f'{etiqueta} no puede ser negativo.')
    if numero > maximo:
        raise ValueError(f'{etiqueta} supera el valor máximo permitido ({maximo}).')
    return numero


def _limpiar_espacios(texto: str) -> str:
    return re.sub(r'\s+', ' ', texto.strip())


def _guardar_error(errores: dict, campo: str, mensaje: str) -> None:
    errores.setdefault(campo, mensaje)


# ---------------------------------------------------------------------------
# Validación de captura
# ---------------------------------------------------------------------------
def _validar_catalogo(
    cur,
    errores: dict,
    datos: Mapping,
    campo: str,
    tipo: str,
    existente: Mapping | None,
) -> int | None:
    etiqueta = ETIQUETA_CATALOGO[tipo]
    bruto = datos.get(campo)
    vacio = bruto is None or (isinstance(bruto, str) and not bruto.strip())
    # En edición se permite conservar en NULL un histórico que ya venía sin
    # laboratorio o kit. En captura nueva ambos catálogos son obligatorios.
    if existente is not None and existente.get(f'id_{tipo}') is None and vacio:
        return None
    try:
        item_id = _leer_entero(bruto, 1, 2_147_483_647, f'El {etiqueta}')
    except ValueError:
        _guardar_error(errores, campo, MENSAJE_CATALOGO[tipo])
        return None
    item = model.obtener_catalogo_item(tipo, item_id, cur)
    if not item:
        _guardar_error(errores, campo, MENSAJE_CATALOGO[tipo])
        return None
    es_actual = bool(existente and int(existente.get(f'id_{tipo}') or 0) == item_id)
    if not item.get('activo') and not es_actual:
        _guardar_error(errores, campo, f'El {etiqueta} seleccionado está inactivo; elige uno activo.')
        return None
    return item_id


def _validar_persona_catalogo(
    cur,
    errores: dict,
    datos: Mapping,
    campo: str,
    tipo: str,
    existente: Mapping | None,
) -> int | None:
    """Valida un ID opcional de los catalogos compartidos de personas.

    Los historicos de Excel no traen estos datos: vacio/NULL es valido.
    Si se envia un ID, debe existir; en edicion se permite conservar una
    opcion que haya quedado inactiva, igual que en Necropsias/Digestivo.
    """
    etiqueta = CATALOGO_PERSONAS[tipo][1]
    bruto = datos.get(campo)
    if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
        return None
    try:
        item_id = _leer_entero(bruto, 1, 2_147_483_647, f'El {etiqueta}')
    except ValueError:
        _guardar_error(errores, campo, f'El valor de {etiqueta} no es válido.')
        return None
    item = model.obtener_persona_catalogo(cur, tipo, item_id)
    if not item:
        _guardar_error(errores, campo, f'El valor de {etiqueta} no existe en el catálogo.')
        return None
    es_actual = bool(existente and int(existente.get(campo) or 0) == item_id)
    if not item.get('activo') and not es_actual:
        _guardar_error(errores, campo, f'El valor de {etiqueta} está inactivo; elige uno activo.')
        return None
    return item_id


def normalizar_medicion(
    datos: Mapping,
    cur,
    existente: Mapping | None = None,
) -> dict[str, Any]:
    """Valida todos los campos del formulario y devuelve el diccionario normalizado."""
    errores: dict[str, str] = {}
    normalizado: dict[str, Any] = {}

    # Fecha
    try:
        fecha = _leer_fecha(datos.get('fecha'))
    except ValueError as exc:
        _guardar_error(errores, 'fecha', str(exc))
    else:
        if fecha > date.today():
            _guardar_error(errores, 'fecha', 'La fecha no puede ser futura.')
        elif fecha < FECHA_MINIMA:
            _guardar_error(errores, 'fecha', 'La fecha no puede ser anterior al 01/01/2020.')
        else:
            normalizado['fecha'] = fecha

    # Código / Historia
    codigo_raw = datos.get('codigo_historia')
    if not isinstance(codigo_raw, str) or not codigo_raw.strip():
        _guardar_error(errores, 'codigo_historia', 'El Código / Historia es obligatorio.')
    else:
        codigo = _limpiar_espacios(codigo_raw)
        if len(codigo) > CODIGO_MAX:
            _guardar_error(
                errores, 'codigo_historia',
                f'El Código / Historia no puede superar {CODIGO_MAX} caracteres.',
            )
        else:
            normalizado['codigo_historia'] = codigo

    # Lote
    try:
        id_lote = _leer_entero(datos.get('id_lote'), 1, 2_147_483_647, 'El lote')
    except ValueError:
        _guardar_error(errores, 'id_lote', 'Selecciona un lote válido.')
    else:
        lote = model.obtener_lote(id_lote, cur)
        if not lote:
            _guardar_error(errores, 'id_lote', 'El lote seleccionado no existe en cabecera de lotes.')
        else:
            normalizado['id_lote'] = id_lote

    # Sede (catálogo normalizado compartido Lourdes / Vargas)
    granja_raw = datos.get('granja_sede')
    granja_existente = str((existente or {}).get('granja_sede') or '').strip()
    granja_requerida = existente is None or bool(granja_existente)
    granja = ''
    if granja_raw is None:
        granja = ''
    elif isinstance(granja_raw, str):
        granja = _limpiar_espacios(granja_raw)
    else:
        _guardar_error(errores, 'granja_sede', 'La Sede no es válida.')
    if 'granja_sede' not in errores:
        if not granja and granja_requerida:
            _guardar_error(errores, 'granja_sede', 'La Sede es obligatoria.')
        elif len(granja) > GRANJA_MAX:
            _guardar_error(
                errores, 'granja_sede',
                f'La Sede no puede superar {GRANJA_MAX} caracteres.',
            )
        elif granja:
            sede = model.obtener_sede_por_codigo(cur, granja)
            es_actual = bool(
                existente and granja_existente
                and granja_existente.upper() == str((sede or {}).get('codigo') or '').upper()
            )
            if not sede:
                _guardar_error(errores, 'granja_sede', 'Selecciona una Sede válida del catálogo.')
            elif not sede.get('activo') and not es_actual:
                _guardar_error(errores, 'granja_sede', 'La Sede seleccionada está inactiva; elige una activa.')
            else:
                normalizado['granja_sede'] = str(sede.get('codigo') or '').upper()
        else:
            normalizado['granja_sede'] = None

    # Sububicación retirada del formulario: nuevas mediciones guardan NULL;
    # en edición se conserva el valor histórico sin validarlo.
    normalizado['sububicacion_galpon'] = (
        existente.get('sububicacion_galpon') if existente is not None else None
    )

    # Semana / Edad
    try:
        normalizado['semana'] = _leer_entero(
            datos.get('semana'), SEMANA_MIN, SEMANA_MAX, 'La Semana / Edad',
        )
    except ValueError as exc:
        _guardar_error(errores, 'semana', str(exc))

    # Catálogos
    for campo, tipo in (
        ('id_enfermedad', 'enfermedad'),
        ('id_laboratorio', 'laboratorio'),
        ('id_kit', 'kit'),
    ):
        valor = _validar_catalogo(cur, errores, datos, campo, tipo, existente)
        if campo not in errores:
            normalizado[campo] = valor

    # Personas de catalogos compartidos (Necropsias / Sistema Digestivo).
    # Opcionales: NULL permitido en captura nueva y en historicos de Excel.
    for campo, tipo in (
        ('id_quien_diligencia', 'quien_diligencia'),
        ('id_tecnico', 'tecnico'),
    ):
        normalizado[campo] = _validar_persona_catalogo(
            cur, errores, datos, campo, tipo, existente,
        )

    # Bloque numérico
    definiciones_numericas = (
        ('media_g', 'MediaG / PG', NUMERO_MAX),
        ('cv_pct', '% CV', CV_MAX),
        ('minimo', 'Mínimo', NUMERO_MAX),
        ('maximo', 'Máximo', NUMERO_MAX),
    )
    for campo, etiqueta, maximo in definiciones_numericas:
        try:
            normalizado[campo] = _leer_decimal(datos.get(campo), etiqueta, maximo)
        except ValueError as exc:
            _guardar_error(errores, campo, str(exc))

    if all(campo in normalizado for campo in ('media_g', 'minimo', 'maximo')):
        if not (normalizado['minimo'] <= normalizado['media_g'] <= normalizado['maximo']):
            _guardar_error(
                errores, 'rango', 'Debe cumplirse Mínimo ≤ MediaG ≤ Máximo.',
            )

    # Histograma g0..g18 (vacío equivale a 0)
    for g in G_FIELDS:
        valor = datos.get(g)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            normalizado[g] = 0
            continue
        try:
            numero = _leer_entero(valor, 0, SMALLINT_MAX, g)
        except ValueError as exc:
            mensaje = str(exc).replace(f'{g} ', f'{g}: ')
            _guardar_error(errores, g, mensaje)
        else:
            normalizado[g] = numero

    # Positividad (negativas / dudosas / positivas)
    campos_muestras = (
        ('muestras_negativas', 'Las muestras negativas'),
        ('muestras_dudosas', 'Las muestras dudosas'),
        ('muestras_positivas', 'Las muestras positivas'),
    )
    valores_muestras: dict[str, int | None] = {}
    for campo, etiqueta in campos_muestras:
        if campo not in datos and existente is not None:
            valores_muestras[campo] = existente.get(campo)
            continue
        bruto = datos.get(campo)
        if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
            valores_muestras[campo] = None
            continue
        try:
            valores_muestras[campo] = _leer_entero(bruto, 0, 2_147_483_647, etiqueta)
        except ValueError as exc:
            _guardar_error(errores, campo, str(exc))

    existente_muestras = bool(existente and any(
        existente.get(c) is not None for c in (
            'muestras_negativas', 'muestras_dudosas', 'muestras_positivas',
        )
    ))
    tiene_muestras = any(valor is not None for valor in valores_muestras.values())
    requiere_muestras = existente is None or existente_muestras or tiene_muestras
    if not requiere_muestras:
        for campo, _ in campos_muestras:
            normalizado[campo] = None
    else:
        if valores_muestras.get('muestras_negativas') is None and 'muestras_negativas' not in errores:
            _guardar_error(errores, 'muestras_negativas', 'Las muestras negativas son obligatorias.')
        if valores_muestras.get('muestras_positivas') is None and 'muestras_positivas' not in errores:
            _guardar_error(errores, 'muestras_positivas', 'Las muestras positivas son obligatorias.')
        if valores_muestras.get('muestras_dudosas') is None and 'muestras_dudosas' not in errores:
            valores_muestras['muestras_dudosas'] = 0
        for campo, _ in campos_muestras:
            normalizado[campo] = valores_muestras.get(campo)
        if (
            all(valores_muestras.get(campo) is not None for campo, _ in campos_muestras)
            and all(g in normalizado for g in G_FIELDS)
        ):
            total_histograma = sum(int(normalizado.get(g) or 0) for g in G_FIELDS)
            suma_muestras = (
                int(valores_muestras['muestras_negativas'])
                + int(valores_muestras['muestras_dudosas'])
                + int(valores_muestras['muestras_positivas'])
            )
            if suma_muestras != total_histograma:
                _guardar_error(
                    errores, 'positividad',
                    f'Negativas + dudosas + positivas ({suma_muestras}) debe ser igual '
                    f'al total de sueros del histograma ({total_histograma}).',
                )

    # Cut-off S/P (opcional; en ediciones externas que no lo envían se conserva)
    if 'cutoff_sp' not in datos and existente is not None:
        normalizado['cutoff_sp'] = existente.get('cutoff_sp')
    else:
        cutoff_raw = datos.get('cutoff_sp')
        if cutoff_raw is None:
            normalizado['cutoff_sp'] = None
        elif not isinstance(cutoff_raw, str):
            _guardar_error(errores, 'cutoff_sp', 'El cut-off S/P no es válido.')
        else:
            cutoff = cutoff_raw.strip()
            if len(cutoff) > CUTOFF_SP_MAX:
                _guardar_error(
                    errores, 'cutoff_sp',
                    f'El cut-off S/P no puede superar {CUTOFF_SP_MAX} caracteres.',
                )
            else:
                normalizado['cutoff_sp'] = cutoff or None

    # Estadística complementaria opcional
    for campo, etiqueta in (
        ('media_aritmetica', 'La media aritmética'),
        ('desviacion_estandar', 'La desviación estándar'),
    ):
        bruto = datos.get(campo)
        if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
            normalizado[campo] = None
            continue
        try:
            normalizado[campo] = _leer_decimal(bruto, etiqueta, NUMERO_MAX)
        except ValueError as exc:
            _guardar_error(errores, campo, str(exc))

    # Campos retirados del formulario: en edición se conserva el histórico;
    # en nuevas mediciones quedan NULL (no se exponen en vista/payload).
    for campo_retirado in (
        'id_reporte_laboratorio',
        'lote_kit',
        'motivo_muestreo',
        'vacuna_via',
        'tratamiento_activo',
    ):
        normalizado[campo_retirado] = (
            existente.get(campo_retirado) if existente is not None else None
        )

    # Fechas opcionales de laboratorio
    for campo, etiqueta in (
        ('fecha_ingreso_lab', 'La fecha de ingreso al laboratorio'),
        ('fecha_analisis_lab', 'La fecha de análisis del laboratorio'),
        ('fecha_emision_lab', 'La fecha de emisión resultado laboratorio'),
    ):
        bruto = datos.get(campo)
        if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
            normalizado[campo] = None
            continue
        try:
            fecha_lab = _leer_fecha(bruto)
        except ValueError:
            _guardar_error(errores, campo, f'{etiqueta} no es válida; use el formato YYYY-MM-DD.')
            continue
        if fecha_lab > date.today():
            _guardar_error(errores, campo, f'{etiqueta} no puede ser futura.')
        elif fecha_lab < FECHA_MINIMA:
            _guardar_error(errores, campo, f'{etiqueta} no puede ser anterior al 01/01/2020.')
        else:
            normalizado[campo] = fecha_lab

    ingreso = normalizado.get('fecha_ingreso_lab')
    analisis = normalizado.get('fecha_analisis_lab')
    emision = normalizado.get('fecha_emision_lab')
    if ingreso and analisis and analisis < ingreso:
        _guardar_error(errores, 'fecha_analisis_lab', 'La fecha de análisis no puede ser anterior a la fecha de ingreso.')
    if analisis and emision and emision < analisis:
        _guardar_error(errores, 'fecha_emision_lab', 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de análisis.')
    elif ingreso and emision and emision < ingreso and 'fecha_emision_lab' not in errores:
        _guardar_error(errores, 'fecha_emision_lab', 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de ingreso.')

    # Observaciones
    obs_raw = datos.get('observaciones')
    if obs_raw is None:
        normalizado['observaciones'] = None
    elif not isinstance(obs_raw, str):
        _guardar_error(errores, 'observaciones', 'Las observaciones no son válidas.')
    else:
        obs = obs_raw.strip()
        if len(obs) > OBSERVACIONES_MAX:
            _guardar_error(
                errores, 'observaciones',
                f'Las observaciones no pueden superar {OBSERVACIONES_MAX} caracteres.',
            )
        else:
            normalizado['observaciones'] = obs or None

    if errores:
        raise ErrorValidacion('Revisa los campos marcados.', errores, codigo=400)
    return normalizado


# ---------------------------------------------------------------------------
# Duplicados y auditoría
# ---------------------------------------------------------------------------
def _clave_duplicado_medicion(datos: Mapping) -> tuple | None:
    """Clave normalizada de unicidad de mediciones activas."""
    try:
        id_lote = int(datos.get('id_lote') or 0)
        semana = int(datos.get('semana') or 0)
        id_enfermedad = int(datos.get('id_enfermedad') or 0)
    except (TypeError, ValueError):
        return None
    if not id_lote or not semana or not id_enfermedad:
        return None
    codigo = str(datos.get('codigo_historia') or '').strip().upper()
    return (id_lote, semana, id_enfermedad, codigo)


def _mensaje_duplicado(existente: Mapping) -> str:
    lote = (
        existente.get('lote')
        or existente.get('lote_codigo')
        or existente.get('id_lote')
        or ''
    )
    enfermedad = (
        existente.get('enfermedad_codigo')
        or existente.get('enfermedad_nombre')
        or existente.get('id_enfermedad')
        or ''
    )
    historia = str(existente.get('codigo_historia') or '').strip()
    historia_txt = f'Historia {historia}' if historia else 'Historia: (sin historia)'
    fecha_txt = _fecha_display(existente.get('fecha'))
    return (
        f'Ya existe una medición registrada para el Lote {lote}, '
        f'Semana {existente.get("semana")}, Enfermedad {enfermedad} '
        f'e {historia_txt} (Fecha: {fecha_txt}).'
    )


def _serializar_existente_duplicado(existente: Mapping) -> dict:
    fecha_iso = _fecha_iso(existente.get('fecha'))
    lote = str(
        existente.get('lote') or existente.get('lote_codigo')
        or existente.get('id_lote') or ''
    )
    enfermedad = str(
        existente.get('enfermedad_codigo')
        or existente.get('enfermedad_nombre')
        or existente.get('id_enfermedad') or ''
    )
    historia = str(existente.get('codigo_historia') or '').strip()
    fecha_display = _fecha_display(fecha_iso) if fecha_iso else '—'
    resumen = (
        f'Lote {lote} · Semana {existente.get("semana")} · '
        f'{enfermedad} · '
        f'Historia {historia if historia else "(sin historia)"} · '
        f'{fecha_display}'
    )
    return {
        'id': existente.get('id'),
        'fecha': fecha_iso,
        'fecha_display': fecha_display,
        'semana': existente.get('semana'),
        'lote': lote,
        'lote_codigo': lote,
        'enfermedad_codigo': str(existente.get('enfermedad_codigo') or ''),
        'enfermedad_nombre': str(existente.get('enfermedad_nombre') or ''),
        'codigo_historia': historia,
        'kit_nombre': str(existente.get('kit_nombre') or ''),
        'resumen': resumen,
    }


def _error_duplicado(existente: Mapping) -> DuplicadoError:
    return DuplicadoError(
        _mensaje_duplicado(existente),
        existente=_serializar_existente_duplicado(existente),
    )


def _serializar_medicion_historico(fila: Mapping) -> dict:
    fecha_iso = _fecha_iso(fila.get('fecha'))
    return {
        'id_medicion': int(fila.get('id_medicion') or 0),
        'id': int(fila.get('id_medicion') or 0),
        'fecha': fecha_iso or '',
        'fecha_display': _fecha_display(fecha_iso) if fecha_iso else '',
        'semana': int(fila.get('semana') or 0),
        'id_lote': int(fila.get('id_lote') or 0),
        'lote_codigo': str(fila.get('lote_codigo') or ''),
        'id_enfermedad': int(fila.get('id_enfermedad') or 0),
        'enfermedad_codigo': str(fila.get('enfermedad_codigo') or ''),
        'enfermedad_nombre': str(fila.get('enfermedad_nombre') or ''),
        'codigo_historia': str(fila.get('codigo_historia') or ''),
        'media_g': _numero_json(fila.get('media_g')),
    }


def listar_historico_reciente_lote(id_lote) -> dict[str, Any]:
    """Últimas 10 mediciones activas de un lote y resumen de la más reciente."""
    try:
        id_lote_int = int(id_lote)
    except (TypeError, ValueError) as exc:
        raise ErrorValidacion('El lote indicado no es válido.') from exc
    if id_lote_int <= 0:
        raise ErrorValidacion('El lote indicado no es válido.')
    resultado = model.listar_historico_reciente_lote(id_lote_int, limite=10)
    mediciones = [
        _serializar_medicion_historico(fila)
        for fila in (resultado.get('mediciones') or [])
    ]
    return {
        'id_lote': id_lote_int,
        'total': int(resultado.get('total') or 0),
        'ultima_medicion': mediciones[0] if mediciones else None,
        'mediciones': mediciones,
    }


def verificar_duplicado_medicion(
    id_lote,
    semana,
    id_enfermedad,
    codigo_historia,
    excluir_id=None,
) -> dict[str, Any]:
    """Verifica duplicado activo por lote/semana/enfermedad/historia."""
    def _entero_positivo(valor):
        if valor is None or str(valor).strip() == '':
            return None
        try:
            numero = int(str(valor).strip())
        except (TypeError, ValueError):
            return None
        return numero if numero > 0 else None

    id_lote_int = _entero_positivo(id_lote)
    semana_int = _entero_positivo(semana)
    id_enfermedad_int = _entero_positivo(id_enfermedad)
    excluir_int = _entero_positivo(excluir_id)
    vacio = {
        'duplicado': False,
        'permitido_por_historico': False,
        'mensaje': '',
        'existente': None,
    }
    if not id_lote_int or not semana_int or not id_enfermedad_int:
        return vacio
    datos = {
        'id_lote': id_lote_int,
        'semana': semana_int,
        'id_enfermedad': id_enfermedad_int,
        'codigo_historia': str(codigo_historia or '').strip(),
    }
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        actual = None
        if excluir_int:
            actual = model.obtener_medicion(cur, excluir_int, incluir_anulada=False)
        duplicado = model.buscar_duplicado(cur, datos, excluir_id=excluir_int)
        if not duplicado:
            return vacio
        permitido = bool(
            actual is not None
            and _clave_duplicado_medicion(datos) == _clave_duplicado_medicion(actual)
        )
        if permitido:
            mensaje = (
                'Existe otra medición activa con la misma combinación de Lote, '
                'Semana, Enfermedad e Historia, pero se permite guardar este '
                'registro porque esos cuatro campos no cambiaron.'
            )
        else:
            mensaje = _mensaje_duplicado(duplicado)
        return {
            'duplicado': True,
            'permitido_por_historico': permitido,
            'mensaje': mensaje,
            'existente': _serializar_existente_duplicado(duplicado),
        }
    finally:
        cur.close()
        conn.close()


def _nombre_catalogo(cur, tipo: str, item_id) -> str:
    if not item_id:
        return ''
    item = model.obtener_catalogo_item(tipo, int(item_id), cur)
    return item.get('nombre') if item else str(item_id)


def _nombre_persona(cur, tipo: str, item_id) -> str:
    if not item_id:
        return ''
    item = model.obtener_persona_catalogo(cur, tipo, int(item_id))
    return item.get('nombre') if item else str(item_id)


def _resumen_medicion(datos: Mapping, cur) -> str:
    lote = model.obtener_lote(int(datos['id_lote']), cur) if datos.get('id_lote') else None
    enfermedad = _nombre_catalogo(cur, 'enfermedad', datos.get('id_enfermedad'))
    laboratorio = _nombre_catalogo(cur, 'laboratorio', datos.get('id_laboratorio')) or SIN_ESPECIFICAR
    kit = _nombre_catalogo(cur, 'kit', datos.get('id_kit')) or SIN_ESPECIFICAR
    fecha_txt = _fecha_iso(datos.get('fecha')) or ''
    partes = [
        f'Fecha {fecha_txt}',
        f'Código {datos.get("codigo_historia") or ""}',
        f'Lote {lote.get("lote") if lote else datos.get("id_lote")}',
    ]
    partes.extend([
        f'Semana {datos.get("semana")}',
        f'Enfermedad {enfermedad}',
        f'Laboratorio {laboratorio}',
        f'Kit {kit}',
        f'MediaG {_decimal_texto(datos.get("media_g"))}',
        f'%CV {_decimal_texto(datos.get("cv_pct"))}',
        f'Mín {_decimal_texto(datos.get("minimo"))}',
        f'Máx {_decimal_texto(datos.get("maximo"))}',
    ])
    return '; '.join(partes)


def _registrar_cambios_medicion(
    cur,
    id_medicion: int,
    existente: Mapping,
    norm: Mapping,
    usuario_id,
    usuario_nombre,
) -> None:
    """Registra en auditoría los campos que cambiaron en una edición."""
    cambios: list[tuple[str, Any, Any]] = []

    vieja_fecha = _fecha_iso(existente.get('fecha'))
    nueva_fecha = _fecha_iso(norm.get('fecha'))
    if vieja_fecha != nueva_fecha:
        cambios.append((ETIQUETAS_CAMPO['fecha'], vieja_fecha, nueva_fecha))

    for campo in ('codigo_historia',):
        viejo = existente.get(campo) or ''
        nuevo = norm.get(campo) or ''
        if viejo != nuevo:
            cambios.append((ETIQUETAS_CAMPO[campo], viejo, nuevo))

    if int(existente.get('id_lote') or 0) != int(norm.get('id_lote') or 0):
        nuevo_lote = model.obtener_lote(int(norm['id_lote']), cur)
        cambios.append((
            ETIQUETAS_CAMPO['id_lote'],
            existente.get('lote'),
            nuevo_lote.get('lote') if nuevo_lote else norm.get('id_lote'),
        ))

    if int(existente.get('semana') or 0) != int(norm.get('semana') or 0):
        cambios.append((ETIQUETAS_CAMPO['semana'], existente.get('semana'), norm.get('semana')))

    catalogos = (
        ('id_enfermedad', 'enfermedad', 'enfermedad_nombre'),
        ('id_laboratorio', 'laboratorio', 'laboratorio_nombre'),
        ('id_kit', 'kit', 'kit_nombre'),
    )
    for campo, tipo, columna_nombre in catalogos:
        if int(existente.get(campo) or 0) != int(norm.get(campo) or 0):
            cambios.append((
                ETIQUETAS_CAMPO[campo],
                existente.get(columna_nombre) or existente.get(campo),
                _nombre_catalogo(cur, tipo, norm.get(campo)),
            ))

    personas = (
        ('id_quien_diligencia', 'quien_diligencia', 'quien_diligencia_nombre'),
        ('id_tecnico', 'tecnico', 'tecnico_nombre'),
    )
    for campo, tipo, columna_nombre in personas:
        if int(existente.get(campo) or 0) != int(norm.get(campo) or 0):
            cambios.append((
                ETIQUETAS_CAMPO[campo],
                existente.get(columna_nombre) or '',
                _nombre_persona(cur, tipo, norm.get(campo)),
            ))

    for campo, etiqueta in (
        ('media_g', 'MediaG / PG'),
        ('cv_pct', '% CV'),
        ('minimo', 'Mínimo'),
        ('maximo', 'Máximo'),
    ):
        viejo_txt = _decimal_texto(existente.get(campo))
        nuevo_txt = _decimal_texto(norm.get(campo))
        if viejo_txt != nuevo_txt:
            cambios.append((etiqueta, viejo_txt, nuevo_txt))

    cambios_g = []
    for g in G_FIELDS:
        viejo_g = int(existente.get(g) or 0)
        nuevo_g = int(norm.get(g) or 0)
        if viejo_g != nuevo_g:
            cambios_g.append((g, viejo_g, nuevo_g))
    if cambios_g:
        antes_g = '; '.join(f'{g}={viejo}' for g, viejo, _ in cambios_g)
        despues_g = '; '.join(f'{g}={nuevo}' for g, _, nuevo in cambios_g)
        cambios.append(('Histograma g0–g18', antes_g, despues_g))

    vieja_obs = existente.get('observaciones') or ''
    nueva_obs = norm.get('observaciones') or ''
    if vieja_obs != nueva_obs:
        cambios.append((ETIQUETAS_CAMPO['observaciones'], vieja_obs, nueva_obs))

    for campo in (
        'granja_sede',
        'muestras_negativas',
        'muestras_dudosas',
        'muestras_positivas',
        'cutoff_sp',
        'media_aritmetica',
        'desviacion_estandar',
        'id_reporte_laboratorio',
        'lote_kit',
        'fecha_ingreso_lab',
        'fecha_analisis_lab',
        'fecha_emision_lab',
        'motivo_muestreo',
        'vacuna_via',
        'tratamiento_activo',
    ):
        antes = _valor_auditoria(existente.get(campo))
        despues = _valor_auditoria(norm.get(campo))
        if antes != despues:
            cambios.append((ETIQUETAS_CAMPO[campo], antes, despues))

    for campo, antes, despues in cambios:
        registrar_cambio(
            usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
            id_medicion, campo, antes, despues, 'UPDATE', cur,
        )


# ---------------------------------------------------------------------------
# Captura, edición y anulación
# ---------------------------------------------------------------------------
def _archivo_presente(archivo) -> bool:
    return archivo is not None and bool(getattr(archivo, 'filename', ''))


def crear_medicion(
    datos: Mapping,
    archivo_pdf,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Valida, guarda una medición nueva y registra auditoría."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    pdf_info = None
    try:
        norm = normalizar_medicion(datos, cur)
        existente = model.buscar_duplicado(cur, norm)
        if existente:
            raise _error_duplicado(existente)

        if _archivo_presente(archivo_pdf):
            pdf_info = adjuntos.procesar_pdf(archivo_pdf)

        try:
            id_medicion = model.insertar_medicion(cur, norm, usuario_id)
            if pdf_info:
                model.insertar_adjunto(cur, id_medicion, pdf_info, usuario_id)
                registrar_cambio(
                    usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
                    id_medicion, 'Adjunto PDF', None, pdf_info['nombre_original'], 'INSERT', cur,
                )
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
                id_medicion, 'Nueva medición', None, _resumen_medicion(norm, cur), 'INSERT', cur,
            )
            conn.commit()
            invalidar_cache_opciones()
        except pg_errors.UniqueViolation:
            conn.rollback()
            if pdf_info:
                adjuntos.eliminar_pdf(pdf_info['ruta_relativa'])
                pdf_info = None
            duplicado = model.buscar_duplicado(cur, norm)
            if duplicado:
                raise _error_duplicado(duplicado)
            raise ErrorValidacion(
                'Ya existe una medición activa con los mismos datos.',
                {'duplicado': 'Registro duplicado.'},
                codigo=409,
            )
        except Exception:
            conn.rollback()
            if pdf_info:
                adjuntos.eliminar_pdf(pdf_info['ruta_relativa'])
                pdf_info = None
            raise
        return {'id': id_medicion}
    except ErrorValidacion:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_medicion(
    id_medicion: int,
    datos: Mapping,
    archivo_pdf,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Valida y actualiza una medición activa, con auditoría y manejo del PDF."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    pdf_info = None
    adjunto_viejo = None
    try:
        existente = model.obtener_medicion(cur, id_medicion, incluir_anulada=False)
        if not existente:
            raise ErrorValidacion('La medición no existe o está anulada.', codigo=404)

        norm = normalizar_medicion(datos, cur, existente=existente)
        duplicado = model.buscar_duplicado(cur, norm, excluir_id=id_medicion)
        if duplicado and (
            _clave_duplicado_medicion(norm) != _clave_duplicado_medicion(existente)
        ):
            raise _error_duplicado(duplicado)

        if _archivo_presente(archivo_pdf):
            adjunto_viejo = model.obtener_adjunto(cur, id_medicion)
            pdf_info = adjuntos.procesar_pdf(archivo_pdf)

        try:
            model.actualizar_medicion(cur, id_medicion, norm, usuario_id)
            if pdf_info:
                model.actualizar_adjunto(cur, id_medicion, pdf_info, usuario_id)
                registrar_cambio(
                    usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
                    id_medicion, 'Adjunto PDF',
                    adjunto_viejo.get('nombre_original') if adjunto_viejo else None,
                    pdf_info['nombre_original'], 'UPDATE', cur,
                )
            _registrar_cambios_medicion(
                cur, id_medicion, existente, norm, usuario_id, usuario_nombre,
            )
            conn.commit()
            invalidar_cache_opciones()
        except pg_errors.UniqueViolation:
            conn.rollback()
            if pdf_info:
                adjuntos.eliminar_pdf(pdf_info['ruta_relativa'])
                pdf_info = None
            duplicado = model.buscar_duplicado(cur, norm, excluir_id=id_medicion)
            if duplicado:
                raise _error_duplicado(duplicado)
            raise ErrorValidacion(
                'Ya existe otra medición activa con los mismos datos.',
                {'duplicado': 'Registro duplicado.'},
                codigo=409,
            )
        except Exception:
            conn.rollback()
            if pdf_info:
                adjuntos.eliminar_pdf(pdf_info['ruta_relativa'])
                pdf_info = None
            raise

        if pdf_info and adjunto_viejo:
            ruta_vieja = adjunto_viejo.get('ruta_relativa')
            if ruta_vieja != pdf_info.get('ruta_relativa'):
                adjuntos.eliminar_pdf(ruta_vieja)
        return {'id': id_medicion}
    except ErrorValidacion:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_adjunto_medicion(
    id_medicion: int,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Elimina el PDF adjunto de una medición activa con auditoría (solo Superadmin)."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    ruta_relativa = None
    id_adjunto = None
    nombre_original = ''
    try:
        existente = model.obtener_medicion(cur, id_medicion, incluir_anulada=False)
        if not existente:
            raise ErrorValidacion('La medición no existe o está anulada.', codigo=404)
        adjunto = model.obtener_adjunto(cur, id_medicion)
        if not adjunto:
            raise ErrorValidacion('La medición no tiene un PDF adjunto.', codigo=404)
        id_adjunto = model.eliminar_adjunto(cur, id_medicion)
        if not id_adjunto:
            raise ErrorValidacion('La medición no tiene un PDF adjunto.', codigo=404)
        ruta_relativa = adjunto.get('ruta_relativa')
        nombre_original = str(adjunto.get('nombre_original') or '')
        registrar_cambio(
            usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
            id_medicion, 'Adjunto PDF', nombre_original, None, 'DELETE', cur,
        )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        cur.close()
        conn.close()

    adjuntos.eliminar_pdf(ruta_relativa)
    return {
        'id': id_medicion,
        'id_adjunto': int(id_adjunto or 0),
        'nombre_original': nombre_original,
    }


def anular_medicion(
    id_medicion: int,
    motivo,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Anulación lógica con motivo opcional y auditoría."""
    if motivo is None:
        motivo_limpio = ''
    elif not isinstance(motivo, str):
        raise ErrorValidacion(
            'El motivo de anulación no es válido.',
            {'motivo': 'El motivo debe ser texto.'},
        )
    else:
        motivo_limpio = _limpiar_espacios(motivo)
    if len(motivo_limpio) > MOTIVO_ANULACION_MAX:
        raise ErrorValidacion(
            f'El motivo no puede superar {MOTIVO_ANULACION_MAX} caracteres.',
            {'motivo': f'Máximo {MOTIVO_ANULACION_MAX} caracteres.'},
        )
    motivo_db = motivo_limpio or None

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        existente = model.obtener_medicion(cur, id_medicion, incluir_anulada=True)
        if not existente:
            raise ErrorValidacion('La medición no existe.', codigo=404)
        if existente.get('anulado_en'):
            raise ErrorValidacion(
                'La medición ya está anulada.',
                {'estado': 'La medición ya fue anulada previamente.'},
                codigo=409,
            )
        anulada = model.anular_medicion(cur, id_medicion, motivo_db, usuario_id)
        if not anulada:
            raise ErrorValidacion(
                'No se pudo anular la medición porque cambió de estado.',
                codigo=409,
            )
        registrar_cambio(
            usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
            id_medicion, 'Anulación', 'Activa', motivo_limpio or '(sin motivo)', 'UPDATE', cur,
        )
        conn.commit()
        invalidar_cache_opciones()
        return {'id': id_medicion}
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Catálogos rápidos y resaltado manual de PG
# ---------------------------------------------------------------------------
def crear_catalogo_rapido(
    tipo: str,
    datos: Mapping,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Alta rápida de enfermedad, kit ELISA o laboratorio desde el formulario."""
    clave_tipo = str(tipo or '').strip().lower()
    definicion = CATALOGOS_RAPIDOS.get(clave_tipo)
    if not definicion:
        raise ErrorValidacion('Tipo de catálogo no válido.', codigo=404)
    tabla, etiqueta, max_codigo, max_nombre = definicion
    datos = datos or {}
    errores: dict[str, str] = {}

    codigo_bruto = datos.get('codigo')
    codigo = ''
    if not isinstance(codigo_bruto, str) or not codigo_bruto.strip():
        _guardar_error(errores, 'codigo', f'El código de {etiqueta} es obligatorio.')
    else:
        codigo = _limpiar_espacios(codigo_bruto).upper()
        if len(codigo) > max_codigo:
            _guardar_error(
                errores, 'codigo',
                f'El código de {etiqueta} no puede superar {max_codigo} caracteres.',
            )

    nombre_bruto = datos.get('nombre')
    nombre = ''
    if not isinstance(nombre_bruto, str) or not nombre_bruto.strip():
        _guardar_error(errores, 'nombre', f'El nombre de {etiqueta} es obligatorio.')
    else:
        nombre = _limpiar_espacios(nombre_bruto)
        if len(nombre) > max_nombre:
            _guardar_error(
                errores, 'nombre',
                f'El nombre de {etiqueta} no puede superar {max_nombre} caracteres.',
            )
    if errores:
        raise ErrorValidacion('Revisa los datos del catálogo.', errores, codigo=400)

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        duplicado = model.buscar_catalogo_duplicado(cur, clave_tipo, codigo, nombre)
        if duplicado:
            detalles: dict[str, str] = {}
            if str(duplicado.get('codigo') or '').strip().upper() == codigo:
                detalles['codigo'] = f'Ya existe un registro con el código {codigo}.'
            if str(duplicado.get('nombre') or '').strip().casefold() == nombre.casefold():
                detalles['nombre'] = f'Ya existe un registro con el nombre {nombre}.'
            if not detalles:
                detalles['codigo'] = 'Ya existe un registro con ese código o nombre.'
            raise ErrorValidacion(
                f'Ese registro de {etiqueta} ya existe en el catálogo.',
                detalles,
                codigo=409,
            )
        try:
            creado = model.insertar_catalogo_rapido(cur, clave_tipo, codigo, nombre)
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', tabla, creado['id'],
                'Nuevo registro', None,
                f"{creado['codigo']} · {creado['nombre']}", 'INSERT', cur,
            )
            conn.commit()
            invalidar_cache_opciones()
            return {
                'id': int(creado['id']),
                'codigo': str(creado['codigo'] or ''),
                'nombre': str(creado['nombre'] or ''),
                'activo': bool(creado['activo']),
                'orden': int(creado.get('orden') or 0),
                'total_mediciones': 0,
            }
        except pg_errors.UniqueViolation:
            conn.rollback()
            raise ErrorValidacion(
                f'Ese registro de {etiqueta} ya existe en el catálogo.',
                {'codigo': 'Código o nombre duplicado.'},
                codigo=409,
            )
        except Exception:
            conn.rollback()
            raise
    finally:
        cur.close()
        conn.close()


def _definicion_catalogo_rapido(tipo: str) -> tuple[str, tuple]:
    clave = str(tipo or '').strip().lower()
    definicion = CATALOGOS_RAPIDOS.get(clave)
    if not definicion:
        raise ErrorValidacion('Tipo de catálogo no válido.', codigo=404)
    return clave, definicion


def _booleano_catalogo(valor, campo: str = 'activo') -> bool:
    """Normaliza un booleano recibido como JSON o formulario."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    texto = str(valor if valor is not None else '').strip().lower()
    if texto in ('1', 'true', 'on', 'si', 'sí', 'activo', 'activa'):
        return True
    if texto in ('0', 'false', 'off', 'no', 'inactivo', 'inactiva'):
        return False
    raise ErrorValidacion(
        'El estado del registro no es válido.',
        {campo: 'Usa true para activo o false para inactivo.'},
        codigo=400,
    )


def _catalogo_rapido_json(fila: Mapping) -> dict[str, Any]:
    return {
        'id': int(fila.get('id') or 0),
        'codigo': str(fila.get('codigo') or ''),
        'nombre': str(fila.get('nombre') or ''),
        'activo': bool(fila.get('activo')),
        'orden': int(fila.get('orden') or 0),
        'total_mediciones': int(fila.get('total_mediciones') or 0),
    }


def listar_catalogos_rapidos(tipo: str) -> list[dict[str, Any]]:
    """Listado completo del catálogo con conteo real de mediciones asociadas."""
    clave_tipo, _definicion = _definicion_catalogo_rapido(tipo)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        filas = model.listar_catalogo_rapido_admin(cur, clave_tipo)
        return [_catalogo_rapido_json(fila) for fila in filas]
    finally:
        cur.close()
        conn.close()


def actualizar_catalogo_rapido(
    tipo: str,
    id_registro: int,
    datos: Mapping,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Edita código/nombre y/o activa-inactiva un registro del catálogo rápido."""
    clave_tipo, definicion = _definicion_catalogo_rapido(tipo)
    tabla, etiqueta, max_codigo, max_nombre = definicion
    datos = datos or {}
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        actual = model.obtener_catalogo_item_bloqueo(cur, clave_tipo, int(id_registro))
        if not actual:
            raise ErrorValidacion(f'El registro de {etiqueta} no existe.', codigo=404)
        errores: dict[str, str] = {}
        codigo = str(actual.get('codigo') or '').strip()
        if 'codigo' in datos:
            codigo_bruto = datos.get('codigo')
            if not isinstance(codigo_bruto, str) or not codigo_bruto.strip():
                _guardar_error(errores, 'codigo', f'El código de {etiqueta} es obligatorio.')
            else:
                codigo = _limpiar_espacios(codigo_bruto).upper()
                if len(codigo) > max_codigo:
                    _guardar_error(
                        errores, 'codigo',
                        f'El código de {etiqueta} no puede superar {max_codigo} caracteres.',
                    )
        nombre = str(actual.get('nombre') or '').strip()
        if 'nombre' in datos:
            nombre_bruto = datos.get('nombre')
            if not isinstance(nombre_bruto, str) or not nombre_bruto.strip():
                _guardar_error(errores, 'nombre', f'El nombre de {etiqueta} es obligatorio.')
            else:
                nombre = _limpiar_espacios(nombre_bruto)
                if len(nombre) > max_nombre:
                    _guardar_error(
                        errores, 'nombre',
                        f'El nombre de {etiqueta} no puede superar {max_nombre} caracteres.',
                    )
        activo = bool(actual.get('activo'))
        if 'activo' in datos:
            activo = _booleano_catalogo(datos.get('activo'))
        if errores:
            raise ErrorValidacion('Revisa los datos del catálogo.', errores, codigo=400)

        duplicado = model.buscar_catalogo_duplicado(
            cur, clave_tipo, codigo, nombre, excluir_id=int(id_registro),
        )
        if duplicado:
            detalles: dict[str, str] = {}
            if str(duplicado.get('codigo') or '').strip().upper() == codigo.upper():
                detalles['codigo'] = f'Ya existe un registro con el código {codigo}.'
            if str(duplicado.get('nombre') or '').strip().casefold() == nombre.casefold():
                detalles['nombre'] = f'Ya existe un registro con el nombre {nombre}.'
            if not detalles:
                detalles['codigo'] = 'Ya existe un registro con ese código o nombre.'
            raise ErrorValidacion(
                f'Ese registro de {etiqueta} ya existe en el catálogo.',
                detalles,
                codigo=409,
            )

        try:
            actualizado = model.actualizar_catalogo_rapido(
                cur, clave_tipo, int(id_registro), codigo, nombre, activo,
            )
        except pg_errors.UniqueViolation as exc:
            conn.rollback()
            raise ErrorValidacion(
                f'Ese registro de {etiqueta} ya existe en el catálogo.',
                {'codigo': 'Código o nombre duplicado.'},
                codigo=409,
            ) from exc
        if not actualizado:
            raise ErrorValidacion(f'El registro de {etiqueta} no existe.', codigo=404)

        anterior_codigo = str(actual.get('codigo') or '').strip()
        anterior_nombre = str(actual.get('nombre') or '').strip()
        if anterior_codigo != str(actualizado.get('codigo') or ''):
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', tabla, int(id_registro),
                'Código', anterior_codigo, str(actualizado.get('codigo') or ''), 'UPDATE', cur,
            )
        if anterior_nombre != str(actualizado.get('nombre') or ''):
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', tabla, int(id_registro),
                'Nombre', anterior_nombre, str(actualizado.get('nombre') or ''), 'UPDATE', cur,
            )
        if bool(actual.get('activo')) != bool(actualizado.get('activo')):
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', tabla, int(id_registro),
                'Estado',
                'activo' if actual.get('activo') else 'inactivo',
                'activo' if actualizado.get('activo') else 'inactivo',
                'UPDATE', cur,
            )
        total = model.contar_mediciones_catalogo(cur, clave_tipo, int(id_registro))
        actualizado['total_mediciones'] = total
        conn.commit()
        invalidar_cache_opciones()
        return _catalogo_rapido_json(actualizado)
    except ErrorValidacion:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def eliminar_catalogo_rapido(
    tipo: str,
    id_registro: int,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Elimina físicamente un registro del catálogo si no tiene mediciones asociadas."""
    clave_tipo, definicion = _definicion_catalogo_rapido(tipo)
    tabla, etiqueta, _max_codigo, _max_nombre = definicion
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        actual = model.obtener_catalogo_item_bloqueo(cur, clave_tipo, int(id_registro))
        if not actual:
            raise ErrorValidacion(f'El registro de {etiqueta} no existe.', codigo=404)
        total = model.contar_mediciones_catalogo(cur, clave_tipo, int(id_registro))
        if total > 0:
            mensaje = (
                f'No se puede eliminar {etiqueta} '
                f'"{actual.get("nombre") or actual.get("codigo")}": '
                f'tiene {total} mediciones asociadas; usa Inactivar.'
            )
            raise ErrorValidacion(mensaje, {'eliminar': mensaje}, codigo=409)
        try:
            eliminado = model.eliminar_catalogo_rapido(cur, clave_tipo, int(id_registro))
        except pg_errors.ForeignKeyViolation as exc:
            conn.rollback()
            mensaje = (
                f'No se puede eliminar {etiqueta}: tiene mediciones asociadas; '
                'usa Inactivar.'
            )
            raise ErrorValidacion(mensaje, {'eliminar': mensaje}, codigo=409) from exc
        if not eliminado:
            raise ErrorValidacion(f'El registro de {etiqueta} no existe.', codigo=404)
        nombre_completo = f"{actual.get('codigo') or ''} · {actual.get('nombre') or ''}".strip(' ·')
        registrar_cambio(
            usuario_id, usuario_nombre or 'Usuario', tabla, int(id_registro),
            'Registro eliminado', nombre_completo, None, 'DELETE', cur,
        )
        conn.commit()
        invalidar_cache_opciones()
        return {
            'id': int(actual.get('id') or id_registro),
            'codigo': str(actual.get('codigo') or ''),
            'nombre': str(actual.get('nombre') or ''),
            'activo': bool(actual.get('activo')),
            'eliminado': True,
            'total_mediciones': 0,
        }
    except ErrorValidacion:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def normalizar_resaltado(valor, campo: str = 'pg') -> str | None:
    """Normaliza el resaltado manual (verde/rojo/NULL) para PG, MIN o MAX."""
    etiqueta = RESALTADO_CAMPOS.get(str(campo or '').lower(), ('', 'PG'))[1]
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErrorValidacion(
            f'El resaltado de {etiqueta} no es válido.',
            {f'{campo}_resaltado': 'Selecciona verde, rojo o sin resaltar.'},
        )
    texto = valor.strip().lower()
    if texto in ('', 'ninguno', 'sin resaltar', 'sin_resaltar', 'none', 'null'):
        return None
    if texto in RESALTADOS_VALIDOS:
        return texto
    raise ErrorValidacion(
        f'El resaltado de {etiqueta} no es válido.',
        {f'{campo}_resaltado': 'Selecciona verde, rojo o sin resaltar.'},
    )


def normalizar_pg_resaltado(valor) -> str | None:
    """Compatibilidad: normaliza el resaltado PG: verde, rojo o NULL."""
    return normalizar_resaltado(valor, 'pg')


def actualizar_resaltado(
    id_medicion: int,
    campo: str,
    valor,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Persiste el resaltado manual de PG/MIN/MAX con auditoría (solo roles de edición)."""
    campo_norm = str(campo or '').strip().lower()
    if campo_norm not in RESALTADO_CAMPOS:
        raise ErrorValidacion(
            'El campo de resaltado no es válido.',
            {'campo': 'Debe ser pg, min o max.'},
        )
    columna, etiqueta = RESALTADO_CAMPOS[campo_norm]
    nuevo = normalizar_resaltado(valor, campo_norm)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        existente = model.obtener_medicion(cur, id_medicion, incluir_anulada=False)
        if not existente:
            raise ErrorValidacion('La medición no existe o está anulada.', codigo=404)
        anterior = normalizar_resaltado(existente.get(columna), campo_norm)
        if anterior != nuevo:
            actualizado = model.actualizar_resaltado(
                cur, id_medicion, campo_norm, nuevo, usuario_id,
            )
            if not actualizado:
                raise ErrorValidacion(
                    f'No se pudo actualizar el resaltado de {etiqueta}.', codigo=409,
                )
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario', 'serologia_medicion',
                id_medicion, f'Resaltado {etiqueta}',
                anterior or '(sin resaltar)', nuevo or '(sin resaltar)', 'UPDATE', cur,
            )
            conn.commit()
        return {
            'id': id_medicion,
            'campo': campo_norm,
            'columna': columna,
            'resaltado': nuevo or '',
            f'{columna}': nuevo or '',
        }
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        cur.close()
        conn.close()


def actualizar_pg_resaltado(
    id_medicion: int,
    valor,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Compatibilidad: persiste el resaltado manual de PG con auditoría."""
    resultado = actualizar_resaltado(
        id_medicion, 'pg', valor, usuario_id, usuario_nombre,
    )
    return {
        'id': resultado['id'],
        'pg_resaltado': resultado.get('pg_resaltado') or '',
    }


# ---------------------------------------------------------------------------
# Consultas para vistas
# ---------------------------------------------------------------------------
def listar_lotes_selector() -> list[dict]:
    return model.listar_lotes_selector()


def listar_catalogos_formulario(existente: Mapping | None = None) -> dict[str, list[dict]]:
    """Catálogos activos; conserva el ítem inactivo que ya usa una medición en edición.

    Los selectores de personas (Quien diligencia y Tecnico) reutilizan el
    mismo servicio que alimenta el formulario de Sistema Digestivo, quien a su
    vez usa los catálogos compartidos de Necropsias.
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        todos = model.listar_catalogos(incluir_inactivos=True, cur=cur)
    finally:
        cur.close()
        conn.close()
    salida = {
        tipo: [dict(item) for item in items if item.get('activo')]
        for tipo, items in todos.items()
    }
    if existente:
        for tipo in TABLAS_CATALOGO:
            actual = existente.get(f'id_{tipo}')
            if not actual:
                continue
            if not any(int(item['id']) == int(actual) for item in salida[tipo]):
                item = next(
                    (item for item in todos[tipo] if int(item['id']) == int(actual)),
                    None,
                )
                if item:
                    salida[tipo].append(dict(item))

    # Reutiliza la consulta/servicio de los selectores de Sistema Digestivo
    # (catalogos_compartidos) e incluye la opcion inactiva ya seleccionada.
    from models.digestivo import services as digestivo_services
    evaluacion_personas = None
    if existente:
        evaluacion_personas = {
            'id_quien_diligencia': existente.get('id_quien_diligencia'),
            'id_responsable': existente.get('id_tecnico'),
        }
    personas = digestivo_services.catalogos_formulario(evaluacion_personas)
    salida['quienes_diligencia'] = [
        dict(item) for item in (personas.get('quienes_diligencia') or [])
    ]
    salida['responsables'] = [
        dict(item) for item in (personas.get('responsables') or [])
    ]
    return salida


def listar_catalogos_filtros() -> dict[str, list[dict]]:
    """Todos los catálogos (incluye inactivos) para filtrar históricos."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        todos = model.listar_catalogos(incluir_inactivos=True, cur=cur)
    finally:
        cur.close()
        conn.close()
    return {tipo: [dict(item) for item in items] for tipo, items in todos.items()}


MENSAJE_PDF_SIN_CAMPOS = (
    'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente'
)


def _pdf_normalizar(texto) -> str:
    valor = unicodedata.normalize('NFKD', str(texto or ''))
    valor = ''.join(c for c in valor if not unicodedata.combining(c))
    return ' '.join(valor.upper().split())


def _pdf_clave(texto) -> str:
    """Clave para comparar códigos/nombres ignorando tildes y puntuación."""
    return re.sub(r'[^A-Z0-9]+', '', _pdf_normalizar(texto))


_PDF_ALIAS_CATALOGO = {
    'enfermedad': {
        'ELAPV': 'AMPV', 'APV': 'AMPV', 'AMPV': 'AMPV',
        'PNEUMOVIRUS': 'AMPV', 'PNEUMOVIRUS AVIAR': 'AMPV',
        'METANEUMOVIRUS': 'AMPV', 'METANEUMOVIRUS AVIAR': 'AMPV',
        'NEWCASTLE': 'NDV', 'ENFERMEDAD DE NEWCASTLE': 'NDV', 'NDV': 'NDV',
        'BRONQUITIS': 'IBV', 'BRONQUITIS INFECCIOSA AVIAR': 'IBV', 'IBV': 'IBV',
        'LARINGOTRAQUEITIS': 'ILT', 'LARINGOTRAQUEITIS AVIAR': 'ILT', 'ILT': 'ILT',
        'GUMBORO': 'IBD', 'IBD': 'IBD',
        'MICOPLASMA GALLISEPTICUM': 'MG', 'MYCOPLASMA GALLISEPTICUM': 'MG', 'MG': 'MG',
        'MICOPLASMA SYNOVIAE': 'MS', 'MYCOPLASMA SYNOVIAE': 'MS', 'MS': 'MS',
    },
    'kit': {
        'BIOCHEK': 'BIOCHEK', 'BIOCHECK': 'BIOCHEK',
        'IDEXX': 'IDEXX',
        'ID.VET': 'IDVET', 'ID VET': 'IDVET', 'IDVET': 'IDVET',
        'ID.VET (HOM. IDEXX)': 'IDVET',
    },
    'laboratorio': {
        'ATP': 'ATP', 'ATP LABORATORIO': 'ATP',
        'ATP LABORATORIO CLINICO VETERINARIO': 'ATP',
        'ANIMED': 'ANIMED', 'ANIMED LTDA': 'ANIMED',
        'SERVET': 'SERVET',
    },
    'sede': {
        'VARGAS': 'VARGAS',
        'LOURDES': 'LOURDES',
    },
}


def _pdf_alias(tipo: str, texto) -> str | None:
    normal = _pdf_normalizar(texto)
    if not normal:
        return None
    alias = _PDF_ALIAS_CATALOGO.get(tipo) or {}
    if normal in alias:
        return alias[normal]
    clave = _pdf_clave(normal)
    for origen, destino in alias.items():
        if _pdf_clave(origen) == clave:
            return destino
    return None


def _pdf_numero_texto(valor):
    if valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero):
        return None
    if numero.is_integer():
        return str(int(numero))
    return str(numero).rstrip('0').rstrip('.')


def _pdf_resolver_catalogo(
    items,
    texto,
    campos_busqueda=('codigo', 'nombre'),
    tipo: str | None = None,
):
    """Devuelve el ID de un catálogo solo si hay coincidencia clara y única.

    Acepta alias explícitos (ELAPV/APV → AMPV, ID.VET → IDVET...), normaliza
    sin tildes y permite contención segura (p. ej. "Vargas Municipio..." →
    VARGAS) únicamente cuando todos los ítems coincidentes apuntan al mismo ID.
    """
    limpio = _pdf_normalizar(texto)
    if not limpio:
        return None
    limpio_clave = _pdf_clave(limpio)
    alias = _pdf_alias(tipo or '', limpio) if tipo else None
    alias_norm = _pdf_normalizar(alias) if alias else None
    alias_clave = _pdf_clave(alias_norm) if alias_norm else None

    exactos: list = []
    por_contencion: list = []
    for item in items or []:
        item_id = item.get('id')
        coincide_exacto = False
        coincide_contencion = False
        for campo in campos_busqueda:
            valor_norm = _pdf_normalizar(item.get(campo))
            if not valor_norm:
                continue
            valor_clave = _pdf_clave(valor_norm)
            if valor_norm == limpio or (valor_clave and valor_clave == limpio_clave):
                coincide_exacto = True
            if alias_norm and (
                valor_norm == alias_norm
                or (alias_clave and valor_clave == alias_clave)
            ):
                coincide_exacto = True
            if not coincide_exacto and len(valor_norm) >= 3:
                patron = r'(?<![A-Z0-9])' + re.escape(valor_norm) + r'(?![A-Z0-9])'
                if re.search(patron, limpio):
                    coincide_contencion = True
                elif len(limpio) >= 3:
                    patron_inv = r'(?<![A-Z0-9])' + re.escape(limpio) + r'(?![A-Z0-9])'
                    if re.search(patron_inv, valor_norm):
                        coincide_contencion = True
        if item_id is None:
            continue
        if coincide_exacto and item_id not in exactos:
            exactos.append(item_id)
        elif coincide_contencion and item_id not in por_contencion:
            por_contencion.append(item_id)
    if len(exactos) == 1:
        return exactos[0]
    if not exactos and len(por_contencion) == 1:
        return por_contencion[0]
    return None


def _pdf_resolver_lote(lotes, texto_lote):
    """Resuelve un lote tolerando ruido de separadores/etiquetas en el PDF.

    Orden: coincidencia exacta normalizada del código; luego tupla numérica
    normalizada con preferencia de sufijo alfabético; finalmente prefijo único
    cuando el PDF solo trae un número. Si hay ambigüedad se abstiene.
    """
    limpio = str(texto_lote or '').strip()
    if not limpio:
        return None
    normalizado = _pdf_normalizar(limpio)
    lista_lotes = [l for l in (lotes or []) if l and l.get('id') is not None]

    def _unico(ids):
        unicos = []
        for item_id in ids:
            if item_id not in unicos:
                unicos.append(item_id)
        return unicos[0] if len(unicos) == 1 else None

    # 1) Coincidencia exacta normalizada por código/nombre del catálogo.
    exactos = []
    for lote in lista_lotes:
        for campo in ('lote', 'nombre'):
            nombre = _pdf_normalizar(lote.get(campo))
            if nombre and nombre == normalizado:
                exactos.append(lote.get('id'))
                break
        else:
            alt = _pdf_normalizar(str(lote.get('lote') or '').replace('-', ' '))
            if alt and alt == normalizado:
                exactos.append(lote.get('id'))
    resultado_exacto = _unico(exactos)
    if resultado_exacto is not None:
        return resultado_exacto

    # 2) Comparación por tupla numérica normalizada.
    tupla_pdf = pdf_lectura.normalizar_lote_numerico(limpio)
    if not tupla_pdf:
        return None
    sufijo_pdf = pdf_lectura.sufijo_lote_numerico(limpio)
    entradas = []
    for lote in lista_lotes:
        nombre = str(lote.get('lote') or lote.get('nombre') or '')
        tupla = pdf_lectura.normalizar_lote_numerico(nombre)
        if not tupla:
            continue
        entradas.append({
            'id': lote.get('id'),
            'tupla': tupla,
            'sufijo': pdf_lectura.sufijo_lote_numerico(nombre),
        })
    coincidencias = [e for e in entradas if e['tupla'] == tupla_pdf]
    if coincidencias:
        misma_letra = [e for e in coincidencias if e['sufijo'] == sufijo_pdf]
        resultado = _unico([e['id'] for e in misma_letra])
        if resultado is not None:
            return resultado
        if sufijo_pdf:
            # Si el PDF trae sufijo A/B y el catálogo no, se ignora la letra
            # solo si la tupla numérica apunta a un único lote.
            resultado = _unico([e['id'] for e in coincidencias])
            if resultado is not None:
                return resultado
        return None

    # 3) Un solo número en el PDF (p. ej. "58"): solo si el prefijo identifica
    # un único lote del catálogo; con varios lotes 58-* se abstiene.
    if len(tupla_pdf) == 1:
        prefijo = [
            e for e in entradas
            if len(e['tupla']) > 1 and e['tupla'][0] == tupla_pdf[0]
        ]
        if len(prefijo) == 1:
            return prefijo[0]['id']
    return None


def extraer_campos_pdf_medicion(contenido: bytes) -> dict[str, Any]:
    """Endpoint ligero: detecta campos claros del PDF sin guardar nada.

    Devuelve ``campos`` con valores listos para el formulario (incluidos IDs de
    catálogos existentes) y ``detectados`` con las etiquetas lógicas aplicadas.
    Si el PDF es escaneado o no hay coincidencias devuelve el aviso oficial.
    """
    advertencias: list[str] = []
    try:
        crudos = pdf_lectura.extraer_campos_pdf(contenido)
    except Exception:
        crudos = {}
    if not crudos:
        return {
            'campos': {}, 'detectados': [],
            'mensaje': MENSAJE_PDF_SIN_CAMPOS, 'advertencias': [],
        }
    advertencias = [
        str(a).strip() for a in (crudos.pop('_advertencias', None) or [])
        if str(a).strip()
    ]

    catalogos = listar_catalogos_formulario(None)
    lotes = listar_lotes_selector()
    campos: dict[str, Any] = {}
    detectados: list[dict[str, str]] = []

    def agregar(campo: str, etiqueta: str, valor, a_formulario: bool = True):
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return
        campos[campo] = valor
        if a_formulario:
            detectados.append({'campo': campo, 'etiqueta': etiqueta})

    agregar('fecha', 'Fecha de toma de muestras', crudos.get('fecha'))
    agregar('fecha_ingreso_lab', 'Fecha ingreso laboratorio', crudos.get('fecha_ingreso_lab'))
    agregar('fecha_analisis_lab', 'Fecha análisis laboratorio', crudos.get('fecha_analisis_lab'))
    agregar('fecha_emision_lab', 'Fecha de emisión resultado laboratorio', crudos.get('fecha_emision_lab'))
    agregar('codigo_historia', 'Código / Historia', crudos.get('codigo_historia'))
    agregar('semana', 'Semana / Edad', crudos.get('semana'))

    sede_id = _pdf_resolver_catalogo(
        catalogos.get('sede'), crudos.get('granja_sede_texto'), ('codigo', 'nombre'),
        tipo='sede',
    )
    if sede_id:
        # El formulario usa el código de la sede (LOURDES / VARGAS).
        sede = next(
            (s for s in catalogos.get('sede') or [] if s.get('id') == sede_id), None,
        )
        agregar('granja_sede', 'Sede', sede.get('codigo') if sede else sede_id)

    lote_id = _pdf_resolver_lote(lotes, crudos.get('lote_texto'))
    if lote_id:
        agregar('id_lote', 'Lote', str(lote_id))

    enf_id = _pdf_resolver_catalogo(
        catalogos.get('enfermedad'), crudos.get('enfermedad_texto'), ('codigo',),
        tipo='enfermedad',
    )
    if enf_id:
        agregar('id_enfermedad', 'Enfermedad', str(enf_id))

    lab_id = _pdf_resolver_catalogo(
        catalogos.get('laboratorio'), crudos.get('laboratorio_texto'), ('codigo', 'nombre'),
        tipo='laboratorio',
    )
    if lab_id:
        agregar('id_laboratorio', 'Laboratorio', str(lab_id))

    kit_id = _pdf_resolver_catalogo(
        catalogos.get('kit'), crudos.get('kit_texto'), ('codigo', 'nombre'),
        tipo='kit',
    )
    if kit_id:
        agregar('id_kit', 'Kit ELISA', str(kit_id))

    for campo, etiqueta in (
        ('media_g', 'MediaG / PG'),
        ('cv_pct', '% CV'),
        ('minimo', 'Mínimo'),
        ('maximo', 'Máximo'),
        ('media_aritmetica', 'Media aritmética'),
        ('desviacion_estandar', 'Desviación estándar / SD'),
    ):
        valor = _pdf_numero_texto(crudos.get(campo))
        if valor is not None:
            agregar(campo, etiqueta, valor)

    # Campos extraídos para trazabilidad; se muestran en la respuesta y solo se
    # enlazan al formulario los que tengan control existente en la plantilla.
    for campo, etiqueta in (
        ('id_reporte_laboratorio', 'Reporte de laboratorio'),
        ('lote_kit', 'Lote del kit'),
        ('cutoff_sp', 'Cut-off S/P'),
    ):
        valor = crudos.get(campo)
        if valor is not None:
            agregar(campo, etiqueta, str(valor).strip(), a_formulario=False)

    for campo, etiqueta in (
        ('muestras_negativas', 'Muestras negativas'),
        ('muestras_dudosas', 'Muestras dudosas'),
        ('muestras_positivas', 'Muestras positivas'),
    ):
        valor = crudos.get(campo)
        if valor is not None:
            agregar(campo, etiqueta, str(int(valor)))

    if crudos.get('_histograma_detectado'):
        for indice in range(len(G_FIELDS)):
            valor = crudos.get(f'g{indice}')
            if valor is not None:
                campos[f'g{indice}'] = str(int(valor))
        detectados.append({'campo': 'histograma', 'etiqueta': 'Histograma (g0–g18)'})

    if not detectados:
        return {
            'campos': campos, 'detectados': [],
            'mensaje': MENSAJE_PDF_SIN_CAMPOS, 'advertencias': advertencias,
        }
    return {
        'campos': campos,
        'detectados': detectados,
        'mensaje': f'Se detectaron {len(detectados)} campos en el PDF.',
        'advertencias': advertencias,
    }


def listar_reportes_laboratorio(excluir_id: int | None = None) -> list[dict]:
    """Reportes de laboratorio activos para alerta visual anti-duplicado."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        filas = model.listar_reportes_activos(cur, excluir_id=excluir_id)
    finally:
        cur.close()
        conn.close()
    return [
        {
            'id': int(fila.get('id') or 0),
            'id_reporte_laboratorio': str(fila.get('id_reporte_laboratorio') or '').strip(),
            'codigo_historia': str(fila.get('codigo_historia') or ''),
            'fecha_display': _fecha_display(fila.get('fecha')),
        }
        for fila in filas
    ]


def obtener_medicion_edicion(id_medicion: int) -> dict | None:
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        fila = model.obtener_medicion(cur, id_medicion, incluir_anulada=True)
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def obtener_medicion_detalle_json(
    id_medicion: int,
    incluir_anulada: bool = False,
) -> dict | None:
    """Devuelve la ficha JSON completa para el modal de detalle individual."""
    raw = obtener_medicion_edicion(id_medicion)
    if not raw:
        return None
    if raw.get('anulado_en') and not incluir_anulada:
        return None
    datos = _formatear_fila_historico(raw)
    salida = _fila_para_json(datos)
    fecha_base = datos.get('fecha_recepcion') or datos.get('fecha_encasetamiento')
    salida['fecha_base_display'] = _fecha_display(fecha_base) if fecha_base else ''
    salida['fecha_recepcion_display'] = (
        _fecha_display(datos.get('fecha_recepcion')) if datos.get('fecha_recepcion') else ''
    )
    salida['fecha_encasetamiento_display'] = (
        _fecha_display(datos.get('fecha_encasetamiento'))
        if datos.get('fecha_encasetamiento') else ''
    )
    salida['galpon'] = str(
        datos.get('marca_galpon') or datos.get('sububicacion_galpon') or ''
    ).strip()
    return salida


def _normalizar_tipo_persona(tipo) -> str:
    clave = str(tipo or '').strip().lower()
    if clave in ('quien_diligencia', 'quienes_diligencia'):
        return 'quien_diligencia'
    if clave in ('responsable', 'responsables', 'tecnico', 'técnico'):
        return 'responsable'
    raise ErrorValidacion('Tipo de catálogo no válido.', codigo=404)


def _persona_json(tipo: str, fila: Mapping) -> dict:
    salida = {
        'id': int(fila.get('id') or 0),
        'nombre': str(fila.get('nombre') or ''),
        'activo': bool(fila.get('activo')),
    }
    if tipo == 'responsable':
        salida['cargo'] = str(fila.get('cargo') or '')
    return salida


def _tabla_catalogo_persona(tipo: str) -> str:
    return 'catalogo_responsables' if tipo == 'responsable' else 'catalogo_quien_diligencia'


def listar_personas_catalogo() -> dict[str, list[dict]]:
    """Lista completa (activos e inactivos) de quienes diligencian y técnicos."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        return {
            'quien_diligencia': [
                _persona_json('quien_diligencia', fila)
                for fila in model.listar_personas_catalogo(cur, 'quien_diligencia', True)
            ],
            'responsable': [
                _persona_json('responsable', fila)
                for fila in model.listar_personas_catalogo(cur, 'responsable', True)
            ],
        }
    finally:
        cur.close()
        conn.close()


def crear_persona_catalogo(
    tipo,
    datos: Mapping,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Crea un nombre en el catálogo compartido de personas desde Serologías."""
    tipo_norm = _normalizar_tipo_persona(tipo)
    datos = datos or {}
    try:
        nombre = normalizar_nombre_catalogo(datos.get('nombre'))
    except ValueError as exc:
        raise ErrorValidacion(str(exc), {'nombre': str(exc)}, codigo=400) from exc
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        try:
            validar_nombre_disponible(cur, tipo_norm, nombre)
            fila = model.insertar_persona_catalogo(cur, tipo_norm, nombre)
            registrar_cambio(
                usuario_id, usuario_nombre or 'Usuario',
                _tabla_catalogo_persona(tipo_norm), int(fila['id']),
                'Nuevo registro', None, nombre, 'INSERT', cur,
            )
            conn.commit()
            return _persona_json(tipo_norm, fila)
        except ValueError as exc:
            conn.rollback()
            codigo = 409 if 'Ya existe' in str(exc) else 400
            raise ErrorValidacion(str(exc), {'nombre': str(exc)}, codigo=codigo) from exc
        except pg_errors.UniqueViolation as exc:
            conn.rollback()
            mensaje = mensaje_duplicado(tipo_norm)
            raise ErrorValidacion(mensaje, {'nombre': mensaje}, codigo=409) from exc
        except Exception:
            conn.rollback()
            raise
    finally:
        cur.close()
        conn.close()


def actualizar_persona_catalogo(
    tipo,
    id_registro: int,
    datos: Mapping,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Edita el nombre de una persona del catálogo compartido."""
    tipo_norm = _normalizar_tipo_persona(tipo)
    datos = datos or {}
    try:
        nombre = normalizar_nombre_catalogo(datos.get('nombre'))
    except ValueError as exc:
        raise ErrorValidacion(str(exc), {'nombre': str(exc)}, codigo=400) from exc
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        try:
            anterior = model.obtener_persona_por_id(cur, tipo_norm, int(id_registro))
            if not anterior:
                raise ErrorValidacion('El registro del catálogo no existe.', codigo=404)
            validar_nombre_disponible(cur, tipo_norm, nombre, excluir_id=int(id_registro))
            fila = model.actualizar_persona_catalogo(cur, tipo_norm, int(id_registro), nombre)
            if not fila:
                raise ErrorValidacion('El registro del catálogo no existe.', codigo=404)
            anterior_nombre = str(anterior.get('nombre') or '')
            if anterior_nombre != nombre:
                registrar_cambio(
                    usuario_id, usuario_nombre or 'Usuario',
                    _tabla_catalogo_persona(tipo_norm), int(id_registro),
                    'Nombre', anterior_nombre, nombre, 'UPDATE', cur,
                )
            conn.commit()
            return _persona_json(tipo_norm, fila)
        except ErrorValidacion:
            conn.rollback()
            raise
        except ValueError as exc:
            conn.rollback()
            codigo = 409 if 'Ya existe' in str(exc) else 400
            raise ErrorValidacion(str(exc), {'nombre': str(exc)}, codigo=codigo) from exc
        except pg_errors.UniqueViolation as exc:
            conn.rollback()
            mensaje = mensaje_duplicado(tipo_norm)
            raise ErrorValidacion(mensaje, {'nombre': mensaje}, codigo=409) from exc
        except Exception:
            conn.rollback()
            raise
    finally:
        cur.close()
        conn.close()


def cambiar_estado_persona_catalogo(
    tipo,
    id_registro: int,
    activo,
    usuario_id,
    usuario_nombre: str | None,
) -> dict[str, Any]:
    """Activa o inactiva una persona del catálogo compartido."""
    tipo_norm = _normalizar_tipo_persona(tipo)
    estado = bool(activo)
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        try:
            anterior = model.obtener_persona_por_id(cur, tipo_norm, int(id_registro))
            if not anterior:
                raise ErrorValidacion('El registro del catálogo no existe.', codigo=404)
            fila = model.cambiar_estado_persona_catalogo(cur, tipo_norm, int(id_registro), estado)
            if not fila:
                raise ErrorValidacion('El registro del catálogo no existe.', codigo=404)
            if bool(anterior.get('activo')) != estado:
                registrar_cambio(
                    usuario_id, usuario_nombre or 'Usuario',
                    _tabla_catalogo_persona(tipo_norm), int(id_registro),
                    'Estado', 'activo' if anterior.get('activo') else 'inactivo',
                    'activo' if estado else 'inactivo', 'UPDATE', cur,
                )
            conn.commit()
            return _persona_json(tipo_norm, fila)
        except ErrorValidacion:
            conn.rollback()
            raise
        except Exception:
            conn.rollback()
            raise
    finally:
        cur.close()
        conn.close()


def obtener_adjunto_para_descarga(id_adjunto: int) -> dict | None:
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        fila = model.obtener_adjunto_por_id(cur, id_adjunto)
        return dict(fila) if fila else None
    finally:
        cur.close()
        conn.close()


def valores_formulario(existente: Mapping | None = None) -> dict[str, str]:
    """Valores listos para pintar en el formulario (nuevo o edición)."""
    valores: dict[str, str] = {
        'fecha': '',
        'codigo_historia': '',
        'granja_sede': '',
        'id_lote': '',
        'sububicacion_galpon': '',
        'semana': '',
        'id_enfermedad': '',
        'id_laboratorio': '',
        'id_kit': '',
        'media_g': '',
        'cv_pct': '',
        'minimo': '',
        'maximo': '',
        'muestras_negativas': '',
        'muestras_dudosas': '',
        'muestras_positivas': '',
        'cutoff_sp': '',
        'media_aritmetica': '',
        'desviacion_estandar': '',
        'id_reporte_laboratorio': '',
        'lote_kit': '',
        'fecha_ingreso_lab': '',
        'fecha_analisis_lab': '',
        'fecha_emision_lab': '',
        'motivo_muestreo': '',
        'vacuna_via': '',
        'tratamiento_activo': '',
        'id_quien_diligencia': '',
        'id_tecnico': '',
        'observaciones': '',
    }
    for g in G_FIELDS:
        valores[g] = ''
    if not existente:
        return valores

    def _entero_opcional(valor) -> str:
        return '' if valor is None else str(int(valor))

    valores.update({
        'fecha': _fecha_iso(existente.get('fecha')) or '',
        'codigo_historia': existente.get('codigo_historia') or '',
        'granja_sede': existente.get('granja_sede') or '',
        'id_lote': str(existente.get('id_lote') or ''),
        'sububicacion_galpon': existente.get('sububicacion_galpon') or '',
        'semana': str(existente.get('semana') or ''),
        'id_enfermedad': str(existente.get('id_enfermedad') or ''),
        'id_laboratorio': str(existente.get('id_laboratorio') or ''),
        'id_kit': str(existente.get('id_kit') or ''),
        'media_g': _decimal_texto(existente.get('media_g')),
        'cv_pct': _decimal_texto(existente.get('cv_pct')),
        'minimo': _decimal_texto(existente.get('minimo')),
        'maximo': _decimal_texto(existente.get('maximo')),
        'muestras_negativas': _entero_opcional(existente.get('muestras_negativas')),
        'muestras_dudosas': _entero_opcional(existente.get('muestras_dudosas')),
        'muestras_positivas': _entero_opcional(existente.get('muestras_positivas')),
        'cutoff_sp': existente.get('cutoff_sp') or '',
        'media_aritmetica': _decimal_texto(existente.get('media_aritmetica')),
        'desviacion_estandar': _decimal_texto(existente.get('desviacion_estandar')),
        'id_reporte_laboratorio': existente.get('id_reporte_laboratorio') or '',
        'lote_kit': existente.get('lote_kit') or '',
        'fecha_ingreso_lab': _fecha_iso(existente.get('fecha_ingreso_lab')) or '',
        'fecha_analisis_lab': _fecha_iso(existente.get('fecha_analisis_lab')) or '',
        'fecha_emision_lab': _fecha_iso(existente.get('fecha_emision_lab')) or '',
        'motivo_muestreo': existente.get('motivo_muestreo') or '',
        'vacuna_via': existente.get('vacuna_via') or '',
        'tratamiento_activo': existente.get('tratamiento_activo') or '',
        'id_quien_diligencia': str(existente.get('id_quien_diligencia') or ''),
        'id_tecnico': str(existente.get('id_tecnico') or ''),
        'observaciones': existente.get('observaciones') or '',
    })
    for g in G_FIELDS:
        valores[g] = str(int(existente.get(g) or 0))
    return valores


def _formatear_fila_historico(fila: Mapping) -> dict:
    datos = dict(fila)
    datos['laboratorio_nombre'] = _texto_catalogo_sin_especificar(
        datos.get('laboratorio_nombre')
    )
    datos['kit_nombre'] = _texto_catalogo_sin_especificar(
        datos.get('kit_nombre')
    )
    fecha = datos.get('fecha')
    datos['fecha_iso'] = _fecha_iso(fecha) or ''
    datos['fecha_display'] = _fecha_display(fecha)
    datos['anulado_en_display'] = (
        _fecha_hora_display(datos.get('anulado_en')) if datos.get('anulado_en') else ''
    )
    datos['creado_en_display'] = (
        _fecha_hora_display(datos.get('creado_en')) if datos.get('creado_en') else ''
    )
    datos['actualizado_en_display'] = (
        _fecha_hora_display(datos.get('actualizado_en'))
        if datos.get('actualizado_en') else ''
    )
    datos['activa'] = datos.get('anulado_en') is None
    datos['media_g_txt'] = _decimal_texto(datos.get('media_g'))
    datos['cv_pct_txt'] = _decimal_texto(datos.get('cv_pct'))
    datos['minimo_txt'] = _decimal_texto(datos.get('minimo'))
    datos['maximo_txt'] = _decimal_texto(datos.get('maximo'))
    datos['media_g_fmt'] = _formato_miles(datos.get('media_g'))
    datos['cv_pct_fmt'] = _formato_cv(datos.get('cv_pct'))
    datos['minimo_fmt'] = _formato_miles(datos.get('minimo'))
    datos['maximo_fmt'] = _formato_miles(datos.get('maximo'))
    datos['media_aritmetica_fmt'] = _formato_miles(datos.get('media_aritmetica'))
    datos['desviacion_estandar_fmt'] = _formato_miles(datos.get('desviacion_estandar'))
    datos['g_valores'] = [int(datos.get(g) or 0) for g in G_FIELDS]
    datos['total_sueros'] = int(datos.get('total_sueros') or sum(datos['g_valores']))
    datos['pg_resaltado'] = str(datos.get('pg_resaltado') or '').strip().lower()
    datos['min_resaltado'] = str(datos.get('min_resaltado') or '').strip().lower()
    datos['max_resaltado'] = str(datos.get('max_resaltado') or '').strip().lower()
    datos['kit_tono'] = _tono_kit(datos.get('kit_nombre'), datos.get('id_kit'))
    for campo in ('fecha_ingreso_lab', 'fecha_analisis_lab', 'fecha_emision_lab'):
        datos[f'{campo}_iso'] = _fecha_iso(datos.get(campo)) or ''
        datos[f'{campo}_display'] = (
            _fecha_display(datos.get(campo)) if datos.get(campo) else ''
        )
    for campo in ('muestras_negativas', 'muestras_dudosas', 'muestras_positivas'):
        valor = datos.get(campo)
        datos[campo] = int(valor) if valor is not None else None
    cutoff = str(datos.get('cutoff_sp') or '').strip()
    datos['cutoff_sp'] = cutoff or None
    positivas = datos.get('muestras_positivas')
    if positivas is not None and datos['total_sueros'] > 0:
        porcentaje = (
            Decimal(positivas) / Decimal(datos['total_sueros']) * Decimal(100)
        ).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
        datos['porcentaje_positivos'] = float(porcentaje)
        datos['porcentaje_positivos_fmt'] = f'{porcentaje:.1f}%'
    else:
        datos['porcentaje_positivos'] = None
        datos['porcentaje_positivos_fmt'] = ''
    codigo_enfermedad = str(datos.get('enfermedad_codigo') or '').strip().upper()
    datos['alerta_positivos'] = bool(
        positivas is not None and positivas > 0
        and codigo_enfermedad in ENFERMEDADES_ALERTA_POSITIVOS
    )
    fecha_ingreso = _fecha_objeto(datos.get('fecha_ingreso_lab'))
    fecha_emision = _fecha_objeto(datos.get('fecha_emision_lab'))
    datos['tiempo_respuesta_dias'] = (
        (fecha_emision - fecha_ingreso).days
        if fecha_ingreso and fecha_emision else None
    )
    datos['histograma_tooltip'] = ' · '.join(
        f'{g}: {int(datos.get(g) or 0)}' for g in G_FIELDS
    )
    # El sombreado se calcula por bloque en listar_historico_agrupado.
    datos['ref_inicio'] = None
    datos['ref_fin'] = None
    datos['ref_tono'] = ''
    creado = (
        datos.get('creado_por_nombre')
        or datos.get('creado_por_username')
        or ''
    )
    if not creado and datos.get('creado_por'):
        creado = f'Usuario {datos.get("creado_por")}'
    datos['creado_por_display'] = str(creado)
    return datos


def _formatear_fila_listado(fila: Mapping) -> dict:
    """Formato liviano para el listado agrupado y sus gráficos.

    Evita calcular textos de auditoría, positividad, fechas de laboratorio y
    demás derivados que solo usa el modal de detalle individual (el cual
    consulta su ficha completa bajo demanda).
    """
    datos = dict(fila)
    datos['laboratorio_nombre'] = _texto_catalogo_sin_especificar(
        datos.get('laboratorio_nombre')
    )
    datos['kit_nombre'] = _texto_catalogo_sin_especificar(
        datos.get('kit_nombre')
    )
    fecha = datos.get('fecha')
    datos['fecha_iso'] = _fecha_iso(fecha) or ''
    datos['fecha_display'] = _fecha_display(fecha)
    datos['activa'] = datos.get('anulado_en') is None
    datos['media_g_fmt'] = _formato_miles(datos.get('media_g'))
    datos['cv_pct_fmt'] = _formato_cv(datos.get('cv_pct'))
    datos['minimo_fmt'] = _formato_miles(datos.get('minimo'))
    datos['maximo_fmt'] = _formato_miles(datos.get('maximo'))
    datos['g_valores'] = [int(datos.get(g) or 0) for g in G_FIELDS]
    datos['total_sueros'] = int(datos.get('total_sueros') or sum(datos['g_valores']))
    datos['pg_resaltado'] = str(datos.get('pg_resaltado') or '').strip().lower()
    datos['min_resaltado'] = str(datos.get('min_resaltado') or '').strip().lower()
    datos['max_resaltado'] = str(datos.get('max_resaltado') or '').strip().lower()
    datos['kit_tono'] = _tono_kit(datos.get('kit_nombre'), datos.get('id_kit'))
    datos['histograma'] = datos['g_valores']
    # El sombreado se calcula por bloque en listar_historico_agrupado.
    datos['ref_inicio'] = None
    datos['ref_fin'] = None
    datos['ref_tono'] = ''
    return datos


def listar_historico(filtros: dict, pagina: int = 1, por_pagina: int = 25) -> dict:
    resultado = model.listar_mediciones(
        filtros,
        pagina=pagina,
        por_pagina=por_pagina,
        incluir_anuladas=bool(filtros.get('incluir_anuladas')),
    )
    resultado['filas'] = [_formatear_fila_historico(f) for f in resultado['filas']]
    return resultado


def _fila_para_json(datos: Mapping) -> dict:
    """Versión JSON segura para gráficos y modales ampliados."""
    return {
        'id': int(datos.get('id') or 0),
        'bloque_clave': datos.get('bloque_clave') or '',
        'grupo_clave': datos.get('grupo_clave') or '',
        'fecha_iso': datos.get('fecha_iso') or '',
        'fecha_display': datos.get('fecha_display') or '',
        'codigo_historia': str(datos.get('codigo_historia') or ''),
        'id_lote': int(datos.get('id_lote') or 0),
        'lote': str(datos.get('lote') or ''),
        'semana': int(datos.get('semana') or 0),
        'id_enfermedad': int(datos.get('id_enfermedad') or 0),
        'enfermedad_codigo': str(datos.get('enfermedad_codigo') or ''),
        'enfermedad_nombre': str(datos.get('enfermedad_nombre') or ''),
        'id_laboratorio': int(datos.get('id_laboratorio') or 0),
        'laboratorio_nombre': _texto_catalogo_sin_especificar(datos.get('laboratorio_nombre')),
        'id_kit': int(datos.get('id_kit') or 0),
        'kit_nombre': _texto_catalogo_sin_especificar(datos.get('kit_nombre')),
        'total_sueros': int(datos.get('total_sueros') or 0),
        'media_g': _numero_json(datos.get('media_g')),
        'cv_pct': _numero_json(datos.get('cv_pct')),
        'minimo': _numero_json(datos.get('minimo')),
        'maximo': _numero_json(datos.get('maximo')),
        'media_g_fmt': datos.get('media_g_fmt') or '',
        'cv_pct_fmt': datos.get('cv_pct_fmt') or '',
        'minimo_fmt': datos.get('minimo_fmt') or '',
        'maximo_fmt': datos.get('maximo_fmt') or '',
        'histograma': list(datos.get('g_valores') or []),
        'observaciones': str(datos.get('observaciones') or ''),
        'granja_sede': str(datos.get('granja_sede') or ''),
        'pg_resaltado': str(datos.get('pg_resaltado') or ''),
        'min_resaltado': str(datos.get('min_resaltado') or ''),
        'max_resaltado': str(datos.get('max_resaltado') or ''),
        'kit_tono': int(datos.get('kit_tono') or 0),
        'muestras_negativas': datos.get('muestras_negativas'),
        'muestras_dudosas': datos.get('muestras_dudosas'),
        'muestras_positivas': datos.get('muestras_positivas'),
        'cutoff_sp': str(datos.get('cutoff_sp') or ''),
        'porcentaje_positivos': datos.get('porcentaje_positivos'),
        'porcentaje_positivos_fmt': str(datos.get('porcentaje_positivos_fmt') or ''),
        'alerta_positivos': bool(datos.get('alerta_positivos')),
        'media_aritmetica': _numero_json(datos.get('media_aritmetica')),
        'media_aritmetica_fmt': str(datos.get('media_aritmetica_fmt') or ''),
        'desviacion_estandar': _numero_json(datos.get('desviacion_estandar')),
        'desviacion_estandar_fmt': str(datos.get('desviacion_estandar_fmt') or ''),
        'fecha_ingreso_lab': str(datos.get('fecha_ingreso_lab_iso') or ''),
        'fecha_ingreso_lab_display': str(datos.get('fecha_ingreso_lab_display') or ''),
        'fecha_analisis_lab': str(datos.get('fecha_analisis_lab_iso') or ''),
        'fecha_analisis_lab_display': str(datos.get('fecha_analisis_lab_display') or ''),
        'fecha_emision_lab': str(datos.get('fecha_emision_lab_iso') or ''),
        'fecha_emision_lab_display': str(datos.get('fecha_emision_lab_display') or ''),
        'tiempo_respuesta_dias': datos.get('tiempo_respuesta_dias'),
        'empresa': str(datos.get('empresa') or ''),
        'granja_prod': str(datos.get('granja_prod') or ''),
        'granja_lev': str(datos.get('granja_lev') or ''),
        'sububicacion_galpon': str(datos.get('sububicacion_galpon') or ''),
        'variedad': str(datos.get('variedad') or ''),
        'tipo_galpon': str(datos.get('tipo_galpon') or ''),
        'marca_galpon': str(datos.get('marca_galpon') or ''),
        'creado_por_display': str(datos.get('creado_por_display') or ''),
        'id_quien_diligencia': (
            int(datos['id_quien_diligencia']) if datos.get('id_quien_diligencia') else None
        ),
        'quien_diligencia_nombre': str(datos.get('quien_diligencia_nombre') or ''),
        'id_tecnico': (
            int(datos['id_tecnico']) if datos.get('id_tecnico') else None
        ),
        'tecnico_nombre': str(datos.get('tecnico_nombre') or ''),
        'creado_en_display': str(datos.get('creado_en_display') or ''),
        'actualizado_en_display': str(datos.get('actualizado_en_display') or ''),
        'anulado_en_display': str(datos.get('anulado_en_display') or ''),
        'motivo_anulacion': str(datos.get('motivo_anulacion') or ''),
        'activa': bool(datos.get('activa')),
        'id_adjunto': int(datos['id_adjunto']) if datos.get('id_adjunto') else None,
        'adjunto_nombre': str(datos.get('adjunto_nombre') or ''),
    }


def _fila_para_json_listado(datos: Mapping) -> dict:
    """JSON compacto para la vista general (lista, gráficos y modales de lote).

    El detalle individual completo se sirve únicamente al abrir el modal desde
    /api/serologias/mediciones/<id>/detalle.
    """
    return {
        'id': int(datos.get('id') or 0),
        'bloque_clave': datos.get('bloque_clave') or '',
        'grupo_clave': datos.get('grupo_clave') or '',
        'fecha_iso': datos.get('fecha_iso') or '',
        'fecha_display': datos.get('fecha_display') or '',
        'codigo_historia': str(datos.get('codigo_historia') or ''),
        'id_lote': int(datos.get('id_lote') or 0),
        'lote': str(datos.get('lote') or ''),
        'semana': int(datos.get('semana') or 0),
        'id_enfermedad': int(datos.get('id_enfermedad') or 0),
        'enfermedad_orden': int(datos.get('enfermedad_orden') or 9999),
        'enfermedad_codigo': str(datos.get('enfermedad_codigo') or ''),
        'enfermedad_nombre': str(datos.get('enfermedad_nombre') or ''),
        'id_laboratorio': int(datos.get('id_laboratorio') or 0),
        'laboratorio_nombre': _texto_catalogo_sin_especificar(datos.get('laboratorio_nombre')),
        'id_kit': int(datos.get('id_kit') or 0),
        'kit_nombre': _texto_catalogo_sin_especificar(datos.get('kit_nombre')),
        'kit_tono': int(datos.get('kit_tono') or 0),
        'total_sueros': int(datos.get('total_sueros') or 0),
        'media_g': _numero_json(datos.get('media_g')),
        'cv_pct': _numero_json(datos.get('cv_pct')),
        'minimo': _numero_json(datos.get('minimo')),
        'maximo': _numero_json(datos.get('maximo')),
        'media_g_fmt': datos.get('media_g_fmt') or '',
        'cv_pct_fmt': datos.get('cv_pct_fmt') or '',
        'minimo_fmt': datos.get('minimo_fmt') or '',
        'maximo_fmt': datos.get('maximo_fmt') or '',
        'histograma': list(datos.get('g_valores') or []),
        'observaciones': str(datos.get('observaciones') or ''),
        'pg_resaltado': str(datos.get('pg_resaltado') or ''),
        'min_resaltado': str(datos.get('min_resaltado') or ''),
        'max_resaltado': str(datos.get('max_resaltado') or ''),
        'activa': bool(datos.get('activa')),
        'motivo_anulacion': str(datos.get('motivo_anulacion') or ''),
        'id_adjunto': int(datos['id_adjunto']) if datos.get('id_adjunto') else None,
        'adjunto_nombre': str(datos.get('adjunto_nombre') or ''),
    }


def listar_historico_agrupado(
    filtros: Mapping,
    pagina: int = 1,
    lotes_por_pagina: int | None = None,
) -> dict:
    """Vista general tipo Excel agrupada jerárquicamente por lote.

    Primero construye un contenedor maestro por lote (id_lote) y dentro de
    cada lote agrupa las mediciones por (enfermedad, kit ELISA), sin separar
    por laboratorio ni por sububicación. Las filas internas se ordenan por
    edad/semana y fecha ascendente. La paginación, cuando se solicita, se
    aplica por lotes completos para no partir un lote entre páginas.
    """
    filas = [
        _formatear_fila_listado(f)
        for f in model.listar_mediciones_vista(
            dict(filtros or {}),
            incluir_anuladas=bool((filtros or {}).get('incluir_anuladas')),
        )
    ]

    mapa_lotes: dict[int, dict] = {}
    mapa_bloques: dict[str, dict] = {}
    for fila in filas:
        id_lote = int(fila.get('id_lote') or 0)
        id_enfermedad = int(fila.get('id_enfermedad') or 0)
        id_kit = int(fila.get('id_kit') or 0)
        clave = f'lote-{id_lote}-enf-{id_enfermedad}-kit-{id_kit}'
        fila['bloque_clave'] = clave

        lote = mapa_lotes.get(id_lote)
        if lote is None:
            lote = {
                'id_lote': id_lote,
                'lote': str(fila.get('lote') or ''),
                'bloques': [],
                '_filas': [],
            }
            mapa_lotes[id_lote] = lote

        bloque = mapa_bloques.get(clave)
        if bloque is None:
            orden_bruto = fila.get('enfermedad_orden')
            try:
                enfermedad_orden = int(orden_bruto) if orden_bruto is not None else 9999
            except (TypeError, ValueError):
                enfermedad_orden = 9999
            bloque = {
                'clave': clave,
                'id_lote': id_lote,
                'lote': str(fila.get('lote') or ''),
                'enfermedad_codigo': str(fila.get('enfermedad_codigo') or ''),
                'enfermedad_nombre': str(fila.get('enfermedad_nombre') or ''),
                'id_enfermedad': id_enfermedad,
                'enfermedad_orden': enfermedad_orden,
                'kit_nombre': str(fila.get('kit_nombre') or ''),
                'id_kit': id_kit,
                'ref_inicio': None,
                'ref_fin': None,
                'ref_tono': '',
                'filas': [],
                'sumas_g': [0] * len(HISTOGRAM_BINS),
            }
            mapa_bloques[clave] = bloque
            lote['bloques'].append(bloque)

        bloque['filas'].append(fila)
        for indice, g in enumerate(G_FIELDS):
            bloque['sumas_g'][indice] += int(fila.get(g) or 0)
        lote['_filas'].append(fila)

    for bloque in mapa_bloques.values():
        filas_bloque = bloque['filas']
        filas_bloque.sort(key=lambda f: (
            int(f.get('semana') or 0),
            str(f.get('fecha_iso') or ''),
            int(f.get('id') or 0),
        ))
        bloque['sububicaciones'] = sorted({
            str(f.get('sububicacion_galpon') or '').strip()
            for f in filas_bloque
            if str(f.get('sububicacion_galpon') or '').strip()
        })
        bloque['laboratorios'] = sorted({
            str(f.get('laboratorio_nombre') or '').strip()
            for f in filas_bloque
            if str(f.get('laboratorio_nombre') or '').strip()
        })
        bloque['n_mediciones'] = len(filas_bloque)
        bloque['total_sueros'] = sum(bloque['sumas_g'])
        # La sombra clínica se calcula por (Lote, Enfermedad) más abajo; aquí
        # no se recalcula para no repetir el mismo trabajo dos veces.
        bloque['sumas_g_fmt'] = [
            f'{valor:,}' if valor else '' for valor in bloque['sumas_g']
        ]
        semanas = [int(f.get('semana') or 0) for f in filas_bloque]
        bloque['semana_min'] = min(semanas) if semanas else 0
        bloque['semana_max'] = max(semanas) if semanas else 0
        fechas = sorted(
            str(f.get('fecha_iso') or '') for f in filas_bloque
            if f.get('fecha_iso')
        )
        bloque['fecha_min'] = _fecha_display(fechas[0]) if fechas else ''
        bloque['fecha_max'] = _fecha_display(fechas[-1]) if fechas else ''
        bloque['_fecha_max_iso'] = fechas[-1] if fechas else ''
        bloque['_fecha_min_iso'] = fechas[0] if fechas else ''

    lotes: list[dict] = []
    for lote in mapa_lotes.values():
        filas_lote = lote.pop('_filas')
        filas_lote.sort(key=lambda f: (
            int(f.get('enfermedad_orden') or 9999),
            str(f.get('enfermedad_codigo') or '').upper(),
            int(f.get('semana') or 0),
            str(f.get('fecha_iso') or ''),
            int(f.get('id') or 0),
        ))
        bloques_lote = sorted(
            lote['bloques'],
            key=lambda b: (
                int(b.get('enfermedad_orden') or 9999),
                str(b.get('enfermedad_codigo') or '').upper(),
                str(b.get('kit_nombre') or '').upper(),
                int(b.get('id_kit') or 0),
                int(b.get('id_enfermedad') or 0),
            ),
        )
        lote['bloques'] = bloques_lote
        lote['n_bloques'] = len(bloques_lote)
        lote['n_mediciones'] = len(filas_lote)
        lote['total_sueros'] = sum(int(b.get('total_sueros') or 0) for b in bloques_lote)
        lote['n_enfermedades'] = len({
            int(f.get('id_enfermedad') or 0) for f in filas_lote
        })
        semanas = [int(f.get('semana') or 0) for f in filas_lote]
        lote['semana_min'] = min(semanas) if semanas else 0
        lote['semana_max'] = max(semanas) if semanas else 0
        fechas = sorted(
            str(f.get('fecha_iso') or '') for f in filas_lote
            if f.get('fecha_iso')
        )
        lote['fecha_min'] = _fecha_display(fechas[0]) if fechas else ''
        lote['fecha_max'] = _fecha_display(fechas[-1]) if fechas else ''
        lote['_fecha_max_iso'] = fechas[-1] if fechas else ''
        lote['_fecha_min_iso'] = fechas[0] if fechas else ''
        granjas = []
        variedades = []
        for fila_lote in filas_lote:
            for campo in ('granja_prod', 'granja_lev'):
                valor = str(fila_lote.get(campo) or '').strip()
                if valor and valor not in granjas:
                    granjas.append(valor)
            variedad = str(fila_lote.get('variedad') or '').strip()
            if variedad and variedad not in variedades:
                variedades.append(variedad)
        lote['granjas'] = granjas
        lote['variedades'] = variedades
        lote['granja_display'] = ' / '.join(granjas)
        lote['variedad_display'] = ' / '.join(variedades)
        lote['granja_variedad'] = ' · '.join(
            parte for parte in (lote['granja_display'], lote['variedad_display']) if parte
        )

        # Filas consecutivas del lote: todas las enfermedades/kits juntos,
        # ordenadas por enfermedad, edad ascendente y fecha ascendente.
        lote['filas'] = filas_lote

        # La sombra clínica se calcula por (Lote, Enfermedad), sin separar kits.
        # Los bloques ya traen su histograma acumulado; se suman por enfermedad
        # en lugar de volver a recorrer todas las filas.
        sumas_por_enfermedad: dict[int, list[int]] = {}
        info_por_enfermedad: dict[int, tuple[str, str]] = {}
        for bloque in bloques_lote:
            enf_id = int(bloque.get('id_enfermedad') or 0)
            info_por_enfermedad.setdefault(
                enf_id,
                (
                    str(bloque.get('enfermedad_codigo') or ''),
                    str(bloque.get('enfermedad_nombre') or ''),
                ),
            )
            acumulado = sumas_por_enfermedad.setdefault(
                enf_id, [0] * len(HISTOGRAM_BINS),
            )
            for indice, valor in enumerate(bloque.get('sumas_g') or []):
                if indice < len(HISTOGRAM_BINS):
                    acumulado[indice] += int(valor or 0)
        sombras_enf = {
            enf_id: _sombra_bloque(
                sumas,
                enfermedad_codigo=info_por_enfermedad.get(enf_id, ('', ''))[0],
                enfermedad_nombre=info_por_enfermedad.get(enf_id, ('', ''))[1],
            )
            for enf_id, sumas in sumas_por_enfermedad.items()
        }
        for fila_lote in filas_lote:
            enf_id = int(fila_lote.get('id_enfermedad') or 0)
            inicio, fin, tono = sombras_enf.get(enf_id, (None, None, ''))
            fila_lote['ref_inicio'] = inicio
            fila_lote['ref_fin'] = fin
            fila_lote['ref_tono'] = tono
            fila_lote['grupo_sombra_clave'] = (
                f'lote-{int(fila_lote.get("id_lote") or 0)}-enf-{enf_id}'
            )
        for bloque in bloques_lote:
            enf_id = int(bloque.get('id_enfermedad') or 0)
            inicio, fin, tono = sombras_enf.get(enf_id, (None, None, ''))
            bloque['ref_inicio'] = inicio
            bloque['ref_fin'] = fin
            bloque['ref_tono'] = tono

        # Subgrupos consolidados por (Lote, Enfermedad) dentro de la tabla única.
        grupos_lote: list[dict] = []
        grupos_por_enf: dict[int, dict] = {}
        for fila_lote in filas_lote:
            enf_id = int(fila_lote.get('id_enfermedad') or 0)
            grupo = grupos_por_enf.get(enf_id)
            if grupo is None:
                grupo = {
                    'clave': f'grupo-lote-{int(fila_lote.get("id_lote") or 0)}-enf-{enf_id}',
                    'id_lote': int(fila_lote.get('id_lote') or 0),
                    'lote': str(fila_lote.get('lote') or ''),
                    'id_enfermedad': enf_id,
                    'enfermedad_codigo': str(fila_lote.get('enfermedad_codigo') or ''),
                    'enfermedad_nombre': str(fila_lote.get('enfermedad_nombre') or ''),
                    'filas': [],
                    'sumas_g': list(sumas_por_enfermedad.get(
                        enf_id, [0] * len(HISTOGRAM_BINS),
                    )),
                    'sumas_g_fmt': [],
                    'kits_mapa': {},
                }
                grupos_por_enf[enf_id] = grupo
                grupos_lote.append(grupo)
            fila_lote['grupo_clave'] = grupo['clave']
            fila_lote['grupo_etiqueta'] = (
                f"{lote.get('lote') or ''} · {grupo.get('enfermedad_codigo') or ''}"
            )
            grupo['filas'].append(fila_lote)
            kit_nombre = str(fila_lote.get('kit_nombre') or '').strip()
            if kit_nombre and kit_nombre not in grupo['kits_mapa']:
                grupo['kits_mapa'][kit_nombre] = {
                    'nombre': kit_nombre,
                    'tono': int(fila_lote.get('kit_tono') or 0),
                }
        for indice_grupo, grupo in enumerate(grupos_lote):
            kit_mapa = grupo.pop('kits_mapa', {})
            grupo['kits'] = sorted(kit_mapa.values(), key=lambda k: k['nombre'].lower())
            grupo['kits_mezclados'] = len(grupo['kits']) > 1
            grupo['n_mediciones'] = len(grupo['filas'])
            grupo['total_sueros'] = sum(grupo['sumas_g'])
            grupo['sumas_g_fmt'] = [
                f'{valor:,}' if valor else '' for valor in grupo['sumas_g']
            ]
            semanas_grupo = [int(f.get('semana') or 0) for f in grupo['filas']]
            grupo['semana_min'] = min(semanas_grupo) if semanas_grupo else 0
            grupo['semana_max'] = max(semanas_grupo) if semanas_grupo else 0
            inicio, fin, tono = sombras_enf.get(
                int(grupo.get('id_enfermedad') or 0), (None, None, ''),
            )
            grupo['ref_inicio'] = inicio
            grupo['ref_fin'] = fin
            grupo['ref_tono'] = tono
            grupo['es_fin_lote'] = indice_grupo == len(grupos_lote) - 1
        lote['grupos'] = grupos_lote

        sumas_lote = [0] * len(HISTOGRAM_BINS)
        for bloque in bloques_lote:
            for indice, valor in enumerate(bloque.get('sumas_g') or []):
                if indice < len(HISTOGRAM_BINS):
                    sumas_lote[indice] += int(valor or 0)
        lote['sumas_g'] = sumas_lote
        lote['sumas_g_fmt'] = [
            f'{valor:,}' if valor else '' for valor in sumas_lote
        ]
        lote['kits'] = sorted({
            str(f.get('kit_nombre') or '').strip()
            for f in filas_lote
            if str(f.get('kit_nombre') or '').strip()
        })
        lote['laboratorios'] = sorted({
            str(f.get('laboratorio_nombre') or '').strip()
            for f in filas_lote
            if str(f.get('laboratorio_nombre') or '').strip()
        })
        lote['enfermedades_resumen'] = sorted({
            (str(f.get('enfermedad_codigo') or ''), str(f.get('enfermedad_nombre') or ''))
            for f in filas_lote
            if str(f.get('enfermedad_codigo') or '').strip()
        })
        lote['kits_mezclados'] = len(lote['kits']) > 1
        lotes.append(lote)

    orden = str((filtros or {}).get('orden') or 'desc').strip().lower()
    if orden not in ('asc', 'desc'):
        orden = 'desc'

    def _orden_lote(lote):
        return (
            _clave_orden_natural(lote.get('lote')),
            int(lote.get('id_lote') or 0),
        )

    # Los lotes se ordenan por fecha de su medición más reciente (desc =
    # más recientes primero), con desempate natural por código de lote.
    # Los sub-bloques internos siempre siguen el orden de enfermedad del
    # catálogo y luego kit ELISA; las filas internas y las gráficas de PG
    # conservan orden cronológico ascendente por edad/semana y fecha.
    lotes.sort(key=_orden_lote)
    lotes.sort(key=lambda l: l.get('_fecha_max_iso') or '', reverse=(orden == 'desc'))

    bloques = [b for lote in lotes for b in lote['bloques']]
    bloques_json = [
        {
            'clave': b['clave'],
            'id_lote': b['id_lote'],
            'lote': b['lote'],
            'enfermedad_codigo': b['enfermedad_codigo'],
            'enfermedad_nombre': b['enfermedad_nombre'],
            'id_enfermedad': b['id_enfermedad'],
            'enfermedad_orden': b['enfermedad_orden'],
            'kit_nombre': b['kit_nombre'],
            'id_kit': b['id_kit'],
            'laboratorios': b['laboratorios'],
            'n_mediciones': b['n_mediciones'],
            'total_sueros': b['total_sueros'],
            'semana_min': b['semana_min'],
            'semana_max': b['semana_max'],
            'fecha_min': b['fecha_min'],
            'fecha_max': b['fecha_max'],
            'sumas_g': list(b['sumas_g']),
            'sumas_g_fmt': list(b['sumas_g_fmt']),
            'ref_inicio': b['ref_inicio'],
            'ref_fin': b['ref_fin'],
            'ref_tono': b['ref_tono'],
        }
        for b in bloques
    ]

    total_lotes = len(lotes)
    try:
        pagina = max(1, int(pagina or 1))
    except (TypeError, ValueError):
        pagina = 1
    if lotes_por_pagina:
        try:
            por_pagina = max(1, int(lotes_por_pagina))
        except (TypeError, ValueError):
            por_pagina = total_lotes or 1
        paginas = max(1, (total_lotes + por_pagina - 1) // por_pagina)
        if pagina > paginas:
            pagina = paginas
        inicio = (pagina - 1) * por_pagina
        lotes_pagina = lotes[inicio:inicio + por_pagina]
    else:
        por_pagina = total_lotes
        paginas = 1
        pagina = 1
        lotes_pagina = lotes

    filas_pagina = [
        fila
        for lote_pagina in lotes_pagina
        for fila in (lote_pagina.get('filas') or [])
    ]
    sumas_pagina = [0] * len(HISTOGRAM_BINS)
    for lote_pagina in lotes_pagina:
        for indice, valor in enumerate(lote_pagina.get('sumas_g') or []):
            if indice < len(HISTOGRAM_BINS):
                sumas_pagina[indice] += int(valor or 0)
    enfermedades_pagina = sorted({
        str(f.get('enfermedad_codigo') or '')
        for f in filas_pagina
        if str(f.get('enfermedad_codigo') or '').strip()
    })
    kits_pagina = sorted({
        str(f.get('kit_nombre') or '')
        for f in filas_pagina
        if str(f.get('kit_nombre') or '').strip()
    })
    totales_pagina = {
        'sumas_g': sumas_pagina,
        'sumas_g_fmt': [f'{valor:,}' if valor else '' for valor in sumas_pagina],
        'total_sueros': sum(sumas_pagina),
        'n_mediciones': len(filas_pagina),
        'n_lotes': len(lotes_pagina),
        'enfermedades': enfermedades_pagina,
        'kits': kits_pagina,
        'mezcla': len(enfermedades_pagina) > 1 or len(kits_pagina) > 1,
    }
    todas_enfermedades = {
        int(f.get('id_enfermedad') or 0) for f in filas
    }
    mostrar_enf = (
        not (filtros or {}).get('id_enfermedad')
        and len(todas_enfermedades) > 1
    )
    hay_kits_mezclados_lote = any(
        len(lote.get('kits') or []) > 1 for lote in lotes
    )

    filas_json = [_fila_para_json_listado(f) for f in filas]
    # Metadatos de lote sin duplicar las filas (las filas ya viajan una vez en
    # datos_vista.filas; aqu? galp?n/variedad viajan una sola vez por lote).
    lotes_json = []
    lotes_meta = {}
    for l in lotes:
        meta_lote = _meta_lote_galpon_variedad(
            ' / '.join(str(v).strip() for v in (l.get('variedades') or []) if str(v).strip()),
            ' / '.join(str(v).strip() for v in (l.get('sububicaciones') or []) if str(v).strip()),
        )
        item_lote = {
            'id_lote': int(l.get('id_lote') or 0),
            'lote': str(l.get('lote') or ''),
            'n_mediciones': int(l.get('n_mediciones') or 0),
            'total_sueros': int(l.get('total_sueros') or 0),
            'kits': list(l.get('kits') or []),
            'laboratorios': list(l.get('laboratorios') or []),
            'sumas_g': list(l.get('sumas_g') or []),
        }
        item_lote.update(meta_lote)
        lotes_json.append(item_lote)
        lotes_meta[str(int(l.get('id_lote') or 0))] = {
            'id_lote': int(l.get('id_lote') or 0),
            'lote': str(l.get('lote') or ''),
            **meta_lote,
        }
    grupos_json = [
        {
            'clave': g['clave'],
            'id_lote': g['id_lote'],
            'lote': g['lote'],
            'id_enfermedad': g['id_enfermedad'],
            'enfermedad_codigo': g['enfermedad_codigo'],
            'enfermedad_nombre': g['enfermedad_nombre'],
            'n_mediciones': g['n_mediciones'],
            'total_sueros': g['total_sueros'],
            'sumas_g': list(g['sumas_g']),
            'sumas_g_fmt': list(g['sumas_g_fmt']),
            'kits': list(g['kits']),
            'kits_mezclados': g['kits_mezclados'],
            'semana_min': g['semana_min'],
            'semana_max': g['semana_max'],
            'ref_inicio': g['ref_inicio'],
            'ref_fin': g['ref_fin'],
            'ref_tono': g['ref_tono'],
            'es_fin_lote': g['es_fin_lote'],
        }
        for l in lotes
        for g in (l.get('grupos') or [])
    ]
    pares = {
        (r['id_enfermedad'], r['id_kit'])
        for r in filas_json
    }
    return {
        'total': len(filas),
        'total_sueros': sum(int(l.get('total_sueros') or 0) for l in lotes),
        'filas': filas,
        'bloques': bloques,
        'lotes': lotes,
        'lotes_pagina': lotes_pagina,
        'total_lotes': total_lotes,
        'pagina': pagina,
        'paginas': paginas,
        'lotes_por_pagina': por_pagina,
        'totales_pagina': totales_pagina,
        'mostrar_enf': mostrar_enf,
        'hay_kits_mezclados_lote': hay_kits_mezclados_lote,
        'datos_vista': {
            'filas': filas_json,
            'bloques': bloques_json,
            'lotes': lotes_json,
            'lotes_meta': lotes_meta,
            'grupos': grupos_json,
            'pares_enfermedad_kit': len(pares),
        },
    }


def paginas_visibles(pagina: int, paginas: int, radio: int = 2) -> list[int]:
    inicio = max(1, pagina - radio)
    fin = min(max(1, paginas), pagina + radio)
    return list(range(inicio, fin + 1))


# ---------------------------------------------------------------------------
# Filtros de consulta
# ---------------------------------------------------------------------------
def _valores_parametro(args, clave: str) -> list:
    if hasattr(args, 'getlist'):
        return list(args.getlist(clave))
    valor = args.get(clave) if hasattr(args, 'get') else None
    if valor is None or valor == '':
        return []
    if isinstance(valor, (list, tuple, set)):
        return list(valor)
    return [valor]


def _valor_unico(args, clave: str):
    valores = _valores_parametro(args, clave)
    return valores[-1] if valores else None


def hay_consulta(filtros: Mapping) -> bool:
    """True cuando hay al menos un filtro de consulta en la vista general.

    ``orden`` e ``incluir_anuladas`` no cuentan como filtros de búsqueda; sin
    un lote, semana, fecha, enfermedad, laboratorio, kit o código la vista
    general debe permanecer vacía hasta que el usuario consulte.
    """
    datos = filtros or {}
    if datos.get('lotes'):
        return True
    for clave in ('semana', 'fecha', 'id_enfermedad', 'id_laboratorio', 'id_kit', 'codigo'):
        valor = datos.get(clave)
        if valor is not None and str(valor).strip() != '':
            return True
    return False


def normalizar_filtros(args) -> dict[str, Any]:
    """Convierte los parámetros GET del listado/exportación en filtros validados."""
    errores: dict[str, str] = {}

    lotes: list[int] = []
    for bruto in _valores_parametro(args, 'lote'):
        if bruto is None or str(bruto).strip() == '':
            continue
        try:
            id_lote = _leer_entero(bruto, 1, 2_147_483_647, 'El lote')
        except ValueError:
            _guardar_error(errores, 'lote', 'El filtro de lote no es válido.')
            continue
        if id_lote not in lotes:
            lotes.append(id_lote)

    def _entero_opcional(clave: str, etiqueta: str, maximo: int) -> int | None:
        bruto = _valor_unico(args, clave)
        if bruto is None or str(bruto).strip() == '':
            return None
        try:
            return _leer_entero(bruto, 1, maximo, etiqueta)
        except ValueError as exc:
            _guardar_error(errores, clave, str(exc))
            return None

    def _fecha_opcional(clave: str, etiqueta: str) -> str | None:
        bruto = _valor_unico(args, clave)
        if bruto is None or str(bruto).strip() == '':
            return None
        try:
            return _leer_fecha(bruto).isoformat()
        except ValueError as exc:
            _guardar_error(errores, clave, f'{etiqueta}: {exc}')
            return None

    semana = _entero_opcional('semana', 'La semana', SEMANA_MAX)
    fecha = _fecha_opcional('fecha', 'Fecha')

    def _catalogo_opcional(clave: str, etiqueta: str, maximo: int):
        bruto = _valor_unico(args, clave)
        if bruto is None or str(bruto).strip() == '':
            return None
        if _es_sin_especificar(bruto):
            return SIN_ESPECIFICAR_FILTRO
        try:
            return _leer_entero(bruto, 1, maximo, etiqueta)
        except ValueError as exc:
            _guardar_error(errores, clave, str(exc))
            return None

    id_enfermedad = _entero_opcional('id_enfermedad', 'La enfermedad', 2_147_483_647)
    id_laboratorio = _catalogo_opcional('id_laboratorio', 'El laboratorio', 2_147_483_647)
    id_kit = _catalogo_opcional('id_kit', 'El kit ELISA', 2_147_483_647)

    codigo_bruto = _valor_unico(args, 'codigo')
    codigo = None
    if codigo_bruto is not None and str(codigo_bruto).strip():
        codigo = _limpiar_espacios(str(codigo_bruto))
        if len(codigo) > CODIGO_MAX:
            _guardar_error(errores, 'codigo', f'El código no puede superar {CODIGO_MAX} caracteres.')

    incluir_bruto = _valor_unico(args, 'incluir_anuladas')
    incluir_anuladas = str(incluir_bruto or '').strip().lower() in (
        '1', 'true', 'on', 'si', 'sí', 'yes',
    )
    orden_bruto = _valor_unico(args, 'orden')
    orden = str(orden_bruto or '').strip().lower()
    if orden not in ('asc', 'desc'):
        orden = 'desc'

    if id_kit is not None and id_enfermedad is None:
        _guardar_error(
            errores, 'id_kit',
            'Selecciona primero una enfermedad para filtrar por Kit ELISA.',
        )

    if errores:
        primero = next(iter(errores.values()))
        raise ErrorValidacion(primero, errores, codigo=400)

    return {
        'lotes': lotes,
        'semana': semana,
        'fecha': fecha,
        'id_enfermedad': id_enfermedad,
        'id_laboratorio': id_laboratorio,
        'id_kit': id_kit,
        'codigo': codigo,
        'incluir_anuladas': incluir_anuladas,
        'orden': orden,
    }


def listar_semanas_disponibles(filtros: Mapping) -> list[int]:
    """Semanas disponibles para el selector en cascada (sin contar anuladas)."""
    return model.listar_semanas_disponibles(dict(filtros or {}))


def listar_fechas_disponibles(filtros: Mapping) -> list[dict]:
    """Fechas con mediciones activas y cantidad, para el filtro desplegable."""
    return model.listar_fechas_disponibles(dict(filtros or {}))


def opciones_filtros_disponibles(filtros: Mapping) -> dict[str, Any]:
    """Opciones en cascada cruzada para todos los filtros activos del listado.

    model.opciones_filtros ya devuelve los catálogos y los metadatos de lote en
    una sola consulta; aquí solo se normaliza el formato que consume la UI.
    """
    filtros_dict = dict(filtros or {})
    clave_cache = _clave_cache_opciones(filtros_dict)
    cacheado = _CACHE_OPCIONES_FILTROS.get(clave_cache)
    if cacheado is not None:
        return copy.deepcopy(cacheado)
    opciones = model.opciones_filtros(filtros_dict)
    lotes: list[dict] = []
    for item in opciones.get('lotes') or []:
        item_id = int(item.get('id') or 0)
        if not item_id:
            continue
        lote_nombre = str(item.get('lote') or '')
        fecha_rec = _fecha_iso(item.get('fecha_recepcion')) or ''
        fecha_enc = _fecha_iso(item.get('fecha_encasetamiento')) or ''
        lotes.append({
            'id': item_id,
            'lote': lote_nombre,
            'variedad': str(item.get('variedad') or ''),
            'granja_prod': str(item.get('granja_prod') or ''),
            'granja_lev': str(item.get('granja_lev') or ''),
            'tipo_galpon': str(item.get('tipo_galpon') or ''),
            'marca_galpon': str(item.get('marca_galpon') or ''),
            'fecha_recepcion': fecha_rec,
            'fecha_encasetamiento': fecha_enc,
            'empresa': str(item.get('empresa') or ''),
            'estado': str(item.get('estado') or 'ACTIVO'),
            'granja': str(item.get('granja_prod') or item.get('granja_lev') or ''),
            'galpon': str(item.get('marca_galpon') or ''),
            'fecha_base': fecha_rec or fecha_enc,
            'prefijo': model._prefijo_lote(lote_nombre),
        })
    lotes.sort(key=lambda l: _clave_orden_natural(l.get('lote')))

    def _normalizar_catalogo(crudos: list[dict], con_codigo: bool) -> list[dict]:
        salida: list[dict] = []
        vistos: set[int] = set()
        for crudo in crudos:
            item_id = int(crudo.get('id') or 0)
            if not item_id or item_id in vistos:
                continue
            vistos.add(item_id)
            item = {
                'id': item_id,
                'nombre': str(crudo.get('nombre') or ''),
                'activo': bool(crudo.get('activo', True)),
                'orden': int(crudo.get('orden') or 0),
            }
            if con_codigo:
                item['codigo'] = str(crudo.get('codigo') or '')
            salida.append(item)
        return salida

    fechas = [
        {
            'fecha': str(item.get('fecha') or '')[:10],
            'fecha_display': _fecha_display(item.get('fecha')),
            'total': int(item.get('total') or 0),
        }
        for item in (opciones.get('fechas') or [])
        if item.get('fecha')
    ]
    resultado = {
        'lotes': lotes,
        'enfermedades': _normalizar_catalogo(
            opciones.get('enfermedades') or [], True,
        ),
        'kits': _normalizar_catalogo(opciones.get('kits') or [], True),
        'laboratorios': _normalizar_catalogo(
            opciones.get('laboratorios') or [], True,
        ),
        'semanas': [int(s) for s in (opciones.get('semanas') or [])],
        'fechas': fechas,
        'codigos': [str(c) for c in (opciones.get('codigos') or [])],
    }
    _CACHE_OPCIONES_FILTROS[clave_cache] = copy.deepcopy(resultado)
    return resultado


def construir_query_filtros(filtros: Mapping) -> str:
    """Query string con los filtros activos (para paginación y exportación)."""
    pares: list[tuple[str, str]] = []
    for id_lote in filtros.get('lotes') or []:
        pares.append(('lote', str(id_lote)))
    if filtros.get('semana') is not None:
        pares.append(('semana', str(filtros['semana'])))
    if filtros.get('fecha'):
        pares.append(('fecha', str(filtros['fecha'])))
    for clave in ('id_enfermedad', 'id_laboratorio', 'id_kit'):
        valor = filtros.get(clave)
        if valor is not None:
            pares.append((clave, str(valor)))
    if filtros.get('codigo'):
        pares.append(('codigo', str(filtros['codigo'])))
    if filtros.get('incluir_anuladas'):
        pares.append(('incluir_anuladas', '1'))
    pares.append(('orden', str(filtros.get('orden') or 'desc')))
    return urlencode(pares)


# ---------------------------------------------------------------------------
# Exportación Excel
# ---------------------------------------------------------------------------
COLUMNAS_EXPORTACION = (
    {'key': 'fecha', 'label': 'FECHA', 'width': 58.0, 'align': 'center'},
    {'key': 'codigo', 'label': 'C\u00d3DIGO', 'width': 58.0, 'align': 'center'},
    {'key': 'lote', 'label': 'LOTE', 'width': 42.0, 'align': 'center'},
    {'key': 'enf', 'label': 'ENF', 'width': 26.0, 'align': 'center'},
    {'key': 'edad', 'label': 'EDAD', 'width': 28.0, 'align': 'center'},
    {'key': 'lab', 'label': 'LABORATORIO', 'width': 58.0, 'align': 'left'},
    {'key': 'kit', 'label': 'KIT ELISA', 'width': 62.0, 'align': 'left'},
    *(
        {'key': f'g{i}', 'label': str(i), 'width': 13.5, 'align': 'center'}
        for i in range(len(G_FIELDS))
    ),
    {'key': 'hist', 'label': 'HISTOGRAMAS', 'width': 60.0, 'align': 'center'},
    {'key': 'pg', 'label': 'PG', 'width': 38.0, 'align': 'right'},
    {'key': 'cv', 'label': 'CV', 'width': 28.0, 'align': 'right'},
    {'key': 'min', 'label': 'MIN', 'width': 36.0, 'align': 'right'},
    {'key': 'max', 'label': 'MAX', 'width': 36.0, 'align': 'right'},
    {'key': 'pdf', 'label': 'PDF', 'width': 28.0, 'align': 'center'},
    {'key': 'grafico', 'label': 'GR\u00c1FICO PG', 'width': 96.0, 'align': 'center'},
)
COLUMNAS_EXPORTACION_MAPA = {c['key']: dict(c) for c in COLUMNAS_EXPORTACION}
COLUMNAS_BASE_CONSOLIDADA = ('fecha', 'codigo', 'lote', 'enf', 'edad')
COLORES_KIT_EXCEL = tuple(
    {'bg': pal['bg'].lstrip('#'), 'text': pal['text'].lstrip('#')}
    for pal in KIT_TONOS_PALETA
)


def _columnas_exportacion_default(mostrar_enf: bool = False) -> list[str]:
    claves = ['fecha', 'codigo', 'lote']
    if mostrar_enf:
        claves.append('enf')
    claves.append('edad')
    claves.extend(f'g{i}' for i in range(len(G_FIELDS)))
    claves.extend(['hist', 'grafico'])
    return claves


def _normalizar_columnas_exportacion(columnas, mostrar_enf: bool = False) -> list[dict]:
    if isinstance(columnas, (list, tuple)):
        bruto = list(columnas)
    elif columnas is None:
        bruto = []
    else:
        bruto = str(columnas).split(',')
    claves: list[str] = []
    for item in bruto:
        clave = str(item or '').strip().lower()
        if clave in COLUMNAS_EXPORTACION_MAPA and clave not in claves:
            claves.append(clave)
    if not claves:
        claves = _columnas_exportacion_default(mostrar_enf)
    return [dict(COLUMNAS_EXPORTACION_MAPA[c]) for c in claves]


def _texto_histograma_compacto(valores) -> str:
    partes: list[str] = []
    for indice, valor in enumerate(valores or []):
        try:
            numero = int(valor or 0)
        except (TypeError, ValueError):
            numero = 0
        if numero > 0:
            partes.append(f'g{indice}:{numero}')
    return ' \u00b7 '.join(partes) if partes else '\u2014'


def _resumen_grafico_pg_grupo(grupo: Mapping) -> str:
    filas = sorted(
        list(grupo.get('filas') or []),
        key=lambda f: (
            int(f.get('semana') or 0),
            str(f.get('fecha_iso') or ''),
            int(f.get('id') or 0),
        ),
    )
    puntos: list[str] = []
    for fila in filas:
        if fila.get('media_g') is None:
            continue
        puntos.append(f"S{int(fila.get('semana') or 0)}: {_formato_miles(fila.get('media_g'))}")
    if not puntos:
        return 'Sin PG'
    return 'PG por edad: ' + ' \u2192 '.join(puntos)


def _valor_numerico_export(fila: Mapping, campo: str):
    valor = fila.get(campo)
    if valor is None or str(valor).strip() == '':
        return None
    try:
        return float(Decimal(str(valor)))
    except (InvalidOperation, ValueError):
        return None


def _valor_celda_excel(fila: Mapping, clave: str):
    if clave == 'fecha':
        return _fecha_objeto(fila.get('fecha'))
    if clave == 'codigo':
        return str(fila.get('codigo_historia') or '')
    if clave == 'lote':
        return str(fila.get('lote') or '')
    if clave == 'enf':
        return str(fila.get('enfermedad_codigo') or '')
    if clave == 'edad':
        return int(fila.get('semana') or 0)
    if clave == 'lab':
        return str(fila.get('laboratorio_nombre') or SIN_ESPECIFICAR)
    if clave == 'kit':
        return str(fila.get('kit_nombre') or SIN_ESPECIFICAR)
    if clave.startswith('g') and clave[1:].isdigit():
        return int(fila.get(clave) or 0)
    if clave == 'hist':
        return _texto_histograma_compacto(fila.get('g_valores') or fila.get('histograma'))
    if clave in ('pg', 'min', 'max'):
        campo = {'pg': 'media_g', 'min': 'minimo', 'max': 'maximo'}[clave]
        return _valor_numerico_export(fila, campo)
    if clave == 'cv':
        return _valor_numerico_export(fila, 'cv_pct')
    if clave == 'pdf':
        return 'PDF' if fila.get('id_adjunto') else '\u2014'
    return ''


def _valor_celda_total_excel(lote: Mapping, grupo: Mapping, clave: str):
    if clave in COLUMNAS_BASE_CONSOLIDADA:
        return ''
    if clave == 'lab':
        return ''
    if clave == 'kit':
        kits = grupo.get('kits') or []
        if len(kits) > 1:
            return ' / '.join(str(k.get('nombre') or '') for k in kits if k.get('nombre'))
        return ''
    if clave.startswith('g') and clave[1:].isdigit():
        indice = int(clave[1:])
        sumas = grupo.get('sumas_g') or []
        return int(sumas[indice]) if indice < len(sumas) else 0
    if clave == 'hist':
        return _texto_histograma_compacto(grupo.get('sumas_g'))
    return ''


def exportar_mediciones_excel(filtros: Mapping, columnas=None) -> bytes:
    """Genera el .xlsx respetando columnas visibles, bloques y estilos del listado."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - dependencia del proyecto
        raise RuntimeError('openpyxl no est\u00e1 instalado en el entorno.') from exc

    filtros_dict = dict(filtros or {})
    resultado = listar_historico_agrupado(filtros_dict, lotes_por_pagina=None)
    specs = _normalizar_columnas_exportacion(
        columnas, bool(resultado.get('mostrar_enf')),
    )
    claves = [s['key'] for s in specs]
    lote_items = list(resultado.get('lotes') or [])

    wb = Workbook()
    ws = wb.active
    ws.title = 'Serolog\u00edas'
    ws.sheet_view.showGridLines = False

    borde_lado_fino = Side(style='thin', color='B7C0CA')
    borde_lado_medio = Side(style='medium', color='000000')
    borde_fino = Border(
        left=borde_lado_fino, right=borde_lado_fino,
        top=borde_lado_fino, bottom=borde_lado_fino,
    )
    borde_fin_lote = Border(
        left=borde_lado_fino, right=borde_lado_fino,
        top=borde_lado_fino, bottom=borde_lado_medio,
    )
    fill_amarillo = PatternFill('solid', fgColor='FFFF00')
    fill_salmon = PatternFill('solid', fgColor='F4B6A0')
    fill_blanco = PatternFill('solid', fgColor='FFFFFF')
    fill_verde = PatternFill('solid', fgColor='C6EFCE')
    fill_rojo = PatternFill('solid', fgColor='FFC7CE')

    ws.append([s['label'] for s in specs])
    for indice in range(1, len(specs) + 1):
        celda = ws.cell(row=1, column=indice)
        celda.fill = fill_blanco
        celda.font = Font(size=9, bold=True, color='111111')
        celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        celda.border = Border(
            left=borde_lado_fino, right=borde_lado_fino,
            top=borde_lado_fino, bottom=Side(style='medium', color='000000'),
        )
    ws.row_dimensions[1].height = 28
    max_largos = [len(str(s['label'])) for s in specs]

    def registrar_largo(indice: int, valor) -> None:
        if valor is None:
            texto = ''
        else:
            texto = str(valor)
        max_largos[indice] = max(max_largos[indice], min(46, len(texto)))

    for lote in lote_items:
        grupos = list(lote.get('grupos') or [])
        for indice_grupo, grupo in enumerate(grupos):
            filas_grupo = list(grupo.get('filas') or [])
            fila_inicio = ws.max_row + 1
            for fila in filas_grupo:
                valores = [_valor_celda_excel(fila, clave) for clave in claves]
                ws.append(valores)
                fila_actual = ws.max_row
                for indice_col, spec in enumerate(specs):
                    clave = spec['key']
                    celda = ws.cell(row=fila_actual, column=indice_col + 1)
                    valor = valores[indice_col]
                    registrar_largo(indice_col, valor)
                    celda.border = borde_fino
                    celda.font = Font(size=9, bold=(clave == 'fecha'))
                    alineacion = spec.get('align') or 'center'
                    celda.alignment = Alignment(
                        horizontal=alineacion, vertical='center',
                        wrap_text=(clave == 'hist'),
                    )
                    if clave == 'fecha':
                        celda.number_format = 'DD/MM/YYYY'
                    elif clave == 'edad':
                        celda.number_format = '0'
                    elif clave.startswith('g') and clave[1:].isdigit():
                        idx_g = int(clave[1:])
                        ref_ini = fila.get('ref_inicio')
                        ref_fin = fila.get('ref_fin')
                        if (ref_ini is not None and ref_fin is not None
                                and int(ref_ini) <= idx_g <= int(ref_fin)):
                            celda.fill = fill_salmon
                        celda.number_format = '0;-0;;@'
                    elif clave == 'kit':
                        tono = int(fila.get('kit_tono') or 0) % len(COLORES_KIT_EXCEL)
                        paleta = COLORES_KIT_EXCEL[tono]
                        celda.fill = PatternFill('solid', fgColor=paleta['bg'])
                        celda.font = Font(size=9, bold=True, color=paleta['text'])
                        celda.alignment = Alignment(horizontal='left', vertical='center')
                    elif clave == 'lab':
                        celda.alignment = Alignment(horizontal='left', vertical='center')
                    elif clave in ('pg', 'min', 'max'):
                        campo_res = {
                            'pg': 'pg_resaltado', 'min': 'min_resaltado', 'max': 'max_resaltado',
                        }[clave]
                        resaltado = str(fila.get(campo_res) or '').strip().lower()
                        if resaltado == 'verde':
                            celda.fill = fill_verde
                            celda.font = Font(size=9, bold=True, color='006100')
                        elif resaltado == 'rojo':
                            celda.fill = fill_rojo
                            celda.font = Font(size=9, bold=True, color='9C0006')
                        celda.number_format = '#,##0.00'
                    elif clave == 'cv':
                        celda.number_format = '0.0'
                    elif clave == 'hist':
                        celda.font = Font(size=8, color='334155')
                    elif clave == 'pdf':
                        if valor == 'PDF':
                            celda.font = Font(size=9, bold=True, color='B02A37')
                    elif clave == 'grafico':
                        celda.fill = fill_blanco

            etiqueta_total = f"Total {lote.get('lote') or ''}"
            if len(grupos) > 1 and grupo.get('enfermedad_codigo'):
                etiqueta_total += ' \u00b7 ' + str(grupo.get('enfermedad_codigo'))
            total_valores = []
            for indice_col, clave in enumerate(claves):
                if indice_col == 0 and clave in COLUMNAS_BASE_CONSOLIDADA:
                    total_valores.append(etiqueta_total)
                else:
                    total_valores.append(_valor_celda_total_excel(lote, grupo, clave))
            ws.append(total_valores)
            fila_total = ws.max_row
            es_fin_lote = indice_grupo == len(grupos) - 1
            for indice_col, spec in enumerate(specs):
                clave = spec['key']
                celda = ws.cell(row=fila_total, column=indice_col + 1)
                valor = total_valores[indice_col]
                registrar_largo(indice_col, valor)
                celda.fill = fill_amarillo
                celda.font = Font(size=9, bold=True, color='000000')
                celda.border = borde_fin_lote if es_fin_lote else borde_fino
                celda.alignment = Alignment(
                    horizontal=('left' if (clave in COLUMNAS_BASE_CONSOLIDADA or clave == 'kit') else (spec.get('align') or 'center')),
                    vertical='center', wrap_text=(clave in ('kit', 'hist')),
                )
                if clave.startswith('g') and clave[1:].isdigit():
                    celda.number_format = '0'

            if 'grafico' in claves:
                idx_grafico = claves.index('grafico') + 1
                resumen_pg = _resumen_grafico_pg_grupo(grupo)
                registrar_largo(idx_grafico - 1, resumen_pg)
                for fila_rango in range(fila_inicio, fila_total + 1):
                    celda_graf = ws.cell(row=fila_rango, column=idx_grafico)
                    celda_graf.border = borde_fino
                    celda_graf.alignment = Alignment(
                        horizontal='left', vertical='center', wrap_text=True,
                    )
                    celda_graf.font = Font(size=8, color='334155')
                celda_tope = ws.cell(row=fila_inicio, column=idx_grafico)
                celda_tope.value = resumen_pg
                celda_tope.fill = fill_blanco
                celda_tope.border = borde_fin_lote if es_fin_lote else borde_fino
                if fila_total > fila_inicio:
                    ws.merge_cells(
                        start_row=fila_inicio, start_column=idx_grafico,
                        end_row=fila_total, end_column=idx_grafico,
                    )

    for indice_col, spec in enumerate(specs):
        clave = spec['key']
        largo = max_largos[indice_col]
        if clave.startswith('g') and clave[1:].isdigit():
            ancho = max(6.0, min(11.0, float(largo) + 2.0))
        elif clave in ('pg', 'min', 'max'):
            ancho = max(12.0, min(18.0, float(largo) + 2.0))
        elif clave == 'cv':
            ancho = max(9.0, min(14.0, float(largo) + 2.0))
        elif clave == 'fecha':
            ancho = max(12.0, min(14.0, float(largo) + 2.0))
        elif clave == 'grafico':
            ancho = 34.0
        elif clave == 'hist':
            ancho = 30.0
        elif clave == 'lab':
            ancho = max(16.0, min(30.0, float(largo) + 2.0))
        elif clave == 'kit':
            ancho = max(14.0, min(28.0, float(largo) + 2.0))
        elif clave == 'codigo':
            ancho = max(13.0, min(24.0, float(largo) + 2.0))
        elif clave == 'lote':
            ancho = max(9.0, min(16.0, float(largo) + 2.0))
        else:
            ancho = max(8.0, min(20.0, float(largo) + 2.0))
        ws.column_dimensions[get_column_letter(indice_col + 1)].width = ancho

    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = (
        f"A1:{get_column_letter(max(1, len(specs)))}{max(1, ws.max_row)}"
    )
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def exportar_reporte_grafico_pdf(payload: Mapping) -> bytes:
    """Genera el PDF horizontal de una vista de gráficos (solo lectura)."""
    from models.serologias import pdf_export

    if not isinstance(payload, Mapping):
        raise ErrorValidacion('El contenido del reporte no es válido.')
    return pdf_export.construir_pdf_graficos(payload, generado_en=datetime.now())


def _resumen_filtros_pdf(filtros: Mapping) -> str:
    """Resumen legible de los filtros activos para el encabezado del PDF."""
    datos = dict(filtros or {})
    lotes_mapa = {
        int(item['id']): str(item.get('lote') or '')
        for item in model.listar_lotes_selector()
        if item.get('id') is not None
    }
    catalogos = listar_catalogos_filtros()
    enf_mapa = {
        int(item['id']): ' · '.join(
            parte for parte in (
                str(item.get('codigo') or ''), str(item.get('nombre') or ''),
            ) if parte
        )
        for item in (catalogos.get('enfermedad') or [])
        if item.get('id') is not None
    }
    kit_mapa = {
        int(item['id']): str(item.get('nombre') or '')
        for item in (catalogos.get('kit') or [])
        if item.get('id') is not None
    }
    lab_mapa = {
        int(item['id']): str(item.get('nombre') or '')
        for item in (catalogos.get('laboratorio') or [])
        if item.get('id') is not None
    }
    partes: list[str] = []
    lotes = datos.get('lotes') or []
    if lotes:
        partes.append('Lote: ' + ', '.join(
            f"LOTE {lotes_mapa.get(int(id_lote), str(id_lote))}" for id_lote in lotes
        ))
    if datos.get('fecha'):
        partes.append('Fecha: ' + _fecha_display(datos.get('fecha')))
    if datos.get('semana') is not None:
        partes.append('Semana: ' + str(datos.get('semana')))
    if datos.get('id_enfermedad'):
        partes.append('Enfermedad: ' + enf_mapa.get(
            int(datos['id_enfermedad']), str(datos['id_enfermedad']),
        ))
    if datos.get('id_kit'):
        valor_kit = datos['id_kit']
        partes.append('Kit: ' + (
            SIN_ESPECIFICAR if _es_sin_especificar(valor_kit)
            else kit_mapa.get(int(valor_kit), str(valor_kit))
        ))
    if datos.get('id_laboratorio'):
        valor_lab = datos['id_laboratorio']
        partes.append('Laboratorio: ' + (
            SIN_ESPECIFICAR if _es_sin_especificar(valor_lab)
            else lab_mapa.get(int(valor_lab), str(valor_lab))
        ))
    if datos.get('codigo'):
        partes.append('Código: ' + str(datos['codigo']))
    if datos.get('incluir_anuladas'):
        partes.append('Incluye anuladas')
    partes.append('Orden: ' + (
        'Ascendente' if str(datos.get('orden') or '').lower() == 'asc' else 'Descendente'
    ))
    return ' · '.join(partes) if partes else 'Sin filtros activos'


def exportar_mediciones_pdf(filtros: Mapping, columnas=None) -> bytes:
    """Genera el PDF horizontal con columnas visibles, bloques y colores del listado."""
    from models.serologias import pdf_export

    filtros_dict = dict(filtros or {})
    resultado = listar_historico_agrupado(filtros_dict, lotes_por_pagina=None)
    specs = _normalizar_columnas_exportacion(
        columnas, bool(resultado.get('mostrar_enf')),
    )
    return pdf_export.construir_pdf_listado_general(
        resultado.get('lotes') or [],
        specs,
        resumen_filtros=_resumen_filtros_pdf(filtros_dict),
        generado_en=datetime.now(),
    )


# ---------------------------------------------------------------------------
# SEROLOGIAS-PRODUCCION (hoja SEROLOGIAS-PRODUCCION)
# ---------------------------------------------------------------------------
def _convertir_valor_real(bruto) -> tuple[float | None, str | None]:
    """Convierte un valor de referencia y describe por que es invalido."""
    if bruto is None or str(bruto).strip() == '':
        return None, 'vacio'
    try:
        valor = float(Decimal(str(bruto)))
    except (InvalidOperation, ValueError):
        return None, 'no_numerico'
    if not math.isfinite(valor):
        return None, 'no_finito'
    return valor, None


def _minimo_real_sin_irreales(
    filas: list[Mapping],
    campo: str,
) -> tuple[float | None, set[int]]:
    """Promedio de mínimos reales, permitiendo 0 y excluyendo irreales.

    Se descartan NULL/vacíos, no finitos, < 0 y > 100000. No se aplica Tukey.
    """
    total = 0.0
    cantidad = 0
    excluidos: set[int] = set()
    for fila in filas or []:
        valor, error = _convertir_valor_real(fila.get(campo))
        pid = int(fila.get('id') or 0)
        if error is not None or valor is None:
            if pid:
                excluidos.add(pid)
            continue
        if valor < 0.0 or valor > 100000.0:
            if pid:
                excluidos.add(pid)
            continue
        total += valor
        cantidad += 1
    if not cantidad:
        return None, excluidos
    return total / cantidad, excluidos


def _promedio_real_sin_irreales(
    filas: list[Mapping],
    campo: str,
) -> tuple[float | None, set[int]]:
    """Promedio aritmetico real sin Tukey; descarta NULL, < 0 y > 100000."""
    total = 0.0
    cantidad = 0
    excluidos: set[int] = set()
    for fila in filas or []:
        valor, error = _convertir_valor_real(fila.get(campo))
        pid = int(fila.get('id') or 0)
        if error is not None or valor is None:
            if pid:
                excluidos.add(pid)
            continue
        if valor < 0.0 or valor > 100000.0:
            if pid:
                excluidos.add(pid)
            continue
        total += valor
        cantidad += 1
    if not cantidad:
        return None, excluidos
    return total / cantidad, excluidos


def _maximo_real_sin_irreales(
    filas: list[Mapping],
    campo: str,
) -> tuple[float | None, set[int]]:
    """Promedio de máximos reales excluyendo solo valores irreales.

    Se descartan NULL/vacíos, no finitos, <= 0 y > 100000. No se aplica Tukey.
    """
    total = 0.0
    cantidad = 0
    excluidos: set[int] = set()
    for fila in filas or []:
        valor, error = _convertir_valor_real(fila.get(campo))
        pid = int(fila.get('id') or 0)
        if error is not None or valor is None:
            if pid:
                excluidos.add(pid)
            continue
        if valor <= 0.0 or valor > 100000.0:
            if pid:
                excluidos.add(pid)
            continue
        total += valor
        cantidad += 1
    if not cantidad:
        return None, excluidos
    return total / cantidad, excluidos


def _calcular_referencias_robustas(filas: list[Mapping]) -> dict:
    """Calcula Min, Promedio MediaG y Max reales sobre las filas filtradas."""
    filas = list(filas or [])
    ref_min, excl_min = _minimo_real_sin_irreales(filas, 'minimo')
    ref_prom, excl_pg = _promedio_real_sin_irreales(filas, 'media_g')
    ref_max, excl_max = _maximo_real_sin_irreales(filas, 'maximo')
    total_mediciones = 0
    lotes: set[int] = set()
    kits: set[int] = set()
    for fila in filas:
        tiene = any(
            fila.get(campo) is not None and str(fila.get(campo)).strip() != ''
            for campo in ('minimo', 'media_g', 'maximo')
        )
        if not tiene:
            continue
        total_mediciones += 1
        if fila.get('id_lote') is not None:
            lotes.add(int(fila.get('id_lote') or 0))
        if fila.get('id_kit') is not None:
            kits.add(int(fila.get('id_kit') or 0))
    excluidos = excl_min | excl_pg | excl_max
    ref_prom_redondeado = _redondear_1(ref_prom)
    return {
        'ref_min': _redondear_1(ref_min),
        'ref_prom_pg': ref_prom_redondeado,
        'ref_promedio': ref_prom_redondeado,
        'ref_max': _redondear_1(ref_max),
        'total_mediciones_ref': total_mediciones,
        'total_lotes_ref': len(lotes),
        'kits_count': len(kits),
        'atipicos_excluidos': len(excluidos),
        'atipicos_max': len(excl_max),
        'atipicos_pg': len(excl_pg),
        'atipicos_min': len(excl_min),
    }


def _redondear_1(valor):
    if valor is None or str(valor).strip() == '':
        return None
    try:
        return round(float(Decimal(str(valor))), 1)
    except (InvalidOperation, ValueError):
        return None


def _redondear_2(valor):
    if valor is None or str(valor).strip() == '':
        return None
    try:
        return round(float(Decimal(str(valor))), 2)
    except (InvalidOperation, ValueError):
        return None


def obtener_analisis_enfermedad_lote(
    enfermedad_id=None,
    lote_id=None,
    kit_id=None,
    lote_ids=None,
    lote_ids_explicitos: bool = False,
    semana_desde=None,
    semana_hasta=None,
) -> dict:
    """Datos completos para la pestaña SEROLOGIAS-PRODUCCION.

    Solo considera mediciones activas (anulado_en IS NULL). La selección de
    enfermedad, kit y lote(s) se resuelve con los valores recibidos o con los
    valores por defecto solicitados por la vista. Acepta ``lote_ids`` (lista o
    cadena separada por comas) para la comparación multilote y mantiene
    ``lote_id`` por compatibilidad.
    """
    def _entero(valor):
        if valor is None or str(valor).strip() == '':
            return None
        try:
            return int(valor)
        except (TypeError, ValueError):
            return None

    def _lista_ids(valor):
        if valor is None:
            return []
        if isinstance(valor, (str, int)):
            valor = [valor]
        salida = []
        for item in valor:
            if item is None:
                continue
            for parte in str(item).replace(';', ',').split(','):
                entero = _entero(parte.strip())
                if entero is not None and entero > 0 and entero not in salida:
                    salida.append(entero)
        return salida

    enfermedad_id = _entero(enfermedad_id)
    lote_id = _entero(lote_id)
    kit_id = ('sin_especificar' if _es_sin_especificar(kit_id) else _entero(kit_id))
    semana_desde = _entero(semana_desde)
    semana_hasta = _entero(semana_hasta)
    if semana_desde is not None and semana_desde < 1:
        semana_desde = None
    if semana_hasta is not None and semana_hasta < 1:
        semana_hasta = None
    if (semana_desde is not None and semana_hasta is not None
            and semana_desde > semana_hasta):
        semana_desde, semana_hasta = semana_hasta, semana_desde
    lote_ids_solicitados = _lista_ids(lote_ids)
    if not lote_ids_solicitados and lote_id is not None:
        lote_ids_solicitados = [lote_id]

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        contexto = model.listar_contexto_analisis(cur)
        enfermedades_contexto = contexto.get('enfermedades') or []
        enfermedades = [
            {
                'id': e['id'],
                'codigo': e['codigo'],
                'nombre': e['nombre'],
                'conteo_mediciones': e['conteo_mediciones'],
            }
            for e in enfermedades_contexto
        ]
        kits_por_enfermedad = {
            e['id']: e.get('kits') or [] for e in enfermedades_contexto
        }

        seleccionada = None
        if enfermedad_id is not None:
            seleccionada = next(
                (e for e in enfermedades if e['id'] == enfermedad_id), None,
            )
        if seleccionada is None:
            seleccionada = next(
                (
                    e for e in enfermedades
                    if str(e.get('codigo') or '').strip().upper() == 'NDV'
                    and e['conteo_mediciones'] > 0
                ),
                None,
            )
        if seleccionada is None:
            seleccionada = next(
                (e for e in enfermedades if e['conteo_mediciones'] > 0), None,
            )
        if seleccionada is None and enfermedades:
            seleccionada = enfermedades[0]

        if seleccionada is None:
            return {
                'enfermedades': enfermedades,
                'kits': [],
                'lotes': [],
                'seleccion_actual': {
                    'enfermedad_id': None,
                    'enfermedad_nombre': '',
                    'enfermedad_codigo': '',
                    'lote_id': None,
                    'lote_nombre': '',
                    'lote_ids': [],
                    'lotes_seleccionados': [],
                    'kit_id': None,
                    'kit_nombre': '',
                    'escalas_mezcladas': False,
                    'semana_desde': semana_desde,
                    'semana_hasta': semana_hasta,
                },
                'referencias_historicas': {
                    'ref_min': None,
                    'ref_prom_pg': None,
                    'ref_promedio': None,
                    'ref_max': None,
                    'total_mediciones_ref': 0,
                    'total_lotes_ref': 0,
                    'atipicos_excluidos': 0,
                    'atipicos_max': 0,
                    'atipicos_pg': 0,
                    'atipicos_min': 0,
                },
                'lotes_meta': {},
                'puntos_lote': [],
                'series_lotes': [],
            }

        kits = [
            {
                'id': _id_catalogo_json(k.get('id')),
                'nombre': str(k.get('nombre') or ''),
                'conteo_mediciones': int(k.get('conteo_mediciones') or 0),
            }
            for k in kits_por_enfermedad.get(seleccionada['id'], [])
        ]

        kit_seleccionado = None
        if kit_id is not None:
            kit_seleccionado = next(
                (k for k in kits if k['id'] == kit_id), None,
            )
        if kit_seleccionado is None and len(kits) == 1:
            kit_seleccionado = kits[0]
        kit_seleccionado_id = kit_seleccionado['id'] if kit_seleccionado else None
        escalas_mezcladas = bool(kit_seleccionado_id is None and len(kits) > 1)
        if kit_seleccionado:
            kit_nombre = kit_seleccionado['nombre']
        elif len(kits) > 1:
            kit_nombre = 'Todos los kits'
        else:
            kit_nombre = ''

        lotes = []
        for l in model.listar_lotes_analisis(
            seleccionada['id'], kit_seleccionado_id, cur,
        ):
            item_lote = {
                'id': int(l.get('id') or 0),
                'nombre': str(l.get('nombre') or ''),
                'estado': str(l.get('estado') or 'ACTIVO'),
                'prefijo': str(l.get('prefijo') or 'Otros'),
                'fecha_base': str(l.get('fecha_base') or ''),
                'fecha_recepcion': str(l.get('fecha_recepcion') or ''),
                'fecha_encasetamiento': str(l.get('fecha_encasetamiento') or ''),
                'marca_galpon': str(l.get('marca_galpon') or '').strip(),
                'conteo_mediciones': int(l.get('conteo_mediciones') or 0),
                'semana_min': int(l.get('semana_min') or 0),
                'semana_max': int(l.get('semana_max') or 0),
            }
            item_lote.update(_meta_lote_galpon_variedad(
                l.get('variedad'), l.get('sububicacion_galpon'), l.get('marca_galpon'),
            ))
            lotes.append(item_lote)
        lotes_meta = {
            str(l['id']): {
                k: v for k, v in l.items()
                if k in (
                    'galpon', 'sububicacion_galpon', 'variedad', 'marca_galpon',
                    'fecha_recepcion', 'fecha_encasetamiento',
                )
            }
            for l in lotes
        }

        # La selección visual siempre se ordena cronológicamente (antiguo→nuevo),
        # independiente del orden de selección del usuario.
        ids_validos = {l['id'] for l in lotes}
        seleccionados = [
            l for l in lotes if l['id'] in set(lote_ids_solicitados)
        ] if lote_ids_solicitados else []
        if not seleccionados and lotes and not lote_ids_explicitos:
            seleccionados = [lotes[0]]
        seleccionados = sorted(seleccionados, key=_clave_cronologica_lote)

        ids_lotes_ref = [int(l['id']) for l in seleccionados]
        datos_analisis = model.listar_datos_analisis_lotes(
            ids_lotes_ref, seleccionada['id'], kit_seleccionado_id, cur,
            semana_desde=semana_desde, semana_hasta=semana_hasta,
        )
        filas_ref = datos_analisis.get('valores') or []
        refs_raw = _calcular_referencias_robustas(filas_ref) or {}
        ref_promedio = _redondear_1(refs_raw.get('ref_promedio'))
        if ref_promedio is None:
            ref_promedio = _redondear_1(refs_raw.get('ref_prom_pg'))
        referencias = {
            'ref_min': _redondear_1(refs_raw.get('ref_min')),
            'ref_prom_pg': ref_promedio,
            'ref_promedio': ref_promedio,
            'ref_max': _redondear_1(refs_raw.get('ref_max')),
            'total_mediciones_ref': int(refs_raw.get('total_mediciones_ref') or 0),
            'total_lotes_ref': int(refs_raw.get('total_lotes_ref') or 0),
            'atipicos_excluidos': int(refs_raw.get('atipicos_excluidos') or 0),
            'atipicos_max': int(refs_raw.get('atipicos_max') or 0),
            'atipicos_pg': int(refs_raw.get('atipicos_pg') or 0),
            'atipicos_min': int(refs_raw.get('atipicos_min') or 0),
        }

        puntos_por_lote = {l['id']: [] for l in seleccionados}
        for fila in datos_analisis.get('puntos') or []:
            id_lote_fila = int(fila.get('id_lote') or 0)
            if id_lote_fila in puntos_por_lote:
                puntos_por_lote[id_lote_fila].append(fila)
        mortalidad_por_lote = datos_analisis.get('mortalidad') or {}

        def _formatear_punto(p, id_lote):
            medicion_id = int(p.get('medicion_id') or 0)
            fecha = p.get('fecha')
            semana_punto = int(p.get('semana') or 0)
            mortalidad = (mortalidad_por_lote.get(int(id_lote or 0)) or {}).get(semana_punto) or {}
            return {
                'semana': semana_punto,
                'media_g': _redondear_2(p.get('media_g')),
                'conteo_semana': int(p.get('conteo_semana') or 0),
                'cv_pct': _redondear_2(p.get('cv_pct')),
                'minimo': _redondear_2(p.get('minimo')),
                'maximo': _redondear_2(p.get('maximo')),
                'fecha': _fecha_iso(fecha) or '',
                'fecha_display': _fecha_display(fecha) if fecha else '',
                'codigo_historia': str(p.get('codigo_historia') or ''),
                'kit_nombre': _texto_catalogo_sin_especificar(p.get('kit_nombre')),
                'mortalidad_semanal': mortalidad.get('semanal'),
                'mortalidad_acumulada': mortalidad.get('acumulada'),
                'medicion_id': medicion_id,
            }

        series_lotes = []
        for lote in seleccionados:
            serie_lote = {
                'lote_id': lote['id'],
                'lote_nombre': lote['nombre'],
                'conteo_mediciones': lote['conteo_mediciones'],
                'semana_min': lote['semana_min'],
                'semana_max': lote['semana_max'],
                'puntos': [
                    _formatear_punto(p, lote['id'])
                    for p in puntos_por_lote.get(lote['id'], [])
                ],
            }
            serie_lote.update(lotes_meta.get(str(lote['id']), {}))
            series_lotes.append(serie_lote)

        lote_seleccionado = seleccionados[0] if seleccionados else None
        puntos = series_lotes[0]['puntos'] if series_lotes else []

        return {
            'enfermedades': enfermedades,
            'kits': kits,
            'lotes': lotes,
            'lotes_meta': lotes_meta,
            'seleccion_actual': {
                'enfermedad_id': seleccionada['id'],
                'enfermedad_nombre': seleccionada['nombre'],
                'enfermedad_codigo': seleccionada['codigo'],
                'lote_id': lote_seleccionado['id'] if lote_seleccionado else None,
                'lote_nombre': lote_seleccionado['nombre'] if lote_seleccionado else '',
                'lote_ids': [l['id'] for l in seleccionados],
                'lotes_seleccionados': [
                    {
                        'id': l['id'],
                        'nombre': l['nombre'],
                        'conteo_mediciones': l['conteo_mediciones'],
                        'semana_min': l['semana_min'],
                        'semana_max': l['semana_max'],
                        **lotes_meta.get(str(l['id']), {}),
                    }
                    for l in seleccionados
                ],
                'kit_id': kit_seleccionado_id,
                'kit_nombre': kit_nombre,
                'escalas_mezcladas': escalas_mezcladas,
                'semana_desde': semana_desde,
                'semana_hasta': semana_hasta,
            },
            'referencias_historicas': referencias,
            'puntos_lote': puntos,
            'series_lotes': series_lotes,
        }
    finally:
        cur.close()
        conn.close()


def _clave_natural_lote(nombre) -> tuple:
    """Clave de orden natural por codigo de lote, con respaldo para texto extra."""
    texto = str(nombre or '').strip().upper()
    return tuple(
        (0, int(parte)) if parte.isdigit() else (1, parte)
        for parte in re.split(r'(\d+)', texto)
        if parte
    )


def _orden_natural_lote(item: Mapping) -> tuple:
    return (_clave_natural_lote(item.get('nombre')), int(item.get('id') or 0))


def obtener_serologias_x_enfermedad(
    enfermedad_ids=None,
    lote_ids=None,
    kit_id=None,
) -> dict:
    """Datos en vivo para la pestaña Serologías x Enfermedad.

    Mantiene el histórico de una o varias enfermedades en uno o varios lotes.
    Solo usa mediciones activas (anulado_en IS NULL). Por defecto inicia sin
    enfermedades seleccionadas (``None`` o lista vacía); ``lote_ids`` en
    ``None`` mantiene los 3 lotes más recientes. El frontend envía la
    selección explícita de enfermedades en cada panel.
    """
    def _entero(valor):
        if valor is None or str(valor).strip() == '':
            return None
        try:
            return int(valor)
        except (TypeError, ValueError):
            return None

    def _lista_ids(valor):
        if valor is None:
            return None
        if isinstance(valor, (str, int)):
            valor = [valor]
        salida = []
        for item in valor:
            if item is None:
                continue
            for parte in str(item).replace(';', ',').split(','):
                entero = _entero(parte.strip())
                if entero is not None and entero > 0 and entero not in salida:
                    salida.append(entero)
        return salida

    solicitadas_enf = _lista_ids(enfermedad_ids)
    solicitados_lotes = _lista_ids(lote_ids)
    kit_solicitado = (
        SIN_ESPECIFICAR_FILTRO if _es_sin_especificar(kit_id)
        else _entero(kit_id)
    )

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        contexto = model.listar_contexto_x_enfermedad(cur)
        enfermedades = contexto.get('enfermedades') or []
        ids_catalogo = {e['id'] for e in enfermedades}
        if solicitadas_enf is None:
            ids_enf_sel = []
        else:
            ids_enf_sel = [eid for eid in solicitadas_enf if eid in ids_catalogo]
        ids_enf_set = set(ids_enf_sel)
        enfermedades_sel = [dict(e) for e in enfermedades if e['id'] in ids_enf_set]

        lotes = []
        for l in contexto.get('lotes') or []:
            item_lote = {
                'id': int(l.get('id') or 0),
                'nombre': str(l.get('nombre') or ''),
                'estado': str(l.get('estado') or 'ACTIVO'),
                'prefijo': str(l.get('prefijo') or 'Otros'),
                'fecha_base': str(l.get('fecha_base') or ''),
                'fecha_recepcion': str(l.get('fecha_recepcion') or ''),
                'fecha_encasetamiento': str(l.get('fecha_encasetamiento') or ''),
                'marca_galpon': str(l.get('marca_galpon') or '').strip(),
                'conteo_mediciones': int(l.get('conteo_mediciones') or 0),
                'semana_min': int(l.get('semana_min') or 0),
                'semana_max': int(l.get('semana_max') or 0),
            }
            item_lote.update(_meta_lote_galpon_variedad(
                l.get('variedad'), l.get('sububicacion_galpon'), l.get('marca_galpon'),
            ))
            lotes.append(item_lote)
        lotes_meta = {
            str(l['id']): {
                k: v for k, v in l.items()
                if k in (
                    'galpon', 'sububicacion_galpon', 'variedad', 'marca_galpon',
                    'fecha_recepcion', 'fecha_encasetamiento',
                )
            }
            for l in lotes
        }
        ids_lotes = {l['id'] for l in lotes}
        if solicitados_lotes is None:
            ids_lotes_sel = [l['id'] for l in lotes[:3]]
        else:
            ids_lotes_sel = [lid for lid in solicitados_lotes if lid in ids_lotes]
        ids_lotes_set = set(ids_lotes_sel)
        lotes_sel = sorted(
            [l for l in lotes if l['id'] in ids_lotes_set],
            key=_clave_cronologica_lote,
        )
        ids_lotes_sel = [l['id'] for l in lotes_sel]

        kits = []
        if enfermedades_sel and lotes_sel:
            kits = model.listar_kits_x_enfermedad_completo(
                [e['id'] for e in enfermedades_sel],
                [l['id'] for l in lotes_sel],
                cur,
            )
        kit_valido = None
        if kit_solicitado is not None:
            kit_valido = next(
                (k['id'] for k in kits if k['id'] == kit_solicitado), None,
            )
        escalas_mezcladas = bool(len(kits) > 1 and kit_valido is None)
        lote_nombres = {l['id']: l['nombre'] for l in lotes_sel}
        mortalidad_por_lote = {}
        filas_series = []
        if enfermedades_sel and lotes_sel:
            datos_xenf = model.listar_datos_x_enfermedad(
                [e['id'] for e in enfermedades_sel],
                [l['id'] for l in lotes_sel],
                kit_valido,
                cur,
            )
            filas_series = datos_xenf.get('filas') or []
            mortalidad_por_lote = datos_xenf.get('mortalidad') or {}

        def _formatear_punto_xenf(fila):
            medicion_id = int(fila.get('medicion_id') or 0)
            fecha = fila.get('fecha')
            lote_id = int(fila.get('id_lote') or 0)
            semana_punto = int(fila.get('semana') or 0)
            mortalidad = (mortalidad_por_lote.get(lote_id) or {}).get(semana_punto) or {}
            return {
                'lote_id': lote_id,
                'lote_nombre': lote_nombres.get(lote_id, ''),
                'semana': semana_punto,
                'media_g': _redondear_1(fila.get('media_g')),
                'conteo_semana': int(fila.get('conteo_semana') or 0),
                'cv_pct': _redondear_2(fila.get('cv_pct')),
                'minimo': _redondear_2(fila.get('minimo')),
                'maximo': _redondear_2(fila.get('maximo')),
                'fecha': _fecha_iso(fecha) or '',
                'fecha_display': _fecha_display(fecha) if fecha else '',
                'codigo_historia': str(fila.get('codigo_historia') or ''),
                'kit_nombre': _texto_catalogo_sin_especificar(fila.get('kit_nombre')),
                'mortalidad_semanal': mortalidad.get('semanal'),
                'mortalidad_acumulada': mortalidad.get('acumulada'),
                'medicion_id': medicion_id,
            }

        puntos_por_enfermedad: dict[int, list[dict]] = {}
        rangos_lote: dict[int, dict] = {}
        for fila in filas_series:
            enf_id = int(fila.get('id_enfermedad') or 0)
            punto = _formatear_punto_xenf(fila)
            puntos_por_enfermedad.setdefault(enf_id, []).append(punto)
            lote_id = punto['lote_id']
            semana = punto['semana']
            rango = rangos_lote.setdefault(lote_id, {'min': None, 'max': None})
            if rango['min'] is None or semana < rango['min']:
                rango['min'] = semana
            if rango['max'] is None or semana > rango['max']:
                rango['max'] = semana

        orden_lotes = {lid: idx for idx, lid in enumerate(ids_lotes_sel)}
        lotes_ordenados = []
        for l in lotes_sel:
            rango = rangos_lote.get(l['id']) or {}
            smin = rango.get('min')
            smax = rango.get('max')
            if smin is None or smax is None:
                smin = l['semana_min'] or 0
                smax = l['semana_max'] or 0
            item_ordenado = {
                'id': l['id'],
                'nombre': l['nombre'],
                'semana_min': int(smin),
                'semana_max': int(smax),
                'fecha_recepcion': l.get('fecha_recepcion') or '',
                'fecha_encasetamiento': l.get('fecha_encasetamiento') or '',
                'marca_galpon': l.get('marca_galpon') or '',
            }
            item_ordenado.update(_meta_lote_galpon_variedad(
                l.get('variedad'), l.get('sububicacion_galpon'), l.get('marca_galpon'),
            ))
            lotes_ordenados.append(item_ordenado)

        series_enfermedades = []
        for enf in enfermedades_sel:
            puntos = puntos_por_enfermedad.get(enf['id'], [])
            puntos.sort(key=lambda p: (
                orden_lotes.get(p['lote_id'], 9999),
                p['semana'],
                p['lote_id'],
            ))
            series_enfermedades.append({
                'enfermedad_id': enf['id'],
                'codigo': enf['codigo'],
                'nombre': enf['nombre'],
                'por_lote': puntos,
            })

        return {
            'enfermedades': enfermedades,
            'lotes': lotes,
            'lotes_meta': lotes_meta,
            'kits': kits,
            'seleccion_actual': {
                'enfermedad_ids': [e['id'] for e in enfermedades_sel],
                'lote_ids': [l['id'] for l in lotes_sel],
                'lotes_ordenados': lotes_ordenados,
                'lotes_meta': {
                    str(l['id']): lotes_meta.get(str(l['id']), {})
                    for l in lotes_sel
                },
                'kit_id': kit_valido,
                'escalas_mezcladas': escalas_mezcladas,
            },
            'series_enfermedades': series_enfermedades,
        }
    finally:
        cur.close()
        conn.close()
