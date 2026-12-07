# models/gestion_ambiental/captura.py
"""Captura de datos de Gestión Ambiental.

Escribe en las tablas que ya existen en master_ga (las mismas que usa el
aplicativo de AppSheet). Por ahora solo Consumo de agua.
"""
import base64
import os
import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from models.base import get_ga_connection

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
         'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

SEDES = {
    'lourdes': {
        'nombre': 'Lourdes',
        'tabla': 'lourdes_consumo_agua',
        'id': 'lourdes_consumo_agua_id',
        'fecha': 'fecha',
        'aves_col': 'numero_aves_final',
        'contadores': [
            ('ptap', 'lectura_contador_agua_salida_ptap', 'Salida PTAP', True),
            ('galpon_1', 'lectura_galpon_1', 'Galpón 1', True),
            ('galpon_2', 'lectura_galpon_2', 'Galpón 2', True),
            ('lavanderia', 'lectura_lavanderia_lourdes', 'Lavandería', True),
        ],
    },
    'vargas': {
        'nombre': 'Vargas',
        'tabla': 'vargas_consumo_agua',
        'id': 'vargas_id',
        'fecha': 'fecha_registro',
        'aves_col': 'num_aves_final',
        'contadores': [
            ('contador_aves', 'lectura_contador_aves', 'Contador aves', True),
            ('domestico', 'contador_agua_domestico_oficinas', 'Doméstico / oficinas', True),
            ('mortalidad', 'contador_mortalidad', 'Mortalidad', False),
            ('lavanderia', 'lectura_contador_lavanderia', 'Lavandería', False),
        ],
    },
}


