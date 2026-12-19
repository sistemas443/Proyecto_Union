-- ============================================================================
-- ROLLBACK FASE 1 — MÓDULO SEROLOGÍAS
-- ADVERTENCIA: elimina las tablas y datos del módulo. Ejecutar solo en local
-- y con respaldo previo.
-- ============================================================================

BEGIN;

SET search_path TO public;

DROP VIEW IF EXISTS public.vw_serologia_banda_edad;
DROP VIEW IF EXISTS public.vw_serologia_medicion;
DROP TABLE IF EXISTS public.serologia_adjunto;
DROP TABLE IF EXISTS public.serologia_medicion;
DROP TABLE IF EXISTS public.serologia_kit;
DROP TABLE IF EXISTS public.serologia_laboratorio;
DROP TABLE IF EXISTS public.serologia_enfermedad;

COMMIT;
