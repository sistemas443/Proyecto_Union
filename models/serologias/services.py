# -*- coding: utf-8 -*-
"""Lógica de negocio y validaciones del módulo Serologías (Fase 1)."""
from __future__ import annotations

import io
import re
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
from models.serologias import adjuntos, model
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

# Regla "Sombra" del libro Excel de laboratorio (tablas Tabla13 y similares):
# se totalizan las columnas de títulos 0..18 del bloque, se calcula
# RANK(..., 1) ascendente y se sombrean los títulos cuyo rank queda entre
# 13 y 19 (los 7 títulos con mayor suma). Si todas las columnas son 0 no se
# sombrea ninguna. La franja visible va del título sombreado menor al mayor.
SOMBRA_RANK_MIN = 13
SOMBRA_RANK_MAX = 19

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


def _sombra_bloque(sumas_g: list[int]) -> tuple[int | None, int | None, str]:
    """Calcula la ventana dinámica de exactamente 9 columnas para el bloque.

    Regla:
    - total = suma de sueros de g0..g18.
    - Si total == 0 no se sombrea (None, None, '').
    - promedio ponderado = sum(i * suma_g[i]) / total.
    - centro = round(promedio ponderado).
    - inicio = max(0, min(10, centro - 4)); fin = inicio + 8.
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
    inicio = max(0, min(10, centro - 4))
    fin = inicio + 8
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
    try:
        item_id = _leer_entero(datos.get(campo), 1, 2_147_483_647, f'El {etiqueta}')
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
        if valor is not None:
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
def _error_duplicado(existente: Mapping) -> DuplicadoError:
    fecha_txt = _fecha_display(existente.get('fecha'))
    resumen = (
        f"Lote {existente.get('lote') or existente.get('id_lote')} · "
        f"Semana {existente.get('semana')} · "
        f"{existente.get('enfermedad_nombre') or ''} · "
        f"{existente.get('kit_nombre') or ''} · {fecha_txt}"
    )
    mensaje = (
        'Ya existe una medición activa con ese Código/Historia, lote, '
        'sububicación/galpón, semana, enfermedad y kit ELISA '
        f"(ID {existente.get('id')})."
    )
    return DuplicadoError(mensaje, existente={
        'id': existente.get('id'),
        'fecha': existente.get('fecha'),
        'semana': existente.get('semana'),
        'lote': existente.get('lote'),
        'enfermedad_nombre': existente.get('enfermedad_nombre'),
        'kit_nombre': existente.get('kit_nombre'),
        'resumen': resumen,
        'url_editar': f"/proceso-seguimiento-lotes/serologias/{existente.get('id')}/editar",
    })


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
    laboratorio = _nombre_catalogo(cur, 'laboratorio', datos.get('id_laboratorio'))
    kit = _nombre_catalogo(cur, 'kit', datos.get('id_kit'))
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
        if duplicado:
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
            return {
                'id': int(creado['id']),
                'codigo': str(creado['codigo'] or ''),
                'nombre': str(creado['nombre'] or ''),
                'activo': bool(creado['activo']),
                'orden': int(creado.get('orden') or 0),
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


def obtener_medicion_detalle_json(id_medicion: int) -> dict | None:
    """Devuelve la misma fila JSON que usa la vista general para un modal."""
    raw = obtener_medicion_edicion(id_medicion)
    if not raw or raw.get('anulado_en'):
        return None
    return _fila_para_json(_formatear_fila_historico(raw))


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
        'laboratorio_nombre': str(datos.get('laboratorio_nombre') or ''),
        'id_kit': int(datos.get('id_kit') or 0),
        'kit_nombre': str(datos.get('kit_nombre') or ''),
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
        _formatear_fila_historico(f)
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
        ref_inicio, ref_fin, ref_tono = _sombra_bloque(bloque['sumas_g'])
        bloque['ref_inicio'] = ref_inicio
        bloque['ref_fin'] = ref_fin
        bloque['ref_tono'] = ref_tono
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
        sumas_por_enfermedad: dict[int, list[int]] = {}
        for fila_lote in filas_lote:
            enf_id = int(fila_lote.get('id_enfermedad') or 0)
            acumulado = sumas_por_enfermedad.setdefault(
                enf_id, [0] * len(HISTOGRAM_BINS),
            )
            for indice, valor in enumerate(fila_lote.get('g_valores') or []):
                if indice < len(HISTOGRAM_BINS):
                    acumulado[indice] += int(valor or 0)
        sombras_enf = {
            enf_id: _sombra_bloque(sumas)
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
        for fila_lote in filas_lote:
            for indice, valor in enumerate(fila_lote.get('g_valores') or []):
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
    for fila_pagina in filas_pagina:
        for indice, valor in enumerate(fila_pagina.get('g_valores') or []):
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

    filas_json = [_fila_para_json(f) for f in filas]
    lotes_json = [
        {
            'id_lote': int(l.get('id_lote') or 0),
            'lote': str(l.get('lote') or ''),
            'n_mediciones': int(l.get('n_mediciones') or 0),
            'total_sueros': int(l.get('total_sueros') or 0),
            'kits': list(l.get('kits') or []),
            'laboratorios': list(l.get('laboratorios') or []),
            'sumas_g': list(l.get('sumas_g') or []),
            'filas': [_fila_para_json(f) for f in (l.get('filas') or [])],
        }
        for l in lotes
    ]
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

    id_enfermedad = _entero_opcional('id_enfermedad', 'La enfermedad', 2_147_483_647)
    id_laboratorio = _entero_opcional('id_laboratorio', 'El laboratorio', 2_147_483_647)
    id_kit = _entero_opcional('id_kit', 'El kit ELISA', 2_147_483_647)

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
    """Opciones en cascada cruzada para todos los filtros activos del listado."""
    filtros_dict = dict(filtros or {})
    opciones = model.opciones_filtros(filtros_dict)
    catalogos = listar_catalogos_filtros()

    catalogo_lotes = {
        int(item['id']): dict(item) for item in model.listar_lotes_selector()
    }
    lotes: list[dict] = []
    for item in opciones.get('lotes') or []:
        item_id = int(item.get('id') or 0)
        base = catalogo_lotes.get(item_id)
        if base:
            lotes.append(base)
        else:
            lotes.append({
                'id': item_id,
                'lote': str(item.get('lote') or ''),
                'estado': 'ACTIVO',
                'prefijo': 'Otros',
                'fecha_base': '',
                'variedad': '',
            })
    lotes.sort(key=lambda l: _clave_orden_natural(l.get('lote')))

    def _completar_catalogo(tipo: str, crudos: list[dict], clave_id: str) -> list[dict]:
        mapa = {
            int(item['id']): dict(item)
            for item in (catalogos.get(tipo) or [])
            if item.get('id') is not None
        }
        salida: list[dict] = []
        vistos: set[int] = set()
        for crudo in crudos:
            item_id = int(crudo.get(clave_id) or 0)
            if item_id in vistos:
                continue
            vistos.add(item_id)
            base = mapa.get(item_id)
            if base:
                salida.append(base)
            else:
                if tipo == 'enfermedad':
                    salida.append({
                        'id': item_id,
                        'codigo': str(crudo.get('codigo') or ''),
                        'nombre': str(crudo.get('nombre') or ''),
                        'activo': True,
                    })
                else:
                    salida.append({
                        'id': item_id,
                        'nombre': str(crudo.get('nombre') or ''),
                        'activo': True,
                    })
        return salida

    enfermedades = _completar_catalogo(
        'enfermedad', opciones.get('enfermedades') or [], 'id',
    )
    kits = _completar_catalogo('kit', opciones.get('kits') or [], 'id')
    laboratorios = _completar_catalogo(
        'laboratorio', opciones.get('laboratorios') or [], 'id',
    )
    fechas = [
        {
            'fecha': str(item.get('fecha') or '')[:10],
            'fecha_display': _fecha_display(item.get('fecha')),
            'total': int(item.get('total') or 0),
        }
        for item in (opciones.get('fechas') or [])
        if item.get('fecha')
    ]
    return {
        'lotes': lotes,
        'enfermedades': enfermedades,
        'kits': kits,
        'laboratorios': laboratorios,
        'semanas': [int(s) for s in (opciones.get('semanas') or [])],
        'fechas': fechas,
        'codigos': [str(c) for c in (opciones.get('codigos') or [])],
    }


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
def exportar_mediciones_excel(filtros: Mapping) -> bytes:
    """Genera el libro .xlsx de las mediciones que cumplen los filtros activos."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - dependencia del proyecto
        raise RuntimeError('openpyxl no está instalado en el entorno.') from exc

    filas = model.listar_mediciones_exportar(
        dict(filtros), incluir_anuladas=bool(filtros.get('incluir_anuladas')),
    )
    orden = str((filtros or {}).get('orden') or 'desc').strip().lower()
    if orden not in ('asc', 'desc'):
        orden = 'desc'
    filas.sort(
        key=lambda fila: (str(_fecha_iso(fila.get('fecha')) or ''), int(fila.get('id') or 0)),
        reverse=(orden == 'desc'),
    )

    wb = Workbook()
    ws = wb.active
    ws.title = 'Serologías'

    encabezados = [
        'Fecha',
        'Lote',
        'Código / Historia',
        'Edad / Semana',
        'Enfermedad',
        'Laboratorio',
        'Kit ELISA',
    ] + [str(i) for i in range(19)] + [
        'Total sueros',
        'MediaG / PG',
        '% CV',
        'Mínimo / Min',
        'Máximo / Max',
        'Observaciones',
        'PDF adjunto',
        'Motivo anulación',
        'Sede',
        'Muestras negativas',
        'Muestras positivas',
        '% positivos',
        'Media aritmética',
        'Desviación estándar',
        'Fecha ingreso laboratorio',
        'Fecha análisis laboratorio',
        'Fecha de emisión resultado laboratorio',
        'Tiempo de respuesta (días)',
        'Quien diligencia',
        'Tecnico',
    ]
    ws.append(encabezados)

    fill_cabecera = PatternFill('solid', fgColor='8A5A00')
    fuente_cabecera = Font(bold=True, color='FFFFFF', size=10)
    alineacion_cabecera = Alignment(horizontal='center', vertical='center', wrap_text=True)
    borde_fino = Border(
        left=Side(style='thin', color='E6E2D8'),
        right=Side(style='thin', color='E6E2D8'),
        top=Side(style='thin', color='E6E2D8'),
        bottom=Side(style='thin', color='E6E2D8'),
    )
    for celda in ws[1]:
        celda.fill = fill_cabecera
        celda.font = fuente_cabecera
        celda.alignment = alineacion_cabecera
        celda.border = borde_fino
    ws.row_dimensions[1].height = 32

    def _fecha_celda(valor):
        fecha_obj = _fecha_objeto(valor)
        return fecha_obj

    for fila in filas:
        fecha_val = _fecha_celda(fila.get('fecha'))
        enfermedad = ' - '.join(
            parte for parte in (
                fila.get('enfermedad_codigo') or '',
                fila.get('enfermedad_nombre') or '',
            ) if parte
        )
        total_sueros = int(fila.get('total_sueros') or 0)
        pos = fila.get('muestras_positivas')
        pct_pos = None
        if pos is not None and total_sueros > 0:
            pct_pos = float((
                Decimal(int(pos)) / Decimal(total_sueros) * Decimal(100)
            ).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
        ingreso_lab = _fecha_celda(fila.get('fecha_ingreso_lab'))
        emision_lab = _fecha_celda(fila.get('fecha_emision_lab'))
        tiempo_respuesta = (
            (emision_lab - ingreso_lab).days
            if ingreso_lab and emision_lab else None
        )
        valores = [
            fecha_val,
            fila.get('lote') or '',
            fila.get('codigo_historia') or '',
            int(fila.get('semana') or 0),
            enfermedad,
            fila.get('laboratorio_nombre') or '',
            fila.get('kit_nombre') or '',
        ] + [int(fila.get(g) or 0) for g in G_FIELDS] + [
            total_sueros,
            float(fila.get('media_g')) if fila.get('media_g') is not None else None,
            float(fila.get('cv_pct')) if fila.get('cv_pct') is not None else None,
            float(fila.get('minimo')) if fila.get('minimo') is not None else None,
            float(fila.get('maximo')) if fila.get('maximo') is not None else None,
            fila.get('observaciones') or '',
            fila.get('adjunto_nombre') or '',
            fila.get('motivo_anulacion') or '',
            fila.get('granja_sede') or '',
            int(fila['muestras_negativas']) if fila.get('muestras_negativas') is not None else None,
            int(fila['muestras_positivas']) if fila.get('muestras_positivas') is not None else None,
            pct_pos,
            float(fila.get('media_aritmetica')) if fila.get('media_aritmetica') is not None else None,
            float(fila.get('desviacion_estandar')) if fila.get('desviacion_estandar') is not None else None,
            ingreso_lab,
            _fecha_celda(fila.get('fecha_analisis_lab')),
            emision_lab,
            tiempo_respuesta,
            fila.get('quien_diligencia_nombre') or '',
            fila.get('tecnico_nombre') or '',
        ]
        ws.append(valores)
        idx = ws.max_row
        for columna in range(1, len(encabezados) + 1):
            celda = ws.cell(row=idx, column=columna)
            celda.font = Font(size=10)
            celda.border = borde_fino
            celda.alignment = Alignment(
                vertical='top',
                wrap_text=columna in (5, 6, 7, 32, 33, 34, 35, 45, 46),
            )
        # Respetar resaltados manuales PG / MIN / MAX también en Excel.
        for columna_resaltado, campo_resaltado in (
            (28, 'pg_resaltado'), (30, 'min_resaltado'), (31, 'max_resaltado'),
        ):
            resaltado = str(fila.get(campo_resaltado) or '').strip().lower()
            celda_res = ws.cell(row=idx, column=columna_resaltado)
            if resaltado == 'verde':
                celda_res.fill = PatternFill('solid', fgColor='C6EFCE')
                celda_res.font = Font(size=10, bold=True, color='006100')
            elif resaltado == 'rojo':
                celda_res.fill = PatternFill('solid', fgColor='FFC7CE')
                celda_res.font = Font(size=10, bold=True, color='9C0006')
        for columna_fecha in (1, 41, 42, 43):
            ws.cell(row=idx, column=columna_fecha).number_format = 'DD/MM/YYYY'
        for columna_entero in (4, 27, 36, 37, 44, *range(8, 8 + len(G_FIELDS))):
            ws.cell(row=idx, column=columna_entero).number_format = '0'
        for columna_decimal in (28, 30, 31, 39, 40):
            ws.cell(row=idx, column=columna_decimal).number_format = '#,##0.00'
        ws.cell(row=idx, column=29).number_format = '0.0'
        ws.cell(row=idx, column=38).number_format = '0.0"%"'

    anchos = {
        1: 12, 2: 12, 3: 20, 4: 11, 5: 30, 6: 16, 7: 20,
        27: 11, 28: 13, 29: 10, 30: 13, 31: 13,
        32: 36, 33: 28, 34: 24, 35: 14,
        36: 13, 37: 13, 38: 11, 39: 13, 40: 14,
        41: 17, 42: 17, 43: 24, 44: 14,
        45: 30, 46: 30,
    }
    for columna in range(1, len(encabezados) + 1):
        letra = get_column_letter(columna)
        ws.column_dimensions[letra].width = anchos.get(columna, 7)
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(encabezados))}{max(1, ws.max_row)}'

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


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
        partes.append('Kit: ' + kit_mapa.get(
            int(datos['id_kit']), str(datos['id_kit']),
        ))
    if datos.get('id_laboratorio'):
        partes.append('Laboratorio: ' + lab_mapa.get(
            int(datos['id_laboratorio']), str(datos['id_laboratorio']),
        ))
    if datos.get('codigo'):
        partes.append('Código: ' + str(datos['codigo']))
    if datos.get('incluir_anuladas'):
        partes.append('Incluye anuladas')
    partes.append('Orden: ' + (
        'Ascendente' if str(datos.get('orden') or '').lower() == 'asc' else 'Descendente'
    ))
    return ' · '.join(partes) if partes else 'Sin filtros activos'


