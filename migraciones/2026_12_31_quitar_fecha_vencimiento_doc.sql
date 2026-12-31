-- 2026-12-31: retirar fecha_vencimiento_doc de colaboradores (campo no necesario)
-- Se respalda el contenido antes de eliminar la columna.

CREATE TABLE IF NOT EXISTS respaldo_colaboradores_fecha_vencimiento_doc_20261231 AS
SELECT id, num_doc, fecha_vencimiento_doc
FROM colaboradores;

ALTER TABLE colaboradores DROP COLUMN IF EXISTS fecha_vencimiento_doc;
