# models/gestion_ambiental/captura_registros.py
"""Captura genérica de registros de Gestión Ambiental.

Cada módulo declara su tabla de master_ga, la columna de fecha, los campos que
se ingresan y los cálculos que replica AppSheet (ver `docs/appsheet_ga`).

Se reutilizan los helpers de `captura.py` (números, formatos y firmas) para que
el histórico y las capturas se vean iguales en todos los módulos.
"""
import re
import uuid
from datetime import date, time
from decimal import Decimal

from models.base import get_ga_connection
from models.gestion_ambiental.captura import (
    _entero,
    _formato_numero,
    _guardar_firma,
    _guardar_foto,
    _num,
    _url_firma,
)
from models.gestion_ambiental.capturas_lab import MODULOS_LAB


# ---------------------------------------------------------------------------
# Cálculos auxiliares (tolerantes a nulos y división por cero)
# ---------------------------------------------------------------------------
def _suma(valores, *claves):
    total = 0
    hay = False
    for clave in claves:
        valor = valores.get(clave)
        if valor is not None:
            total += valor
            hay = True
    return round(total, 6) if hay else None


def _div(numerador, denominador, factor=1):
    if numerador is None or not denominador:
        return None
    return round((numerador / denominador) * factor, 8)


def _promedio(valores, *claves):
    vistos = [valores.get(c) for c in claves if valores.get(c) is not None]
    return round(sum(vistos) / len(vistos), 6) if vistos else None


def _serializar(valor):
    """Convierte fechas y horas de la BD a texto apto para JSON/HTML."""
    if valor is None:
        return None
    if isinstance(valor, time):
        return valor.strftime('%H:%M')
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def _preparar_glp(fecha, valores, cur):
    """Calcula el consumo de GLP contra las lecturas anteriores.

    Consumo = (lecturas anteriores + recargos) - lecturas actuales, para cada
    tanque. La fórmula de AppSheet multiplica el total por 26,79 para pasarlo
    a kW; aquí se corrige la referencia (el histórico guardado usaba la suma
    del día anterior como si fuera consumo).
    """
    cur.execute(
        "SELECT lectura_contador_glp_tanque_1, lectura_contador_glp_tanque_2 "
        "FROM lourdes_consu_combustible "
        "WHERE fecha < %s AND (lectura_contador_glp_tanque_1 IS NOT NULL "
        "OR lectura_contador_glp_tanque_2 IS NOT NULL) "
        "ORDER BY fecha DESC LIMIT 1", (fecha,))
    anterior = cur.fetchone()
    if not anterior:
        valores['consumo_glp_total'] = None
        return

    def _f(valor):
        return float(valor) if valor is not None else 0.0

    prev1, prev2 = _f(anterior[0]), _f(anterior[1])
    act1 = _f(valores.get('lectura_contador_glp_tanque_1'))
    act2 = _f(valores.get('lectura_contador_glp_tanque_2'))
    rec1 = _f(valores.get('agregar_recargo_tanque_1'))
    rec2 = _f(valores.get('agregar_recargo_tanque_2'))

    consumo = (prev1 + rec1 - act1) + (prev2 + rec2 - act2)
    valores['consumo_glp_total'] = round(max(consumo, 0.0), 2)


# ---------------------------------------------------------------------------
# Definición de módulos
# ---------------------------------------------------------------------------
OPCIONES_GALPON = ['10', '11', '7', '12', '13', '14']


