# models/digestivo/services.py
"""Logica de negocio de la evaluacion de sistema digestivo."""
from datetime import date, datetime
from decimal import Decimal

from models.auditoria.services import registrar_cambio
from models.base import get_db_connection
from models.digestivo import calculos, fotos, model
from models.digestivo.schemas import (
    ITEMS_FOTO, MAX_FOTOS_POR_ITEM, RANGO_RATIO_INTESTINO, SEMANAS_HABILITADAS,
    ErrorConflicto, ErrorValidacion, color_regla, normalizar_aves,
)


def _fecha(valor):
    """Convierte el texto del formulario en fecha."""
    if not valor:
        raise ErrorValidacion('La fecha es obligatoria.', 'fecha')
    if isinstance(valor, date):
        return valor
    try:
        return datetime.strptime(str(valor)[:10], '%Y-%m-%d').date()
    except ValueError:
        raise ErrorValidacion('La fecha no tiene un formato válido.', 'fecha')


def _texto(valor, limite=4000):
    return (valor or '').strip()[:limite] or None


def _advertencias_intestino(aves):
    """Avisa cuando la relacion intestino/ave queda fuera de 2.00-5.50."""
    minimo, maximo = RANGO_RATIO_INTESTINO
    avisos = []
    for ave in aves:
        ratio = ave.get('ratio_intestino')
        if ratio is None:
            continue
        if not (minimo <= ratio <= maximo):
            avisos.append(
                f'Ave {ave["numero_ave"]}: intestino 4 y 5x = {ratio:.2f}, '
                f'fuera del rango {minimo:.2f}–{maximo:.2f}.'
            )
    return avisos


def _auditar(cursor, usuario_id, usuario_nombre, accion, id_registro, campo,
             anterior=None, nuevo=None, tabla='digestivo_evaluaciones'):
    """Registra un cambio en la auditoria existente."""
    registrar_cambio(
        usuario_id, usuario_nombre, tabla, id_registro, campo,
        anterior, nuevo, accion, cursor,
    )


def _float(valor):
    return float(valor) if isinstance(valor, Decimal) else valor


def _distinto(anterior, nuevo):
    """Compara valores ignorando formato (510.00 y 510 son iguales)."""
    if anterior is None and nuevo is None:
        return False
    if anterior is None or nuevo is None:
        return True
    try:
        return Decimal(str(anterior)) != Decimal(str(nuevo))
    except Exception:
        return str(anterior) != str(nuevo)


def _fila_ave(ave):
    """Ave lista para JSON o plantilla."""
    fila = {clave: _float(valor) for clave, valor in ave.items()}
    fila['fotos'] = ave.get('fotos', [])
    fila['color_molleja'] = color_regla(ave.get('porc_molleja'))
    fila['color_intestino'] = color_regla(ave.get('ratio_intestino'))
    return fila


def _promedios(aves):
    """Promedios con formato para pantalla."""
    calculados = calculos.promedios_aves(aves)
    salida = {clave: _float(valor) for clave, valor in calculados.items()}
    salida['color_molleja'] = color_regla(calculados.get('porc_molleja'))
    salida['color_intestino'] = color_regla(calculados.get('ratio_intestino'))
    return salida


def _serializar(evaluacion, aves, historico=None):
    """Estructura unica para API y plantillas."""
    promedios = _promedios(aves)
    return {
        'id': evaluacion['id'],
        'id_lote': evaluacion['id_lote'],
        'lote': evaluacion['lote'],
        'semana': evaluacion['semana'],
        'fecha': evaluacion['fecha'].strftime('%Y-%m-%d') if isinstance(evaluacion['fecha'], (date, datetime)) else str(evaluacion['fecha']),
        'n_aves': evaluacion['n_aves'],
        'peso_prom_g': _float(evaluacion['peso_prom_g']),
        'peso_prom_origen': evaluacion.get('peso_prom_origen'),
        'peso_prom_fecha': str(evaluacion.get('peso_prom_fecha') or ''),
        'observaciones': evaluacion.get('observaciones') or '',
        'estado_lote': evaluacion.get('estado_lote') or 'ACTIVO',
        'variedad': evaluacion.get('variedad') or '',
        'aves': [_fila_ave(a) for a in aves],
        'total_fotos': sum(len(a.get('fotos') or []) for a in aves),
        'promedios': promedios,
        'historico': historico or {},
    }


