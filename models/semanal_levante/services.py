# models/semanal_levante/services.py
from datetime import datetime, timedelta

import psycopg2.extras

from models.base import (get_db_connection, parse_empty, to_float_safe,
                         redondear, a_numero)
from models.semanal_levante.schemas import COLUMNAS_PERMITIDAS
from models.semanal_levante import model
from models.cabecera.model import fetch_cabecera_by_lote


def _resumen_diario_por_semana(id_lote, cur):
    """Totales de data_diario agrupados por semana (1 a 18) en una sola consulta.

    La base es remota y cada viaje cuesta ~200 ms. Antes se hacían hasta 4
    SELECT SUM por cada semana (72 viajes); así se conserva el mismo cálculo
    con un único viaje.
    """
    cur.execute("""
        SELECT ((dias - 1) / 7) + 1 AS semana,
               COALESCE(SUM(consumo_kg), 0) AS consumo_kg,
               COALESCE(SUM(mortalidad), 0) AS mortalidad,
               COALESCE(SUM(sel), 0) AS sel,
               COALESCE(SUM(otros), 0) AS otros
        FROM data_diario
        WHERE id_lote = %s AND dias BETWEEN 1 AND 126
        GROUP BY 1
    """, (id_lote,))
    resumen = {}
    for semana, consumo_kg, mortalidad, sel, otros in cur.fetchall():
        resumen[int(semana)] = (
            to_float_safe(consumo_kg),
            to_float_safe(mortalidad),
            to_float_safe(sel),
            to_float_safe(otros),
        )
    return resumen


def _parsear_fecha_recepcion(fecha_recepcion):
    """Devuelve la fecha de recepción como datetime, o None si no es válida."""
    if not fecha_recepcion or str(fecha_recepcion).strip().lower() in ('', 'none'):
        return None
    try:
        return datetime.strptime(str(fecha_recepcion)[:10], '%Y-%m-%d')
    except (ValueError, TypeError):
        return None


def completar_fechas_semanales(id_lote, fecha_recepcion):
    """Rellena la fecha de fin de semana en las filas que quedaron vacías.

    Pasa cuando al lote se le generó la estructura antes de registrar su fecha
    de recepción. Solo completa los valores vacíos: no altera fechas guardadas.
    Devuelve cuántas filas se completaron.
    """
    fecha_base = _parsear_fecha_recepcion(fecha_recepcion)
    if not id_lote or not fecha_base:
        return 0

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT COUNT(*) FROM semanal_levante "
            "WHERE id_lote = %s AND (fecha_fin_sem IS NULL OR fecha_fin_sem = '')",
            (id_lote,))
        if not cur.fetchone()[0]:
            return 0

        completadas = 0
        for semana in range(1, 19):
            fecha_str = (fecha_base + timedelta(days=(semana * 7) - 1)).strftime('%Y-%m-%d')
            cur.execute(
                "UPDATE semanal_levante SET fecha_fin_sem = %s "
                "WHERE id_lote = %s AND sem = %s "
                "AND (fecha_fin_sem IS NULL OR fecha_fin_sem = '')",
                (fecha_str, id_lote, semana))
            completadas += cur.rowcount

        conn.commit()
        if completadas:
            print(f"[LEVANTE] Fechas completadas: {completadas} fila(s) del lote {id_lote}")
        return completadas
    except Exception as e:
        conn.rollback()
        print(f"[ERROR COMPLETANDO FECHAS LEVANTE]: {e}")
        return 0
    finally:
        cur.close()
        conn.close()


def generar_estructura_semanal_levante(lote_nombre, fecha_recepcion, id_lote):
    # Validaciones iniciales para evitar procesar datos nulos
    if not id_lote or not lote_nombre:
        return

    # Sin fecha de recepcion no se generan semanas (lote registrado sin gestion).
    fecha_base = _parsear_fecha_recepcion(fecha_recepcion)
    if not fecha_base:
        return

    # Evita duplicar la estructura si el lote ya tiene semanas registradas,
    # pero completa las fechas que hayan quedado vacías.
    if model.count_semanal(id_lote) > 0:
        completar_fechas_semanales(id_lote, fecha_base)
        return

    # Genera los registros básicos para las 18 semanas de levante
    valores = []
    for i in range(18):
        semana_vida = i + 1
        # Calcula el último día de cada semana de vida
        fecha_str = (fecha_base + timedelta(days=(semana_vida * 7) - 1)).strftime('%Y-%m-%d')
        valores.append((lote_nombre, id_lote, fecha_str, semana_vida))

    try:
        model.insert_estructura_semanal(valores)
    except Exception as e:
        print(f"[ERROR INSERT ORIGINAL LEVANTE]: {e}")
        return

    # Tablas guía/estándar del manual genético para las 18 semanas
    guia_tab = [14, 21, 25, 30, 36, 44, 49, 56, 61, 64, 69, 72, 74, 77, 79, 82, 85, 0]
    guia_porc_tab = [0.4, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.6, 1.7, 1.8, 1.9, 2.0, 0.0]
    guia_peso_tab = [80, 145, 220, 320, 420, 520, 640, 760, 880, 995, 1105, 1205, 1295, 1365, 1445, 1510, 1590, 0]
    guia_unif_tab = [85, 85, 85, 80, 80, 80, 85, 85, 85, 85, 85, 85, 85, 85, 85, 85, 90, 0]
    guia_tarso_tab = [33, 40, 50, 58, 66, 72, 78, 83, 88, 92, 95, 98, 100, 101, 102, 103, 104, 105]
    guia_agua_tab = [28, 42, 50, 60, 73, 89, 98, 112, 122, 129, 137, 144, 148, 154, 158, 164, 170, 0]
    guia_ganan_tab = [45.0, 65.0, 75.0, 100.0, 100.0, 100.0, 120.0, 120.0, 120.0, 115.0, 110.0, 100.0, 90.0, 70.0, 80.0, 65.0, 80.0, 0.0]
    guia_conv_tab = [2.18, 2.26, 2.33, 2.10, 2.52, 3.08, 2.86, 3.27, 3.56, 3.90, 4.39, 5.04, 5.76, 7.70, 6.91, 8.83, 7.44, 0.0]
    
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Inyecta los valores de la guía genética en cada semana recién creada
        for i in range(18):
            semana_vida = i + 1
            cur.execute("""
                UPDATE semanal_levante 
                SET cons_tab = %s, porc_tab = %s, peso_tab = %s, unif_porc_uni = %s, 
                    t_tarso = %s, agua_tabla = %s, ganancia_ave = %s, conv_sem_tab = %s
                WHERE id_lote = %s AND sem = %s
            """, (guia_tab[i], guia_porc_tab[i], guia_peso_tab[i], guia_unif_tab[i], 
                  guia_tarso_tab[i], guia_agua_tab[i], guia_ganan_tab[i], guia_conv_tab[i], id_lote, semana_vida))
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"[ERROR INYECTANDO TAB LEVANTE]: {e}")
    finally:
        cur.close()
        conn.close()