MODULOS = {
    'residuos-produccion': {
        'nombre': 'Residuos sólidos',
        'titulo': 'Residuos sólidos — Producción (Vargas)',
        'linea': 'produccion',
        'sede': 'vargas',
        'icono': 'bx-recycle',
        'tabla': 'vargas_residuos_solidos',
        'id_col': 'residuos_solidos_id',
        'fecha_col': 'fecha',
        'grupos': [
            {'titulo': 'Datos generales', 'campos': [
                ('num_aves_inicial', 'Aves iniciales', 'entero', False),
                ('num_aves_final', 'Aves finales', 'entero', False),
                ('num_empleados', 'Empleados', 'entero', False),
                ('aves_muertas', 'Aves muertas', 'entero', False),
                ('huevo_producido', 'Huevos producidos', 'entero', False),
            ]},
            {'titulo': 'Residuos generados (kg)', 'campos': [
                ('cant_residuos_ordinarios', 'Ordinarios', 'num', False),
                ('cant_residuos_peligrosos', 'Especiales / peligrosos', 'num', False),
                ('cant_residuos_reciclables', 'Reciclables', 'num', False),
                ('cant_residuos_organicos_comedor', 'Orgánicos comedor', 'num', False),
                ('cant_residuos_organicos_clasificadora',
                 'Orgánicos clasificadora', 'num', False),
            ]},
            {'titulo': 'Abono', 'campos': [
                ('venta_abono_kg', 'Venta de abono (kg)', 'num', True),
            ]},
        ],
        'calculos': [
            ('total_residuos_generados', 'Total residuos generados (kg)',
             lambda v: _suma(v, 'cant_residuos_ordinarios', 'cant_residuos_peligrosos',
                             'cant_residuos_reciclables',
                             'cant_residuos_organicos_comedor',
                             'cant_residuos_organicos_clasificadora')),
            ('total_residuos_aprovechados', 'Total residuos aprovechados (kg)',
             lambda v: _suma(v, 'cant_residuos_reciclables',
                             'cant_residuos_organicos_comedor',
                             'cant_residuos_organicos_clasificadora')),
            ('porcentaje_aprovechamiento_residuos', '% aprovechamiento',
             lambda v: _div(v.get('total_residuos_generados'), v.get('total_residuos_aprovechados'), 100)),
            ('ind_residuos_ordinarios', 'Ordinarios por ave',
             lambda v: _div(v.get('cant_residuos_ordinarios'), v.get('num_aves_final'))),
            ('ind_residuos_peligrosos', 'Especiales por ave',
             lambda v: _div(v.get('cant_residuos_peligrosos'), v.get('num_aves_final'))),
            ('ind_residuos_reciclables', 'Reciclables por ave',
             lambda v: _div(v.get('cant_residuos_reciclables'), v.get('num_aves_final'))),
            ('ind_residuos_organicos_comedor', 'Orgánicos por empleado',
             lambda v: _div(v.get('cant_residuos_organicos_comedor'), v.get('num_empleados'))),
            ('ind_abono_generado', 'Abono por ave',
             lambda v: _div(v.get('venta_abono_kg'), v.get('num_aves_inicial'))),
            ('ind_mortalidad', 'Mortalidad (%)',
             lambda v: _div(v.get('aves_muertas'), v.get('num_aves_inicial'), 100)),
            ('kg_mortalidad', 'Kg mortalidad',
             lambda v: round((v.get('aves_muertas') or 0) * 1.8, 6)),
            ('cantidad_residuos_compostados', 'Residuos compostados (kg)',
             lambda v: _suma(v, 'kg_mortalidad', 'cant_residuos_organicos_comedor',
                             'cant_residuos_organicos_clasificadora')),
        ],
        'calculos_visibles': [
            'total_residuos_generados',
            'total_residuos_aprovechados',
            'porcentaje_aprovechamiento_residuos',
            'kg_mortalidad',
            'cantidad_residuos_compostados',
        ],
        'historico': [
            ('num_aves_inicial', 'Aves iniciales', 'entero'),
            ('num_aves_final', 'Aves finales', 'entero'),
            ('num_empleados', 'Empleados', 'entero'),
            ('aves_muertas', 'Aves muertas', 'entero'),
            ('huevo_producido', 'Huevos producidos', 'entero'),
            ('cant_residuos_ordinarios', 'Ordinarios (kg)', 'num4'),
            ('cant_residuos_peligrosos', 'Especiales / peligrosos (kg)', 'num4'),
            ('cant_residuos_reciclables', 'Reciclables (kg)', 'num4'),
            ('cant_residuos_organicos_comedor', 'Orgánicos comedor (kg)', 'num4'),
            ('cant_residuos_organicos_clasificadora',
             'Orgánicos clasificadora (kg)', 'num4'),
            ('venta_abono_kg', 'Venta de abono (kg)', 'num4'),
            ('total_residuos_generados', 'Total residuos generados (kg)', 'num4'),
            ('total_residuos_aprovechados', 'Total residuos aprovechados (kg)', 'num4'),
            ('porcentaje_aprovechamiento_residuos', '% aprovechamiento', 'num4'),
            ('ind_residuos_ordinarios', 'Ordinarios por ave', 'num4'),
            ('ind_residuos_peligrosos', 'Especiales por ave', 'num4'),
            ('ind_residuos_reciclables', 'Reciclables por ave', 'num4'),
            ('ind_residuos_organicos_comedor', 'Orgánicos por empleado', 'num4'),
            ('ind_abono_generado', 'Abono por ave', 'num4'),
            ('ind_mortalidad', 'Mortalidad (%)', 'num4'),
            ('kg_mortalidad', 'Kg mortalidad', 'num4'),
            ('cantidad_residuos_compostados', 'Residuos compostados (kg)', 'num4'),
        ],
    },
    'residuos-levante': {
        'nombre': 'Residuos sólidos',
        'titulo': 'Residuos sólidos — Levante (Lourdes)',
        'linea': 'levante',
        'sede': 'lourdes',
        'icono': 'bx-recycle',
        'tabla': 'lourdes_residuos_solidos',
        'id_col': 'lourdes_residuos_id',
        'fecha_col': 'fecha',
        'grupos': [
            {'titulo': 'Datos generales', 'campos': [
                ('num_aves_inicial', 'Aves iniciales', 'entero', False),
                ('num_aves_final', 'Aves finales', 'entero', False),
                ('num_empleados', 'Empleados', 'entero', False),
                ('aves_muertas', 'Aves muertas', 'num', False),
            ]},
            {'titulo': 'Residuos generados (kg)', 'campos': [
                ('cant_residuos_ordinarios', 'Ordinarios', 'num', False),
                ('cant_residuos_peligrosos', 'Especiales / peligrosos', 'num', False),
                ('cant_residuos_reciclables', 'Reciclables', 'num', False),
                ('cant_residuos_organicos_comedor', 'Orgánicos comedor', 'num', False),
            ]},
            {'titulo': 'Certificado', 'campos': [
                ('certificado_emitido', 'Certificado emitido', 'texto', False),
            ]},
        ],
        'calculos': [
            ('total_residuos_generados', 'Total residuos generados (kg)',
             lambda v: _suma(v, 'cant_residuos_ordinarios', 'cant_residuos_peligrosos',
                             'cant_residuos_reciclables',
                             'cant_residuos_organicos_comedor')),
            ('total_residuos_aprovechados', 'Total residuos aprovechados (kg)',
             lambda v: _suma(v, 'cant_residuos_reciclables',
                             'cant_residuos_organicos_comedor')),
            ('porcentaje_aprovechamiento_residuos', '% aprovechamiento',
             lambda v: _div(v.get('total_residuos_generados'), v.get('total_residuos_aprovechados'), 100)),
            ('ind_residuos_ordinarios', 'Ordinarios por ave',
             lambda v: _div(v.get('cant_residuos_ordinarios'), v.get('num_aves_final'))),
            ('ind_residuos_peligrosos', 'Especiales por ave',
             lambda v: _div(v.get('cant_residuos_peligrosos'), v.get('num_aves_final'))),
            ('ind_residuos_reciclables', 'Reciclables por ave',
             lambda v: _div(v.get('cant_residuos_reciclables'), v.get('num_aves_final'))),
            ('ind_mortalidad', 'Mortalidad (%)',
             lambda v: _div(v.get('aves_muertas'), v.get('num_aves_inicial'), 100)),
            ('kg_mortalidad', 'Kg mortalidad',
             lambda v: round((v.get('aves_muertas') or 0) * 0.8, 6)),
            ('cantidad_residuos_compostados', 'Residuos compostados (kg)',
             lambda v: _suma(v, 'kg_mortalidad', 'cant_residuos_organicos_comedor')),
        ],
        'calculos_visibles': [
            'total_residuos_generados',
            'total_residuos_aprovechados',
            'porcentaje_aprovechamiento_residuos',
            'kg_mortalidad',
            'cantidad_residuos_compostados',
        ],
        'historico': [
            ('num_aves_inicial', 'Aves iniciales', 'entero'),
            ('num_aves_final', 'Aves finales', 'entero'),
            ('num_empleados', 'Empleados', 'entero'),
            ('aves_muertas', 'Aves muertas', 'num4'),
            ('cant_residuos_ordinarios', 'Ordinarios (kg)', 'num4'),
            ('cant_residuos_peligrosos', 'Especiales / peligrosos (kg)', 'num4'),
            ('cant_residuos_reciclables', 'Reciclables (kg)', 'num4'),
            ('cant_residuos_organicos_comedor', 'Orgánicos comedor (kg)', 'num4'),
            ('certificado_emitido', 'Certificado emitido', 'texto'),
            ('total_residuos_generados', 'Total residuos generados (kg)', 'num4'),
            ('total_residuos_aprovechados', 'Total residuos aprovechados (kg)', 'num4'),
            ('porcentaje_aprovechamiento_residuos', '% aprovechamiento', 'num4'),
            ('ind_residuos_ordinarios', 'Ordinarios por ave', 'num4'),
            ('ind_residuos_peligrosos', 'Especiales por ave', 'num4'),
            ('ind_residuos_reciclables', 'Reciclables por ave', 'num4'),
            ('ind_mortalidad', 'Mortalidad (%)', 'num4'),
            ('kg_mortalidad', 'Kg mortalidad', 'num4'),
            ('cantidad_residuos_compostados', 'Residuos compostados (kg)', 'num4'),
        ],
    },
    'combustible-produccion': {
        'nombre': 'Consumo de combustible',
        'titulo': 'Consumo de combustible — Producción (Vargas)',
        'linea': 'produccion',
        'sede': 'vargas',
        'icono': 'bx-gas-pump',
        'tabla': 'vargas_consumo_combustible',
        'id_col': 'consu_combustible_id',
        'fecha_col': 'fecha_registro',
        'grupos': [
            {'titulo': 'Energía', 'campos': [
                ('consu_energia_epm_kw', 'Consumo energía EPM (kWh)', 'num', True),
            ]},
            {'titulo': 'Gasolina', 'campos': [
                ('consumo_en_galon_gasolina', 'Gasto en gasolina ($)', 'num', False),
                ('valor_actual_de_la_gasolina', 'Precio galón gasolina ($)', 'num', False),
            ]},
            {'titulo': 'ACPM', 'campos': [
                ('consumo_en_galon_acpm', 'Gasto en ACPM ($)', 'num', False),
                ('valor_actual_del_acpm', 'Precio galón ACPM ($)', 'num', False),
            ]},
        ],
        'calculos': [
            ('galones_consumidos_en_gasolina', 'Galones gasolina',
             lambda v: _div(v.get('consumo_en_galon_gasolina'),
                            v.get('valor_actual_de_la_gasolina'))),
            ('galones_consumidos_acpm', 'Galones ACPM',
             lambda v: _div(v.get('consumo_en_galon_acpm'),
                            v.get('valor_actual_del_acpm'))),
            ('consu_acpm_kw', 'Consumo ACPM (kW)',
             lambda v: (round(v['galones_consumidos_acpm'] * 40.7, 6)
                        if v.get('galones_consumidos_acpm') is not None else None)),
            ('consu_gasolina_kw', 'Consumo gasolina (kW)',
             lambda v: (round(v['galones_consumidos_en_gasolina'] * 33.6, 6)
                        if v.get('galones_consumidos_en_gasolina') is not None else None)),
        ],
        'calculos_visibles': [
            'galones_consumidos_en_gasolina',
            'galones_consumidos_acpm',
            'consu_acpm_kw',
            'consu_gasolina_kw',
        ],
        'historico': [
            ('galones_consumidos_en_gasolina', 'Galones gasolina', 'num4'),
            ('galones_consumidos_acpm', 'Galones ACPM', 'num4'),
            ('consu_gasolina_kw', 'Gasolina (kW)', 'num4'),
            ('consu_acpm_kw', 'ACPM (kW)', 'num4'),
            ('consu_energia_epm_kw', 'Energía EPM (kWh)', 'num4'),
            ('consumo_en_galon_gasolina', 'Gasto en gasolina ($)', 'num4'),
            ('valor_actual_de_la_gasolina', 'Precio galón gasolina ($)', 'num4'),
            ('consumo_en_galon_acpm', 'Gasto en ACPM ($)', 'num4'),
            ('valor_actual_del_acpm', 'Precio galón ACPM ($)', 'num4'),
        ],
    },
    'agua-insitu-produccion': {
        'nombre': 'Mediciones in situ de agua',
        'titulo': 'Mediciones in situ — Producción (Vargas)',
        'linea': 'produccion',
        'sede': 'vargas',
        'icono': 'bx-water',
        'tabla': 'vargas_mediciones_in_situ_agua',
        'id_col': 'mediciones_in_situ_agua_id',
        'fecha_col': 'fecha_registro',
        'grupos': [
            {'titulo': 'Planta (PTAP)', 'campos': [
                ('ph_ptap_am', 'pH PTAP (AM)', 'num', False),
                ('cloro_ptap_inicial', 'Cloro PTAP inicial', 'num', True),
                ('cloro_intermedio', 'Cloro intermedio', 'num', False),
                ('cloro_galpon_final', 'Cloro galpón final', 'num', False),
                ('hierro_ptap', 'Hierro PTAP', 'num', False),
            ]},
            {'titulo': 'Galpón inicial', 'campos': [
                ('galpon_inicial', 'Galpón inicial', 'galpon', True),
                ('hora_inicial_am', 'Hora inicial AM', 'hora', False),
                ('toma_1_ph_galpon_inicial_am', 'Toma 1 pH (AM)', 'num', False),
                ('toma_2_ph_galpon_inicial_am', 'Toma 2 pH (AM)', 'num', False),
                ('hora_inicial_pm', 'Hora inicial PM', 'hora', False),
                ('toma_1_ph_galpon_inicial_pm', 'Toma 1 pH (PM)', 'num', False),
                ('toma_2_ph_galpon_inicial_pm', 'Toma 2 pH (PM)', 'num', False),
            ]},
            {'titulo': 'Galpón intermedio', 'campos': [
                ('galpon_intermedio', 'Galpón intermedio', 'galpon', True),
                ('hora_medio_am', 'Hora medio AM', 'hora', False),
                ('toma_1_ph_galpon_medio_am', 'Toma 1 pH (AM)', 'num', False),
                ('toma_2_ph_galpon_medio_am', 'Toma 2 pH (AM)', 'num', False),
                ('hora_medio_pm', 'Hora medio PM', 'hora', False),
                ('toma_1_ph_galpon_medio_pm', 'Toma 1 pH (PM)', 'num', False),
                ('toma_2_ph_galpon_inicial_pm_1', 'Toma 2 pH (PM)', 'num', False),
            ]},
            {'titulo': 'Galpón final', 'campos': [
                ('galpon_final', 'Galpón final', 'galpon', True),
                ('hora_final_am', 'Hora final AM', 'hora', False),
                ('toma_1_ph_galpon_final_am', 'Toma 1 pH (AM)', 'num', False),
                ('toma_2_ph_galpon_final_am', 'Toma 2 pH (AM)', 'num', False),
                ('hora_final_pm', 'Hora final PM', 'hora', False),
                ('toma_1_ph_galpon_final_pm', 'Toma 1 pH (PM)', 'num', False),
                ('toma_2_ph_galpon_final_pm', 'Toma 2 pH (PM)', 'num', False),
            ]},
        ],
        'calculos': [
            ('promedio_inicial_am', 'Promedio inicial AM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_inicial_am',
                                 'toma_2_ph_galpon_inicial_am')),
            ('promedio_inicial_pm', 'Promedio inicial PM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_inicial_pm',
                                 'toma_2_ph_galpon_inicial_pm')),
            ('promedio_medio_am', 'Promedio medio AM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_medio_am',
                                 'toma_2_ph_galpon_medio_am')),
            ('promedio_medio_pm', 'Promedio medio PM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_medio_pm',
                                 'toma_2_ph_galpon_inicial_pm_1')),
            ('promedio_final_am', 'Promedio final AM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_final_am',
                                 'toma_2_ph_galpon_final_am')),
            ('promedio_final_pm', 'Promedio final PM',
             lambda v: _promedio(v, 'toma_1_ph_galpon_final_pm',
                                 'toma_2_ph_galpon_final_pm')),
        ],
        'historico': [
            ('ph_ptap_am', 'pH PTAP (AM)', 'num4'),
            ('cloro_ptap_inicial', 'Cloro PTAP inicial', 'num4'),
            ('cloro_intermedio', 'Cloro intermedio', 'num4'),
            ('cloro_galpon_final', 'Cloro galpón final', 'num4'),
            ('hierro_ptap', 'Hierro PTAP', 'num4'),
            ('galpon_inicial', 'Galpón inicial', 'galpon'),
            ('hora_inicial_am', 'Hora inicial AM', 'hora'),
            ('toma_1_ph_galpon_inicial_am', 'Toma 1 pH inicial AM', 'num4'),
            ('toma_2_ph_galpon_inicial_am', 'Toma 2 pH inicial AM', 'num4'),
            ('promedio_inicial_am', 'Prom. pH inicial AM', 'num4'),
            ('hora_inicial_pm', 'Hora inicial PM', 'hora'),
            ('toma_1_ph_galpon_inicial_pm', 'Toma 1 pH inicial PM', 'num4'),
            ('toma_2_ph_galpon_inicial_pm', 'Toma 2 pH inicial PM', 'num4'),
            ('promedio_inicial_pm', 'Prom. pH inicial PM', 'num4'),
            ('galpon_intermedio', 'Galpón intermedio', 'galpon'),
            ('hora_medio_am', 'Hora medio AM', 'hora'),
            ('toma_1_ph_galpon_medio_am', 'Toma 1 pH medio AM', 'num4'),
            ('toma_2_ph_galpon_medio_am', 'Toma 2 pH medio AM', 'num4'),
            ('promedio_medio_am', 'Prom. pH medio AM', 'num4'),
            ('hora_medio_pm', 'Hora medio PM', 'hora'),
            ('toma_1_ph_galpon_medio_pm', 'Toma 1 pH medio PM', 'num4'),
            ('toma_2_ph_galpon_inicial_pm_1', 'Toma 2 pH medio PM', 'num4'),
            ('promedio_medio_pm', 'Prom. pH medio PM', 'num4'),
            ('galpon_final', 'Galpón final', 'galpon'),
            ('hora_final_am', 'Hora final AM', 'hora'),
            ('toma_1_ph_galpon_final_am', 'Toma 1 pH final AM', 'num4'),
            ('toma_2_ph_galpon_final_am', 'Toma 2 pH final AM', 'num4'),
            ('promedio_final_am', 'Prom. pH final AM', 'num4'),
            ('hora_final_pm', 'Hora final PM', 'hora'),
            ('toma_1_ph_galpon_final_pm', 'Toma 1 pH final PM', 'num4'),
            ('toma_2_ph_galpon_final_pm', 'Toma 2 pH final PM', 'num4'),
            ('promedio_final_pm', 'Prom. pH final PM', 'num4'),
        ],
    },
    'agua-insitu-levante': {
        'nombre': 'Mediciones in situ de agua',
        'titulo': 'Mediciones in situ — Levante (Lourdes)',
        'linea': 'levante',
        'sede': 'lourdes',
        'icono': 'bx-water',
        'tabla': 'lourdes_mediciones_in_situ_agua',
        'id_col': 'lourdes_mediciones_in_situ_agua_id',
        'fecha_col': 'fecha_registro',
        'grupos': [
            {'titulo': 'Planta (PTAP)', 'campos': [
                ('ph_ptap_am', 'pH PTAP (AM)', 'num', False),
                ('cloro_ptap_inicial', 'Cloro PTAP inicial', 'num', True),
                ('hora_de_la_toma', 'Hora de la toma', 'hora', False),
            ]},
            {'titulo': 'Galpones — inicial', 'campos': [
                ('toma_1_ph_galpon_inicial', 'Toma 1 pH', 'num', False),
                ('toma_1_cloro_galpon_inicial', 'Toma 1 cloro', 'num', False),
                ('toma_2_ph_galpon_inicial', 'Toma 2 pH', 'num', False),
                ('toma_2_cloro_galpon_inicial', 'Toma 2 cloro', 'num', False),
            ]},
            {'titulo': 'Galpones — final', 'campos': [
                ('toma_1_ph_galpon_final', 'Toma 1 pH', 'num', False),
                ('toma_1_cloro_galpon_final', 'Toma 1 cloro', 'num', False),
                ('toma_2_ph_galpon_final', 'Toma 2 pH', 'num', False),
                ('toma_2_cloro_galpon_final', 'Toma 2 cloro', 'num', False),
            ]},
            {'titulo': 'Insumos', 'campos': [
                ('cal_hidratada_gr', 'Cal hidratada (gr)', 'num', False),
                ('sulfato_de_aluminio_gr', 'Sulfato de aluminio (gr)', 'num', False),
            ]},
        ],
        'calculos': [
            ('promedio_toma_final_ph', 'Promedio pH final',
             lambda v: _promedio(v, 'toma_1_ph_galpon_final',
                                 'toma_2_ph_galpon_final')),
            ('promedio_cloro_inicial', 'Promedio cloro inicial',
             lambda v: _promedio(v, 'toma_1_cloro_galpon_inicial',
                                 'toma_2_cloro_galpon_inicial')),
            ('promedio_cloro_final', 'Promedio cloro final',
             lambda v: _promedio(v, 'toma_1_cloro_galpon_final',
                                 'toma_2_cloro_galpon_final')),
            ('promedio_cloro_total', 'Promedio cloro total',
             lambda v: _promedio(v, 'toma_1_cloro_galpon_inicial',
                                 'toma_2_cloro_galpon_inicial',
                                 'toma_1_cloro_galpon_final',
                                 'toma_2_cloro_galpon_final')),
        ],
        'historico': [
            ('ph_ptap_am', 'pH PTAP', 'num4'),
            ('cloro_ptap_inicial', 'Cloro PTAP inicial', 'num4'),
            ('hora_de_la_toma', 'Hora de la toma', 'hora'),
            ('toma_1_ph_galpon_inicial', 'Toma 1 pH inicial', 'num4'),
            ('toma_1_cloro_galpon_inicial', 'Toma 1 cloro inicial', 'num4'),
            ('toma_2_ph_galpon_inicial', 'Toma 2 pH inicial', 'num4'),
            ('toma_2_cloro_galpon_inicial', 'Toma 2 cloro inicial', 'num4'),
            ('promedio_cloro_inicial', 'Prom. cloro inicial', 'num4'),
            ('toma_1_ph_galpon_final', 'Toma 1 pH final', 'num4'),
            ('toma_1_cloro_galpon_final', 'Toma 1 cloro final', 'num4'),
            ('toma_2_ph_galpon_final', 'Toma 2 pH final', 'num4'),
            ('toma_2_cloro_galpon_final', 'Toma 2 cloro final', 'num4'),
            ('promedio_toma_final_ph', 'Prom. pH final', 'num4'),
            ('promedio_cloro_final', 'Prom. cloro final', 'num4'),
            ('promedio_cloro_total', 'Prom. cloro total', 'num4'),
            ('cal_hidratada_gr', 'Cal hidratada (gr)', 'num4'),
            ('sulfato_de_aluminio_gr', 'Sulfato de aluminio (gr)', 'num4'),
        ],
    },
    'pollinaza-traz-levante': {
        'nombre': 'Trazabilidad de pollinaza',
        'titulo': 'Trazabilidad de pollinaza — Levante (Lourdes)',
        'linea': 'levante',
        'sede': 'lourdes',
        'icono': 'bx-line-chart',
        'tabla': 'lourdes_parametros_pollinaza',
        'id_col': 'lourdes_para_pollinaza_id',
        'fecha_col': 'fecha',
        'grupos': [
            {'titulo': 'Toma AM', 'campos': [
                ('hora_inicial_am', 'Hora inicial AM', 'hora', False),
                ('toma_1_temp_am_galpon_1', 'Galpón 1 — toma 1 (°C)', 'num', False),
                ('toma_2_temp_am_galpon_1', 'Galpón 1 — toma 2 (°C)', 'num', True),
                ('toma_1_temp_am_galpon_2', 'Galpón 2 — toma 1 (°C)', 'num', False),
                ('toma_2_temp_am_galpon_2', 'Galpón 2 — toma 2 (°C)', 'num', True),
                ('porcentaje_humedad_estacion_inicial', '% humedad inicial', 'num', False),
            ]},
            {'titulo': 'Toma PM', 'campos': [
                ('hora_final', 'Hora final', 'hora', False),
                ('toma_1_temp_pm_galpon_1', 'Galpón 1 — toma 1 (°C)', 'num', True),
                ('toma_2_temp_pm_galpon_1', 'Galpón 1 — toma 2 (°C)', 'num', False),
                ('toma_1_temp_pm_galpon_2', 'Galpón 2 — toma 1 (°C)', 'num', True),
                ('toma_2_temp_pm_galpon_2', 'Galpón 2 — toma 2 (°C)', 'num', False),
                ('porcentaje_humedad_estacion_final', '% humedad final', 'num', False),
            ]},
            {'titulo': 'Salida', 'campos': [
                ('salida_bultos', 'Salida (bultos)', 'num', False),
            ]},
        ],
        'calculos': [],
        'historico': [
            ('hora_inicial_am', 'Hora inicial AM', 'hora'),
            ('toma_1_temp_am_galpon_1', 'Galpón 1 — toma 1 AM (°C)', 'num4'),
            ('toma_2_temp_am_galpon_1', 'Galpón 1 — toma 2 AM (°C)', 'num4'),
            ('toma_1_temp_am_galpon_2', 'Galpón 2 — toma 1 AM (°C)', 'num4'),
            ('toma_2_temp_am_galpon_2', 'Galpón 2 — toma 2 AM (°C)', 'num4'),
            ('porcentaje_humedad_estacion_inicial', '% humedad inicial', 'num4'),
            ('hora_final', 'Hora final PM', 'hora'),
            ('toma_1_temp_pm_galpon_1', 'Galpón 1 — toma 1 PM (°C)', 'num4'),
            ('toma_2_temp_pm_galpon_1', 'Galpón 1 — toma 2 PM (°C)', 'num4'),
            ('toma_1_temp_pm_galpon_2', 'Galpón 2 — toma 1 PM (°C)', 'num4'),
            ('toma_2_temp_pm_galpon_2', 'Galpón 2 — toma 2 PM (°C)', 'num4'),
            ('porcentaje_humedad_estacion_final', '% humedad final', 'num4'),
            ('salida_bultos', 'Salida (bultos)', 'num4'),
        ],
    },
    'combustible-levante': {
        'nombre': 'Consumo de combustible (GLP)',
        'titulo': 'Consumo de combustible — Levante (Lourdes)',
        'linea': 'levante',
        'sede': 'lourdes',
        'icono': 'bx-gas-pump',
        'tabla': 'lourdes_consu_combustible',
        'id_col': 'lourdes_combustible_id',
        'fecha_col': 'fecha',
        'grupos': [
            {'titulo': 'Tanque 1', 'campos': [
                ('lectura_contador_glp_tanque_1', 'Lectura contador GLP', 'num', False),
                ('agregar_recargo_tanque_1', 'Recargo del tanque', 'num', False),
            ]},
            {'titulo': 'Tanque 2', 'campos': [
                ('lectura_contador_glp_tanque_2', 'Lectura contador GLP', 'num', False),
                ('agregar_recargo_tanque_2', 'Recargo del tanque', 'num', False),
            ]},
            {'titulo': 'Energía', 'campos': [
                ('consu_energia_epm_kw', 'Consumo energía EPM (kWh)', 'num', False),
            ]},
            {'titulo': 'Mantenimiento', 'campos': [
                ('cambio_de_valvulas', 'Cambio de válvulas', 'texto', False),
                ('prueba_quinquenal', 'Prueba quinquenal', 'texto', False),
                ('retiro_de_sedimento', 'Retiro de sedimento', 'texto', False),
                ('limpieza', 'Limpieza', 'texto', False),
                ('tipo_mantenimiento', 'Tipo de mantenimiento', 'texto', False),
            ]},
        ],
        'calculos': [
            ('consu_glp_kw', 'Consumo GLP (kW)',
             lambda v: (round(v['consumo_glp_total'] * 26.79, 2)
                        if v.get('consumo_glp_total') is not None else None)),
        ],
        'preparar': _preparar_glp,
        'historico': [
            ('lectura_contador_glp_tanque_1', 'Lectura tanque 1', 'num4'),
            ('agregar_recargo_tanque_1', 'Recargo tanque 1', 'num4'),
            ('lectura_contador_glp_tanque_2', 'Lectura tanque 2', 'num4'),
            ('agregar_recargo_tanque_2', 'Recargo tanque 2', 'num4'),
            ('consu_glp_kw', 'Consumo GLP (kW)', 'num4'),
            ('consu_energia_epm_kw', 'Energía EPM (kWh)', 'num4'),
            ('cambio_de_valvulas', 'Cambio de válvulas', 'texto'),
            ('prueba_quinquenal', 'Prueba quinquenal', 'texto'),
            ('retiro_de_sedimento', 'Retiro de sedimento', 'texto'),
            ('limpieza', 'Limpieza', 'texto'),
            ('tipo_mantenimiento', 'Tipo de mantenimiento', 'texto'),
        ],
    },
    'gallinaza-produccion': {
        'nombre': 'Parámetros de gallinaza',
        'titulo': 'Parámetros de gallinaza — Producción (Vargas)',
        'linea': 'produccion',
        'sede': 'vargas',
        'icono': 'bx-leaf',
        'tabla': 'vargas_parametros_gallinaza',
        'id_col': 'parametros_gallinaza_id',
        'fecha_col': 'fecha_registro',
        'grupos': [
            {'titulo': 'Datos generales', 'campos': [
                ('mes', 'Mes', 'texto', False),
            ]},
            {'titulo': 'Estación inicial', 'campos': [
                ('temperatura_estacion_inicial', 'Temperatura estación inicial (°C)', 'num', False),
                ('peso_inicial_estacion_inicial', 'Peso inicial estación inicial (kg)', 'num', False),
                ('peso_final_estacion_inicial', 'Peso final estación inicial (kg)', 'num', False),
                ('foto_estacion_inicial', 'Foto estación inicial', 'foto', False),
            ]},
            {'titulo': 'Estación final', 'campos': [
                ('temperatura_estacion_final', 'Temperatura estación final (°C)', 'num', False),
                ('peso_inicial_estacion_final', 'Peso inicial estación final (kg)', 'num', False),
                ('peso_final_estacion_final', 'Peso final estación final (kg)', 'num', False),
                ('foto_estacion_final', 'Foto estación final', 'foto', False),
            ]},
            {'titulo': 'Calidad del aire', 'campos': [
                ('nh3_ppm', 'NH3 (ppm)', 'num', False),
                ('ppm_permisible', 'PPM permisible', 'num', False),
                ('temperatura_c', 'Temperatura (°C)', 'num', False),
                ('humedad', 'Humedad (%)', 'num', False),
            ]},
            {'titulo': 'Promedios de exposición', 'campos': [
                ('promedio_exp_mensual', 'Promedio mensual', 'num', False),
                ('promedio_exp_semanal', 'Promedio semanal', 'num', False),
            ]},
        ],
        'calculos': [
            ('humedad_gallinaza_estacion_inicial', 'Humedad estación inicial (%)',
             lambda v: (_div(v.get('peso_inicial_estacion_inicial') - v['peso_final_estacion_inicial'],
                              v.get('peso_inicial_estacion_inicial'), 100)
                        if v.get('peso_final_estacion_inicial') is not None
                        and v.get('peso_inicial_estacion_inicial') else None)),
            ('humedad_gallinaza_estacion_final', 'Humedad estación final (%)',
             lambda v: (_div(v.get('peso_inicial_estacion_final') - v['peso_final_estacion_final'],
                              v.get('peso_inicial_estacion_final'), 100)
                        if v.get('peso_final_estacion_final') is not None
                        and v.get('peso_inicial_estacion_final') else None)),
        ],
        'calculos_visibles': [
            'humedad_gallinaza_estacion_inicial',
            'humedad_gallinaza_estacion_final',
        ],
        'historico': [
            ('mes', 'Mes', 'texto'),
            ('temperatura_estacion_inicial', 'Temperatura estación inicial (°C)', 'num4'),
            ('peso_inicial_estacion_inicial', 'Peso inicial estación inicial (kg)', 'num4'),
            ('peso_final_estacion_inicial', 'Peso final estación inicial (kg)', 'num4'),
            ('humedad_gallinaza_estacion_inicial', 'Humedad estación inicial (%)', 'num4'),
            ('foto_estacion_inicial', 'Foto estación inicial', 'texto'),
            ('temperatura_estacion_final', 'Temperatura estación final (°C)', 'num4'),
            ('peso_inicial_estacion_final', 'Peso inicial estación final (kg)', 'num4'),
            ('peso_final_estacion_final', 'Peso final estación final (kg)', 'num4'),
            ('humedad_gallinaza_estacion_final', 'Humedad estación final (%)', 'num4'),
            ('foto_estacion_final', 'Foto estación final', 'texto'),
            ('nh3_ppm', 'NH3 (ppm)', 'num4'),
            ('ppm_permisible', 'PPM permisible', 'num4'),
            ('temperatura_c', 'Temperatura (°C)', 'num4'),
            ('humedad', 'Humedad (%)', 'num4'),
            ('promedio_exp_mensual', 'Promedio mensual', 'num4'),
            ('promedio_exp_semanal', 'Promedio semanal', 'num4'),
        ],
    },
}

