-- 2026-12-31: normalizar opciones seleccionables de Talento Humano
-- Todas las opciones de listas (catálogos y valores fijos) quedan en MAYÚSCULAS
-- y sin tildes para que indicadores y filtros no se dividan por variantes.
--
-- 1) Catálogos (áreas, ciudades, departamentos, EPS, ARL, fondos, etc.)
-- 2) Valores de opciones guardados en colaboradores y tablas hijas
-- 3) CHECK constraints recreados con los nuevos valores permitidos

BEGIN;

CREATE OR REPLACE FUNCTION _th_norm_opcion(txt TEXT) RETURNS TEXT
LANGUAGE sql IMMUTABLE AS $$
    SELECT upper(translate(
        trim(txt),
        'ÁÉÍÓÚÜÑáéíóúüñÀÈÌÒÙàèìòù',
        'AEIOUUNaeiouunAEIOUaeiou'
    ))
$$;

-- ------------------------------------------------------------
-- 1) Eliminar registros de catálogo que colisionarían al normalizar
--    (p. ej. CHIMA y CHIMÁ). Se conserva el de menor id.
-- ------------------------------------------------------------
DELETE FROM areas c WHERE EXISTS (
    SELECT 1 FROM areas c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM eps c WHERE EXISTS (
    SELECT 1 FROM eps c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM arl c WHERE EXISTS (
    SELECT 1 FROM arl c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM tallas_camisa c WHERE EXISTS (
    SELECT 1 FROM tallas_camisa c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM tallas_pantalon c WHERE EXISTS (
    SELECT 1 FROM tallas_pantalon c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM tallas_botas c WHERE EXISTS (
    SELECT 1 FROM tallas_botas c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM tallas_casco c WHERE EXISTS (
    SELECT 1 FROM tallas_casco c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM departamentos c WHERE EXISTS (
    SELECT 1 FROM departamentos c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM ciudades c WHERE EXISTS (
    SELECT 1 FROM ciudades c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM departamentos_nacimiento c WHERE EXISTS (
    SELECT 1 FROM departamentos_nacimiento c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM paises_nacimiento c WHERE EXISTS (
    SELECT 1 FROM paises_nacimiento c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM nacionalidades c WHERE EXISTS (
    SELECT 1 FROM nacionalidades c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM religiones c WHERE EXISTS (
    SELECT 1 FROM religiones c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM fondos_pension c WHERE EXISTS (
    SELECT 1 FROM fondos_pension c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM fondos_cesantias c WHERE EXISTS (
    SELECT 1 FROM fondos_cesantias c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM cajas_compensacion c WHERE EXISTS (
    SELECT 1 FROM cajas_compensacion c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM bancos c WHERE EXISTS (
    SELECT 1 FROM bancos c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));
DELETE FROM lugares_expedicion c WHERE EXISTS (
    SELECT 1 FROM lugares_expedicion c2 WHERE c2.id < c.id
      AND _th_norm_opcion(c2.nombre) = _th_norm_opcion(c.nombre));

-- ------------------------------------------------------------
-- 2) Quitar CHECK constraints que se van a actualizar
-- ------------------------------------------------------------
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_estado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_estado_civil_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_etnia_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_examen_auditivo_resultado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_examen_visual_resultado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_espirometria_resultado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_factor_riesgo_cardiovascular_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_nivel_educativo_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_prueba_covid_resultado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_radiografia_torax_resultado_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_resultado_examen_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_contrato_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_cuenta_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_discapacidad_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_ultimo_examen_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_vinculacion_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_vivienda_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_tipo_vivienda_detalle_check;
ALTER TABLE colaboradores DROP CONSTRAINT IF EXISTS colaboradores_transporte_tipo_check;

ALTER TABLE colaborador_documentos DROP CONSTRAINT IF EXISTS colaborador_documentos_tipo_documento_check;
ALTER TABLE colaborador_estudios DROP CONSTRAINT IF EXISTS colaborador_estudios_nivel_check;
ALTER TABLE colaborador_cursos DROP CONSTRAINT IF EXISTS colaborador_cursos_modalidad_check;

-- ------------------------------------------------------------
-- 3) Normalizar nombres de catálogos
-- ------------------------------------------------------------
UPDATE areas                  SET nombre = _th_norm_opcion(nombre);
UPDATE eps                    SET nombre = _th_norm_opcion(nombre);
UPDATE arl                    SET nombre = _th_norm_opcion(nombre);
UPDATE tallas_camisa          SET nombre = _th_norm_opcion(nombre);
UPDATE tallas_pantalon        SET nombre = _th_norm_opcion(nombre);
UPDATE tallas_botas           SET nombre = _th_norm_opcion(nombre);
UPDATE tallas_casco           SET nombre = _th_norm_opcion(nombre);
UPDATE departamentos          SET nombre = _th_norm_opcion(nombre);
UPDATE ciudades               SET nombre = _th_norm_opcion(nombre);
UPDATE departamentos_nacimiento SET nombre = _th_norm_opcion(nombre);
UPDATE paises_nacimiento      SET nombre = _th_norm_opcion(nombre);
UPDATE nacionalidades         SET nombre = _th_norm_opcion(nombre);
UPDATE religiones             SET nombre = _th_norm_opcion(nombre);
UPDATE fondos_pension         SET nombre = _th_norm_opcion(nombre);
UPDATE fondos_cesantias       SET nombre = _th_norm_opcion(nombre);
UPDATE cajas_compensacion     SET nombre = _th_norm_opcion(nombre);
UPDATE bancos                 SET nombre = _th_norm_opcion(nombre);
UPDATE lugares_expedicion     SET nombre = _th_norm_opcion(nombre);

-- ------------------------------------------------------------
-- 4) Normalizar valores guardados
-- ------------------------------------------------------------
UPDATE colaboradores SET
    tipo_doc                  = _th_norm_opcion(tipo_doc),
    genero                    = _th_norm_opcion(genero),
    estado_civil              = _th_norm_opcion(estado_civil),
    zona                      = _th_norm_opcion(zona),
    tipo_contrato             = _th_norm_opcion(tipo_contrato),
    tipo_vinculacion          = _th_norm_opcion(tipo_vinculacion),
    estado                    = _th_norm_opcion(estado),
    tipo_cuenta               = _th_norm_opcion(tipo_cuenta),
    nivel_educativo           = _th_norm_opcion(nivel_educativo),
    pais_origen               = _th_norm_opcion(pais_origen),
    etnia                     = _th_norm_opcion(etnia),
    tipo_vivienda             = _th_norm_opcion(tipo_vivienda),
    tipo_vivienda_detalle     = _th_norm_opcion(tipo_vivienda_detalle),
    transporte_tipo           = _th_norm_opcion(transporte_tipo),
    tipo_discapacidad         = _th_norm_opcion(tipo_discapacidad),
    servicios_publicos        = _th_norm_opcion(servicios_publicos),
    sede_planta               = _th_norm_opcion(sede_planta),
    area                      = _th_norm_opcion(area),
    ciudad                    = _th_norm_opcion(ciudad),
    departamento              = _th_norm_opcion(departamento),
    lugar_nacimiento_ciudad   = _th_norm_opcion(lugar_nacimiento_ciudad),
    lugar_nacimiento_departamento = _th_norm_opcion(lugar_nacimiento_departamento),
    lugar_nacimiento_pais     = _th_norm_opcion(lugar_nacimiento_pais),
    nacionalidad              = _th_norm_opcion(nacionalidad),
    religion                  = _th_norm_opcion(religion),
    eps                       = _th_norm_opcion(eps),
    arl                       = _th_norm_opcion(arl),
    fondo_pension             = _th_norm_opcion(fondo_pension),
    fondo_cesantias           = _th_norm_opcion(fondo_cesantias),
    caja_compensacion         = _th_norm_opcion(caja_compensacion),
    banco                     = _th_norm_opcion(banco),
    lugar_expedicion_doc      = _th_norm_opcion(lugar_expedicion_doc),
    talla_camisa              = _th_norm_opcion(talla_camisa),
    talla_pantalon            = _th_norm_opcion(talla_pantalon),
    talla_botas               = _th_norm_opcion(talla_botas),
    talla_casco               = _th_norm_opcion(talla_casco),
    tipo_ultimo_examen        = _th_norm_opcion(tipo_ultimo_examen),
    resultado_examen          = _th_norm_opcion(resultado_examen),
    factor_riesgo_cardiovascular = _th_norm_opcion(factor_riesgo_cardiovascular),
    examen_visual_resultado   = _th_norm_opcion(examen_visual_resultado),
    examen_auditivo_resultado = _th_norm_opcion(examen_auditivo_resultado),
    espirometria_resultado    = _th_norm_opcion(espirometria_resultado),
    prueba_covid_resultado    = _th_norm_opcion(prueba_covid_resultado),
    radiografia_torax_resultado = _th_norm_opcion(radiografia_torax_resultado);

UPDATE usuarios                 SET area = _th_norm_opcion(area) WHERE area IS NOT NULL;
UPDATE evaluaciones_desempeno   SET area = _th_norm_opcion(area) WHERE area IS NOT NULL;
UPDATE indicadores_evaluacion   SET area = _th_norm_opcion(area) WHERE area IS NOT NULL;
UPDATE cabecera_lotes           SET ciudad = _th_norm_opcion(ciudad) WHERE ciudad IS NOT NULL;

UPDATE colaborador_capacitaciones SET tipo_capacitacion = _th_norm_opcion(tipo_capacitacion);
UPDATE colaborador_experiencia    SET motivo_retiro = _th_norm_opcion(motivo_retiro);
UPDATE colaborador_familiares     SET tipo_familiar = _th_norm_opcion(tipo_familiar),
                                      tipo_documento = _th_norm_opcion(tipo_documento);
UPDATE colaborador_documentos     SET tipo_documento = _th_norm_opcion(tipo_documento);
UPDATE colaborador_estudios       SET nivel = _th_norm_opcion(nivel) WHERE nivel IS NOT NULL;
UPDATE colaborador_cursos         SET modalidad = _th_norm_opcion(modalidad) WHERE modalidad IS NOT NULL;
UPDATE colaborador_examenes_medicos SET
    tipo_examen                  = _th_norm_opcion(tipo_examen),
    resultado                    = _th_norm_opcion(resultado),
    factor_riesgo_cardiovascular = _th_norm_opcion(factor_riesgo_cardiovascular),
    examen_visual_resultado      = _th_norm_opcion(examen_visual_resultado),
    examen_auditivo_resultado    = _th_norm_opcion(examen_auditivo_resultado),
    espirometria_resultado       = _th_norm_opcion(espirometria_resultado);

-- ------------------------------------------------------------
-- 5) Recrear CHECK constraints con valores en MAYÚSCULAS sin tilde
-- ------------------------------------------------------------
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_estado_check
    CHECK (estado IN ('ACTIVO', 'RETIRADO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_estado_civil_check
    CHECK (estado_civil IN ('SOLTERO', 'CASADO', 'UNION LIBRE', 'SEPARADO', 'DIVORCIADO', 'VIUDO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_etnia_check
    CHECK (etnia IN ('NINGUNA', 'INDIGENA', 'RAIZAL', 'PALENQUERO', 'NEGRO/AFRO', 'ROM', 'OTRO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_nivel_educativo_check
    CHECK (nivel_educativo IN ('NINGUNO', 'PRIMARIA', 'SECUNDARIA', 'TECNICO', 'TECNOLOGO', 'PROFESIONAL',
                               'ESPECIALIZACION', 'MAESTRIA', 'DOCTORADO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_contrato_check
    CHECK (tipo_contrato IN ('INDEFINIDO', 'FIJO', 'OBRA', 'APRENDIZAJE', 'PRESTACION SERVICIOS', 'TEMPORAL'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_cuenta_check
    CHECK (tipo_cuenta IN ('AHORROS', 'CORRIENTE'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_vinculacion_check
    CHECK (tipo_vinculacion IN ('EMPLEADO', 'CONTRATISTA', 'APRENDIZ', 'PRACTICANTE', 'TEMPORAL', 'MISIONERO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_vivienda_check
    CHECK (tipo_vivienda IN ('PROPIA', 'ARRIENDO', 'FAMILIAR', 'EMPRESA', 'OTRA'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_vivienda_detalle_check
    CHECK (tipo_vivienda_detalle IN ('CASA', 'APARTAMENTO', 'FINCA', 'HABITACION', 'OTRO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_transporte_tipo_check
    CHECK (transporte_tipo IN ('PROPIO', 'PUBLICO', 'EMPRESA', 'MIXTO', 'BICICLETA', 'CAMINANDO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_discapacidad_check
    CHECK (tipo_discapacidad IS NULL OR tipo_discapacidad ~
           '^(FISICA|SENSORIAL|MENTAL|MULTIPLE|OTRA)(, (FISICA|SENSORIAL|MENTAL|MULTIPLE|OTRA))*$');
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_tipo_ultimo_examen_check
    CHECK (tipo_ultimo_examen IN ('INGRESO', 'PERIODICO', 'RETIRO', 'CAMBIO CARGO', 'POST INCAPACIDAD', 'POST LICENCIA'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_resultado_examen_check
    CHECK (resultado_examen IN ('APTO', 'APTO CON RESTRICCIONES', 'NO APTO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_factor_riesgo_cardiovascular_check
    CHECK (factor_riesgo_cardiovascular IN ('BAJO', 'MODERADO', 'ALTO', 'MUY ALTO'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_examen_visual_resultado_check
    CHECK (examen_visual_resultado IN ('NORMAL', 'CON CORRECCION', 'ANORMAL'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_examen_auditivo_resultado_check
    CHECK (examen_auditivo_resultado IN ('NORMAL', 'HIPOACUSIA LEVE', 'HIPOACUSIA MODERADA', 'HIPOACUSIA SEVERA', 'ANORMAL'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_espirometria_resultado_check
    CHECK (espirometria_resultado IN ('NORMAL', 'OBSTRUCTIVO LEVE', 'OBSTRUCTIVO MODERADO', 'OBSTRUCTIVO SEVERO', 'RESTRICTIVO', 'ANORMAL'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_prueba_covid_resultado_check
    CHECK (prueba_covid_resultado IN ('POSITIVO', 'NEGATIVO', 'NO REALIZADA'));
ALTER TABLE colaboradores ADD CONSTRAINT colaboradores_radiografia_torax_resultado_check
    CHECK (radiografia_torax_resultado IN ('NORMAL', 'ANORMAL'));

ALTER TABLE colaborador_documentos ADD CONSTRAINT colaborador_documentos_tipo_documento_check
    CHECK (tipo_documento IN ('CONTRATO', 'HOJA DE VIDA', 'EXAMENES MEDICOS', 'CERTIFICADO LABORAL',
        'CURSO CAPACITACION', 'CARNE VACUNACION', 'ARL', 'EPS', 'FONDO PENSION', 'FONDO CESANTIAS',
        'CUENTA BANCARIA', 'LICENCIA CONDUCCION', 'PASAPORTE', 'ANTECEDENTES PENALES',
        'REFERENCIA PERSONAL', 'REFERENCIA FAMILIAR', 'OTRO'));
ALTER TABLE colaborador_estudios ADD CONSTRAINT colaborador_estudios_nivel_check
    CHECK (nivel IN ('PRIMARIA', 'SECUNDARIA', 'TECNICO', 'TECNOLOGO', 'PROFESIONAL',
                     'ESPECIALIZACION', 'MAESTRIA', 'DOCTORADO', 'CURSO LIBRE', 'DIPLOMADO'));
ALTER TABLE colaborador_cursos ADD CONSTRAINT colaborador_cursos_modalidad_check
    CHECK (modalidad IN ('PRESENCIAL', 'VIRTUAL', 'HIBRIDO'));

DROP FUNCTION IF EXISTS _th_norm_opcion(TEXT);

COMMIT;
