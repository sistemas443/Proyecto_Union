# models/digestivo/services.py
"""Logica de negocio de la evaluacion de sistema digestivo."""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg2

from models.auditoria.services import registrar_cambio
from models.base import get_db_connection
from models.catalogos_comunes import (
    normalizar_detalle_catalogo, normalizar_nombre_catalogo,
)
from models.digestivo import calculos, fotos, model
from models.digestivo.schemas import (
    FECHA_CORTE_CATALOGOS, ITEMS_FOTO, MAX_FOTOS_POR_ITEM, MAX_OBSERVACION,
    RANGO_RATIO_INTESTINO, SEMANAS_HABILITADAS, ErrorConflicto, ErrorValidacion,
    color_regla, normalizar_aves, normalizar_uuid,
)


PATRON_LOTE_LEVANTE = re.compile(r'^\d+(-\d+)?$')


def _es_lote_levante(nombre):
    """Un lote de levante se identifica como 72, 72-11, 69-10, etc."""
    return bool(PATRON_LOTE_LEVANTE.match((nombre or '').strip()))


def _en_levante(lote):
    """True si el lote aun no ha pasado a produccion."""
    fecha = lote.get('fecha_encasetamiento')
    if not fecha:
        return True
    if isinstance(fecha, datetime):
        fecha = fecha.date()
    if isinstance(fecha, str):
        try:
            fecha = date.fromisoformat(fecha[:10])
        except ValueError:
            return True
    return fecha >= date.today()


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


def _texto(valor, limite=4000, campo=None):
    if valor is None:
        return None
    if not isinstance(valor, str):
        if campo:
            raise ErrorValidacion(f'El valor de {campo} no es válido.', campo)
        raise ErrorValidacion('El texto enviado no es válido.')
    return valor.strip()[:limite] or None


def _id_lote_positivo(valor):
    """Convierte y valida un id_lote entero positivo."""
    if isinstance(valor, bool) or valor is None:
        raise ErrorValidacion('El lote seleccionado no es válido.', 'id_lote')
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, float) and valor.is_integer():
        numero = int(valor)
    else:
        texto = str(valor).strip()
        if not re.fullmatch(r'[0-9]+', texto):
            raise ErrorValidacion('El lote seleccionado no es válido.', 'id_lote')
        numero = int(texto)
    if numero <= 0:
        raise ErrorValidacion('El lote seleccionado no es válido.', 'id_lote')
    return numero


CAMPOS_CATALOGO_EVALUACION = (
    ('id_cuidador', 'cuidador', 'Selecciona el cuidador de aves.'),
    ('id_responsable', 'responsable', 'Selecciona el responsable de evaluación.'),
    ('id_quien_diligencia', 'quien_diligencia',
     'Selecciona quién diligencia la evaluación.'),
)


def _id_catalogo_positivo(valor, campo, mensaje):
    """Convierte un id de catalogo; vacio devuelve None."""
    if valor in (None, ''):
        return None
    if isinstance(valor, bool):
        raise ErrorValidacion(mensaje, campo)
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, float) and valor.is_integer():
        numero = int(valor)
    else:
        texto = str(valor).strip()
        if not re.fullmatch(r'[0-9]+', texto):
            raise ErrorValidacion(mensaje, campo)
        numero = int(texto)
    if numero <= 0:
        raise ErrorValidacion(mensaje, campo)
    return numero


