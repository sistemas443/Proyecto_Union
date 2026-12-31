-- 2026-12-31: Consolidar el estado del colaborador en solo dos opciones: Activo / Retirado.
-- Los colaboradores que estaban en 'Inactivo' (y cualquier otro estado histórico)
-- pasan a 'Retirado'. El botón de la tabla ahora alterna Activo <-> Retirado.

UPDATE colaboradores
SET estado = 'Retirado'
WHERE estado = 'Inactivo';

-- Cualquier otro estado histórico (Licencia, Suspendido, Fallecido) también se consolida.
UPDATE colaboradores
SET estado = 'Retirado'
WHERE estado NOT IN ('Activo', 'Retirado');

ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_estado_check;
ALTER TABLE colaboradores
    ADD CONSTRAINT colaboradores_estado_check CHECK (estado IN ('Activo', 'Retirado'));
