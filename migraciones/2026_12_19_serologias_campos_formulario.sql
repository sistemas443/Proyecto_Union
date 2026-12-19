-- ============================================================================
-- MÓDULO SEROLOGÍAS · CAMPOS AMPLIADOS DEL FORMULARIO Y DEL DETALLE
-- Migración aditiva: todas las columnas nuevas son NULLABLE para mantener
-- compatibilidad con históricos de Excel existentes o futuros.
-- Base: data_vargas (PostgreSQL 15)
-- Rollback: migraciones/2026_12_19_serologias_campos_formulario_rollback.sql
-- ============================================================================

BEGIN;

SET search_path TO public;

-- ----------------------------------------------------------------------------
-- 1. DATOS PRINCIPALES Y CONTEXTO
-- ----------------------------------------------------------------------------
ALTER TABLE public.serologia_medicion
    ADD COLUMN IF NOT EXISTS granja_sede varchar(100),
    ADD COLUMN IF NOT EXISTS muestras_negativas integer,
    ADD COLUMN IF NOT EXISTS muestras_dudosas integer,
    ADD COLUMN IF NOT EXISTS muestras_positivas integer,
    ADD COLUMN IF NOT EXISTS media_aritmetica numeric(12,2),
    ADD COLUMN IF NOT EXISTS desviacion_estandar numeric(12,2),
    ADD COLUMN IF NOT EXISTS cutoff_sp varchar(40),
    ADD COLUMN IF NOT EXISTS id_reporte_laboratorio varchar(120),
    ADD COLUMN IF NOT EXISTS lote_kit varchar(60),
    ADD COLUMN IF NOT EXISTS fecha_ingreso_lab date,
    ADD COLUMN IF NOT EXISTS fecha_analisis_lab date,
    ADD COLUMN IF NOT EXISTS fecha_emision_lab date,
    ADD COLUMN IF NOT EXISTS motivo_muestreo varchar(80),
    ADD COLUMN IF NOT EXISTS vacuna_via varchar(200),
    ADD COLUMN IF NOT EXISTS tratamiento_activo varchar(200),
    ADD COLUMN IF NOT EXISTS id_quien_diligencia integer,
    ADD COLUMN IF NOT EXISTS id_tecnico integer;

-- Llaves foraneas hacia los catalogos compartidos de personas:
--   * id_quien_diligencia -> catalogo_quien_diligencia (Quien diligencia)
--   * id_tecnico          -> catalogo_responsables (Tecnico / responsable)
-- Ambas columnas son NULLABLE para conservar los historicos de Excel.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_serologia_medicion_quien_diligencia'
    ) THEN
        ALTER TABLE public.serologia_medicion
            ADD CONSTRAINT fk_serologia_medicion_quien_diligencia
            FOREIGN KEY (id_quien_diligencia)
            REFERENCES public.catalogo_quien_diligencia (id)
            ON DELETE SET NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_serologia_medicion_tecnico'
    ) THEN
        ALTER TABLE public.serologia_medicion
            ADD CONSTRAINT fk_serologia_medicion_tecnico
            FOREIGN KEY (id_tecnico)
            REFERENCES public.catalogo_responsables (id)
            ON DELETE SET NULL;
    END IF;
END $$;

-- Restricciones de no negatividad para los campos numéricos nuevos.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_serologia_muestras_no_negativas'
    ) THEN
        ALTER TABLE public.serologia_medicion
            ADD CONSTRAINT ck_serologia_muestras_no_negativas CHECK (
                (muestras_negativas IS NULL OR muestras_negativas >= 0)
                AND (muestras_dudosas IS NULL OR muestras_dudosas >= 0)
                AND (muestras_positivas IS NULL OR muestras_positivas >= 0)
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_serologia_estadistica_no_negativa'
    ) THEN
        ALTER TABLE public.serologia_medicion
            ADD CONSTRAINT ck_serologia_estadistica_no_negativa CHECK (
                (media_aritmetica IS NULL OR media_aritmetica >= 0)
                AND (desviacion_estandar IS NULL OR desviacion_estandar >= 0)
            );
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_serologia_medicion_reporte_lab
    ON public.serologia_medicion (upper(btrim(id_reporte_laboratorio)))
    WHERE anulado_en IS NULL AND id_reporte_laboratorio IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_quien_diligencia
    ON public.serologia_medicion (id_quien_diligencia)
    WHERE id_quien_diligencia IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_tecnico
    ON public.serologia_medicion (id_tecnico)
    WHERE id_tecnico IS NOT NULL;

COMMENT ON COLUMN public.serologia_medicion.granja_sede IS
    'Granja o sede donde se tomó la muestra (ej. VARGAS, LOURDES).';
COMMENT ON COLUMN public.serologia_medicion.muestras_negativas IS
    'Cantidad de sueros negativos; NULL en históricos de Excel sin el dato.';
COMMENT ON COLUMN public.serologia_medicion.muestras_dudosas IS
    'Cantidad de sueros dudosos; NULL en históricos de Excel sin el dato.';
COMMENT ON COLUMN public.serologia_medicion.muestras_positivas IS
    'Cantidad de sueros positivos; NULL en históricos de Excel sin el dato.';
COMMENT ON COLUMN public.serologia_medicion.media_aritmetica IS
    'Media aritmética reportada por el laboratorio (opcional).';
COMMENT ON COLUMN public.serologia_medicion.desviacion_estandar IS
    'Desviación estándar (SD) reportada por el laboratorio (opcional).';
COMMENT ON COLUMN public.serologia_medicion.cutoff_sp IS
    'Punto de corte S/P informado por el laboratorio (opcional).';
COMMENT ON COLUMN public.serologia_medicion.id_reporte_laboratorio IS
    'Identificador del reporte de laboratorio (alerta anti-duplicado en formulario).';
COMMENT ON COLUMN public.serologia_medicion.lote_kit IS
    'Lote del reactivo o kit utilizado (opcional).';
COMMENT ON COLUMN public.serologia_medicion.motivo_muestreo IS
    'Motivo de muestreo (RUTINA, PRE-VACUNACION, POST-VACUNACION, RETO DE CAMPO, POST-RETO, SEGUIMIENTO TRATAMIENTO).';
COMMENT ON COLUMN public.serologia_medicion.vacuna_via IS
    'Vacuna y vía de aplicación (opcional).';
COMMENT ON COLUMN public.serologia_medicion.tratamiento_activo IS
    'Medicamento o ciclo de tratamiento activo (opcional).';
COMMENT ON COLUMN public.serologia_medicion.id_quien_diligencia IS
    'ID de quien diligencia la medicion en catalogo_quien_diligencia (NULL en historicos de Excel).';
COMMENT ON COLUMN public.serologia_medicion.id_tecnico IS
    'ID del tecnico responsable de la toma de muestras en catalogo_responsables (NULL en historicos de Excel).';

-- ----------------------------------------------------------------------------
-- 2. RECREAR VISTA DE LECTURA PARA EXPONER LAS COLUMNAS NUEVAS
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS public.vw_serologia_medicion;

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

COMMENT ON VIEW public.vw_serologia_medicion IS
    'Vista base de mediciones con lote, empresa, catalogos, personas (quien diligencia y tecnico), adjunto y total de sueros.';

COMMIT;