def _catalogos_evaluacion(id_cuidador, id_responsable, id_quien_diligencia,
                          actual=None, fecha=None):
    """Valida los 3 catalogos y devuelve ids/nombres.

    Antes de FECHA_CORTE_CATALOGOS los campos son opcionales. Desde esa
    fecha son obligatorios, conservando la compatibilidad de edicion de
    registros antiguos que ya tenian los 3 valores en NULL.
    """
    ids = {
        'id_cuidador': _id_catalogo_positivo(
            id_cuidador, 'id_cuidador', 'Selecciona el cuidador de aves.'),
        'id_responsable': _id_catalogo_positivo(
            id_responsable, 'id_responsable',
            'Selecciona el responsable de evaluación.'),
        'id_quien_diligencia': _id_catalogo_positivo(
            id_quien_diligencia, 'id_quien_diligencia',
            'Selecciona quién diligencia la evaluación.'),
    }
    vacios = {
        'id_cuidador': None,
        'id_responsable': None,
        'id_quien_diligencia': None,
        'cuidador': None,
        'responsable': None,
        'quien_diligencia': None,
    }
    catalogo_opcional = fecha is not None and fecha < FECHA_CORTE_CATALOGOS
    if catalogo_opcional and all(valor is None for valor in ids.values()):
        return vacios

    if not catalogo_opcional and actual is not None:
        actuales = [actual.get(campo) for campo, _, _ in CAMPOS_CATALOGO_EVALUACION]
        if all(valor is None for valor in actuales) and all(
                valor is None for valor in ids.values()):
            return vacios

    if not catalogo_opcional:
        for campo, _, mensaje in CAMPOS_CATALOGO_EVALUACION:
            if ids[campo] is None:
                raise ErrorValidacion(mensaje, campo)

    nombres = model.obtener_nombres_catalogos(
        ids['id_cuidador'], ids['id_responsable'], ids['id_quien_diligencia'])
    if ids['id_cuidador'] is not None and not nombres.get('cuidador'):
        raise ErrorValidacion(
            'El cuidador de aves seleccionado no existe.', 'id_cuidador')
    if ids['id_responsable'] is not None and not nombres.get('responsable'):
        raise ErrorValidacion(
            'El responsable de evaluación seleccionado no existe.',
            'id_responsable')
    if (ids['id_quien_diligencia'] is not None
            and not nombres.get('quien_diligencia')):
        raise ErrorValidacion(
            'La opción de quién diligencia la evaluación no existe.',
            'id_quien_diligencia')
    return {
        **ids,
        'cuidador': nombres.get('cuidador') if ids['id_cuidador'] is not None else None,
        'responsable': (
            nombres.get('responsable')
            if ids['id_responsable'] is not None else None
        ),
        'quien_diligencia': (
            nombres.get('quien_diligencia')
            if ids['id_quien_diligencia'] is not None else None
        ),
    }


def catalogos_formulario(evaluacion=None):
    """Catalogos activos para el formulario (incluye el seleccionado inactivo)."""
    with model.conexion_lectura_digestivo():
        compartidos = model.catalogos_compartidos()
        cuidadores = compartidos['cuidadores']
        responsables = compartidos['responsables']
        quienes = compartidos['quienes_diligencia']

        if evaluacion:
            def _incluir_si_falta(lista, id_actual, todos):
                if not id_actual:
                    return
                try:
                    id_actual = int(id_actual)
                except (TypeError, ValueError):
                    return
                if any(int(op['id']) == id_actual for op in lista):
                    return
                extra = next(
                    (op for op in todos if int(op['id']) == id_actual), None)
                if extra:
                    lista.append(extra)

            falta = False
            for lista, campo in (
                (cuidadores, 'id_cuidador'),
                (responsables, 'id_responsable'),
                (quienes, 'id_quien_diligencia'),
            ):
                id_actual = evaluacion.get(campo)
                if not id_actual:
                    continue
                try:
                    id_actual = int(id_actual)
                except (TypeError, ValueError):
                    continue
                if not any(int(op['id']) == id_actual for op in lista):
                    falta = True
                    break

            if falta:
                todos = model.catalogos_compartidos(incluir_inactivos=True)
                _incluir_si_falta(
                    cuidadores, evaluacion.get('id_cuidador'),
                    todos['cuidadores'])
                _incluir_si_falta(
                    responsables, evaluacion.get('id_responsable'),
                    todos['responsables'])
                _incluir_si_falta(
                    quienes, evaluacion.get('id_quien_diligencia'),
                    todos['quienes_diligencia'])

    return {
        'cuidadores': cuidadores,
        'responsables': responsables,
        'quienes_diligencia': quienes,
    }


def _normalizar_tipo_catalogo(tipo):
    """Normaliza y valida el tipo de catalogo editable/creable."""
    tipo = (tipo or '').strip().lower()
    if tipo in ('quien_diligencia', 'quien-diligencia'):
        return 'quien_diligencia'
    if tipo in ('cuidador', 'responsable'):
        return tipo
    raise ErrorValidacion('Tipo de catálogo no válido.', 'tipo')