def _peso_del_lote(id_lote, semana):
    """Peso de referencia y sus metadatos."""
    peso = model.obtener_peso(id_lote, semana)
    if not peso or peso.get('peso') in (None, 0):
        etiqueta = f'Semana {semana}'
        raise ErrorValidacion(
            f'El lote no tiene peso registrado en semanal levante para {etiqueta}. '
            'Registra el peso del lote antes de evaluarlo.'
        )
    return peso


def listar_lotes(semana, solo_evaluados=False, solo_activos=False):
    """Lotes disponibles para registrar o consultar, con su estado."""
    lotes = model.listar_lotes(semana)
    if solo_evaluados:
        lotes = [l for l in lotes if l.get('id_evaluacion')]
    if solo_activos:
        lotes = [l for l in lotes if l.get('estado') == 'ACTIVO']
    for lote in lotes:
        lote['ya_evaluado'] = bool(lote.get('id_evaluacion'))
    return lotes


def peso_lote(id_lote, semana):
    """Peso de referencia para el formulario."""
    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote no existe.')
    peso = _peso_del_lote(id_lote, semana)
    return {
        'id_lote': lote['id'],
        'lote': lote['lote'],
        'variedad': lote.get('variedad') or '',
        'estado': lote.get('estado'),
        'peso': _float(peso['peso']),
        'origen': peso.get('origen'),
        'fecha': str(peso.get('fecha_fin_sem') or ''),
    }


def crear_evaluacion(semana, id_lote, fecha, aves, observaciones, usuario_id, usuario_nombre):
    """Registra una evaluacion nueva."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')

    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote seleccionado no existe.')
    if lote.get('estado') != 'ACTIVO':
        raise ErrorValidacion('Solo se pueden evaluar lotes activos.')

    if model.buscar_evaluacion_activa(id_lote, semana):
        raise ErrorConflicto(
            f'El lote {lote["lote"]} ya tiene una evaluación de Semana {semana}.'
        )

    peso = _peso_del_lote(id_lote, semana)
    aves_normalizadas = [calculos.derivados(a) for a in normalizar_aves(aves)]
    fecha_eval = _fecha(fecha)
    observaciones = _texto(observaciones)

    advertencias = []
    if len(aves_normalizadas) < 3:
        advertencias.append(
            'Se registraron menos de 3 aves. La evaluación queda guardada, '
            'pero la muestra es baja para el análisis.'
        )
    advertencias.extend(_advertencias_intestino(aves_normalizadas))

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        id_evaluacion = model.insertar_evaluacion(cur, {
            'id_lote': id_lote,
            'lote': lote['lote'],
            'semana': semana,
            'fecha': fecha_eval,
            'peso_prom_g': peso['peso'],
            'peso_prom_origen': peso.get('origen') or 'tabla',
            'peso_prom_fecha': peso.get('fecha_fin_sem') or None,
            'n_aves': len(aves_normalizadas),
            'observaciones': observaciones,
            'usuario_id': usuario_id,
        })
        for ave in aves_normalizadas:
            model.insertar_ave(cur, id_evaluacion, ave)
        _auditar(
            cur, usuario_id, usuario_nombre, 'INSERT', id_evaluacion,
            'registro', None,
            f'Lote {lote["lote"]} · Semana {semana} · {len(aves_normalizadas)} aves',
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return {'id': id_evaluacion, 'advertencias': advertencias}


def _aves_actuales(id_evaluacion):
    return model.aves_de_evaluacion(id_evaluacion)


def actualizar_evaluacion(id_evaluacion, semana, id_lote, fecha, aves,
                          observaciones, usuario_id, usuario_nombre):
    """Edicion en sitio con auditoria campo por campo."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')

    actual = model.obtener_evaluacion(id_evaluacion)
    if not actual or actual.get('eliminado_en'):
        raise ErrorValidacion('La evaluación no existe o fue anulada.')

    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote seleccionado no existe.')

    duplicado = model.buscar_evaluacion_activa(id_lote, semana, excluir_id=id_evaluacion)
    if duplicado:
        raise ErrorConflicto(
            f'El lote {lote["lote"]} ya tiene otra evaluación de Semana {semana}.'
        )

    aves_normalizadas = [calculos.derivados(a) for a in normalizar_aves(aves)]
    fecha_eval = _fecha(fecha)
    observaciones = _texto(observaciones)

    cambia_lote_semana = (
        int(actual['id_lote']) != int(id_lote) or int(actual['semana']) != int(semana)
    )
    if cambia_lote_semana:
        peso = _peso_del_lote(id_lote, semana)
    else:
        peso = {
            'peso': actual['peso_prom_g'],
            'origen': actual.get('peso_prom_origen') or 'tabla',
            'fecha_fin_sem': actual.get('peso_prom_fecha'),
        }

    aves_actuales = {a['numero_ave']: a for a in _aves_actuales(id_evaluacion)}
    advertencias = []
    if len(aves_normalizadas) < 3:
        advertencias.append(
            'Se registraron menos de 3 aves. La evaluación queda guardada, '
            'pero la muestra es baja para el análisis.'
        )
    advertencias.extend(_advertencias_intestino(aves_normalizadas))

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cabecera = {
            'id_lote': id_lote,
            'lote': lote['lote'],
            'semana': semana,
            'fecha': fecha_eval,
            'peso_prom_g': peso['peso'],
            'peso_prom_origen': peso.get('origen') or 'tabla',
            'peso_prom_fecha': peso.get('fecha_fin_sem') or None,
            'n_aves': len(aves_normalizadas),
            'observaciones': observaciones,
            'usuario_id': usuario_id,
        }
        model.actualizar_cabecera(cur, id_evaluacion, cabecera)

        if _distinto(actual['lote'], lote['lote']):
            _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                     'lote', actual['lote'], lote['lote'])
        if _distinto(actual['semana'], semana):
            _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                     'semana', actual['semana'], semana)
        if _distinto(actual['fecha'], fecha_eval):
            _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                     'fecha', actual['fecha'], fecha_eval)
        if _distinto(actual['n_aves'], len(aves_normalizadas)):
            _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                     'aves', actual['n_aves'], len(aves_normalizadas))
        if (actual.get('observaciones') or '') != (observaciones or ''):
            _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                     'observaciones', actual.get('observaciones'), observaciones)

        numeros = []
        for ave in aves_normalizadas:
            numero = ave['numero_ave']
            numeros.append(numero)
            existente = aves_actuales.get(numero)
            if existente:
                model.actualizar_ave(cur, existente['id'], ave)
                for campo in (
                    'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm',
                    'peso_bolsa_g', 'tamano_bolsa', 'peso_bazo_g',
                    'longitud_intestino_cm', 'peso_molleja_g',
                ):
                    if _distinto(existente.get(campo), ave.get(campo)):
                        _auditar(cur, usuario_id, usuario_nombre, 'UPDATE',
                                 id_evaluacion, f'ave {numero} · {campo}',
                                 existente.get(campo), ave.get(campo),
                                 tabla='digestivo_aves')
            else:
                model.insertar_ave(cur, id_evaluacion, ave)
                _auditar(cur, usuario_id, usuario_nombre, 'INSERT',
                         id_evaluacion, f'ave {numero}', None, 'agregada',
                         tabla='digestivo_aves')

        model.anular_aves_sobrantes(cur, id_evaluacion, numeros)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return {'id': id_evaluacion, 'advertencias': advertencias}


