-- ============================================================================
-- MÓDULO SEROLOGÍAS (ANÁLISIS EDAD-AVE / TÍTULOS-PRODUCCIÓN)
-- Fase 1: esquema base normalizado, catálogos, adjunto PDF y vistas de lectura.
--
-- Base: data_vargas (PostgreSQL 15)
-- Migración aditiva: no modifica tablas existentes.
-- Rollback: migraciones/2026_12_18_serologias_rollback.sql
-- ============================================================================

BEGIN;

SET search_path TO public;

-- ----------------------------------------------------------------------------
-- 1. CATÁLOGOS ADMINISTRABLES
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.serologia_enfermedad (
    id serial PRIMARY KEY,
    codigo varchar(10) NOT NULL,
    nombre varchar(100) NOT NULL,
    activo boolean NOT NULL DEFAULT true,
    orden smallint NOT NULL DEFAULT 0,
    creado_en timestamptz NOT NULL DEFAULT now(),
    actualizado_en timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_enfermedad_codigo
    ON public.serologia_enfermedad (upper(btrim(codigo)));
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_enfermedad_nombre
    ON public.serologia_enfermedad (lower(btrim(nombre)));

COMMENT ON TABLE public.serologia_enfermedad IS
    'Catálogo de enfermedades evaluadas por serología (NDV, IBV, ILT, MS, MG, AMPV, IBD).';

CREATE TABLE IF NOT EXISTS public.serologia_laboratorio (
    id serial PRIMARY KEY,
    codigo varchar(30) NOT NULL,
    nombre varchar(100) NOT NULL,
    activo boolean NOT NULL DEFAULT true,
    orden smallint NOT NULL DEFAULT 0,
    creado_en timestamptz NOT NULL DEFAULT now(),
    actualizado_en timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_laboratorio_codigo
    ON public.serologia_laboratorio (upper(btrim(codigo)));
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_laboratorio_nombre
    ON public.serologia_laboratorio (lower(btrim(nombre)));

COMMENT ON TABLE public.serologia_laboratorio IS
    'Catálogo de laboratorios que emiten resultados de serología.';

CREATE TABLE IF NOT EXISTS public.serologia_kit (
    id serial PRIMARY KEY,
    codigo varchar(30) NOT NULL,
    nombre varchar(100) NOT NULL,
    activo boolean NOT NULL DEFAULT true,
    orden smallint NOT NULL DEFAULT 0,
    creado_en timestamptz NOT NULL DEFAULT now(),
    actualizado_en timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_kit_codigo
    ON public.serologia_kit (upper(btrim(codigo)));
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_kit_nombre
    ON public.serologia_kit (lower(btrim(nombre)));

COMMENT ON TABLE public.serologia_kit IS
    'Catálogo de kits ELISA. Su separación evita mezclar escalas de títulos.';

INSERT INTO public.serologia_enfermedad (codigo, nombre, orden) VALUES
    ('NDV',  'Newcastle', 1),
    ('IBV',  'Bronquitis Infecciosa Aviar', 2),
    ('ILT',  'Laringotraqueitis Aviar', 3),
    ('MS',   'Mycoplasma synoviae', 4),
    ('MG',   'Mycoplasma gallisepticum', 5),
    ('AMPV', 'Pneumovirus Aviar', 6),
    ('IBD',  'Gumboro', 7)
ON CONFLICT DO NOTHING;

INSERT INTO public.serologia_laboratorio (codigo, nombre, orden) VALUES
    ('SERVET', 'SERVET', 1),
    ('ANIMED', 'ANIMED', 2),
    ('UNAL',   'UNAL', 3),
    ('BIOARA', 'BIOARA', 4),
    ('CEVA',   'CEVA', 5),
    ('ATP',    'ATP', 6)
ON CONFLICT DO NOTHING;

INSERT INTO public.serologia_kit (codigo, nombre, orden) VALUES
    ('IDEXX',       'IDEXX', 1),
    ('BIOCHEK',     'BioChek', 2),
    ('IDVET',       'ID.VET', 3),
    ('IDVET_IDEXX', 'ID.VET (hom. IDEXX)', 4)
ON CONFLICT DO NOTHING;

-- ----------------------------------------------------------------------------
-- 2. MEDICIONES DE SEROLOGÍA (1 fila = 1 medición / envío de formulario)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.serologia_medicion (
    id serial PRIMARY KEY,
    fecha date NOT NULL,
    codigo_historia varchar(80) NOT NULL,
    id_lote integer NOT NULL
        REFERENCES public.cabecera_lotes(id) ON DELETE RESTRICT,
    sububicacion_galpon varchar(120),
    semana smallint NOT NULL,
    id_enfermedad integer NOT NULL
        REFERENCES public.serologia_enfermedad(id) ON DELETE RESTRICT,
    id_laboratorio integer NOT NULL
        REFERENCES public.serologia_laboratorio(id) ON DELETE RESTRICT,
    id_kit integer NOT NULL
        REFERENCES public.serologia_kit(id) ON DELETE RESTRICT,
    media_g numeric(12,2) NOT NULL,
    cv_pct numeric(6,2) NOT NULL,
    minimo numeric(12,2) NOT NULL,
    maximo numeric(12,2) NOT NULL,
    g0 smallint NOT NULL DEFAULT 0,
    g1 smallint NOT NULL DEFAULT 0,
    g2 smallint NOT NULL DEFAULT 0,
    g3 smallint NOT NULL DEFAULT 0,
    g4 smallint NOT NULL DEFAULT 0,
    g5 smallint NOT NULL DEFAULT 0,
    g6 smallint NOT NULL DEFAULT 0,
    g7 smallint NOT NULL DEFAULT 0,
    g8 smallint NOT NULL DEFAULT 0,
    g9 smallint NOT NULL DEFAULT 0,
    g10 smallint NOT NULL DEFAULT 0,
    g11 smallint NOT NULL DEFAULT 0,
    g12 smallint NOT NULL DEFAULT 0,
    g13 smallint NOT NULL DEFAULT 0,
    g14 smallint NOT NULL DEFAULT 0,
    g15 smallint NOT NULL DEFAULT 0,
    g16 smallint NOT NULL DEFAULT 0,
    g17 smallint NOT NULL DEFAULT 0,
    g18 smallint NOT NULL DEFAULT 0,
    observaciones varchar(500),
    creado_por integer REFERENCES public.usuarios(id) ON DELETE SET NULL,
    actualizado_por integer REFERENCES public.usuarios(id) ON DELETE SET NULL,
    anulado_por integer REFERENCES public.usuarios(id) ON DELETE SET NULL,
    creado_en timestamptz NOT NULL DEFAULT now(),
    actualizado_en timestamptz NOT NULL DEFAULT now(),
    anulado_en timestamptz,
    motivo_anulacion varchar(300),
    CONSTRAINT ck_serologia_fecha_min CHECK (fecha >= DATE '2020-01-01'),
    CONSTRAINT ck_serologia_codigo CHECK (btrim(codigo_historia) <> ''),
    CONSTRAINT ck_serologia_semana CHECK (semana BETWEEN 1 AND 120),
    CONSTRAINT ck_serologia_media_g CHECK (media_g >= 0),
    CONSTRAINT ck_serologia_cv CHECK (cv_pct >= 0),
    CONSTRAINT ck_serologia_minmax CHECK (
        minimo >= 0 AND maximo >= 0
        AND minimo <= media_g AND media_g <= maximo
    ),
    CONSTRAINT ck_serologia_histograma CHECK (
        g0 >= 0 AND g1 >= 0 AND g2 >= 0 AND g3 >= 0 AND g4 >= 0 AND
        g5 >= 0 AND g6 >= 0 AND g7 >= 0 AND g8 >= 0 AND g9 >= 0 AND
        g10 >= 0 AND g11 >= 0 AND g12 >= 0 AND g13 >= 0 AND g14 >= 0 AND
        g15 >= 0 AND g16 >= 0 AND g17 >= 0 AND g18 >= 0
    )
);

COMMENT ON TABLE public.serologia_medicion IS
    'Una fila por medición individual de serología (lote, semana, enfermedad, laboratorio y kit).';

COMMENT ON COLUMN public.serologia_medicion.sububicacion_galpon IS
    'Galpón o sububicación complementaria opcional (ej. 73-10, 64-11 LAT, 12 y 14).';

-- Anti-duplicados lógico estricto para mediciones no anuladas.
CREATE UNIQUE INDEX IF NOT EXISTS uq_serologia_medicion_natural
    ON public.serologia_medicion (
        upper(btrim(codigo_historia)),
        id_lote,
        coalesce(upper(btrim(sububicacion_galpon)), ''),
        semana,
        id_enfermedad,
        id_kit
    )
    WHERE anulado_en IS NULL;

CREATE INDEX IF NOT EXISTS idx_serologia_medicion_fecha
    ON public.serologia_medicion (fecha)
    WHERE anulado_en IS NULL;
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_lote
    ON public.serologia_medicion (id_lote, id_enfermedad)
    WHERE anulado_en IS NULL;
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_semana
    ON public.serologia_medicion (id_enfermedad, semana)
    WHERE anulado_en IS NULL;
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_kit
    ON public.serologia_medicion (id_kit);
CREATE INDEX IF NOT EXISTS idx_serologia_medicion_lab
    ON public.serologia_medicion (id_laboratorio);

-- ----------------------------------------------------------------------------
-- 3. ADJUNTO PDF OPCIONAL (1 por medición)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.serologia_adjunto (
    id serial PRIMARY KEY,
    id_medicion integer NOT NULL UNIQUE
        REFERENCES public.serologia_medicion(id) ON DELETE CASCADE,
    nombre_original varchar(255) NOT NULL,
    nombre_archivo varchar(255) NOT NULL UNIQUE,
    ruta_relativa varchar(500) NOT NULL,
    mime varchar(80) NOT NULL DEFAULT 'application/pdf',
    tamano_bytes integer NOT NULL CHECK (tamano_bytes > 0),
    hash_sha256 char(64) NOT NULL,
    subido_por integer REFERENCES public.usuarios(id) ON DELETE SET NULL,
    creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_serologia_adjunto_hash
    ON public.serologia_adjunto (hash_sha256);

COMMENT ON TABLE public.serologia_adjunto IS
    'Respaldo PDF opcional de la medición. El archivo físico vive fuera de la carpeta pública.';

-- ----------------------------------------------------------------------------
-- 4. VISTAS DE LECTURA
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.vw_serologia_medicion AS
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

COMMENT ON VIEW public.vw_serologia_medicion IS
    'Vista base de mediciones con lote, empresa, catálogos, adjunto y total de sueros.';

CREATE OR REPLACE VIEW public.vw_serologia_banda_edad AS
SELECT
    id_enfermedad,
    id_kit,
    semana,
    COUNT(*)::integer AS n_mediciones,
    AVG(media_g)::numeric(12,2) AS promedio_media_g,
    AVG(minimo)::numeric(12,2) AS promedio_minimo,
    AVG(maximo)::numeric(12,2) AS promedio_maximo,
    AVG(cv_pct)::numeric(6,2) AS promedio_cv
FROM public.serologia_medicion
WHERE anulado_en IS NULL
GROUP BY id_enfermedad, id_kit, semana;

COMMENT ON VIEW public.vw_serologia_banda_edad IS
    'Banda histórica promedio por enfermedad, kit y semana; el filtro por laboratorio se aplica dinámicamente en consulta.';

COMMIT;