def _marcar_cumplimiento(fila):
    """Marca las celdas reales según el dato sugerido por la tabla.

    Reglas (mismas del formato del Excel):
    - Peso real por debajo del peso tabla: rojo; igual o superior: verde.
    - Uniformidad real por debajo de la tabla: rojo; igual o superior: verde.
    - C.V. por encima de 7: rojo; 7 o menos: verde.
    - Tarsos reales por debajo de la tabla: rojo; igual o superior: verde.
    - Agua real por debajo de la tabla: rojo; igual o superior: verde.
    Una tabla en cero o vacía no se evalúa (queda sin color).
    """
    peso_tab = a_numero(fila.get('peso_ave_tab'))
    peso_real = a_numero(fila.get('peso_ave_real'))
    unif_tab = a_numero(fila.get('unif_porc_uni'))
    unif_real = a_numero(fila.get('unif_porc_unif'))
    cv = a_numero(fila.get('unif_cv'))
    tarso_tab = a_numero(fila.get('t_tarso'))
    tarso_real = a_numero(fila.get('t_tarso_r'))
    agua_tab = a_numero(fila.get('agua_tabla'))
    agua_real = a_numero(fila.get('cons_agua_real'))

    def _compara(tabla, real, mayor_es_mejor=True):
        """Devuelve (alerta, cumple) para un par tabla/real."""
        if tabla is None or tabla <= 0 or real is None:
            return False, False
        if mayor_es_mejor:
            return real < tabla, real >= tabla
        return real > tabla, real <= tabla

    fila['alerta_peso'], fila['cumple_peso'] = _compara(peso_tab, peso_real)
    fila['alerta_unif'], fila['cumple_unif'] = _compara(unif_tab, unif_real)
    fila['alerta_tarso'], fila['cumple_tarso'] = _compara(tarso_tab, tarso_real)
    fila['alerta_agua'], fila['cumple_agua'] = _compara(agua_tab, agua_real)

    fila['alerta_cv'] = bool(cv is not None and cv > 7)
    fila['cumple_cv'] = bool(cv is not None and cv <= 7)
    return fila


