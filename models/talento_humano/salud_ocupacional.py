# models/talento_humano/salud_ocupacional.py
"""Modelo de exámenes médicos ocupacionales del colaborador (historial anual)."""
import psycopg2
import psycopg2.extras

from models.base import get_db_connection, parse_empty
from models.talento_humano.colaborador import Colaborador
from models.talento_humano.texto import normalizar_opcion


# Columnas que se mantienen espejadas en `colaboradores` con el examen más reciente
_COLUMNAS_ESPEJO = (
    'fecha_ultimo_examen_medico', 'tipo_ultimo_examen', 'resultado_examen',
    'factor_riesgo_cardiovascular', 'restricciones_medicas', 'alergias_conocidas',
    'medicamentos_uso_continuo', 'enfermedades_cronicas',
    'examen_visual_fecha', 'examen_visual_resultado',
    'examen_auditivo_fecha', 'examen_auditivo_resultado',
    'espirometria_fecha', 'espirometria_resultado',
)

_CAMPOS_TEXTO = (
    'resultado', 'factor_riesgo_cardiovascular', 'restricciones_medicas',
    'alergias_conocidas', 'medicamentos_uso_continuo', 'enfermedades_cronicas',
    'examen_visual_resultado', 'examen_auditivo_resultado', 'espirometria_resultado',
    'observaciones',
)

_CAMPOS_FECHA = (
    'fecha_examen', 'examen_visual_fecha', 'examen_auditivo_fecha', 'espirometria_fecha',
)


def asegurar_esquema():
    """Crea la tabla del historial de exámenes médicos si no existe (idempotente)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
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
                )
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_colab_examenes_colaborador
                    ON colaborador_examenes_medicos (colaborador_id)
                    WHERE eliminado_en IS NULL
            """)
        conn.commit()
    finally:
        conn.close()


