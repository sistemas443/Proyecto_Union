-- 2026-12-31: Salud ocupacional como pestaña con historial de exámenes médicos
-- Anualmente se registra el examen médico ocupacional del colaborador.
-- Los campos de "último examen" de colaboradores se conservan como espejo del
-- registro más reciente (para ficha y reportes); la fuente de verdad es esta tabla.

CREATE TABLE IF NOT EXISTS colaborador_examenes_medicos (
    id                  BIGSERIAL PRIMARY KEY,
    colaborador_id      BIGINT NOT NULL REFERENCES colaboradores(id) ON DELETE CASCADE,
    fecha_examen        DATE NOT NULL,
    tipo_examen         VARCHAR(50) NOT NULL,
    resultado           VARCHAR(50),
    factor_riesgo_cardiovascular VARCHAR(30),
    restricciones_medicas        TEXT,
    alergias_conocidas           TEXT,
    medicamentos_uso_continuo    TEXT,
    enfermedades_cronicas        TEXT,
    examen_visual_fecha          DATE,
    examen_visual_resultado      VARCHAR(50),
    examen_auditivo_fecha        DATE,
    examen_auditivo_resultado    VARCHAR(50),
    espirometria_fecha           DATE,
    espirometria_resultado       VARCHAR(50),
    observaciones       TEXT,
    creado_por          BIGINT,
    creado_en           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_por     BIGINT,
    actualizado_en      TIMESTAMP,
    eliminado_en        TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_colab_examenes_colaborador
    ON colaborador_examenes_medicos (colaborador_id)
    WHERE eliminado_en IS NULL;

-- Semilla: si algún colaborador tiene datos en las columnas históricas de
-- "último examen" y aún no tiene registros, se crea su primer registro.
INSERT INTO colaborador_examenes_medicos (
    colaborador_id, fecha_examen, tipo_examen, resultado,
    factor_riesgo_cardiovascular, restricciones_medicas, alergias_conocidas,
    medicamentos_uso_continuo, enfermedades_cronicas,
    examen_visual_fecha, examen_visual_resultado,
    examen_auditivo_fecha, examen_auditivo_resultado,
    espirometria_fecha, espirometria_resultado
)
SELECT
    c.id,
    COALESCE(
        c.fecha_ultimo_examen_medico,
        c.examen_visual_fecha, c.examen_auditivo_fecha, c.espirometria_fecha,
        c.fecha_ingreso, CURRENT_DATE
    ),
    COALESCE(NULLIF(TRIM(c.tipo_ultimo_examen), ''), 'Periódico'),
    NULLIF(TRIM(c.resultado_examen), ''),
    NULLIF(TRIM(c.factor_riesgo_cardiovascular), ''),
    NULLIF(TRIM(c.restricciones_medicas), ''),
    NULLIF(TRIM(c.alergias_conocidas), ''),
    NULLIF(TRIM(c.medicamentos_uso_continuo), ''),
    NULLIF(TRIM(c.enfermedades_cronicas), ''),
    c.examen_visual_fecha,
    NULLIF(TRIM(c.examen_visual_resultado), ''),
    c.examen_auditivo_fecha,
    NULLIF(TRIM(c.examen_auditivo_resultado), ''),
    c.espirometria_fecha,
    NULLIF(TRIM(c.espirometria_resultado), '')
FROM colaboradores c
WHERE c.eliminado_en IS NULL
  AND (
      c.fecha_ultimo_examen_medico IS NOT NULL
      OR NULLIF(TRIM(c.tipo_ultimo_examen), '') IS NOT NULL
      OR NULLIF(TRIM(c.resultado_examen), '') IS NOT NULL
      OR NULLIF(TRIM(c.factor_riesgo_cardiovascular), '') IS NOT NULL
      OR NULLIF(TRIM(c.restricciones_medicas), '') IS NOT NULL
      OR NULLIF(TRIM(c.alergias_conocidas), '') IS NOT NULL
      OR NULLIF(TRIM(c.medicamentos_uso_continuo), '') IS NOT NULL
      OR c.examen_visual_fecha IS NOT NULL OR NULLIF(TRIM(c.examen_visual_resultado), '') IS NOT NULL
      OR c.examen_auditivo_fecha IS NOT NULL OR NULLIF(TRIM(c.examen_auditivo_resultado), '') IS NOT NULL
      OR c.espirometria_fecha IS NOT NULL OR NULLIF(TRIM(c.espirometria_resultado), '') IS NOT NULL
  )
  AND NOT EXISTS (
      SELECT 1 FROM colaborador_examenes_medicos e
      WHERE e.colaborador_id = c.id AND e.eliminado_en IS NULL
  );