# Formularios de laboratorio (análisis de agua, residuales, abono y pollinaza).
MODULOS.update(MODULOS_LAB)

# La especificación de AppSheet repite algunas columnas con nombres distintos;
# se conserva la primera aparición para no duplicar columnas al guardar.
for _conf in MODULOS.values():
    _vistos = set()
    for _grupo in _conf['grupos']:
        _nuevos = []
        for _c, _e, _t, _r in _grupo['campos']:
            if _c in _vistos:
                continue
            _vistos.add(_c)
            _nuevos.append((_c, _e, _t, _r))
        _grupo['campos'] = _nuevos
    _conf['grupos'] = [_g for _g in _conf['grupos'] if _g['campos']]
    _vistos_hist = set()
    _conf['historico'] = [
        (_c, _t, _tipo) for _c, _t, _tipo in _conf['historico']
        if not (_c in _vistos_hist or _vistos_hist.add(_c))
    ]

# Laboratorio de agua: se diligencia por componentes (parámetro + símbolo/valor).
# Todos los campos "nombre + valor numérico" se mueven a componentes y el
# formulario solo muestra los que el usuario decide reportar.
def _titulo_parametro(etiqueta):
    texto = (etiqueta or '').strip()
    texto = re.sub(r'(?i)\s*-?\s*valor\s+n[uú]?m[eé]rico\s*$', '', texto)
    texto = re.sub(r'(?i)\s*-?\s*n[uú]?m[eé]rico\s*$', '', texto)
    texto = re.sub(r'(?i)\s*simbolo\s*<>\s*$', '', texto)
    return texto.replace('_', ' ').strip(' -:')