def _galpon_catalogo(valor):
    """Valida el galpon opcional del cuidador (entero no negativo)."""
    if valor in (None, ''):
        return None
    if isinstance(valor, bool):
        raise ErrorValidacion('El galpón debe ser un número.', 'galpon')
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ErrorValidacion('El galpón debe ser un número.', 'galpon')
    if numero < 0:
        raise ErrorValidacion('El galpón no puede ser negativo.', 'galpon')
    return numero


def _detalle_catalogo(tipo, creado, galpon=None, cargo=None):
    """Agrega el detalle visible del catalogo a la respuesta."""
    if tipo == 'cuidador':
        creado['detalle'] = f'galpón {galpon}' if galpon is not None else ''
    elif tipo == 'responsable':
        creado['detalle'] = cargo or ''
    else:
        creado['detalle'] = ''
    return creado


def _nombre_catalogo_obligatorio(nombre):
    try:
        return normalizar_nombre_catalogo(nombre, 150)
    except ValueError as error:
        raise ErrorValidacion(str(error), 'nombre')


def _cargo_catalogo(valor):
    try:
        return normalizar_detalle_catalogo(valor, 120, 'cargo')
    except ValueError as error:
        raise ErrorValidacion(str(error), 'cargo')


def crear_catalogo_digestivo(tipo, nombre, galpon=None, cargo=None):
    """Alta rapida de catalogos desde el formulario digestivo."""
    tipo = _normalizar_tipo_catalogo(tipo)
    nombre = _nombre_catalogo_obligatorio(nombre)

    if tipo == 'cuidador':
        galpon_numero = _galpon_catalogo(galpon)
        try:
            creado = model.crear_cuidador(nombre, galpon_numero)
        except ValueError as error:
            raise ErrorValidacion(str(error), 'nombre')
        return _detalle_catalogo(tipo, creado, galpon=galpon_numero)

    if tipo == 'responsable':
        cargo_limpio = _cargo_catalogo(cargo)
        try:
            creado = model.crear_responsable(nombre, cargo_limpio)
        except ValueError as error:
            raise ErrorValidacion(str(error), 'nombre')
        return _detalle_catalogo(tipo, creado, cargo=cargo_limpio)

    try:
        creado = model.crear_quien_diligencia(nombre)
    except ValueError as error:
        raise ErrorValidacion(str(error), 'nombre')
    return _detalle_catalogo(tipo, creado)


def actualizar_catalogo_digestivo(tipo, id_registro, nombre, galpon=None,
                                  cargo=None):
    """Edicion de un registro existente de los catalogos de digestivo."""
    tipo = _normalizar_tipo_catalogo(tipo)
    id_registro = _id_catalogo_positivo(
        id_registro, 'id', 'El registro seleccionado no es válido.')
    if id_registro is None:
        raise ErrorValidacion('El registro seleccionado no es válido.', 'id')
    nombre = _nombre_catalogo_obligatorio(nombre)

    if tipo == 'cuidador':
        galpon_numero = _galpon_catalogo(galpon)
        try:
            actualizado = model.actualizar_cuidador(
                id_registro, nombre, galpon_numero)
        except ValueError as error:
            campo = 'id' if 'no existe' in str(error).lower() else 'nombre'
            raise ErrorValidacion(str(error), campo)
        return _detalle_catalogo(tipo, actualizado, galpon=galpon_numero)

    if tipo == 'responsable':
        cargo_limpio = _cargo_catalogo(cargo)
        try:
            actualizado = model.actualizar_responsable(
                id_registro, nombre, cargo_limpio)
        except ValueError as error:
            campo = 'id' if 'no existe' in str(error).lower() else 'nombre'
            raise ErrorValidacion(str(error), campo)
        return _detalle_catalogo(tipo, actualizado, cargo=cargo_limpio)

    try:
        actualizado = model.actualizar_quien_diligencia(id_registro, nombre)
    except ValueError as error:
        campo = 'id' if 'no existe' in str(error).lower() else 'nombre'
        raise ErrorValidacion(str(error), campo)
    return _detalle_catalogo(tipo, actualizado)


