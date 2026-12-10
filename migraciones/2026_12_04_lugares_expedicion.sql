-- 2026-12-04: catálogo de lugares de expedición
CREATE TABLE IF NOT EXISTS lugares_expedicion (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(150) UNIQUE NOT NULL,
    activa BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO lugares_expedicion (nombre)
SELECT DISTINCT TRIM(c.lugar_expedicion_doc)
FROM colaboradores c
WHERE c.lugar_expedicion_doc IS NOT NULL
  AND TRIM(c.lugar_expedicion_doc) <> ''
  AND NOT EXISTS (
      SELECT 1 FROM lugares_expedicion l
      WHERE l.nombre = TRIM(c.lugar_expedicion_doc)
  );