def anular_evaluacion(id_evaluacion, usuario_id, usuario_nombre, motivo):
    """Anulacion logica con auditoria."""
    actual = model.obtener_evaluacion(id_evaluacion)
    if not actual:
        raise ErrorValidacion('La evaluación no existe.')
    if actual.get('eliminado_en'):
        raise ErrorValidacion('La evaluación ya estaba anulada.')

    motivo = _texto(motivo, 500) or 'Anulación desde el módulo'

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        model.anular_evaluacion(cur, id_evaluacion, usuario_id, motivo)
        _auditar(
            cur, usuario_id, usuario_nombre, 'DELETE', id_evaluacion,
            'registro', f'Lote {actual["lote"]} · Semana {actual["semana"]}',
            f'Anulada: {motivo}',
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return {'id': id_evaluacion}


def _historico(semana, evaluacion_actual_id, evaluaciones, aves_por_evaluacion):
    """Geomean por variable incluyendo la evaluacion actual."""
    promedios = []
    for evaluacion in evaluaciones:
        aves = aves_por_evaluacion.get(evaluacion['id'], [])
        if aves:
            promedios.append(calculos.promedios_aves(aves))
    historico = calculos.historico_geometrico(promedios)
    salida = {clave: _float(valor) for clave, valor in historico.items()}
    salida['incluye_actual'] = any(e['id'] == evaluacion_actual_id for e in evaluaciones)
    salida['color_molleja'] = color_regla(historico.get('porc_molleja'))
    salida['color_intestino'] = color_regla(historico.get('ratio_intestino'))
    return salida


def detalle_evaluacion(id_evaluacion):
    """Evaluacion completa con promedios e historico de la semana."""
    evaluacion = model.obtener_evaluacion(id_evaluacion)
    if not evaluacion:
        return None
    aves = model.aves_de_evaluacion(id_evaluacion)

    evaluaciones = model.listar_evaluaciones(evaluacion['semana'])
    aves_por_evaluacion = model.aves_de_evaluaciones([e['id'] for e in evaluaciones])
    historico = _historico(
        evaluacion['semana'], id_evaluacion, evaluaciones, aves_por_evaluacion
    )

    datos = _serializar(evaluacion, aves, historico)
    datos['eliminado_en'] = bool(evaluacion.get('eliminado_en'))
    return datos


def listar_evaluaciones(semana):
    """Listado para la consulta y la tabla de historicos."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')
    evaluaciones = model.listar_evaluaciones(semana)
    aves_por_evaluacion = model.aves_de_evaluaciones([e['id'] for e in evaluaciones])
    salida = []
    for evaluacion in evaluaciones:
        aves = aves_por_evaluacion.get(evaluacion['id'], [])
        fila = {
            'id': evaluacion['id'],
            'lote': evaluacion['lote'],
            'semana': evaluacion['semana'],
            'fecha': evaluacion['fecha'].strftime('%Y-%m-%d'),
            'n_aves': evaluacion['n_aves'],
            'peso_prom_g': _float(evaluacion['peso_prom_g']),
            'estado_lote': evaluacion.get('estado_lote') or 'ACTIVO',
            'variedad': evaluacion.get('variedad') or '',
            'promedios': _promedios(aves),
        }
        salida.append(fila)
    return salida


def agregar_foto(id_ave, item, archivo, usuario_id, usuario_nombre, id_evaluacion=None):
    """Agrega una foto validando el maximo de 3 por item."""
    if item not in ITEMS_FOTO:
        raise ErrorValidacion('El ítem de la foto no es válido.')

    ave = model.obtener_ave(id_ave)
    if not ave:
        raise ErrorValidacion('El ave no existe o la evaluación fue anulada.')
    if id_evaluacion is not None and int(ave['id_evaluacion']) != int(id_evaluacion):
        raise ErrorValidacion('El ave no pertenece a esta evaluación.')
    if ave.get('eval_eliminada'):
        raise ErrorValidacion('No se pueden agregar fotos a una evaluación anulada.')

    if model.contar_fotos(id_ave, item) >= MAX_FOTOS_POR_ITEM:
        raise ErrorValidacion(f'Ya hay {MAX_FOTOS_POR_ITEM} fotos de {item} para esta ave.')

    orden = model.siguiente_orden_foto(id_ave, item)
    if orden is None:
        raise ErrorValidacion(f'Ya hay {MAX_FOTOS_POR_ITEM} fotos de {item} para esta ave.')

    metadatos = fotos.guardar_foto(archivo, ave['id_evaluacion'])

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        id_foto = model.insertar_foto(cur, {
            'id_ave': id_ave,
            'item': item,
            'orden': orden,
            'ruta': metadatos['ruta'],
            'nombre_original': metadatos['nombre_original'],
            'mime': metadatos['mime'],
            'tamano_bytes': metadatos['tamano_bytes'],
            'usuario_id': usuario_id,
        })
        _auditar(
            cur, usuario_id, usuario_nombre, 'INSERT', id_foto,
            f'foto {item}', None, metadatos['nombre_original'],
            tabla='digestivo_fotos',
        )
        conn.commit()
    except Exception:
        conn.rollback()
        fotos.eliminar_archivo(metadatos['ruta'])
        raise
    finally:
        cur.close()
        conn.close()

    return {
        'id': id_foto,
        'id_ave': id_ave,
        'item': item,
        'orden': orden,
        'nombre_original': metadatos['nombre_original'],
    }


def anular_foto(id_foto, usuario_id, usuario_nombre):
    """Anulacion logica de una foto (el archivo se conserva como evidencia)."""
    foto = model.obtener_foto(id_foto)
    if not foto:
        raise ErrorValidacion('La foto no existe.')
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        model.anular_foto(cur, id_foto, usuario_id)
        _auditar(cur, usuario_id, usuario_nombre, 'DELETE', id_foto,
                 'foto', foto.get('nombre_original'), 'anulada',
                 tabla='digestivo_fotos')
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return {'id': id_foto}