def cambiar_estado_catalogo_digestivo(tipo, id_registro, activo):
    """Activa o inactiva un registro de los catalogos del modulo."""
    tipo = _normalizar_tipo_catalogo(tipo)
    id_registro = _id_catalogo_positivo(
        id_registro, 'id', 'El registro seleccionado no es válido.')
    if id_registro is None:
        raise ErrorValidacion('El registro seleccionado no es válido.', 'id')
    try:
        model.cambiar_estado_catalogo(tipo, id_registro, bool(activo))
    except ValueError as error:
        raise ErrorValidacion(str(error), 'id')
    return {'id': id_registro, 'activo': bool(activo)}


def eliminar_catalogo_digestivo(tipo, id_registro):
    """Elimina un registro de catalogo compartido desde el modulo digestivo."""
    tipo = _normalizar_tipo_catalogo(tipo)
    id_registro = _id_catalogo_positivo(
        id_registro, 'id', 'El registro seleccionado no es válido.')
    if id_registro is None:
        raise ErrorValidacion('El registro seleccionado no es válido.', 'id')
    try:
        resultado = model.eliminar_catalogo(tipo, id_registro)
    except ValueError as error:
        raise ErrorValidacion(str(error), 'id')
    return resultado


def _observacion_general(valor):
    """Valida y limpia las observaciones generales (maximo 400 caracteres)."""
    if valor is None:
        return None
    if not isinstance(valor, str):
        valor = str(valor)
    texto = valor.replace('\r\n', '\n').replace('\r', '\n')
    texto = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', texto).strip()
    if len(texto) > MAX_OBSERVACION:
        raise ErrorValidacion(
            f'Las observaciones generales no pueden superar {MAX_OBSERVACION} caracteres.',
            'observaciones')
    return texto or None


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


def _serializar(evaluacion, aves, historico=None, referencias=None):
    """Estructura unica para API y plantillas."""
    promedios = _promedios(aves)
    incompleta, faltantes = calculos.evaluacion_incompleta(aves)
    desfasada, referencia = _fecha_desfasada(evaluacion, referencias or {})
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
        'id_cuidador': evaluacion.get('id_cuidador'),
        'cuidador': evaluacion.get('cuidador') or '',
        'id_responsable': evaluacion.get('id_responsable'),
        'responsable': evaluacion.get('responsable') or '',
        'id_quien_diligencia': evaluacion.get('id_quien_diligencia'),
        'quien_diligencia': evaluacion.get('quien_diligencia') or '',
        'estado_lote': evaluacion.get('estado_lote') or 'ACTIVO',
        'variedad': evaluacion.get('variedad') or '',
        'aves': [_fila_ave(a) for a in aves],
        'total_fotos': sum(len(a.get('fotos') or []) for a in aves),
        'promedios': promedios,
        'incompleta': incompleta,
        'faltantes': faltantes,
        'desfasada': desfasada,
        'fecha_referencia': referencia.strftime('%Y-%m-%d') if referencia else None,
        'historico': historico or {},
        'es_historico': bool(evaluacion.get('es_historico')),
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


def listar_lotes(semana, solo_evaluados=False, solo_activos=False,
                 incluir_peso=False, rol=None):
    """Lotes disponibles para registrar o consultar, con su estado."""
    with model.conexion_lectura_digestivo():
        lotes = model.listar_lotes(semana, incluir_peso=incluir_peso)
        from models.permisos_roles import normalizar_rol, es_veterinario
        if normalizar_rol(rol) == 'produccion' or es_veterinario(rol):
            nombre = 'SAN MARTIN'
            lotes = [
                l for l in lotes
                if (l.get('empresa_nombre') or '').strip().upper() == nombre
                or bool(l.get('levante_externo'))
            ]
        for lote in lotes:
            lote['ya_evaluado'] = bool(lote.get('id_evaluacion'))
            lote['tiene_evaluacion_anulada'] = bool(lote.get('tiene_evaluacion_anulada'))
            lote['puede_registrar'] = (
                not lote['ya_evaluado']
                and lote.get('estado') == 'ACTIVO'
                and _es_lote_levante(lote.get('lote'))
                and (_en_levante(lote) or lote['tiene_evaluacion_anulada'])
            )
            if incluir_peso:
                lote['peso'] = lote.pop('peso')
                lote['peso_origen'] = lote.pop('peso_origen')
                lote['peso_fecha'] = lote.pop('peso_fecha')
        if solo_evaluados:
            lotes = [l for l in lotes if l.get('ya_evaluado')]
        if solo_activos:
            # Misma regla que /lotes: ACTIVO segun la clasificacion real del lote.
            # Los lotes ya evaluados siguen visibles; solo se marcan como tales.
            lotes = [l for l in lotes if l.get('estado') == 'ACTIVO']
        return lotes


