-- 2026-12-09: lugares de expedición = municipios de Colombia.
-- Fuente: tabla `ciudades` (la misma base que usa el sistema para ciudad y
-- ciudad de nacimiento; 1.022 municipios del listado oficial).
-- Idempotente: compara sin mayúsculas ni espacios para no duplicar.
INSERT INTO lugares_expedicion (nombre)
SELECT DISTINCT UPPER(TRIM(c.nombre))
FROM ciudades c
WHERE c.activa = TRUE
  AND c.nombre IS NOT NULL
  AND TRIM(c.nombre) <> ''
  AND NOT EXISTS (
      SELECT 1 FROM lugares_expedicion l
      WHERE UPPER(TRIM(l.nombre)) = UPPER(TRIM(c.nombre))
  );