def _capitalizar(texto):
    texto = (texto or '').strip()
    if not texto:
        return texto
    return texto[:1].upper() + texto[1:]


def _titulo_componente(col, titulo):
    if col in ('ph', 'ph_ptap'):
        return 'pH'
    return _capitalizar(titulo)


def _reorganizar_lab(conf, generales_cols=None, etiquetas=None,
                     numericos=('ph', 'temperatura'), normalizar_componentes=False,
                     pares_extra=None):
    """Deja solo los datos generales fijos y mueve cada parámetro a componentes.

    generales_cols: columnas que se quedan fijas arriba (además de la fecha).
    etiquetas: títulos propios para las columnas generales.
    numericos: columnas generales que se fuerzan a tipo numérico.
    normalizar_componentes: títulos y etiquetas limpias por componente.
    """
    if generales_cols is None:
        generales_cols = ('fecha_informe', 'tipo_agua', 'ph', 'temperatura')
    info = {}
    orden = []
    for grupo in conf['grupos']:
        for col, etiqueta, tipo, requerido in grupo['campos']:
            if col in info or col.startswith('indicador_'):
                continue
            if col in ('fecha_registro', 'firma', 'observacion'):
                continue
            if col == 'fecha_toma' and col not in generales_cols:
                continue
            info[col] = (etiqueta, tipo, requerido)
            orden.append(col)

    generales = []
    for col in generales_cols:
        if col in info:
            etiqueta, tipo, requerido = info[col]
            if col == 'tipo_agua':
                tipo = 'opciones'
            elif col in numericos:
                tipo = 'num'
            if etiquetas and col in etiquetas:
                etiqueta = etiquetas[col]
            elif col == 'ph':
                etiqueta = 'pH'
            elif col == 'temperatura':
                etiqueta = 'Temperatura (°C)'
            generales.append((col, etiqueta, tipo, requerido))

    # Cada símbolo se empareja con su valor numérico, sin importar en qué
    # grupo haya quedado al generar la configuración.
    pares = {}
    for col in orden:
        if col.endswith('_simbolo'):
            base = col[:-len('_simbolo')]
        elif col.startswith('simbolo_'):
            base = col[len('simbolo_'):]
        else:
            continue
        for cand in (base + '_valor_numerico', base + '_numerico',
                     base + '_valor_n_merico'):
            if cand in info:
                pares[col] = cand
                break

    # Emparejamientos explícitos (columnas cuyo nombre no sigue el patrón).
    for _simb, _num in (pares_extra or {}).items():
        if _simb in info and _num in info:
            pares[_simb] = _num

    componentes = []
    usados = set(c for c, _, _, _ in generales)
    for col in orden:
        if col in usados:
            continue
        if col in pares:
            num = pares[col]
            if num in usados:
                continue
            titulo = _titulo_parametro(info[num][0]) or _titulo_parametro(info[col][0])
            if normalizar_componentes:
                titulo = _titulo_componente(num, titulo)
                et_simbolo = titulo
                et_valor = titulo + ' valor numérico'
            else:
                et_simbolo = info[col][0]
                et_valor = info[num][0]
            componentes.append({
                'titulo': titulo,
                'campos': [
                    (col, et_simbolo, 'simbolo', False),
                    (num, et_valor, 'num', False),
                ],
            })
            usados.update((col, num))
            continue

        if col in pares.values():
            continue

        etiqueta, tipo, _requerido = info[col]
        if tipo in ('presencia', 'positivo_negativo'):
            titulo = _titulo_componente(col, _titulo_parametro(etiqueta) or col)
            componentes.append({
                'titulo': titulo,
                'campos': [(col, titulo, tipo, False)],
            })
            usados.add(col)
            continue
        if tipo == 'texto' and normalizar_componentes:
            titulo = _titulo_componente(col, _titulo_parametro(etiqueta) or col.replace('_', ' '))
            componentes.append({
                'titulo': titulo,
                'campos': [(col, titulo, 'texto', False)],
            })
            usados.add(col)
            continue
        if 'numerico' not in col and 'n_merico' not in col:
            if not (normalizar_componentes and tipo in ('num', 'entero')):
                continue
        titulo = _titulo_parametro(etiqueta) or col.replace('_', ' ').title()
        if normalizar_componentes:
            titulo = _titulo_componente(col, titulo)
            etiqueta = titulo
        componentes.append({
            'titulo': titulo,
            'campos': [(col, etiqueta, 'num', False)],
        })
        usados.add(col)

    conf['grupos'] = [{'titulo': 'Datos generales', 'campos': generales}] + componentes
    conf['componentes'] = True