def peso_lote(id_lote, semana):
    """Peso de referencia para el formulario."""
    with model.conexion_lectura_digestivo():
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


def _resultado_existente(id_evaluacion, semana):
    """Respuesta idempotente para una evaluación ya sincronizada."""
    aves = model.aves_de_evaluacion(id_evaluacion)
    return {
        'id': id_evaluacion,
        'advertencias': [],
        'existente': True,
        'aves': [
            {'id': ave['id'], 'numero_ave': ave['numero_ave']}
            for ave in aves
        ],
    }


def crear_evaluacion(semana, id_lote, fecha, aves, observaciones, usuario_id,
                     usuario_nombre, id_cliente=None, origen='online',
                     id_cuidador=None, id_responsable=None,
                     id_quien_diligencia=None):
    """Registra una evaluacion nueva (online u offline, idempotente)."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')

    id_cliente = normalizar_uuid(id_cliente, 'id_cliente')
    id_lote = _id_lote_positivo(id_lote)

    if id_cliente:
        existente = model.obtener_evaluacion_por_cliente(id_cliente)
        if existente:
            return _resultado_existente(existente, semana)

    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote seleccionado no existe.')
    if lote.get('estado') != 'ACTIVO':
        raise ErrorValidacion('Solo se pueden evaluar lotes activos.')
    if not _es_lote_levante(lote.get('lote')):
        raise ErrorValidacion('El lote seleccionado no corresponde a un lote de levante.')
    if not _en_levante(lote) and not model.tiene_evaluacion_anulada(id_lote, semana):
        raise ErrorValidacion('El lote ya no está en etapa de levante.')

    existente = model.buscar_evaluacion_activa(id_lote, semana)
    if existente:
        raise ErrorConflicto(
            f'El lote {lote["lote"]} ya tiene una evaluación de Semana {semana}.',
            existente,
        )

    peso = _peso_del_lote(id_lote, semana)
    aves_normalizadas = [calculos.derivados(a) for a in normalizar_aves(aves)]
    fecha_eval = _fecha(fecha)
    observaciones = _observacion_general(observaciones)
    catalogos = _catalogos_evaluacion(
        id_cuidador, id_responsable, id_quien_diligencia, fecha=fecha_eval)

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
            'id_cliente': id_cliente,
            'origen': origen if origen in ('online', 'offline') else 'online',
            'id_cuidador': catalogos['id_cuidador'],
            'id_responsable': catalogos['id_responsable'],
            'id_quien_diligencia': catalogos['id_quien_diligencia'],
        })
        aves_creadas = []
        for ave in aves_normalizadas:
            id_ave = model.insertar_ave(cur, id_evaluacion, ave)
            aves_creadas.append({
                'id': id_ave,
                'numero_ave': ave['numero_ave'],
            })
        _auditar(
            cur, usuario_id, usuario_nombre, 'INSERT', id_evaluacion,
            'registro', None,
            f'Lote {lote["lote"]} · Semana {semana} · {len(aves_normalizadas)} aves'
            f' · Cuidador {catalogos["cuidador"] or "-"}'
            f' · Responsable {catalogos["responsable"] or "-"}'
            f' · Diligencia {catalogos["quien_diligencia"] or "-"}',
        )
        conn.commit()
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        if id_cliente:
            existente = model.obtener_evaluacion_por_cliente(id_cliente)
            if existente:
                return _resultado_existente(existente, semana)
        existente = model.buscar_evaluacion_activa(id_lote, semana)
        if existente:
            raise ErrorConflicto(
                f'El lote {lote["lote"]} ya tiene una evaluación de Semana {semana}.',
                existente,
            )
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    return {
        'id': id_evaluacion,
        'advertencias': advertencias,
        'existente': False,
        'aves': aves_creadas,
    }


def _aves_actuales(id_evaluacion):
    return model.aves_de_evaluacion(id_evaluacion)


def actualizar_evaluacion(id_evaluacion, semana, id_lote, fecha, aves,
                          observaciones, usuario_id, usuario_nombre,
                          id_cuidador=None, id_responsable=None,
                          id_quien_diligencia=None):
    """Edicion en sitio con auditoria campo por campo."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')

    id_lote = _id_lote_positivo(id_lote)
    actual = model.obtener_evaluacion(id_evaluacion)
    if not actual or actual.get('eliminado_en'):
        raise ErrorValidacion('La evaluación no existe o fue anulada.')
    if int(actual.get('semana') or 0) != int(semana):
        raise ErrorValidacion('La evaluación no corresponde a la semana indicada.')

    lote = model.obtener_lote(id_lote)
    if not lote:
        raise ErrorValidacion('El lote seleccionado no existe.')
    if not _es_lote_levante(lote.get('lote')):
        raise ErrorValidacion('El lote seleccionado no corresponde a un lote de levante.')

    duplicado = model.buscar_evaluacion_activa(id_lote, semana, excluir_id=id_evaluacion)
    if duplicado:
        raise ErrorConflicto(
            f'El lote {lote["lote"]} ya tiene otra evaluación de Semana {semana}.'
        )

    aves_normalizadas = [calculos.derivados(a) for a in normalizar_aves(aves)]
    fecha_eval = _fecha(fecha)
    observaciones = _observacion_general(observaciones)
    catalogos = _catalogos_evaluacion(
        id_cuidador, id_responsable, id_quien_diligencia,
        actual=actual, fecha=fecha_eval)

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
            'id_cuidador': catalogos['id_cuidador'],
            'id_responsable': catalogos['id_responsable'],
            'id_quien_diligencia': catalogos['id_quien_diligencia'],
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
        for campo, etiqueta in (
            ('id_cuidador', 'cuidador'),
            ('id_responsable', 'responsable'),
            ('id_quien_diligencia', 'quien_diligencia'),
        ):
            if _distinto(actual.get(campo), catalogos[campo]):
                _auditar(cur, usuario_id, usuario_nombre, 'UPDATE', id_evaluacion,
                         etiqueta, actual.get(etiqueta), catalogos[etiqueta])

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

    motivo = _texto(motivo, 500, 'motivo') or 'Anulación desde el módulo'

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


