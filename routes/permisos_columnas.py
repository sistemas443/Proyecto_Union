"""Permisos por columna para las tablas de Producción.

- Las columnas TAB/TB (y las celdas verdes equivalentes) solo pueden ser
  modificadas por el rol Superadmin.
- Las columnas calculadas por fórmulas del sistema no pueden modificarse
  manualmente por ningún rol: el valor lo calcula el backend.
"""
from flask import session

MENSAJE_TAB_TB_SUPERADMIN = 'Solo el rol Superadmin puede modificar las columnas TAB/TB.'
MENSAJE_COLUMNA_CALCULADA = 'Esta columna se calcula automáticamente y no se puede modificar manualmente.'

# Columnas resaltadas en verde (.celda-tabla) de /semanal cuyo nombre no
# contiene literalmente "tab" ni "tb".
COLUMNAS_SOLO_SUPERADMIN_EXTRA = {
    'suma_saldo_aves',
}

# Columnas que el backend calcula con fórmulas y que no deben aceptar edición manual.
COLUMNAS_CALCULADAS = {
    'diario': {
        'fecha_dia', 'dias', 'sem',
        'saldo_aves', 'consumo_gr_a_d', 'percent_diario_prod',
        'prom_ave_dia_cc', 'agua_consumo',
        'cons_k_acum', 'cons_gr_ave_tab_acum', 'cons_gr_ave_ac',
    },
    'semanal': {
        'fecha_fin_sem', 'sem_prod', 'sem_graf',
        'prod_huevo_real', 'h_av_aloj_real', 'consumo_alim_real', 'consumo_alim_k_a_a',
        'conv_sem_tab', 'conv_acum_tab', 'conv_sem_real', 'conv_acum_real',
        'percent_mort_sem', 'percent_mort_acum', 'percent_select_sem',
        'percent_mort_and_select_acum',
        'salidas_acum', 'saldo_ave',
        'porcentaje_prod_tb', 'porcentaje_tb', 'porcentaje_tx', 'porcentaje_rx',
        'haa_tab', 'gr_tb_graf', 'porcentaje_prod_real', 'haa_real', 'gr_ave_dia_graf',
        'porcentaje_mort_acum_graf', 'gr_por_huevo', 'costo_huevo',
        'prod_tab_unidad_huevo', 'consumo_kg_tab_graf', 'huevos_acum_tab',
        'consumo_acum_tab', 'conv_acum_tab_1', 'conv_acum_tab_2',
        'total_huevo_real', 'cant_unidades_perdida', 'suma_saldo_aves',
        'masa_huevo_real_sem', 'masa_huevo_real_acum',
        'conv_kg_doc_acum', 'huevo_acum', 'kg_acum', 'kg_sem',
    },
    'semanal_levante': {
        'fecha_fin_sem', 'sem',
        'cons_real', 'cons_kilos_ajustado', 'cons_k_acum',
        'cons_gr_ave_tab', 'cons_gr_ave_ao',
        'salidas_acum',
        'percent_mort_sem', 'percent_mort_acum', 'percent_select_sem',
        'percent_mort_and_select_acum',
        'saldo_ave', 'conv_sem', 'ganancia_ave_dia',
        'porc_cumpl_ganan', 'porc_cumpl_cons',
    },
    'primera_semana': {
        'porc_mort_sem', 'porc_mort_acum', 'saldo_aves',
        'consumo_gr_a_d', 'cons_k_acum',
        'cons_gr_ave_tab_acum', 'cons_gr_ave_ac',
    },
    'primera_semana_dia2': {
        'porc_mort_sem', 'porc_mort_acum', 'saldo_aves',
        'consumo_gr_a_d', 'cons_k_acum',
        'cons_gr_ave_tab_acum', 'cons_gr_ave_ac',
    },
    'clasificacion': {
        'clas_segundas', 'clas_ttl',
        'acum_jum', 'acum_extra', 'acum_aa', 'acum_a', 'acum_b', 'acum_c',
        'acum_pipo', 'acum_sucio', 'acum_totiao', 'acum_yema',
        'acum_segundas', 'acum_total',
        'porc_sem_jum', 'porc_sem_extra', 'porc_sem_aa', 'porc_sem_a', 'porc_sem_b',
        'porc_sem_c', 'porc_sem_pipo', 'porc_sem_sucio', 'porc_sem_totiao',
        'porc_sem_yema', 'porc_sem_segundas',
        'porc_h_grande',
        'porc_acu_jum', 'porc_acu_extra', 'porc_acu_aa', 'porc_acu_a', 'porc_acu_b',
        'porc_acu_c', 'porc_acu_pipo', 'porc_acu_sucio', 'porc_acu_totiao',
        'porc_acu_yema', 'porc_acu_segundas',
        'roto', 'peso_h_prom', 'peso_h_tabla',
    },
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


def es_columna_calculada(modulo, columna):
    """True si la columna es un resultado calculado automáticamente en el módulo."""
    nombre = str(columna or '').strip().lower()
    return nombre in COLUMNAS_CALCULADAS.get(modulo, set())