def _num(valor):
    """Convierte '1.234,56', '1234.56' o '' en float/None."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return float(valor)
    texto = str(valor).strip().replace(' ', '')
    if not texto:
        return None
    if ',' in texto and '.' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    else:
        texto = texto.replace(',', '.')
    try:
        return float(texto)
    except ValueError:
        return None


def _entero(valor):
    numero = _num(valor)
    return None if numero is None else int(round(numero))


def _fecha(valor):
    if not valor:
        return date.today()
    if isinstance(valor, date):
        return valor
    try:
        return datetime.strptime(str(valor)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def ultima(sede, antes_de=None):
    """Última lectura registrada (antes de una fecha, si se indica)."""
    conf = SEDES.get(sede)
    if not conf:
        return None
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        campos = ', '.join(c for _, c, _, _ in conf['contadores'])
        primer_contador = conf['contadores'][0][1]
        sql = (f"SELECT {conf['fecha']}, {campos}, {conf['aves_col']} "
               f"FROM {conf['tabla']} WHERE {conf['fecha']} IS NOT NULL "
               f"AND {primer_contador} IS NOT NULL")
        parametros = []
        if antes_de:
            sql += f" AND {conf['fecha']} < %s"
            parametros.append(antes_de)
        sql += f" ORDER BY {conf['fecha']} DESC LIMIT 1"
        cur.execute(sql, parametros)
        fila = cur.fetchone()
        if not fila:
            return None
        return {
            'fecha': fila[0].isoformat() if fila[0] else None,
            'valores': {clave: (float(fila[i + 1]) if fila[i + 1] is not None else None)
                        for i, (clave, _, _, _) in enumerate(conf['contadores'])},
            'aves': fila[-1],
        }
    finally:
        cur.close()
        conn.close()


def listar(sede, limite=6):
    conf = SEDES.get(sede)
    if not conf:
        return []
    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        campos = ', '.join(c for _, c, _, _ in conf['contadores'])
        cur.execute(
            f"SELECT {conf['id']}, {conf['fecha']}, {campos}, {conf['aves_col']}, "
            f"firma, observacion FROM {conf['tabla']} "
            f"WHERE {conf['fecha']} IS NOT NULL AND " +
            ' AND '.join(f"{c} IS NOT NULL" for _, c, _, _ in conf['contadores']) +
            f" ORDER BY {conf['fecha']} DESC LIMIT %s",
            (limite,))
        salida = []
        for fila in cur.fetchall():
            salida.append({
                'id': fila[0],
                'fecha': fila[1].isoformat() if fila[1] else None,
                'valores': {clave: (float(fila[i + 2]) if fila[i + 2] is not None else None)
                            for i, (clave, _, _, _) in enumerate(conf['contadores'])},
                'aves': fila[-3],
                'firma': fila[-2],
                'observacion': fila[-1],
            })
        return salida
    finally:
        cur.close()
        conn.close()


def _guardar_firma(data_url, uid):
    if not data_url or not isinstance(data_url, str):
        return None
    m = re.match(r'^data:image/(png|jpeg);base64,(.+)$', data_url, re.S)
    if not m:
        return None
    try:
        crudo = base64.b64decode(m.group(2))
    except Exception:
        return None
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ruta_abs = os.path.join(base, 'static', 'uploads', 'ga', 'firmas')
    os.makedirs(ruta_abs, exist_ok=True)
    nombre = f'{uid}.png'
    with open(os.path.join(ruta_abs, nombre), 'wb') as fh:
        fh.write(crudo)
    return f'uploads/ga/firmas/{nombre}'


def guardar(sede, datos, usuario_id=None, usuario_nombre=None):
    """Valida, calcula diferencias e inserta el registro.

    Devuelve (ok, mensaje, datos_extra).
    """
    conf = SEDES.get(sede)
    if not conf:
        return False, 'Sede no válida.', {}

    fecha = _fecha(datos.get('fecha'))
    if not fecha:
        return False, 'La fecha no es válida.', {}

    valores = {}
    for clave, columna, etiqueta, obligatorio in conf['contadores']:
        numero = _num(datos.get(clave))
        if obligatorio and numero is None:
            return False, f'Falta la lectura de {etiqueta}.', {}
        valores[clave] = numero

    aves = _entero(datos.get('aves'))
    if aves is None:
        return False, 'Indica el número de aves final.', {}

    conn = get_ga_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT 1 FROM {conf['tabla']} WHERE {conf['fecha']} = %s LIMIT 1",
            (fecha,))
        if cur.fetchone():
            conn.rollback()
            return False, 'Ya existe un registro para esa fecha.', {}

        firma = _guardar_firma(datos.get('firma'), str(uuid.uuid4()))
        if not firma:
            conn.rollback()
            return False, 'La firma es obligatoria.', {}

        anterior = ultima(sede, antes_de=fecha)
        diferencias = {}
        if anterior:
            for clave, _, _, _ in conf['contadores']:
                actual = valores.get(clave)
                previo = anterior['valores'].get(clave)
                if actual is not None and previo is not None:
                    diferencias[clave] = round(actual - previo, 4)

        uid = f'WEB-{uuid.uuid4()}'
        observacion = (datos.get('observacion') or '').strip() or None
        mes = MESES[fecha.month - 1]

        if sede == 'lourdes':
            litros = diferencias.get('ptap')
            litros = round(litros * 1000, 2) if litros is not None else None
            cur.execute("""
                INSERT INTO lourdes_consumo_agua (
                    lourdes_consumo_agua_id, fecha, mes,
                    lectura_contador_agua_salida_ptap, consumo_litro_salida_ptap,
                    lectura_galpon_1, lectura_galpon_2, lectura_lavanderia_lourdes,
                    cantidad_ganado, numero_aves_final, numero_de_personas,
                    firma, observacion)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (uid, fecha, mes, valores.get('ptap'), litros,
                  valores.get('galpon_1'), valores.get('galpon_2'),
                  valores.get('lavanderia'),
                  _entero(datos.get('ganado')), aves,
                  _entero(datos.get('personas')), firma, observacion))
        else:
            cur.execute("""
                INSERT INTO vargas_consumo_agua (
                    vargas_id, fecha_registro, lectura_contador_aves,
                    contador_agua_domestico_oficinas, contador_mortalidad,
                    lectura_contador_lavanderia, num_aves_final, firma, observacion)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (uid, fecha, valores.get('contador_aves'), valores.get('domestico'),
                  valores.get('mortalidad'), valores.get('lavanderia'),
                  aves, firma, observacion))

        conn.commit()
        return True, 'Registro guardado.', {
            'id': uid,
            'diferencias': diferencias,
            'anterior': anterior,
        }
    except Exception as e:
        conn.rollback()
        print(f'[GA CAPTURA] Error guardando consumo de agua: {e}')
        return False, 'No se pudo guardar el registro. Intente de nuevo.', {}
    finally:
        cur.close()
        conn.close()