def _faltantes_molleja_intestino(promedios):
    """Devuelve los promedios clave que faltan para calcular el geomean."""
    faltantes = []
    if not promedios or promedios.get('porc_molleja') is None:
        faltantes.append('sin promedio de % molleja')
    if not promedios or promedios.get('ratio_intestino') is None:
        faltantes.append('sin promedio de intestino 4 y 5x')
    return faltantes


def _fecha_desfasada(evaluacion, referencias):
    """True si la fecha difiere mas de 21 dias de la semana del lote."""
    fecha = evaluacion.get('fecha')
    if isinstance(fecha, datetime):
        fecha = fecha.date()
    if not isinstance(fecha, date):
        try:
            fecha = date.fromisoformat(str(fecha)[:10])
        except (TypeError, ValueError):
            return False, None
    referencia = referencias.get(
        (int(evaluacion.get('id_lote')), int(evaluacion.get('semana')))
    )
    if not referencia:
        recepcion = evaluacion.get('fecha_recepcion')
        if isinstance(recepcion, datetime):
            recepcion = recepcion.date()
        if isinstance(recepcion, date):
            dias = 42 if int(evaluacion.get('semana')) == 6 else 84
            referencia = recepcion + timedelta(days=dias)
    if not referencia:
        return False, None
    return abs((referencia - fecha).days) > 21, referencia


