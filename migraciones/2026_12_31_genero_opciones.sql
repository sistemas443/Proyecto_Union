-- 2026-12-31: Nuevas opciones de género: No binario, Prefiero no decirlo y Otro.
-- M = Masculino, F = Femenino, NB = No binario, PND = Prefiero no decirlo, OTRO = Otro.

ALTER TABLE colaboradores
    ALTER COLUMN genero TYPE VARCHAR(10);

UPDATE colaboradores SET genero = 'NB' WHERE genero = 'O';

ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_genero_check;
ALTER TABLE colaboradores
    ADD CONSTRAINT colaboradores_genero_check
    CHECK (genero IN ('M', 'F', 'NB', 'PND', 'OTRO'));