class ExamenMedico:
    """CRUD de exámenes médicos ocupacionales por colaborador."""

    TIPOS_EXAMEN = Colaborador.TIPOS_EXAMEN
    RESULTADOS_EXAMEN = Colaborador.RESULTADOS_EXAMEN
    RIESGOS_CARDIOVASCULAR = Colaborador.RIESGOS_CARDIOVASCULAR

    @staticmethod
    def get_all(colaborador_id: int) -> list:
        """Historial de exámenes del colaborador (más reciente primero)."""
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute("""
                    SELECT id, colaborador_id, fecha_examen, tipo_examen, resultado,
                           factor_riesgo_cardiovascular, restricciones_medicas,
                           alergias_conocidas, medicamentos_uso_continuo, enfermedades_cronicas,
                           examen_visual_fecha, examen_visual_resultado,
                           examen_auditivo_fecha, examen_auditivo_resultado,
                           espirometria_fecha, espirometria_resultado,
                           observaciones, creado_por, creado_en,
                           actualizado_por, actualizado_en
                    FROM colaborador_examenes_medicos
                    WHERE colaborador_id = %s AND eliminado_en IS NULL
                    ORDER BY fecha_examen DESC, id DESC
                """, (colaborador_id,))
                return cur.fetchall()
        finally:
            conn.close()

    @staticmethod
    def get_by_id(examen_id: int) -> dict | None:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute("""
                    SELECT * FROM colaborador_examenes_medicos
                    WHERE id = %s AND eliminado_en IS NULL
                """, (examen_id,))
                row = cur.fetchone()
                return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def _validar(data: dict) -> dict:
        """Normaliza y valida los campos recibidos."""
        fecha = parse_empty(data.get('fecha_examen'))
        if not fecha:
            raise ValueError('La fecha del examen es obligatoria')
        tipo = normalizar_opcion(parse_empty(data.get('tipo_examen')))
        if tipo not in ExamenMedico.TIPOS_EXAMEN:
            raise ValueError(f'Tipo de examen no válido: {tipo}')
        resultado = normalizar_opcion(parse_empty(data.get('resultado')))
        if resultado and resultado not in ExamenMedico.RESULTADOS_EXAMEN:
            raise ValueError(f'Resultado de examen no válido: {resultado}')
        riesgo = normalizar_opcion(parse_empty(data.get('factor_riesgo_cardiovascular')))
        if riesgo and riesgo not in ExamenMedico.RIESGOS_CARDIOVASCULAR:
            raise ValueError(f'Riesgo cardiovascular no válido: {riesgo}')

        limpio = {'fecha_examen': fecha, 'tipo_examen': tipo}
        for campo in _CAMPOS_FECHA:
            if campo != 'fecha_examen':
                limpio[campo] = parse_empty(data.get(campo))
        for campo in _CAMPOS_TEXTO:
            if campo.endswith('_resultado') or campo == 'factor_riesgo_cardiovascular':
                limpio[campo] = normalizar_opcion(parse_empty(data.get(campo)))
            elif campo == 'resultado':
                limpio[campo] = resultado
            else:
                limpio[campo] = parse_empty(data.get(campo))
        return limpio

    @staticmethod
    def _sincronizar_espejo(cur, colaborador_id: int):
        """Copia el examen más reciente a las columnas históricas de `colaboradores`."""
        cur.execute("""
            SELECT fecha_examen, tipo_examen, resultado,
                   factor_riesgo_cardiovascular, restricciones_medicas,
                   alergias_conocidas, medicamentos_uso_continuo, enfermedades_cronicas,
                   examen_visual_fecha, examen_visual_resultado,
                   examen_auditivo_fecha, examen_auditivo_resultado,
                   espirometria_fecha, espirometria_resultado
            FROM colaborador_examenes_medicos
            WHERE colaborador_id = %s AND eliminado_en IS NULL
            ORDER BY fecha_examen DESC, id DESC
            LIMIT 1
        """, (colaborador_id,))
        ultimo = cur.fetchone()

        sets = ', '.join(f'{c} = %s' for c in _COLUMNAS_ESPEJO)
        if ultimo:
            valores = list(ultimo) + [colaborador_id]
        else:
            valores = [None] * len(_COLUMNAS_ESPEJO) + [colaborador_id]
        cur.execute(f"UPDATE colaboradores SET {sets} WHERE id = %s", valores)

    @staticmethod
    def sincronizar_ultimo(colaborador_id: int):
        """Recalcula el espejo de `colaboradores` en una conexión propia."""
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                ExamenMedico._sincronizar_espejo(cur, colaborador_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def create(data: dict, usuario_id: int) -> int:
        limpio = ExamenMedico._validar(data)
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO colaborador_examenes_medicos (
                        colaborador_id, fecha_examen, tipo_examen, resultado,
                        factor_riesgo_cardiovascular, restricciones_medicas, alergias_conocidas,
                        medicamentos_uso_continuo, enfermedades_cronicas,
                        examen_visual_fecha, examen_visual_resultado,
                        examen_auditivo_fecha, examen_auditivo_resultado,
                        espirometria_fecha, espirometria_resultado,
                        observaciones, creado_por, actualizado_por
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    ) RETURNING id
                """, (
                    data['colaborador_id'], limpio['fecha_examen'], limpio['tipo_examen'],
                    limpio['resultado'], limpio['factor_riesgo_cardiovascular'],
                    limpio['restricciones_medicas'], limpio['alergias_conocidas'],
                    limpio['medicamentos_uso_continuo'], limpio['enfermedades_cronicas'],
                    limpio['examen_visual_fecha'], limpio['examen_visual_resultado'],
                    limpio['examen_auditivo_fecha'], limpio['examen_auditivo_resultado'],
                    limpio['espirometria_fecha'], limpio['espirometria_resultado'],
                    limpio['observaciones'], usuario_id, usuario_id,
                ))
                nuevo_id = cur.fetchone()[0]
                ExamenMedico._sincronizar_espejo(cur, data['colaborador_id'])
                conn.commit()
                return nuevo_id
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def update(examen_id: int, data: dict, usuario_id: int) -> bool:
        limpio = ExamenMedico._validar(data)
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT colaborador_id FROM colaborador_examenes_medicos
                    WHERE id = %s AND eliminado_en IS NULL
                """, (examen_id,))
                actual = cur.fetchone()
                if not actual:
                    return False
                colaborador_id = actual[0]

                cur.execute("""
                    UPDATE colaborador_examenes_medicos SET
                        fecha_examen = %s, tipo_examen = %s, resultado = %s,
                        factor_riesgo_cardiovascular = %s, restricciones_medicas = %s,
                        alergias_conocidas = %s, medicamentos_uso_continuo = %s,
                        enfermedades_cronicas = %s,
                        examen_visual_fecha = %s, examen_visual_resultado = %s,
                        examen_auditivo_fecha = %s, examen_auditivo_resultado = %s,
                        espirometria_fecha = %s, espirometria_resultado = %s,
                        observaciones = %s, actualizado_por = %s, actualizado_en = CURRENT_TIMESTAMP
                    WHERE id = %s
                """, (
                    limpio['fecha_examen'], limpio['tipo_examen'], limpio['resultado'],
                    limpio['factor_riesgo_cardiovascular'], limpio['restricciones_medicas'],
                    limpio['alergias_conocidas'], limpio['medicamentos_uso_continuo'],
                    limpio['enfermedades_cronicas'],
                    limpio['examen_visual_fecha'], limpio['examen_visual_resultado'],
                    limpio['examen_auditivo_fecha'], limpio['examen_auditivo_resultado'],
                    limpio['espirometria_fecha'], limpio['espirometria_resultado'],
                    limpio['observaciones'], usuario_id, examen_id,
                ))
                ok = cur.rowcount > 0
                ExamenMedico._sincronizar_espejo(cur, colaborador_id)
                conn.commit()
                return ok
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def delete(examen_id: int, usuario_id: int = None) -> bool:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT colaborador_id FROM colaborador_examenes_medicos
                    WHERE id = %s AND eliminado_en IS NULL
                """, (examen_id,))
                actual = cur.fetchone()
                if not actual:
                    return False
                colaborador_id = actual[0]

                cur.execute("""
                    UPDATE colaborador_examenes_medicos
                    SET eliminado_en = CURRENT_TIMESTAMP,
                        actualizado_por = %s,
                        actualizado_en = CURRENT_TIMESTAMP
                    WHERE id = %s
                """, (usuario_id, examen_id))
                ok = cur.rowcount > 0
                ExamenMedico._sincronizar_espejo(cur, colaborador_id)
                conn.commit()
                return ok
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