def get_semanal_levante_all(lote_nombre: str = '', cabecera=None):
    # Retorna vacío si no hay nombre de lote válido
    if not lote_nombre or lote_nombre == 'VACIO':
        return []

    if cabecera is None:
        cabecera = fetch_cabecera_by_lote(lote_nombre)
    if not cabecera:
        return []

    id_lote = cabecera['id']

    # Si la estructura se creó antes de registrar la fecha de recepción, las
    # semanas quedaron sin fecha; se completan aquí al abrir la pantalla.
    generar_estructura_semanal_levante(lote_nombre, cabecera.get('fecha_recepcion'), id_lote)

    # Fuerza un recálculo de todas las variables antes de devolver los datos para asegurar coherencia
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        recalcular_lote_semanal_levante_directo(id_lote, cur)
        conn.commit()
    except Exception as e:
        print(f"[ERROR EN GET SEMANAL LEVANTE]: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

    rows = model.fetch_semanal_levante(id_lote)

    # Si a pesar de todo no hay registros, genera la estructura desde cero y vuelve a recalcular
    if len(rows) == 0:
        generar_estructura_semanal_levante(lote_nombre, cabecera.get('fecha_recepcion'), id_lote)
        
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            recalcular_lote_semanal_levante_directo(id_lote, cur)
            conn.commit()
        except Exception:
            conn.rollback()
        finally:
            cur.close()
            conn.close()
            
        rows = model.fetch_semanal_levante(id_lote)

    return [_marcar_cumplimiento(dict(fila)) for fila in rows]

def update_semanal_field(id_semanal: int, columna: str, valor: str, 
                         usuario_id=None, usuario_nombre=None) -> tuple[bool, dict, dict, str]:
    # Filtro de seguridad para evitar inyecciones SQL
    if columna not in COLUMNAS_PERMITIDAS:
        return False, {}, {}, f"Columna '{columna}' no permitida"

    from models.auditoria.services import registrar_cambio

    valor_db = parse_empty(valor)
    if valor_db is not None and columna in DECIMALES_SEMANAL_LEVANTE:
        try:
            valor_db = round(
                float(str(valor_db).replace(',', '.')),
                DECIMALES_SEMANAL_LEVANTE[columna]
            )
        except (TypeError, ValueError):
            pass
    campos_actualizados = {}
    filas_actualizadas = {}
    conn = get_db_connection()
    cur = conn.cursor()

    try:
        # Definición de columnas que afectan los cálculos de acumulados y saldos
        columnas_matematicas = [
            'cons_tab', 'cons_kilos_real', 'mort_sem', 
            'mort_select_sem', 'mort_venta', 'peso_ave_real', 'peso_real',
            'peso_ave_tab', 'peso_tab', 'ganancia_ave', 'conv_sem_tab'
        ]

        # El valor anterior se usa en la auditoría. Debe existir para todas las columnas.
        valor_anterior = None

        if columna in columnas_matematicas:
            # Mapea los nombres de las columnas que vienen del frontend a los de la base de datos
            col_db = columna
            if columna == 'mort_sem': col_db = 'mort'
            elif columna == 'mort_select_sem': col_db = 'sel'
            elif columna == 'mort_venta': col_db = 'otros'
            elif columna in ['peso_real', 'peso_ave_real']: col_db = 'peso_real'
            elif columna in ['peso_tab', 'peso_ave_tab']: col_db = 'peso_tab'

            # Una sola consulta trae el lote, el valor anterior (auditoría) y la cabecera
            cur.execute(
                'SELECT sl.id_lote, sl."{}", c.id, c.no_pollitas_recibidas, c.peso, '
                'COALESCE(c.unidad_peso, 1.0) '
                'FROM semanal_levante sl '
                'LEFT JOIN cabecera_lotes c ON c.id = sl.id_lote '
                'WHERE sl.id = %s'.format(col_db),
                (id_semanal,),
            )
            fila_previa = cur.fetchone()
            if not fila_previa or not fila_previa[0]:
                return False, {}, {}, "No se encontró el ID del lote"
            id_lote = fila_previa[0]
            valor_anterior = fila_previa[1]
            if fila_previa[2] is not None:
                aves_iniciales = 10000.0 if fila_previa[3] is None else to_float_safe(fila_previa[3])
                peso_recep = to_float_safe(fila_previa[4]) if fila_previa[4] else 0.0
                u_peso = to_float_safe(fila_previa[5]) if fila_previa[5] else 1.0
            else:
                aves_iniciales = 1.0
                peso_recep = 0.0
                u_peso = 1.0
            if aves_iniciales <= 0: aves_iniciales = 1.0

            # Estas columnas sí se escriben en el UPDATE masivo final; las demás se guardan aquí
            if columna not in ('cons_kilos_real', 'mort_sem', 'mort_select_sem',
                               'mort_venta', 'ganancia_ave', 'conv_sem_tab'):
                cur.execute(f"UPDATE semanal_levante SET {col_db} = %s WHERE id = %s", (valor_db, id_semanal))

            # Sincroniza el peso real de la semana 1 con la tabla de 'primera_semana'
            cur.execute("""
                UPDATE semanal_levante sl
                SET peso_real = ps.peso_real
                FROM primera_semana_activa ps
                WHERE sl.id_lote = ps.id_lote
                  AND ps.semana = '0/7'
                  AND sl.sem = 1
                  AND ps.id_lote = %s
                  AND ps.peso_real > 0
            """, (id_lote,))

            # Extrae todas las semanas del lote para recalcular secuencialmente
            cur.execute("""
                SELECT id, cons_tab, cons_kilos_real, mort, sel, otros, peso_real, sem, peso_tab, ganancia_ave, conv_sem_tab,
                       otros_manual, kilos_manual, mort_manual, sel_manual
                FROM semanal_levante WHERE id_lote = %s ORDER BY sem ASC
            """, (id_lote,))
            filas = cur.fetchall()
            diario_semanal = _resumen_diario_por_semana(id_lote, cur)

            # Variables para llevar los acumulados semana tras semana
            acum_kilos = 0.0
            acum_mort = 0.0
            acum_sel = 0.0
            acum_otros = 0.0
            valores_update = []
            acum_gr_ave_tab_exacto = 0.0
            peso_semana_anterior = peso_recep if peso_recep > 0 else 0.0
            gr_ave_ac_anterior = 0.0          

            # Bucle iterativo de recálculo (recorre semana por semana)
            for idx, f in enumerate(filas):
                f_id = f[0]
                num_semana = int(f[7]) if f[7] is not None else (idx + 1)

                # Si es la celda que se está editando, usa el valor nuevo, si no, usa el de DB
                c_tab = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'cons_tab') else to_float_safe(f[1])
                c_k_real = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'cons_kilos_real') else to_float_safe(f[2])
                m_sem = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'mort_sem') else to_float_safe(f[3])
                s_sem = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'mort_select_sem') else to_float_safe(f[4])
                o_sem = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'mort_venta') else to_float_safe(f[5])
                peso_real_val = to_float_safe(valor_db) if (f_id == id_semanal and columna in ['peso_real', 'peso_ave_real']) else to_float_safe(f[6])
                ganancia_ave_val = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'ganancia_ave') else to_float_safe(f[9])
                conv_sem_tab_val = to_float_safe(valor_db) if (f_id == id_semanal and columna == 'conv_sem_tab') else to_float_safe(f[10])

                # Celdas editadas a mano (aunque queden en cero) no se sobrescriben con el diario
                o_manual = bool(f[11]) if len(f) > 11 else False
                k_manual = bool(f[12]) if len(f) > 12 else False
                m_manual = bool(f[13]) if len(f) > 13 else False
                s_manual = bool(f[14]) if len(f) > 14 else False
                if f_id == id_semanal:
                    if columna == 'mort_venta':
                        o_manual = True
                    elif columna == 'cons_kilos_real':
                        k_manual = True
                    elif columna == 'mort_sem':
                        m_manual = True
                    elif columna == 'mort_select_sem':
                        s_manual = True

                # Si los valores semanales son 0, completarlos con los totales diarios ya agrupados
                d_kilos, d_mort, d_sel, d_otros = diario_semanal.get(
                    num_semana, (0.0, 0.0, 0.0, 0.0)
                )
                if not k_manual and c_k_real == 0 and d_kilos > 0: c_k_real = d_kilos
                if not m_manual and m_sem == 0 and d_mort > 0: m_sem = d_mort
                if not s_manual and s_sem == 0 and d_sel > 0: s_sem = d_sel
                if not o_manual and o_sem == 0 and d_otros != 0: o_sem = d_otros

                # Actualiza variables acumuladoras
                acum_kilos += c_k_real
                acum_mort += m_sem
                acum_sel += s_sem
                acum_otros += o_sem
                acum_gr_ave_tab_exacto += (c_tab * 7.0)

                # Cálculos de inventario de aves (mortalidad y saldos)
                tiene_datos = (c_k_real > 0 or m_sem > 0 or s_sem > 0 or o_sem != 0 or c_tab > 0 or peso_real_val > 0)
                acu_val = acum_mort + acum_sel + acum_otros
                acu_out = int(round(acu_val)) if tiene_datos else None
                saldo_val = int(round(aves_iniciales - acu_val)) if (aves_iniciales > 0 and tiene_datos) else 0

                # Cálculos de porcentajes de mortalidad
                p_mort_sem = round((m_sem / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and m_sem > 0) else None
                p_mort_acum = round((acum_mort / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and acum_mort > 0 and tiene_datos) else None
                p_sel_sem = round((s_sem / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and s_sem > 0) else None
                p_ms_acu = round(((acum_mort + acum_sel) / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and (acum_mort + acum_sel) > 0 and tiene_datos) else None

                # Cálculos de consumos
                c_k_acum_val = int(round(acum_kilos)) if (c_k_real > 0 or c_tab > 0) else None
                c_real_exacto = (c_k_real / float(saldo_val) / 7.0) * 1000.0 if (tiene_datos and saldo_val > 0) else None
                c_real_val = round(c_real_exacto, 1) if c_real_exacto is not None else None
                
                gr_ave_tab_val = int(round(acum_gr_ave_tab_exacto))
                gr_ave_ac_exacto = (float(acum_kilos) / float(saldo_val)) * 1000.0 if (acum_kilos > 0 and saldo_val > 0) else 0.0
                gr_ave_ac_val = int(round(gr_ave_ac_exacto))

                # Definir peso y consumo anterior según la semana
                if num_semana == 1:
                    u_ant = peso_recep if peso_recep > 0 else 0.0
                    i_ant = 0.0
                else:
                    u_ant = peso_semana_anterior
                    i_ant = gr_ave_ac_anterior

                # Cálculos de ganancia de peso
                ganancia_ave_dia_val = round(peso_real_val - u_ant, 2) if (peso_real_val > 0 and u_ant > 0) else 0.0
                porc_cumpl_ganan_val = round(((ganancia_ave_dia_val / ganancia_ave_val) - 1.0) * 100.0, 2) if (ganancia_ave_dia_val > 0 and ganancia_ave_val > 0) else 0.0

                # Conversión alimenticia semanal (fórmula Excel):
                # Sem 1: SI(E12>0, SI(Y(U12>0, W6>0), (I12/(U12-W6)), 0), 0)
                # Sem N: SI(E_n>0, SI(Y(U_n>0, U_(n-1)>0), ((I_n - I_(n-1))/(U_n - U_(n-1))), 0), 0)
                conversion_sem_val = 0.0
                if c_k_real > 0 and peso_real_val > 0 and u_ant > 0:
                    diff_peso = peso_real_val - u_ant
                    diff_consumo = gr_ave_ac_val - i_ant
                    if diff_peso > 0:
                        conversion_sem_val = round(diff_consumo / diff_peso, 2)

                # Actualizar acumuladores para la siguiente semana
                peso_semana_anterior = peso_real_val
                gr_ave_ac_anterior = gr_ave_ac_val

                porc_cumpl_cons_val = 0.0
                if c_real_exacto is not None and c_real_exacto > 0 and c_tab > 0:
                    porc_cumpl_cons_val = round(((c_real_exacto / c_tab) - 1.0) * 100.0, 2)

                try:
                    val_ajustado = int(round(float(u_peso) * float(c_k_real)))
                except Exception:
                    val_ajustado = 0

                tiene_datos_reales = (c_k_real > 0 or peso_real_val > 0 or m_sem > 0)

                # Celdas calculadas que el frontend debe refrescar en esta y las demás semanas
                filas_actualizadas[str(f_id)] = {
                    'cons_kilos_ajustado':           val_ajustado,
                    'cons_real':                     f"{c_real_val:.1f}" if c_real_val is not None else '',
                    'cons_k_acum':                   int(c_k_acum_val) if c_k_acum_val is not None else '',
                    'cons_gr_ave_tab':               int(gr_ave_tab_val) if gr_ave_tab_val is not None else '',
                    'cons_gr_ave_ao':                int(round(gr_ave_ac_val)) if gr_ave_ac_val > 0 else 0,
                    'salidas_acum':                  acu_out if acu_out is not None else '',
                    'percent_mort_sem':              f"{p_mort_sem:.2f}" if p_mort_sem is not None else '',
                    'percent_mort_acum':             f"{p_mort_acum:.2f}" if p_mort_acum is not None else '',
                    'percent_select_sem':            p_sel_sem if p_sel_sem is not None else '',
                    'percent_mort_and_select_acum':  f"{p_ms_acu:.2f}" if p_ms_acu is not None else '',
                    'saldo_ave':                     int(saldo_val),
                    'conv_sem':                      f"{conversion_sem_val:.2f}" if tiene_datos_reales else '',
                    'ganancia_ave_dia':              f"{ganancia_ave_dia_val:.1f}" if tiene_datos_reales else '',
                    'porc_cumpl_ganan':              f"{porc_cumpl_ganan_val:.2f}" if tiene_datos_reales else '',
                    'porc_cumpl_cons':               f"{porc_cumpl_cons_val:.2f}" if tiene_datos_reales else '',
                }

                # Guarda en memoria la fila lista para ser actualizada masivamente luego
                valores_update.append((
                    c_k_real, m_sem, s_sem, o_sem,
                    c_real_val, c_k_acum_val, gr_ave_tab_val, gr_ave_ac_val,
                    acu_out, p_mort_sem, p_mort_acum, p_sel_sem, p_ms_acu, saldo_val, 
                    conversion_sem_val, ganancia_ave_dia_val, ganancia_ave_val, porc_cumpl_ganan_val,
                    conv_sem_tab_val, val_ajustado, porc_cumpl_cons_val,
                    k_manual, m_manual, s_manual, o_manual, f_id
                ))

                # Si es la fila que el usuario editó, prepara el diccionario de respuesta para el frontend
                if f_id == id_semanal:
                    campos_actualizados.update({
                        'cons_kilos_real':               int(round(c_k_real)) if c_k_real > 0 else 0,
                        'cons_kilos_ajustado':           val_ajustado, 
                        'cons_real':                     f"{c_real_val:.1f}" if c_real_val is not None else '', 
                        'cons_k_acum':                   int(c_k_acum_val) if c_k_acum_val is not None else '',   
                        'cons_gr_ave_tab':               int(gr_ave_tab_val) if gr_ave_tab_val is not None else '', 
                        'cons_gr_ave_ao':                int(round(gr_ave_ac_val)) if gr_ave_ac_val > 0 else 0,
                        'salidas_acum':                  acu_out if acu_out is not None else '',
                        'mort_sem':                      int(round(m_sem)),
                        'saldo_ave':                     int(saldo_val),
                        'conv_sem':                      f"{conversion_sem_val:.2f}" if tiene_datos_reales else '',
                        'conv_sem_tab':                  f"{conv_sem_tab_val:.2f}" if conv_sem_tab_val else '',
                        'ganancia_ave_dia':              f"{ganancia_ave_dia_val:.1f}" if tiene_datos_reales else '',
                        'ganancia_ave':                  f"{ganancia_ave_val:.1f}" if ganancia_ave_val else '',
                        'porc_cumpl_ganan':              f"{porc_cumpl_ganan_val:.2f}" if tiene_datos_reales else '',
                        'porc_cumpl_cons':               f"{porc_cumpl_cons_val:.2f}" if tiene_datos_reales else '' 
                    })

            # Ejecuta la actualización masiva de todas las semanas afectadas por el recálculo secuencial
            if valores_update:
                cur.executemany("""
                    UPDATE semanal_levante 
                    SET cons_kilos_real = %s, mort = %s, sel = %s, otros = %s,
                        cons_real = %s, cons_k_acum = %s, cons_gr_ave_tab = %s, cons_gr_ave_ao = %s,
                        acu = %s, porc_mort_sem = %s, porc_mort_acm = %s, porc_sel_sem = %s, porc_ms_acu = %s, 
                        saldo_aves = %s, conv_sem = %s, ganancia_ave_dia = %s, ganancia_ave = %s, porc_cumpl_ganan = %s,
                        conv_sem_tab = %s, cons_kilos_ajustado = %s, porc_cumpl_cons = %s,
                        kilos_manual = %s, mort_manual = %s, sel_manual = %s, otros_manual = %s
                    WHERE id = %s                      
                """, valores_update)
        else:
            # Si no es una columna matemática, simplemente la guarda de forma aislada.
            # Antes se consulta el valor anterior para que la auditoría no falle.
            col_db = columna
            if columna == 'mort_sem': col_db = 'mort'
            elif columna == 'mort_select_sem': col_db = 'sel'
            elif columna == 'mort_venta': col_db = 'otros'
            elif columna == 'mort_tab': col_db = 'porc_tab'
            elif columna == 'peso_ave_real': col_db = 'peso_real'
            elif columna == 'peso_ave_tab': col_db = 'peso_tab'
            elif columna == 'cons_agua_real': col_db = 'agua_real'
            elif columna == 'observaciones_lev': col_db = 'observaciones'
            try:
                cur.execute('SELECT "{}" FROM semanal_levante WHERE id = %s'.format(col_db), (id_semanal,))
                row = cur.fetchone()
                valor_anterior = row[0] if row else None
            except Exception:
                valor_anterior = None
            model.guardar_dato_simple(id_semanal, columna, valor_db, cur)

        # Registrar en auditoría
        registrar_cambio(
            usuario_id=usuario_id,
            usuario_nombre=usuario_nombre or 'Desconocido',
            tabla='semanal_levante',
            id_registro=id_semanal,
            campo=columna,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_db,
            accion='UPDATE',
            cursor=cur
        )

        conn.commit()
        return True, campos_actualizados, filas_actualizadas, "Ok"
    except Exception as e:
        conn.rollback()
        return False, {}, {}, str(e)
    finally:
        cur.close()
        conn.close()

def recalcular_lote_semanal_levante_directo(id_lote, cur):
    """
    Motor interno de sincronización y recalculación matemática profunda.
    BLINDAJE DE SQL ELIMINADO: Usamos comprobación 100% en Python para evitar fallos de base de datos.
    """
    # Se vuelven a definir las tablas guía estándar para llenar posibles huecos (retroactivo)
    guia_tab_retro = [14, 21, 25, 30, 36, 44, 49, 56, 61, 64, 69, 72, 74, 77, 79, 82, 85, 0]
    guia_porc_tab_retro = [0.4, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.6, 1.7, 1.8, 1.9, 2.0, 0.0]
    guia_peso_tab_retro = [80, 145, 220, 320, 420, 520, 640, 760, 880, 995, 1105, 1205, 1295, 1365, 1445, 1510, 1590, 0]
    guia_unif_tab_retro = [85, 85, 85, 80, 80, 80, 85, 85, 85, 85, 85, 85, 85, 85, 85, 85, 90, 0]
    guia_tarso_tab_retro = [33, 40, 50, 58, 66, 72, 78, 83, 88, 92, 95, 98, 100, 101, 102, 103, 104, 105]
    guia_agua_tab_retro = [28, 42, 50, 60, 73, 89, 98, 112, 122, 129, 137, 144, 148, 154, 158, 164, 170, 0]
    guia_ganan_tab_retro = [45.0, 65.0, 75.0, 100.0, 100.0, 100.0, 120.0, 120.0, 120.0, 115.0, 110.0, 100.0, 90.0, 70.0, 80.0, 65.0, 80.0, 0.0]
    guia_conv_tab_retro = [2.18, 2.26, 2.33, 2.10, 2.52, 3.08, 2.86, 3.27, 3.56, 3.90, 4.39, 5.04, 5.76, 7.70, 6.91, 8.83, 7.44, 0.0]
    
    # Función auxiliar para detectar de forma segura campos "vacíos"
    def is_empty(val):
        if val is None: return True
        if str(val).strip() in ('', '0', '0.0', 'None'): return True
        return False

    # Parche retroactivo: Se asegura de que no falte información clave en la base de datos
    try:
        cur.execute("""
            SELECT id, sem, cons_tab, porc_tab, peso_tab, unif_porc_uni, 
                   t_tarso, agua_tabla, ganancia_ave, conv_sem_tab 
            FROM semanal_levante WHERE id_lote = %s
        """, (id_lote,))
        
        # Recorre la BD actual y si nota un campo vital vacío, le inyecta el estándar
        for fila in cur.fetchall():
            f_id = fila[0]
            if not fila[1]: continue
            sem_idx = int(fila[1]) - 1
            
            if 0 <= sem_idx < 18:
                upd_cols = []
                upd_vals = []
                
                if is_empty(fila[2]): upd_cols.append("cons_tab = %s"); upd_vals.append(guia_tab_retro[sem_idx])
                if is_empty(fila[3]): upd_cols.append("porc_tab = %s"); upd_vals.append(guia_porc_tab_retro[sem_idx])
                if is_empty(fila[4]): upd_cols.append("peso_tab = %s"); upd_vals.append(guia_peso_tab_retro[sem_idx])
                if is_empty(fila[5]): upd_cols.append("unif_porc_uni = %s"); upd_vals.append(guia_unif_tab_retro[sem_idx])
                if is_empty(fila[6]): upd_cols.append("t_tarso = %s"); upd_vals.append(guia_tarso_tab_retro[sem_idx])
                if is_empty(fila[7]): upd_cols.append("agua_tabla = %s"); upd_vals.append(guia_agua_tab_retro[sem_idx])
                if is_empty(fila[8]): upd_cols.append("ganancia_ave = %s"); upd_vals.append(guia_ganan_tab_retro[sem_idx])
                if is_empty(fila[9]): upd_cols.append("conv_sem_tab = %s"); upd_vals.append(guia_conv_tab_retro[sem_idx])

                if upd_cols:
                    upd_vals.append(f_id)
                    cur.execute(f"UPDATE semanal_levante SET {', '.join(upd_cols)} WHERE id = %s", tuple(upd_vals))
    except Exception as e:
        print(f"[ADVERTENCIA CRÍTICA] Error en inyección de parche por Python: {e}")

    # Extrae parámetros iniciales del lote
    cur.execute("SELECT no_pollitas_recibidas, peso, COALESCE(unidad_peso, 1.0) FROM cabecera_lotes WHERE id = %s", (id_lote,))
    cab_info = cur.fetchone()
    
    aves_iniciales = to_float_safe(cab_info[0]) if cab_info and cab_info[0] else 10000.0
    peso_recep = to_float_safe(cab_info[1]) if cab_info and cab_info[1] else 0.0
    u_peso = to_float_safe(cab_info[2]) if cab_info and cab_info[2] else 1.0
    if aves_iniciales <= 0: aves_iniciales = 1.0

    # Fuerza la sincronización del peso real de la primera semana
    cur.execute("""
        UPDATE semanal_levante sl
        SET peso_real = ps.peso_real
        FROM primera_semana_activa ps
        WHERE sl.id_lote = ps.id_lote
          AND ps.semana = '0/7'
          AND sl.sem = 1
          AND ps.id_lote = %s
          AND ps.peso_real > 0
    """, (id_lote,))

    # Obtiene toda la información semanal a recalcular
    cur.execute("""
        SELECT id, cons_tab, cons_kilos_real, mort, sel, otros, peso_real, sem, peso_tab, ganancia_ave, conv_sem_tab,
               otros_manual, kilos_manual, mort_manual, sel_manual
        FROM semanal_levante WHERE id_lote = %s ORDER BY sem ASC
    """, (id_lote,))
    filas = cur.fetchall()

    if not filas: return

    diario_semanal = _resumen_diario_por_semana(id_lote, cur)

    # Inicialización de acumuladores
    acum_kilos = 0.0
    acum_mort = 0.0
    acum_sel = 0.0
    acum_otros = 0.0
    valores_update = []
    
    acum_gr_ave_tab_exacto = 0.0
    peso_semana_anterior = peso_recep if peso_recep > 0 else 0.0
    gr_ave_ac_anterior = 0.0          

    # Iteración exhaustiva: Reconstruye todo el historial del lote iterando semana por semana
    for idx, f in enumerate(filas):
        f_id = f[0]
        c_tab = to_float_safe(f[1])
        c_k_real_manual = to_float_safe(f[2])
        m_sem_manual = to_float_safe(f[3])
        s_sem_manual = to_float_safe(f[4])
        o_sem_manual = to_float_safe(f[5])
        peso_real_val = to_float_safe(f[6])
        num_semana = int(f[7]) if f[7] is not None else (idx + 1)
        ganancia_ave_val = to_float_safe(f[9])
        conv_sem_tab_val = to_float_safe(f[10])
        o_manual = bool(f[11]) if len(f) > 11 else False
        k_manual = bool(f[12]) if len(f) > 12 else False
        m_manual = bool(f[13]) if len(f) > 13 else False
        s_manual = bool(f[14]) if len(f) > 14 else False

        # Usa los totales diarios ya agrupados por semana (una sola consulta al inicio).
        # Si encuentra datos diarios, sobrescribe los manuales. Si no, mantiene los manuales.
        # Las celdas editadas a mano en la tabla semanal mandan sobre la suma del diario.
        d_kilos, d_mort, d_sel, d_otros = diario_semanal.get(
            num_semana, (0.0, 0.0, 0.0, 0.0)
        )
        c_k_real = c_k_real_manual if k_manual else (d_kilos if d_kilos > 0 else c_k_real_manual)
        m_sem = m_sem_manual if m_manual else (d_mort if d_mort > 0 else m_sem_manual)
        s_sem = s_sem_manual if s_manual else (d_sel if d_sel > 0 else s_sem_manual)
        o_sem = o_sem_manual if o_manual else (d_otros if d_otros != 0 else o_sem_manual)

        # Continúa el flujo matemático sumando a los acumuladores para usarse en la siguiente semana
        acum_kilos += c_k_real
        acum_mort += m_sem
        acum_sel += s_sem
        acum_otros += o_sem
        
        acum_gr_ave_tab_exacto += (c_tab * 7.0)

        # Re-calcula la viabilidad del inventario de animales
        tiene_datos = (c_k_real > 0 or m_sem > 0 or s_sem > 0 or o_sem != 0 or c_tab > 0 or peso_real_val > 0)
        acu_val = acum_mort + acum_sel + acum_otros
        acu_out = int(round(acu_val)) if tiene_datos else None
        saldo_val = int(round(aves_iniciales - acu_val)) if (aves_iniciales > 0 and tiene_datos) else 0

        p_mort_sem = round((m_sem / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and m_sem > 0) else None
        p_mort_acum = round((acum_mort / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and acum_mort > 0 and tiene_datos) else None
        p_sel_sem = round((s_sem / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and s_sem > 0) else None
        p_ms_acu = round(((acum_mort + acum_sel) / aves_iniciales) * 100, 2) if (aves_iniciales > 0 and (acum_mort + acum_sel) > 0 and tiene_datos) else None

        c_k_acum_val = int(round(acum_kilos)) if (c_k_real > 0 or c_tab > 0) else None
        
        c_real_exacto = (c_k_real / float(saldo_val) / 7.0) * 1000.0 if (tiene_datos and saldo_val > 0) else None
        c_real_val = round(c_real_exacto, 1) if c_real_exacto is not None else None
        
        gr_ave_tab_val = int(round(acum_gr_ave_tab_exacto))
        
        gr_ave_ac_exacto = (float(acum_kilos) / float(saldo_val)) * 1000.0 if (acum_kilos > 0 and saldo_val > 0) else 0.0
        gr_ave_ac_val = int(round(gr_ave_ac_exacto))

        # Definir peso y consumo anterior según la semana
        if num_semana == 1:
            u_ant = peso_recep if peso_recep > 0 else 0.0
            i_ant = 0.0
        else:
            u_ant = peso_semana_anterior
            i_ant = gr_ave_ac_anterior

        # Re-calcula ganancias de peso
        ganancia_ave_dia_val = round(peso_real_val - u_ant, 2) if (peso_real_val > 0 and u_ant > 0) else 0.0
        porc_cumpl_ganan_val = round(((ganancia_ave_dia_val / ganancia_ave_val) - 1.0) * 100.0, 2) if (ganancia_ave_dia_val > 0 and ganancia_ave_val > 0) else 0.0

        # Conversión alimenticia semanal (fórmula Excel):
        # Sem 1: SI(E12>0, SI(Y(U12>0, W6>0), (I12/(U12-W6)), 0), 0)
        # Sem N: SI(E_n>0, SI(Y(U_n>0, U_(n-1)>0), ((I_n - I_(n-1))/(U_n - U_(n-1))), 0), 0)
        conversion_sem_val = 0.0
        if c_k_real > 0 and peso_real_val > 0 and u_ant > 0:
            diff_peso = peso_real_val - u_ant
            diff_consumo = gr_ave_ac_val - i_ant
            if diff_peso > 0:
                conversion_sem_val = round(diff_consumo / diff_peso, 2)

        # Actualizar acumuladores para la siguiente semana
        peso_semana_anterior = peso_real_val
        gr_ave_ac_anterior = gr_ave_ac_val

        porc_cumpl_cons_val = 0.0
        if c_real_exacto is not None and c_real_exacto > 0 and c_tab > 0:
            porc_cumpl_cons_val = round(((c_real_exacto / c_tab) - 1.0) * 100.0, 2)

        try:
            val_ajustado = int(round(float(u_peso) * float(c_k_real)))
        except Exception:
            val_ajustado = 0

        # Almacena los resultados de esta semana reconstruida
        valores_update.append((
            c_k_real, m_sem, s_sem, o_sem,
            c_real_val, c_k_acum_val, gr_ave_tab_val, gr_ave_ac_val,
            acu_out, p_mort_sem, p_mort_acum, p_sel_sem, p_ms_acu, saldo_val, 
            conversion_sem_val, ganancia_ave_dia_val, ganancia_ave_val, porc_cumpl_ganan_val,
            conv_sem_tab_val, val_ajustado, porc_cumpl_cons_val, f_id
        ))

    # Aplica masivamente los resultados reconstruidos de las 18 semanas a la base de datos
    if valores_update:
        psycopg2.extras.execute_values(
            cur,
            """
            UPDATE semanal_levante AS s
            SET cons_kilos_real = v.cons_kilos_real, mort = v.mort, sel = v.sel, otros = v.otros,
                cons_real = v.cons_real, cons_k_acum = v.cons_k_acum, cons_gr_ave_tab = v.cons_gr_ave_tab,
                cons_gr_ave_ao = v.cons_gr_ave_ao, acu = v.acu, porc_mort_sem = v.porc_mort_sem,
                porc_mort_acm = v.porc_mort_acm, porc_sel_sem = v.porc_sel_sem, porc_ms_acu = v.porc_ms_acu,
                saldo_aves = v.saldo_aves, conv_sem = v.conv_sem, ganancia_ave_dia = v.ganancia_ave_dia,
                ganancia_ave = v.ganancia_ave, porc_cumpl_ganan = v.porc_cumpl_ganan,
                conv_sem_tab = v.conv_sem_tab, cons_kilos_ajustado = v.cons_kilos_ajustado,
                porc_cumpl_cons = v.porc_cumpl_cons
            FROM (VALUES %s) AS v(
                cons_kilos_real, mort, sel, otros, cons_real, cons_k_acum, cons_gr_ave_tab,
                cons_gr_ave_ao, acu, porc_mort_sem, porc_mort_acm, porc_sel_sem, porc_ms_acu,
                saldo_aves, conv_sem, ganancia_ave_dia, ganancia_ave, porc_cumpl_ganan,
                conv_sem_tab, cons_kilos_ajustado, porc_cumpl_cons, id
            )
            WHERE s.id = v.id
            """,
            valores_update,
            template="(%s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s::integer)",
        )
        
DECIMALES_SEMANAL_LEVANTE = {
    'peso_real': 1,
    'peso_tab': 2,
    'cons_tab': 0,
    'porc_tab': 1,
    'unif_porc_unif': 1,
    'unif_porc_uni': 2,
    'unif_10_menos': 1,
    'unif_10_mas': 1,
    'unif_cv': 2,
    't_tarso': 0,
    't_tarso_r': 2,
    'agua_real': 2,
    'agua_tabla': 0,
}


def procesar_excel_semanal_levante(archivo_excel, lote_nombre, usuario_id=None, usuario_nombre=None):
    """
    Procesa el Excel para el módulo Semanal Levante.
    Extrae únicamente las columnas crudas digitadas por el usuario (peso, uniformidades, tarso, agua)
    y dispara el recálculo general para sincronizar consumos y mortalidades desde los registros diarios.
    """
    import pandas as pd
    import unicodedata
    from models.base import get_db_connection, to_float_safe
    from models.cabecera.model import fetch_cabecera_by_lote
    from models.semanal_levante import model

    if not lote_nombre or lote_nombre == 'VACIO':
        return False, "Debes seleccionar un lote válido de destino."

    cabecera = fetch_cabecera_by_lote(lote_nombre)
    if not cabecera:
        return False, f"El lote '{lote_nombre}' no existe en el sistema."

    id_lote = cabecera.get('id')

    try:
        # 1. Garantizar las 18 semanas y completar fechas si faltan
        generar_estructura_semanal_levante(lote_nombre, cabecera.get('fecha_recepcion'), id_lote)

        # 2. Leer TODAS las hojas del Excel sin encabezados
        hojas = pd.read_excel(archivo_excel, sheet_name=None, header=None)
        df = None
        header_idx = -1

        def normalizar(texto):
            texto = str(texto).lower().strip()
            texto = ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn')
            return ' '.join(texto.replace('\n', ' ').split())

        # 3. Escáner: se detiene si encuentra "semana" junto a "tarso" o "agua"
        for nombre_hoja, hoja_df in hojas.items():
            for i, row in hoja_df.iterrows():
                fila_texto = " ".join([normalizar(x) for x in row.values])

                if 'semana' in fila_texto and ('tarso' in fila_texto or 'agua' in fila_texto):
                    df = hoja_df
                    header_idx = i
                    break
            if df is not None:
                break

        if df is None:
            return False, "No se encontró la tabla de Levante. Faltan las columnas 'Tarso' o 'Agua' junto a 'Semana'."

        # 4. Fusionar la fila principal y la de abajo (celdas combinadas)
        nuevas_columnas_base = []
        for col_idx in range(df.shape[1]):
            val1 = normalizar(df.iloc[header_idx, col_idx])
            val2 = normalizar(df.iloc[header_idx + 1, col_idx]) if (header_idx + 1) < len(df) else ''

            val1 = val1 if val1 not in ['nan', 'none'] else ''
            val2 = val2 if val2 not in ['nan', 'none'] else ''

            nuevas_columnas_base.append(f"{val1} {val2}".strip())

        # Desduplicar: 'kilos' -> 'kilos', 'kilos__1', 'kilos__2'
        nuevas_columnas = []
        contador = {}
        for col in nuevas_columnas_base:
            if col in contador:
                contador[col] += 1
                nuevas_columnas.append(f"{col}__{contador[col]}")
            else:
                contador[col] = 0
                nuevas_columnas.append(col)

        df.columns = nuevas_columnas
        df = df.iloc[header_idx + 2:].reset_index(drop=True)

        # 5. Ubicar la columna "Semana" con lógica robusta
        col_semana = None

        claves_semana = ['semana', 'sem.', 'sem ', ' sem']
        exclusiones = ['ganancia', 'fecha', 'fin sem', 'conv', 'kilos', 'k.acum',
                       'mort', 'acum', 'acm', '%', 'tab', 'gr ave', 'peso',
                       'uniformidad', 'tarso', 'agua', 'saldo', 'aves', 'observaciones',
                       'marca', 'real', 'c.v', 'otros', 'sel', 'inventario']

        for col in df.columns:
            c = str(col).lower().strip()
            if not c:
                continue
            if any(excl in c for excl in exclusiones):
                continue
            if any(clave in c for clave in claves_semana):
                valores_prueba = df[col].dropna().astype(str).str.replace('.0', '', regex=False).str.strip()
                valores_prueba = valores_prueba[valores_prueba.str.isdigit()]
                if len(valores_prueba) > 0:
                    nums = valores_prueba.astype(int)
                    if ((nums >= 1) & (nums <= 18)).sum() > 0:
                        col_semana = col
                        break

        # Fallback: buscar cualquier columna con valores entre 1 y 18
        if not col_semana:
            for col in df.columns:
                valores_prueba = df[col].dropna().astype(str).str.replace('.0', '', regex=False).str.strip()
                valores_prueba = valores_prueba[valores_prueba.str.isdigit()]
                if len(valores_prueba) > 0:
                    nums = valores_prueba.astype(int)
                    if ((nums >= 1) & (nums <= 18)).sum() >= 3:
                        col_semana = col
                        break

        if not col_semana:
            return False, "Error interno: No se ubicó la columna 'Semana' con valores del 1 al 18."

        def buscar_columna(columnas, principal, debe_tener=(), no_tener=()):
            """Busca columna por igualdad exacta, luego por inclusión con
            desambiguadores. Devuelve None si no hay coincidencia."""
            cols = [str(c) for c in columnas]
            if principal in cols:
                return principal
            for c in cols:
                if (principal in c
                        and all(t in c for t in debe_tener)
                        and not any(t in c for t in no_tener)):
                    return c
            return None

        # 6. MAPEO POR NOMBRE EXACTO (orden: lo más específico primero)
        # (principal, columna_bd, debe_tener, no_tener, por_cien)
        reglas_mapeo = [
            ('peso corporal tab', 'peso_tab', (), (), False),
            ('real__1',           'peso_real', (), (), False),
            ('t. tarso. r',       't_tarso_r', (), (), False),
            ('med. tarsos t. tarso.t', 't_tarso', (), (), False),
            ('%unif',             'unif_porc_unif', (), (), True),
            ('10%-',              'unif_10_menos', (), (), False),
            ('10%+',              'unif_10_mas', (), (), False),
            ('c.v.',              'unif_cv', (), (), False),
            ('agua real',         'agua_real', (), (), False),
            ('o b s e r v a c i o n e s', 'observaciones', (), (), False),
            ('marca - tipo',      'marca_tipo_de', (), (), False),
        ]

        conn = get_db_connection()
        cur = conn.cursor()
        filas_actualizadas = 0

        def extraer_valor(v):
            if isinstance(v, pd.Series):
                v = v.iloc[0] if len(v) > 0 else None
            if v is None or pd.isna(v): return None
            v_str = str(v).strip().lower()
            if v_str in ['', 'nan', '-', 'none']: return None
            return v

        # 7. Iterar sobre las 18 semanas y armar el UPDATE
        semanas_vistas = set()
        errores = []
        for _, row in df.iterrows():
            # --- LIMPIEZA ROBUSTA DEL VALOR DE SEMANA ---
            val_semana_raw = row[col_semana]
            if pd.isna(val_semana_raw):
                continue

            val_semana_str = str(val_semana_raw).strip()
            val_semana_str = val_semana_str.replace(',', '.').replace(' ', '')
            if '.' in val_semana_str:
                val_semana_str = val_semana_str.split('.')[0]
            val_semana_str = val_semana_str.lower().replace('semana', '').replace('sem', '').replace('s', '').strip()

            if not val_semana_str.isdigit():
                continue
            num_semana = int(val_semana_str)
            if not (1 <= num_semana <= 18):
                continue
            if num_semana in semanas_vistas:
                errores.append(num_semana)
                continue
            semanas_vistas.add(num_semana)

            campos_a_actualizar = []
            valores = []
            columnas_ya_procesadas = set()

            for principal, col_db, debe, no_debe, por_cien in reglas_mapeo:
                if col_db in columnas_ya_procesadas:
                    continue

                col_encontrada = buscar_columna(df.columns, principal, debe, no_debe)
                if col_encontrada is None:
                    print(f"[IMPORT WARNING] Columna no encontrada para "
                          f"'{principal}' -> {col_db}")
                    continue

                v = extraer_valor(row[col_encontrada])
                if v is not None:
                    if col_db in ['observaciones', 'marca_tipo_de']:
                        campos_a_actualizar.append(f'"{col_db}" = %s')
                        valores.append(str(v))
                        columnas_ya_procesadas.add(col_db)
                    else:
                        try:
                            num = a_numero(v)
                            if num is None:
                                continue
                            if por_cien and 0 < num <= 1:
                                num *= 100
                            if col_db in ('unif_porc_unif', 'unif_porc_uni',
                                          'unif_10_menos', 'unif_10_mas', 'unif_cv'):
                                if num < 0 or num > 100:
                                    errores.append(
                                        f'Semana {num_semana}: {col_db} fuera de rango ({num})')
                                    continue
                            decimales = DECIMALES_SEMANAL_LEVANTE.get(col_db, 2)
                            campos_a_actualizar.append(f'"{col_db}" = %s')
                            valores.append(round(num, decimales))
                            columnas_ya_procesadas.add(col_db)
                        except: pass

            if campos_a_actualizar:
                valores.extend([id_lote, num_semana])
                query = f"UPDATE semanal_levante SET {', '.join(campos_a_actualizar)} WHERE id_lote = %s AND sem = %s"
                cur.execute(query, valores)
                # rowcount: solo cuenta las semanas que de verdad se actualizaron
                filas_actualizadas += cur.rowcount

        # 8. Si el archivo no actualizó ninguna semana, no se guarda ni se registra como éxito
        if errores:
            conn.rollback()
            cur.close()
            conn.close()
            return False, ("El archivo tiene errores y no se cargó: "
                           + "; ".join(str(e) for e in errores[:5]))
        if filas_actualizadas == 0:
            conn.rollback()
            cur.close()
            conn.close()
            return False, ("La tabla fue detectada, pero el archivo no trae datos para las "
                           "semanas 1 a 18. Revisa que la hoja tenga peso, uniformidad, "
                           "tarso o agua digitados.")

        # Aviso: kilos, mortalidad y saldo no vienen del Excel de levante, salen del informe diario
        cur.execute("""
            SELECT COUNT(1),
                   SUM(CASE WHEN consumo_kg > 0 OR mortalidad > 0 OR saldo_aves > 0
                            THEN 1 ELSE 0 END)
            FROM data_diario WHERE id_lote = %s
        """, (id_lote,))
        diario = cur.fetchone()
        aviso_diario = ''
        if not diario[0] or not (diario[1] or 0):
            aviso_diario = (" Aviso: el informe diario de este lote está vacío, por lo que "
                            "kilos, mortalidad y saldo saldrán en cero.")

        # 9. Recalcular cascada general del lote
        recalcular_lote_semanal_levante_directo(id_lote, cur)

        # Registrar en auditoría (1 solo registro por carga)
        if filas_actualizadas > 0:
            from models.auditoria.services import registrar_cambio
            registrar_cambio(
                usuario_id=usuario_id or 0,
                usuario_nombre=usuario_nombre or 'Sistema',
                tabla='semanal_levante',
                id_registro=id_lote,
                campo='Carga Excel',
                valor_anterior=None,
                valor_nuevo='Datos de levante cargados correctamente',
                accion='IMPORT',
                cursor=cur
            )

        conn.commit()
        cur.close()
        conn.close()

        return True, f"¡Éxito! Se cargaron datos de {filas_actualizadas} semanas de levante.{aviso_diario}"

    except Exception as e:
        import traceback
        traceback.print_exc()
        return False, f"Error al procesar el archivo Excel: {str(e)}"