for _clave in ('agua-lab-produccion', 'agua-lab-levante'):
    _conf = MODULOS.get(_clave)
    if _conf:
        _reorganizar_lab(_conf)

# Agua residual: mismo tratamiento que el laboratorio de agua (parámetro +
# símbolo <> dentro de componentes, dejando fijos solo los datos generales).
_ETIQUETAS_RESIDUAL = {
    'fecha_toma': 'Fecha toma',
    'fecha_informe': 'Fecha informe',
    'resultado_fecha_laboratorio': 'Resultado fecha laboratorio',
    'fecha_resultado_lab': 'Resultado fecha laboratorio',
    'caudal': 'Caudal',
}

for _clave in ('agua-residual-produccion', 'agua-residual-levante'):
    _conf = MODULOS.get(_clave)
    if _conf:
        _reorganizar_lab(
            _conf,
            generales_cols=('fecha_toma', 'fecha_informe',
                            'resultado_fecha_laboratorio',
                            'fecha_resultado_lab', 'caudal',
                            'ph', 'temperatura'),
            etiquetas=_ETIQUETAS_RESIDUAL,
            numericos=('ph', 'temperatura', 'caudal'),
            normalizar_componentes=True,
        )

# Abono (laboratorio): componentes con el mismo buscador. Solo los parámetros
# que en AppSheet tienen símbolo (<, >) lo muestran (coliformes, E. coli y
# hongo fitopatógeno); el resto queda solo con valor numérico.
_abono = MODULOS.get('abono-lab-produccion')
if _abono:
    _campos_abono = {c for _g in _abono['grupos'] for c, _e, _t, _r in _g['campos']}
    for _extra in (('coliformes_fecales', 'Coliformes fecales', 'num', False),
                   ('hongo_fitopatogeno', 'Hongo fitopatógeno', 'num', False)):
        if _extra[0] not in _campos_abono:
            _abono['grupos'][0]['campos'].append(_extra)
    _grupo_abono = _abono['grupos'][0]['campos']
    for _i, (_c, _e, _t, _r) in enumerate(_grupo_abono):
        if _c == 'nematodos':
            _grupo_abono[_i] = (_c, _e, 'presencia', _r)
    _reorganizar_lab(
        _abono,
        generales_cols=('fecha_informe',),
        etiquetas={'fecha_informe': 'Fecha del informe'},
        numericos=(),
        normalizar_componentes=True,
        pares_extra={
            'coliformes_simbolo': 'coliformes_totales',
            'coliformes_fecales_simbolo': 'coliformes_fecales',
            'e_coli_simbolo': 'e_coli',
            'hongo_fitopatogeno_simbolo': 'hongo_fitopatogeno',
        },
    )


