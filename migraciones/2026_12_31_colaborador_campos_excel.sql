-- 2026-12-31: Campos del Excel sociodemográfico inicial que faltaban en colaboradores
-- (deporte, convivencia, cursos, vacuna COVID, seguridad vial y comparendos).
-- Los valores existentes se backfillean desde la hoja BASE DATOS del Excel.

ALTER TABLE colaboradores
    ADD COLUMN IF NOT EXISTS desplazado_lugar VARCHAR(120),
    ADD COLUMN IF NOT EXISTS poblacion_especial VARCHAR(150),
    ADD COLUMN IF NOT EXISTS deporte VARCHAR(80),
    ADD COLUMN IF NOT EXISTS personas_hogar SMALLINT,
    ADD COLUMN IF NOT EXISTS parentesco_hogar VARCHAR(150),
    ADD COLUMN IF NOT EXISTS cursos_realizados TEXT,
    ADD COLUMN IF NOT EXISTS vacuna_covid VARCHAR(60),
    ADD COLUMN IF NOT EXISTS vacuna_covid_fecha VARCHAR(120),
    ADD COLUMN IF NOT EXISTS placa_vehiculo VARCHAR(30),
    ADD COLUMN IF NOT EXISTS licencia_auto_categoria VARCHAR(60),
    ADD COLUMN IF NOT EXISTS licencia_auto_vigencia VARCHAR(120),
    ADD COLUMN IF NOT EXISTS licencia_moto_categoria VARCHAR(60),
    ADD COLUMN IF NOT EXISTS licencia_moto_vigencia VARCHAR(120),
    ADD COLUMN IF NOT EXISTS capacitacion_seguridad_vial VARCHAR(10),
    ADD COLUMN IF NOT EXISTS tema_capacitacion_seguridad_vial TEXT,
    ADD COLUMN IF NOT EXISTS evaluacion_competencia_seguridad_vial VARCHAR(10),
    ADD COLUMN IF NOT EXISTS siniestros_viales_5_anios VARCHAR(10),
    ADD COLUMN IF NOT EXISTS rol_actor_vial VARCHAR(60),
    ADD COLUMN IF NOT EXISTS consulta_rut_simit VARCHAR(120),
    ADD COLUMN IF NOT EXISTS observaciones_plataformas TEXT,
    ADD COLUMN IF NOT EXISTS comparendos_cantidad SMALLINT,
    ADD COLUMN IF NOT EXISTS comparendos_tipo_infraccion TEXT,
    ADD COLUMN IF NOT EXISTS comparendos_estado_pago VARCHAR(60),
    ADD COLUMN IF NOT EXISTS comparendos_paz_y_salvo VARCHAR(10),
    ADD COLUMN IF NOT EXISTS comparendos_fecha_revision DATE,
    ADD COLUMN IF NOT EXISTS rol_plan_estrategico_vial VARCHAR(60);
