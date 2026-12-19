# -*- coding: utf-8 -*-
"""Constantes y reglas de validación del módulo Serologías (Fase 1)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

# Roles
ROLES_LECTURA = (
    'Superadmin',
    'Editor',
    'Lector',
    'PRODUCCION',
    'Director de Planta',
)
ROLES_EDICION = ('Superadmin', 'Editor', 'PRODUCCION')
ROLES_ADMIN = ('Superadmin',)

# Límites de captura
SEMANA_MIN = 1
SEMANA_MAX = 120
FECHA_MINIMA = date(2020, 1, 1)
CODIGO_MAX = 80
SUBUBICACION_MAX = 120
OBSERVACIONES_MAX = 500
MOTIVO_ANULACION_MAX = 300
PDF_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
PDF_MIME = 'application/pdf'
HISTOGRAM_BINS = tuple(range(19))  # 0..18
G_FIELDS = tuple(f'g{i}' for i in HISTOGRAM_BINS)
SMALLINT_MAX = 32767
NUMERO_MAX = Decimal('9999999999.99')
CV_MAX = Decimal('9999.99')
GRANJA_MAX = 100
REPORTE_LAB_MAX = 120
LOTE_KIT_MAX = 60
CUTOFF_SP_MAX = 40
MOTIVO_MUESTREO_MAX = 80
VACUNA_VIA_MAX = 200
TRATAMIENTO_MAX = 200
MOTIVOS_MUESTREO = (
    'RUTINA',
    'PRE-VACUNACION',
    'POST-VACUNACION',
    'RETO DE CAMPO',
    'POST-RETO',
    'SEGUIMIENTO TRATAMIENTO',
)
ENFERMEDADES_ALERTA_POSITIVOS = ('MG', 'MS', 'ILT')

# Etiquetas usadas en auditoría
ETIQUETAS_CAMPO = {
    'fecha': 'Fecha muestreo / evaluación',
    'codigo_historia': 'Código / Historia',
    'granja_sede': 'Granja / Sede',
    'id_lote': 'Lote',
    'sububicacion_galpon': 'Sububicación / Galpón',
    'semana': 'Semana / Edad',
    'id_enfermedad': 'Enfermedad',
    'id_laboratorio': 'Laboratorio',
    'id_kit': 'Kit ELISA',
    'media_g': 'MediaG / PG',
    'cv_pct': '% CV',
    'minimo': 'Mínimo',
    'maximo': 'Máximo',
    'muestras_negativas': 'Muestras negativas',
    'muestras_dudosas': 'Muestras dudosas',
    'muestras_positivas': 'Muestras positivas',
    'media_aritmetica': 'Media aritmética',
    'desviacion_estandar': 'Desviación estándar',
    'cutoff_sp': 'Cut-off S/P',
    'id_reporte_laboratorio': 'ID reporte laboratorio',
    'lote_kit': 'Lote del kit',
    'fecha_ingreso_lab': 'Fecha ingreso laboratorio',
    'fecha_analisis_lab': 'Fecha análisis laboratorio',
    'fecha_emision_lab': 'Fecha emisión laboratorio',
    'motivo_muestreo': 'Motivo de muestreo',
    'vacuna_via': 'Vacuna / Vía',
    'tratamiento_activo': 'Tratamiento activo',
    'id_quien_diligencia': 'Quien diligencia',
    'id_tecnico': 'Tecnico',
    'observaciones': 'Observaciones',
}

TABLAS_CATALOGO = {
    'enfermedad': ('serologia_enfermedad', 'Enfermedad'),
    'laboratorio': ('serologia_laboratorio', 'Laboratorio'),
    'kit': ('serologia_kit', 'Kit ELISA'),
}

# Catalogos compartidos de personas reutilizados de Necropsias / Digestivo.
CATALOGO_PERSONAS = {
    'quien_diligencia': ('catalogo_quien_diligencia', 'Quien diligencia'),
    'tecnico': ('catalogo_responsables', 'Tecnico'),
}


class ErrorValidacion(ValueError):
    """Error de validación de captura o consulta."""

    def __init__(self, mensaje: str, errores: dict | None = None, codigo: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.errores = errores or {}
        self.codigo = codigo


class DuplicadoError(ErrorValidacion):
    """Conflicto con el índice único lógico de mediciones activas."""

    def __init__(self, mensaje: str, existente: dict | None = None):
        super().__init__(mensaje, {'duplicado': mensaje}, codigo=409)
        self.existente = existente or {}