def modulo(clave):
    """Devuelve la definición de un módulo o None."""
    return MODULOS.get((clave or '').strip().lower())


def _campos(conf):
    for grupo in conf['grupos']:
        for campo in grupo['campos']:
            # La firma y la observación se manejan aparte en el formulario.
            if campo[0] in ('observacion', 'firma'):
                continue
            yield campo


def _convertir(valor, tipo):
    if tipo == 'entero':
        return _entero(valor)
    if tipo == 'num':
        return _num(valor)
    if tipo in ('texto', 'hora', 'fecha', 'simbolo', 'opciones', 'galpon',
                'positivo_negativo', 'foto'):
        texto = ('' if valor is None else str(valor)).strip()
        return texto or None
    return valor


def _columnas_lectura(conf):
    """Columnas de entrada + calculadas + firma y observación."""
    columnas = [c for c, _, _, _ in _campos(conf)]
    columnas += [c for c, _, _ in conf['calculos']]
    return columnas


def _valores_calculados(conf, valores):
    """Completa el diccionario con los campos calculados (en orden)."""
    for columna, _, funcion in conf['calculos']:
        valores[columna] = funcion(valores)
    return valores


def _formatear(valor, tipo):
    if tipo == 'fecha':
        if isinstance(valor, date):
            return valor.strftime('%d/%m/%Y')
        return str(valor) if valor else '\u2014'
    if tipo == 'hora':
        serializado = _serializar(valor)
        return serializado or '\u2014'
    if tipo in ('texto', 'foto', 'presencia', 'galpon'):
        texto = '' if valor is None else str(valor).strip()
        return texto or '\u2014'
    if tipo == 'positivo_negativo':
        texto = '' if valor is None else str(valor).strip()
        norm = texto.upper()
        if norm in ('0', 'NEGATIVE', 'NEGATIVO', 'AUSENCIA'):
            return 'NEGATIVO'
        if norm in ('1', 'POSITIVE', 'POSITIVO', 'PRESENCIA'):
            return 'POSITIVO'
        return texto or '\u2014'
    if tipo == 'entero':
        return _formato_numero(valor, 0)
    if tipo == 'num4':
        texto = _formato_numero(valor, 4)
        if texto and ',' in texto:
            entero, decimales = texto.rsplit(',', 1)
            decimales = decimales.rstrip('0')
            texto = entero + ((',' + decimales) if decimales else '')
        return texto
    return _formato_numero(valor, 2)