def _geomean(evaluaciones, aves_por_evaluacion, referencias=None):
    """Calcula los promedios geometricos con evaluaciones completas."""
    if referencias is None:
        referencias = (
            model.fechas_semanales(evaluaciones[0]['semana']) if evaluaciones else {}
        )
    promedios = []
    ids_incluidos = set()
    excluidas = []
    for evaluacion in evaluaciones:
        aves = aves_por_evaluacion.get(evaluacion['id'], [])
        promedios_evaluacion = calculos.promedios_aves(aves) if aves else {}
        faltantes = _faltantes_molleja_intestino(promedios_evaluacion)
        incompleta, _ = calculos.evaluacion_incompleta(aves)
        desfasada, referencia = _fecha_desfasada(evaluacion, referencias)
        motivos = list(faltantes)
        if incompleta:
            motivos.append('datos incompletos en uno o más registros de ave')
        if desfasada:
            motivos.append(
                f'fecha desfasada ({evaluacion.get("fecha")} vs {referencia})'
            )
        if aves and not incompleta and not faltantes and not desfasada:
            promedios.append(promedios_evaluacion)
            ids_incluidos.add(evaluacion['id'])
        else:
            excluidas.append({
                'id': evaluacion['id'],
                'lote': evaluacion.get('lote'),
                'motivos': motivos or ['sin aves'],
            })

    historico = calculos.historico_geometrico(promedios)
    salida = {clave: _float(valor) for clave, valor in historico.items()}
    salida['color_molleja'] = color_regla(historico.get('porc_molleja'))
    salida['color_intestino'] = color_regla(historico.get('ratio_intestino'))
    salida['evaluaciones_incluidas'] = len(promedios)
    salida['evaluaciones_excluidas'] = len(excluidas)
    salida['detalle_excluidas'] = excluidas
    return salida, ids_incluidos


def _historico(semana, evaluacion_actual_id, evaluaciones, aves_por_evaluacion,
               referencias=None):
    """Geomean por variable omitiendo datos faltantes o en cero."""
    salida, ids_incluidos = _geomean(
        evaluaciones, aves_por_evaluacion, referencias)
    salida['incluye_actual'] = evaluacion_actual_id in ids_incluidos
    salida['evaluacion_actual_excluida'] = evaluacion_actual_id not in ids_incluidos
    return salida


def historico_semana(semana, evaluaciones=None, aves_por_evaluacion=None,
                     referencias=None):
    """Promedios geometricos de la semana para la vista general."""
    if evaluaciones is None or aves_por_evaluacion is None:
        with model.conexion_lectura_digestivo():
            if evaluaciones is None:
                evaluaciones = model.listar_evaluaciones(semana)
            if aves_por_evaluacion is None:
                aves_por_evaluacion = model.aves_de_evaluaciones(
                    [e['id'] for e in evaluaciones])
    salida, _ = _geomean(evaluaciones, aves_por_evaluacion, referencias)
    return salida


def datos_semana(semana):
    """Carga una sola vez evaluaciones, aves y referencias para la semana."""
    with model.conexion_lectura_digestivo():
        evaluaciones = model.listar_evaluaciones(semana)
        aves_por_evaluacion = model.aves_de_evaluaciones(
            [e['id'] for e in evaluaciones])
        referencias = model.fechas_semanales(semana)
    return evaluaciones, aves_por_evaluacion, referencias


def detalle_evaluacion(id_evaluacion):
    """Evaluacion completa con promedios e historico de la semana."""
    with model.conexion_lectura_digestivo():
        evaluacion = model.obtener_evaluacion(id_evaluacion)
        if not evaluacion:
            return None
        aves = model.aves_de_evaluacion(id_evaluacion)

        evaluaciones = model.listar_evaluaciones(evaluacion['semana'])
        ids_otras = [
            e['id'] for e in evaluaciones
            if int(e['id']) != int(id_evaluacion)
        ]
        aves_por_evaluacion = model.aves_de_evaluaciones(ids_otras)
        aves_por_evaluacion[id_evaluacion] = aves
        referencias = model.fechas_semanales(evaluacion['semana'])
    historico = _historico(
        evaluacion['semana'], id_evaluacion, evaluaciones, aves_por_evaluacion,
        referencias,
    )
    datos = _serializar(evaluacion, aves, historico, referencias)
    datos['eliminado_en'] = bool(evaluacion.get('eliminado_en'))
    return datos


