-- ============================================================================
-- ROLLBACK: CAMPOS AMPLIADOS DEL FORMULARIO DE SEROLOGÍAS
-- ADVERTENCIA: elimina las columnas y los datos nuevos allí almacenados.
-- ============================================================================

BEGIN;

SET search_path TO public;

DROP VIEW IF EXISTS public.vw_serologia_medicion;

ALTER TABLE public.serologia_medicion
    DROP CONSTRAINT IF EXISTS ck_serologia_muestras_no_negativas,
    DROP CONSTRAINT IF EXISTS ck_serologia_estadistica_no_negativa,
    DROP CONSTRAINT IF EXISTS fk_serologia_medicion_quien_diligencia,
    DROP CONSTRAINT IF EXISTS fk_serologia_medicion_tecnico;

DROP INDEX IF EXISTS public.idx_serologia_medicion_reporte_lab;
DROP INDEX IF EXISTS public.idx_serologia_medicion_quien_diligencia;
DROP INDEX IF EXISTS public.idx_serologia_medicion_tecnico;

ALTER TABLE public.serologia_medicion
    DROP COLUMN IF EXISTS tratamiento_activo,
    DROP COLUMN IF EXISTS vacuna_via,
    DROP COLUMN IF EXISTS motivo_muestreo,
    DROP COLUMN IF EXISTS fecha_emision_lab,
    DROP COLUMN IF EXISTS fecha_analisis_lab,
    DROP COLUMN IF EXISTS fecha_ingreso_lab,
    DROP COLUMN IF EXISTS lote_kit,
    DROP COLUMN IF EXISTS id_reporte_laboratorio,
    DROP COLUMN IF EXISTS cutoff_sp,
    DROP COLUMN IF EXISTS desviacion_estandar,
    DROP COLUMN IF EXISTS media_aritmetica,
    DROP COLUMN IF EXISTS muestras_positivas,
    DROP COLUMN IF EXISTS muestras_dudosas,
    DROP COLUMN IF EXISTS muestras_negativas,
    DROP COLUMN IF EXISTS granja_sede,
    DROP COLUMN IF EXISTS id_tecnico,
    DROP COLUMN IF EXISTS id_quien_diligencia;

CREATE VIEW public.vw_serologia_medicion AS
SELECT
    m.*,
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
    adj.id AS id_adjunto,
    adj.nombre_original AS adjunto_nombre
FROM public.serologia_medicion m
JOIN public.cabecera_lotes l ON l.id = m.id_lote
LEFT JOIN public.empresas e ON e.id = l.empresa_id
JOIN public.serologia_enfermedad enf ON enf.id = m.id_enfermedad
JOIN public.serologia_laboratorio lab ON lab.id = m.id_laboratorio
JOIN public.serologia_kit kit ON kit.id = m.id_kit
LEFT JOIN public.serologia_adjunto adj ON adj.id_medicion = m.id;

COMMIT;