def obtener(clave, fecha):
    """Registro de una fecha (lecturas, cálculos, firma y observación)."""
    conf = modulo(clave)
    if not conf or not fecha:
        return {'existe': False}

    columnas = [conf['id_col'], conf['fecha_col']] + _columnas_lectura(conf)
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT {', '.join(columnas)}, firma, observacion "
            f"FROM {conf['tabla']} WHERE {conf['fecha_col']} = %s LIMIT 1",
            (fecha,))
        fila = cur.fetchone()
        if not fila:
            return {'existe': False}
        nombres = [d[0] for d in cur.description]
        reg = dict(zip(nombres, fila))
    finally:
        cur.close()
        conn.close()

    valores = {}
    campos = {c: t for c, _, t, _ in _campos(conf)}
    for columna in _columnas_lectura(conf):
        tipo = campos.get(columna, 'num')
        if tipo in ('texto', 'hora', 'fecha', 'simbolo', 'opciones', 'galpon',
                    'presencia', 'positivo_negativo', 'foto'):
            valores[columna] = _serializar(reg[columna])
        else:
            valores[columna] = (float(reg[columna])
                                if reg[columna] is not None else None)

    tiene_datos = any(valores.get(c) is not None for c, _, _, _ in _campos(conf))
    if not tiene_datos:
        return {'existe': False}

    return {
        'existe': True,
        'id': reg[conf['id_col']],
        'fecha': fecha.isoformat(),
        'valores': valores,
        'firma': _url_firma(conf['sede'], reg['firma']),
        'firma_texto': ('Ver' if _url_firma(conf['sede'], reg['firma'])
                        else ('No disponible' if reg['firma'] else '\u2014')),
        'firma_ruta': reg['firma'],
        'observacion': reg['observacion'],
    }


def historico(clave, desde=None, hasta=None, solo_datos=True, pagina=1,
              por_pagina=50):
    """Tabla paginada del módulo, con valores ya formateados."""
    conf = modulo(clave)
    if not conf:
        return None

    columnas = [('fecha', 'Fecha', 'fecha')] + [
        (col, titulo, tipo) for col, titulo, tipo in conf['historico']]
    entrada = [c for c, _, _, _ in _campos(conf)]
    calculadas = [c for c, _, _ in conf['calculos']]
    columnas_sql = ([conf['id_col'], conf['fecha_col']] + entrada
                    + calculadas + ['firma', 'observacion'])

    filtros = []
    parametros = []
    if desde:
        filtros.append(f"{conf['fecha_col']} >= %s")
        parametros.append(desde)
    if hasta:
        filtros.append(f"{conf['fecha_col']} <= %s")
        parametros.append(hasta)
    if solo_datos:
        filtros.append('(' + ' OR '.join(f'{c} IS NOT NULL' for c in entrada) + ')')
    donde = ' AND '.join(filtros) if filtros else 'TRUE'

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT COUNT(*) FROM {conf['tabla']} WHERE {donde}", parametros)
        total = cur.fetchone()[0]
        paginas = max(1, (total + por_pagina - 1) // por_pagina)
        pagina = min(max(1, pagina), paginas)
        desplazamiento = (pagina - 1) * por_pagina

        cur.execute(
            f"SELECT {', '.join(columnas_sql)} "
            f"FROM {conf['tabla']} WHERE {donde} "
            f"ORDER BY {conf['fecha_col']} DESC, {conf['id_col']} DESC "
            f"LIMIT %s OFFSET %s",
            parametros + [por_pagina, desplazamiento])

        simbolos = conf.get('historico_simbolos') or {}
        tipos_columnas = {col: tipo for col, _, tipo in columnas}
        filas = []
        for registro in cur.fetchall():
            reg = dict(zip([d[0] for d in cur.description], registro))
            fila = {'valores': {}}
            for col in entrada + calculadas:
                valor = reg.get(col)
                if valor is None:
                    fila['valores'][col] = None
                elif isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
                    fila['valores'][col] = float(valor)
                else:
                    fila['valores'][col] = _serializar(valor)

            for col, _, tipo in columnas:
                raw = reg[conf['fecha_col']] if col == 'fecha' else reg.get(col)
                fila[col] = _serializar(raw)
                texto = _formatear(raw, tipo)
                simbolo_col = simbolos.get(col)
                if simbolo_col:
                    simbolo = reg.get(simbolo_col)
                    simbolo = '' if simbolo is None else str(simbolo).strip()
                    if simbolo and texto not in ('', '\u2014'):
                        texto = '%s %s' % (simbolo, texto)
                fila[col + '_txt'] = texto

            for col, _, _ in conf['calculos']:
                fila[col + '_txt'] = _formatear(
                    fila['valores'].get(col), tipos_columnas.get(col, 'num'))

            fecha_raw = reg[conf['fecha_col']]
            fila['fecha_iso'] = (fecha_raw.isoformat()
                                 if hasattr(fecha_raw, 'isoformat')
                                 else (str(fecha_raw) if fecha_raw else ''))

            firma_ruta = reg.get('firma')
            firma_url = _url_firma(conf['sede'], firma_ruta)
            fila['firma_url'] = firma_url
            fila['firma_texto'] = ('Ver' if firma_url
                                   else ('No disponible' if firma_ruta
                                         else '\u2014'))
            fila['firma_ruta'] = firma_ruta or None
            fila['observacion'] = reg.get('observacion')
            fila['id'] = _serializar(reg.get(conf['id_col']))
            filas.append(fila)

        return {
            'columnas': columnas,
            'filas': filas,
            'total': total,
            'pagina': pagina,
            'paginas': paginas,
            'por_pagina': por_pagina,
        }
    finally:
        cur.close()
        conn.close()


def ultimos(clave, limite=6):
    """Últimos registros capturados, para el panel lateral del formulario."""
    conf = modulo(clave)
    if not conf:
        return []

    columnas = [c for c, _, _ in conf['historico']][:3]
    titulos = {c: t for c, t, _ in conf['historico']}
    tipos = {c: tp for c, _, tp in conf['historico']}
    fecha_col = conf['fecha_col']
    entrada = [c for c, _, _, _ in _campos(conf)]
    cols = [fecha_col] + columnas + ['observacion']
    filtro = ' OR '.join(f'{c} IS NOT NULL' for c in entrada)

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT {', '.join(cols)} FROM {conf['tabla']} "
            f"WHERE {filtro} ORDER BY {fecha_col} DESC LIMIT %s",
            (limite,))
        salida = []
        for fila in cur.fetchall():
            reg = dict(zip(cols, fila))
            fecha = reg[fecha_col]
            salida.append({
                'fecha': fecha.isoformat() if hasattr(fecha, 'isoformat') else str(fecha or ''),
                'fecha_txt': _formatear(fecha, 'fecha'),
                'datos': [(titulos[c], _formatear(reg.get(c), tipos[c]))
                          for c in columnas],
                'observacion': reg.get('observacion'),
            })
        return salida
    finally:
        cur.close()
        conn.close()


