-- ============================================================================
-- ROLLBACK del módulo Necropsias y mortalidad
--
-- Deja la base como estaba antes de 2026_12_01_necropsias.sql.
-- NO toca cabecera_lotes, reporte_diario, colaboradores ni usuarios.
--
-- El schema staging se conserva a propósito: contiene la copia fiel del Excel.
-- Si se quiere eliminar también, descomentar la última línea.
-- ============================================================================

SET search_path TO public;

-- 1. Vistas
DROP VIEW IF EXISTS vw_necropsia_mortalidad_lote CASCADE;
DROP VIEW IF EXISTS vw_necropsia_condicion        CASCADE;
DROP VIEW IF EXISTS vw_necropsia_lesiones         CASCADE;
DROP VIEW IF EXISTS vw_necropsia_causa_muerte     CASCADE;
DROP VIEW IF EXISTS vw_necropsia                  CASCADE;
DROP VIEW IF EXISTS vw_lote_estado                CASCADE;

-- 2. Tablas de hechos y control
DROP TABLE IF EXISTS necropsia_imagen   CASCADE;
DROP TABLE IF EXISTS necropsia_hallazgo CASCADE;
DROP TABLE IF EXISTS necropsia_ave      CASCADE;
DROP TABLE IF EXISTS necropsia          CASCADE;
DROP TABLE IF EXISTS migracion_conciliacion CASCADE;
DROP TABLE IF EXISTS migracion_incidencia   CASCADE;

-- 3. Catálogos y archivos
DROP TABLE IF EXISTS necropsia_hallazgo_catalogo CASCADE;
DROP TABLE IF EXISTS necropsia_sistema           CASCADE;
DROP TABLE IF EXISTS necropsia_causa_muerte      CASCADE;
DROP TABLE IF EXISTS cuidador_aves               CASCADE;
DROP TABLE IF EXISTS archivo                     CASCADE;

-- 4. Cambios a tablas existentes
ALTER TABLE catalogo_responsables DROP COLUMN IF EXISTS cargo;
ALTER TABLE catalogo_responsables DROP COLUMN IF EXISTS activo;

-- 5. Staging (se conserva). Descomentar solo si se quiere borrar la copia cruda.
-- DROP SCHEMA IF EXISTS staging CASCADE;
