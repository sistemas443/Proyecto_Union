-- ============================================================================
-- ROLLBACK — MÓDULO SEROLOGÍAS — RESALTADO MIN / MAX
-- Revierte únicamente la migración 2026_12_26_serologias_resaltado_min_max.sql.
-- Conserva pg_resaltado y catalogo_sedes creados por migraciones anteriores.
-- ============================================================================

BEGIN;

SET search_path TO public;

DROP VIEW IF EXISTS public.vw_serologia_medicion;

ALTER TABLE public.serologia_medicion
    DROP CONSTRAINT IF EXISTS ck_serologia_min_resaltado;
ALTER TABLE public.serologia_medicion
    DROP CONSTRAINT IF EXISTS ck_serologia_max_resaltado;
ALTER TABLE public.serologia_medicion
    DROP COLUMN IF EXISTS min_resaltado;
ALTER TABLE public.serologia_medicion
    DROP COLUMN IF EXISTS max_resaltado;

CREATE VIEW public.vw_serologia_medicion AS
SELECT
    m.id,
    m.fecha,
    m.codigo_historia,
    m.id_lote,
    m.sububicacion_galpon,
    m.semana,
    m.id_enfermedad,
    m.id_laboratorio,
    m.id_kit,
    m.media_g,
    m.cv_pct,
    m.minimo,
    m.maximo,
    m.g0, m.g1, m.g2, m.g3, m.g4, m.g5, m.g6, m.g7, m.g8, m.g9,
    m.g10, m.g11, m.g12, m.g13, m.g14, m.g15, m.g16, m.g17, m.g18,
    m.observaciones,
    m.creado_por,
    m.actualizado_por,
    m.anulado_por,
    m.creado_en,
    m.actualizado_en,
    m.anulado_en,
    m.motivo_anulacion,
    m.granja_sede,
    m.muestras_negativas,
    m.muestras_positivas,
    m.media_aritmetica,
    m.desviacion_estandar,
    m.id_reporte_laboratorio,
    m.lote_kit,
    m.fecha_ingreso_lab,
    m.fecha_analisis_lab,
    m.fecha_emision_lab,
    m.motivo_muestreo,
    m.vacuna_via,
    m.tratamiento_activo,
    m.id_quien_diligencia,
    m.id_tecnico,
    m.pg_resaltado,
    (m.g0::integer + m.g1::integer + m.g2::integer + m.g3::integer +
     m.g4::integer + m.g5::integer + m.g6::integer + m.g7::integer +
     m.g8::integer + m.g9::integer + m.g10::integer + m.g11::integer +
     m.g12::integer + m.g13::integer + m.g14::integer + m.g15::integer +
     m.g16::integer + m.g17::integer + m.g18::integer) AS total_sueros,
    l.lote,
    l.variedad,
    l.granja_prod,
    l.granja_lev,
    l.tipo_galpon,
    l.marca_galpon,
    l.fecha_recepcion,
    l.fecha_encasetamiento,
    e.nombre AS empresa,
    enf.codigo AS enfermedad_codigo,
    enf.nombre AS enfermedad_nombre,
    lab.nombre AS laboratorio_nombre,
    kit.nombre AS kit_nombre,
    qd.nombre AS quien_diligencia_nombre,
    tec.nombre AS tecnico_nombre,
    adj.id AS id_adjunto,
    adj.nombre_original AS adjunto_nombre
FROM public.serologia_medicion m
JOIN public.cabecera_lotes l ON l.id = m.id_lote
LEFT JOIN public.empresas e ON e.id = l.empresa_id
JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad
JOIN public.serologia_laboratorio lab ON lab.id = m.id_laboratorio
JOIN public.serologia_kit kit ON kit.id = m.id_kit
LEFT JOIN public.catalogo_quien_diligencia qd ON qd.id = m.id_quien_diligencia
LEFT JOIN public.catalogo_responsables tec ON tec.id = m.id_tecnico
LEFT JOIN public.serologia_adjunto adj ON adj.id_medicion = m.id;

COMMIT;