def listar_evaluaciones(semana, evaluaciones=None, aves_por_evaluacion=None,
                        referencias=None):
    """Listado para la consulta y la tabla de historicos."""
    if semana not in SEMANAS_HABILITADAS:
        raise ErrorValidacion('Esta semana todavía no está habilitada.')
    if evaluaciones is None or aves_por_evaluacion is None or referencias is None:
        with model.conexion_lectura_digestivo():
            if evaluaciones is None:
                evaluaciones = model.listar_evaluaciones(semana)
            if aves_por_evaluacion is None:
                aves_por_evaluacion = model.aves_de_evaluaciones(
                    [e['id'] for e in evaluaciones])
            if referencias is None:
                referencias = model.fechas_semanales(semana)
    salida = []
    for evaluacion in evaluaciones:
        aves = aves_por_evaluacion.get(evaluacion['id'], [])
        incompleta, faltantes = calculos.evaluacion_incompleta(aves)
        desfasada, referencia = _fecha_desfasada(evaluacion, referencias)
        fila = {
            'id': evaluacion['id'],
            'lote': evaluacion['lote'],
            'semana': evaluacion['semana'],
            'fecha': evaluacion['fecha'].strftime('%Y-%m-%d'),
            'n_aves': evaluacion['n_aves'],
            'peso_prom_g': _float(evaluacion['peso_prom_g']),
            'peso_prom_origen': evaluacion.get('peso_prom_origen'),
            'estado_lote': evaluacion.get('estado_lote') or 'ACTIVO',
            'variedad': evaluacion.get('variedad') or '',
            'id_cuidador': evaluacion.get('id_cuidador'),
            'cuidador': evaluacion.get('cuidador') or '',
            'id_responsable': evaluacion.get('id_responsable'),
            'responsable': evaluacion.get('responsable') or '',
            'id_quien_diligencia': evaluacion.get('id_quien_diligencia'),
            'quien_diligencia': evaluacion.get('quien_diligencia') or '',
            'es_historico': bool(evaluacion.get('es_historico')),
            'promedios': _promedios(aves),
            'incompleta': incompleta,
            'faltantes': faltantes,
            'desfasada': desfasada,
            'fecha_referencia': referencia.strftime('%Y-%m-%d') if referencia else None,
        }
        salida.append(fila)
    return salida


def agregar_foto(id_ave, item, archivo, usuario_id, usuario_nombre,
                 id_evaluacion=None, orden=None):
    """Agrega una foto validando el maximo de 3 por item.

    `orden` permite reintentos idempotentes desde la cola offline: si esa
    posicion ya existe, se devuelve la foto existente en lugar de duplicarla.
    """
    if item not in ITEMS_FOTO:
        raise ErrorValidacion('El ítem de la foto no es válido.')

    ave = model.obtener_ave(id_ave)
    if not ave:
        raise ErrorValidacion('El ave no existe o la evaluación fue anulada.')
    if id_evaluacion is not None and int(ave['id_evaluacion']) != int(id_evaluacion):
        raise ErrorValidacion('El ave no pertenece a esta evaluación.')
    if ave.get('eval_eliminada'):
        raise ErrorValidacion('No se pueden agregar fotos a una evaluación anulada.')

    if orden is not None:
        try:
            orden = int(orden)
        except (TypeError, ValueError):
            orden = None
        if orden is not None and 1 <= orden <= MAX_FOTOS_POR_ITEM:
            existente = model.foto_por_orden(id_ave, item, orden)
            if existente:
                return {
                    'id': existente['id'],
                    'id_ave': id_ave,
                    'item': item,
                    'orden': orden,
                    'nombre_original': existente.get('nombre_original'),
                    'existente': True,
                }

    if model.contar_fotos(id_ave, item) >= MAX_FOTOS_POR_ITEM:
        raise ErrorValidacion(f'Ya hay {MAX_FOTOS_POR_ITEM} fotos de {item} para esta ave.')

    if orden is None or not (1 <= orden <= MAX_FOTOS_POR_ITEM):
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