def previsualizar(clave, datos):
    """Calcula los campos derivados sin guardar (vista previa del formulario)."""
    conf = modulo(clave)
    if not conf:
        return {}
    valores = {}
    for columna, _etiqueta, tipo, _requerido in _campos(conf):
        valores[columna] = _convertir(datos.get(columna), tipo)
    _valores_calculados(conf, valores)
    return {col: valores.get(col) for col, _e, _f in conf['calculos']}


def guardar(clave, datos, usuario_id=None, usuario_nombre=None):
    """Inserta o actualiza el registro de una fecha. Devuelve (ok, msg, extra)."""
    conf = modulo(clave)
    if not conf:
        return False, 'Módulo no válido.', {}

    fecha = datos.get('fecha')
    if hasattr(fecha, 'isoformat'):
        fecha = fecha.isoformat()
    if not fecha:
        return False, 'La fecha no es válida.', {}

    tipos_bd = {}
    try:
        _conn_tipos = get_ga_connection()
        try:
            with _conn_tipos.cursor() as _cur:
                _cur.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name=%s",
                    (conf['tabla'],))
                tipos_bd = dict(_cur.fetchall())
        finally:
            _conn_tipos.close()
    except Exception:
        tipos_bd = {}

    valores = {}
    for columna, etiqueta, tipo, requerido in _campos(conf):
        valor = _convertir(datos.get(columna), tipo)
        if requerido and valor is None:
            return False, f'Falta completar {etiqueta}.', {}
        if (valor is not None and tipo in ('num', 'entero')
                and 'char' in (tipos_bd.get(columna) or '')):
            valor = str(valor)
        valores[columna] = valor

    actualizar = bool(datos.get('actualizar'))

    columnas = [c for c, _, _, _ in _campos(conf)]
    columnas += [c for c, _, _ in conf['calculos']]
    # Algunas tablas usan la misma columna como fecha clave: no repetirla.
    columnas = [c for c in dict.fromkeys(columnas)
                if c not in (conf['id_col'], conf['fecha_col'])]

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        preparar = conf.get('preparar')
        if preparar:
            preparar(fecha, valores, cur)
        _valores_calculados(conf, valores)

        cur.execute(
            f"SELECT {conf['id_col']}, {', '.join(columnas)}, firma "
            f"FROM {conf['tabla']} WHERE {conf['fecha_col']} = %s LIMIT 1",
            (fecha,))
        fila = cur.fetchone()

        existente = None
        firma_anterior = None
        tiene_datos = False
        reg = {}
        if fila:
            nombres = [d[0] for d in cur.description]
            reg = dict(zip(nombres, fila))
            existente = reg[conf['id_col']]
            firma_anterior = reg['firma']
            tiene_datos = any(reg[c] is not None for c, _, _, _ in _campos(conf))

        if tiene_datos and not actualizar:
            conn.rollback()
            return False, ('Ya existe un registro para esa fecha. '
                           'Confirma que deseas actualizarlo.'), {}

        for _col, _et, _tipo, _req in _campos(conf):
            if _tipo != 'foto':
                continue
            _valor = valores.get(_col)
            if isinstance(_valor, str) and _valor.startswith('data:image/'):
                _ruta = _guardar_foto(_valor, conf['sede'], str(uuid.uuid4()))
                if _ruta:
                    valores[_col] = _ruta
            elif not _valor and reg.get(_col):
                valores[_col] = reg.get(_col)

        firma = _guardar_firma(datos.get('firma'), str(uuid.uuid4()))
        if not firma and not firma_anterior:
            conn.rollback()
            return False, 'La firma es obligatoria.', {}

        observacion = (datos.get('observacion') or '').strip() or None

        if existente:
            sets = ', '.join(f'{c} = %s' for c in columnas)
            cur.execute(
                f"UPDATE {conf['tabla']} SET {sets}, firma = COALESCE(%s, firma), "
                f"observacion = %s WHERE {conf['id_col']} = %s",
                [valores.get(c) for c in columnas] + [firma, observacion, existente])
        else:
            nuevo_id = f'WEB-{uuid.uuid4()}'
            columnas_insert = [conf['id_col'], conf['fecha_col']] + columnas
            marcadores = ', '.join(['%s'] * (len(columnas_insert) + 2))
            cur.execute(
                f"INSERT INTO {conf['tabla']} ({', '.join(columnas_insert)}, "
                f"firma, observacion) VALUES ({marcadores})",
                [nuevo_id, fecha] + [valores.get(c) for c in columnas]
                + [firma, observacion])

        conn.commit()
        return True, ('Registro actualizado.' if existente else 'Registro guardado.'), {}
    except Exception as e:
        conn.rollback()
        return False, f'No se pudo guardar el registro: {e}', {}
    finally:
        cur.close()
        conn.close()


def eliminar(clave, id_registro):
    """Elimina definitivamente un registro del módulo."""
    conf = modulo(clave)
    if not conf or id_registro is None or str(id_registro).strip() == '':
        return False, 'Registro no válido.'
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"DELETE FROM {conf['tabla']} "
            f"WHERE CAST({conf['id_col']} AS TEXT) = %s",
            (str(id_registro).strip(),))
        if cur.rowcount == 0:
            conn.rollback()
            return False, 'El registro no existe o ya fue eliminado.'
        conn.commit()
        return True, 'Registro eliminado.'
    except Exception as e:
        conn.rollback()
        print(f'[GA] Error eliminando registro de {clave}: {e}')
        return False, 'No se pudo eliminar el registro.'
    finally:
        cur.close()
        conn.close()