def exportar_mediciones_pdf(filtros: Mapping) -> bytes:
    """Genera el PDF horizontal compacto de las mediciones filtradas."""
    from models.serologias import pdf_export

    filtros_dict = dict(filtros or {})
    resultado = listar_historico_agrupado(filtros_dict, lotes_por_pagina=None)
    filas = [
        fila
        for lote in (resultado.get('lotes') or [])
        for fila in (lote.get('filas') or [])
    ]
    return pdf_export.construir_pdf_serologias(
        filas,
        resumen_filtros=_resumen_filtros_pdf(filtros_dict),
        generado_en=datetime.now(),
    )


# ---------------------------------------------------------------------------
# Análisis Enfermedad-Lote (hoja SEROLOGIAS-PRODUCCION)
# ---------------------------------------------------------------------------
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
) -> dict:
    """Datos completos para la pestaña Análisis Enfermedad-Lote.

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
    kit_id = _entero(kit_id)
    lote_ids_solicitados = _lista_ids(lote_ids)
    if not lote_ids_solicitados and lote_id is not None:
        lote_ids_solicitados = [lote_id]

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        enfermedades = [
            {
                'id': int(e.get('id') or 0),
                'codigo': str(e.get('codigo') or ''),
                'nombre': str(e.get('nombre') or ''),
                'conteo_mediciones': int(e.get('conteo_mediciones') or 0),
            }
            for e in model.listar_enfermedades_analisis(cur)
        ]

        seleccionada = None
        if enfermedad_id is not None:
            seleccionada = next(
                (e for e in enfermedades if e['id'] == enfermedad_id), None,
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
                },
                'referencias_historicas': {
                    'ref_min': None,
                    'ref_prom_pg': None,
                    'ref_max': None,
                    'total_mediciones_ref': 0,
                    'total_lotes_ref': 0,
                },
                'puntos_lote': [],
                'series_lotes': [],
            }

        kits = [
            {
                'id': int(k.get('id') or 0),
                'nombre': str(k.get('nombre') or ''),
                'conteo_mediciones': int(k.get('conteo_mediciones') or 0),
            }
            for k in model.listar_kits_analisis(seleccionada['id'], cur)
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
            lotes.append({
                'id': int(l.get('id') or 0),
                'nombre': str(l.get('nombre') or ''),
                'estado': str(l.get('estado') or 'ACTIVO'),
                'prefijo': str(l.get('prefijo') or 'Otros'),
                'fecha_base': str(l.get('fecha_base') or ''),
                'variedad': str(l.get('variedad') or ''),
                'conteo_mediciones': int(l.get('conteo_mediciones') or 0),
                'semana_min': int(l.get('semana_min') or 0),
                'semana_max': int(l.get('semana_max') or 0),
            })

        # Los lotes se ordenan del más reciente al más antiguo (MAX(fecha)),
        # por eso el primero es el lote más reciente para el botón Limpiar.
        ids_validos = {l['id'] for l in lotes}
        seleccionados = [
            l for l in lotes if l['id'] in set(lote_ids_solicitados)
        ] if lote_ids_solicitados else []
        if not seleccionados and lotes:
            seleccionados = [lotes[0]]

        refs_raw = model.obtener_referencias_analisis(
            seleccionada['id'], kit_seleccionado_id, cur,
        ) or {}
        referencias = {
            'ref_min': _redondear_1(refs_raw.get('ref_min')),
            'ref_prom_pg': _redondear_1(refs_raw.get('ref_prom_pg')),
            'ref_max': _redondear_1(refs_raw.get('ref_max')),
            'total_mediciones_ref': int(refs_raw.get('total_mediciones_ref') or 0),
            'total_lotes_ref': int(refs_raw.get('total_lotes_ref') or 0),
        }

        puntos_por_lote = {l['id']: [] for l in seleccionados}
        ids_seleccionados = [l['id'] for l in seleccionados if l['id'] in ids_validos]
        if ids_seleccionados:
            for fila in model.listar_puntos_analisis_lotes(
                ids_seleccionados, seleccionada['id'],
                kit_seleccionado_id, cur,
            ):
                id_lote_fila = int(fila.get('id_lote') or 0)
                if id_lote_fila in puntos_por_lote:
                    puntos_por_lote[id_lote_fila].append(fila)

        ids_detalle = []
        for filas_lote in puntos_por_lote.values():
            for p in filas_lote:
                medicion_id = int(p.get('medicion_id') or 0)
                if medicion_id and medicion_id not in ids_detalle:
                    ids_detalle.append(medicion_id)
        detalle_por_id = {}
        if ids_detalle:
            for fila in model.listar_mediciones_por_ids(ids_detalle, cur):
                formateada = _formatear_fila_historico(fila)
                detalle_por_id[int(formateada.get('id') or 0)] = _fila_para_json(formateada)

        def _formatear_punto(p):
            medicion_id = int(p.get('medicion_id') or 0)
            fecha = p.get('fecha')
            return {
                'semana': int(p.get('semana') or 0),
                'media_g': _redondear_2(p.get('media_g')),
                'conteo_semana': int(p.get('conteo_semana') or 0),
                'cv_pct': _redondear_2(p.get('cv_pct')),
                'minimo': _redondear_2(p.get('minimo')),
                'maximo': _redondear_2(p.get('maximo')),
                'fecha': _fecha_iso(fecha) or '',
                'fecha_display': _fecha_display(fecha) if fecha else '',
                'codigo_historia': str(p.get('codigo_historia') or ''),
                'kit_nombre': str(p.get('kit_nombre') or ''),
                'medicion_id': medicion_id,
                'detalle': detalle_por_id.get(medicion_id),
            }

        series_lotes = []
        for lote in seleccionados:
            series_lotes.append({
                'lote_id': lote['id'],
                'lote_nombre': lote['nombre'],
                'conteo_mediciones': lote['conteo_mediciones'],
                'semana_min': lote['semana_min'],
                'semana_max': lote['semana_max'],
                'puntos': [
                    _formatear_punto(p)
                    for p in puntos_por_lote.get(lote['id'], [])
                ],
            })

        lote_seleccionado = seleccionados[0] if seleccionados else None
        puntos = series_lotes[0]['puntos'] if series_lotes else []

        return {
            'enfermedades': enfermedades,
            'kits': kits,
            'lotes': lotes,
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
                    }
                    for l in seleccionados
                ],
                'kit_id': kit_seleccionado_id,
                'kit_nombre': kit_nombre,
                'escalas_mezcladas': escalas_mezcladas,
            },
            'referencias_historicas': referencias,
            'puntos_lote': puntos,
            'series_lotes': series_lotes,
        }
    finally:
        cur.close()
        conn.close()
