# routes/reporte_diario/vistas.py
from datetime import date

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

from routes.routes import login_requerido
from models.lotes.services import get_lotes_distintos, get_lotes_agrupados
from models.reporte_diario import (
    MESES,
    actualizar_cliente,
    cabecera_lote,
    consolidado_mes,
    crear_cliente,
    crear_desinfectante,
    crear_proceso,
    eliminar_cliente,
    estado_mes,
    guardar_campo,
    guardar_modulos_entrada,
    guardar_procesos,
    guardar_ventas_dia,
    listar_clientes,
    listar_desinfectantes,
    listar_mes,
    listar_procesos,
    listar_ventas_dia,
    modulos_entrada,
    mort_total_de,
    otras_del_dia,
    resumen_ventas_mes,
    saldo_inicial,
    sincronizar_diario,
    tabla_disponible,
    ventas_tablas_disponibles,
)

reporte_diario_bp = Blueprint('reporte_diario', __name__)


@reporte_diario_bp.route('/reporte-diario', methods=['GET', 'POST'])
@login_requerido
def reporte_diario():
    # --- Lote seleccionado ---------------------------------------------------
    if request.method == 'POST':
        lote = (request.form.get('lote') or '').strip()
        mes_txt = (request.form.get('mes') or '').strip()
        if lote and lote != 'VACIO':
            session['ultimo_lote'] = lote
    else:
        lote = (request.args.get('lote') or '').strip()
        mes_txt = (request.args.get('mes') or '').strip()
        if not lote:
            lote = session.get('ultimo_lote', '')

    # --- Mes visualizado (por defecto, el actual) ----------------------------
    hoy = date.today()
    anio, mes = hoy.year, hoy.month

    if len(mes_txt) == 7 and mes_txt[4] == '-':
        try:
            anio_tmp = int(mes_txt[:4])
            mes_tmp = int(mes_txt[5:7])
            if 1 <= mes_tmp <= 12 and 2000 <= anio_tmp <= 2100:
                anio, mes = anio_tmp, mes_tmp
        except ValueError:
            pass

    # --- Datos ---------------------------------------------------------------
    hay_tabla = tabla_disponible()
    cabecera = None
    filas = []
    totales = {}
    aves_encasetadas = 0
    hay_desinfeccion = False
    mods_entrada = []

    if lote and lote != 'VACIO' and hay_tabla:
        cabecera = cabecera_lote(lote)
        if cabecera:
            aves_encasetadas = (
                cabecera.get('no_aves_encasetadas')
                or cabecera.get('no_pollitas_recibidas')
                or 0
            )
            saldo_apertura = saldo_inicial(cabecera.get('id'), anio, mes)
            if saldo_apertura is None:
                saldo_apertura = aves_encasetadas

            filas, totales = listar_mes(cabecera.get('id'), anio, mes, saldo_apertura)

            if aves_encasetadas > 0:
                totales['porc_mort'] = round(
                    (aves_encasetadas - totales.get('saldo_final', 0)) / aves_encasetadas * 100, 3
                )
            else:
                totales['porc_mort'] = 0.0
            totales['saldo_apertura'] = saldo_apertura
            hay_desinfeccion = any(
                (f['datos'] or {}).get('desinfeccion') == 'Sí' for f in filas
            )
            mods_entrada = modulos_entrada(cabecera.get('id'))

    todos_procesos = listar_procesos(solo_activos=False)
    procesos_catalogo = [p for p in todos_procesos if p.get('activo', True)]
    colores_procesos = {p['nombre']: p['color'] for p in todos_procesos}

    ventas_habilitadas = ventas_tablas_disponibles()
    ventas_mes = {}
    if cabecera and ventas_habilitadas:
        ventas_mes = resumen_ventas_mes(cabecera.get('id'), anio, mes)

    return render_template(
        'produccion/reporte_diario.html',
        lotes=get_lotes_distintos(),
        lotes_agrupados=get_lotes_agrupados(session.get('user_rol')),
        lote_seleccionado=lote,
        cabecera=cabecera,
        filas=filas,
        totales=totales,
        aves_encasetadas=aves_encasetadas,
        anio=anio,
        mes=mes,
        mes_nombre=MESES[mes - 1],
        mes_valor=f'{anio:04d}-{mes:02d}',
        hay_tabla=hay_tabla,
        hoy=hoy,
        hay_desinfeccion=hay_desinfeccion,
        mods_entrada=mods_entrada,
        desinfectantes=listar_desinfectantes(),
        procesos_catalogo=procesos_catalogo,
        colores_procesos=colores_procesos,
        ventas_habilitadas=ventas_habilitadas,
        ventas_mes=ventas_mes,
    )


@reporte_diario_bp.route('/reporte-diario/guardar', methods=['POST'])
@login_requerido
def guardar():
    """Guarda una celda del reporte y devuelve el mes recalculado."""
    datos = request.get_json(silent=True) or {}
    lote = (datos.get('lote') or '').strip()
    fecha_txt = (datos.get('fecha') or '').strip()
    campo = (datos.get('campo') or '').strip()
    valor = datos.get('valor')

    if not lote or not fecha_txt or not campo:
        return jsonify(ok=False, error='Faltan datos para guardar'), 400

    try:
        fecha = date.fromisoformat(fecha_txt)
    except ValueError:
        return jsonify(ok=False, error='Fecha inválida'), 400

    cabecera = cabecera_lote(lote)
    if not cabecera:
        return jsonify(ok=False, error='No se encontró el lote'), 404

    aves = cabecera.get('no_aves_encasetadas') or cabecera.get('no_pollitas_recibidas') or 0
    saldo_ap = saldo_inicial(cabecera['id'], fecha.year, fecha.month)
    if saldo_ap is None:
        saldo_ap = aves

    filas, _ = listar_mes(cabecera['id'], fecha.year, fecha.month, saldo_ap)
    indice = next((i for i, f in enumerate(filas) if f['fecha'] == fecha), None)
    if indice is None:
        return jsonify(ok=False, error='La fecha no pertenece al mes mostrado'), 400

    saldo_previo = filas[indice - 1]['saldo'] if indice > 0 else saldo_ap
    actual = filas[indice]['datos'] or {}

    # Validación: las muertes (y las "otras" que descuentan) no pueden superar el saldo
    if campo in ('muertas', 'otras'):
        def a_entero(v):
            limpio = ''.join(c for c in str(v if v is not None else '') if c.isdigit())
            return int(limpio) if limpio else 0

        muertas = a_entero(actual.get('muertas'))
        otras = a_entero(actual.get('otras'))
        afecta = actual.get('afecta_saldo', True)

        if campo == 'muertas':
            muertas = a_entero(valor)
        else:
            otras = a_entero(valor)

        total = muertas + (otras if afecta else 0)
        if total > saldo_previo:
            return jsonify(
                ok=False,
                error=f'Las muertes del día ({total:,}) superan el saldo disponible ({saldo_previo:,}).',
            ), 400

    try:
        guardar_campo(cabecera['id'], lote, fecha_txt, campo, valor)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400

    # Reporte Diario es la primera captura del día: los campos operativos se
    # replican en el Diario con su misma cascada de cálculo.
    aviso_diario = {'sincronizado': False, 'motivo': 'no_aplica'}
    if campo in ('produccion', 'alimento', 'muertas', 'agua', 'otras'):
        afecta = actual.get('afecta_saldo')
        if afecta is None:
            afecta = True
        aviso_diario = sincronizar_diario(cabecera['id'], fecha, campo, valor, afecta)

    saldos, totales = estado_mes(cabecera['id'], fecha.year, fecha.month, saldo_ap)
    if aves:
        totales['porc_mort'] = round(
            (aves - totales.get('saldo_final', 0)) / aves * 100, 3
        )

    return jsonify(
        ok=True,
        mort_total=mort_total_de(cabecera['id'], fecha_txt),
        saldos=saldos,
        totales=totales,
        diario=aviso_diario,
    )


@reporte_diario_bp.route('/reporte-diario/procesos', methods=['POST'])
@login_requerido
def guardar_procesos_api():
    """Guarda los procesos del día y los módulos donde se aplicaron."""
    datos = request.get_json(silent=True) or {}
    lote = (datos.get('lote') or '').strip()
    fecha_txt = (datos.get('fecha') or '').strip()
    procesos = datos.get('procesos')

    if not lote or not fecha_txt:
        return jsonify(ok=False, error='Faltan datos para guardar'), 400

    try:
        fecha = date.fromisoformat(fecha_txt)
    except ValueError:
        return jsonify(ok=False, error='Fecha inválida'), 400

    cabecera = cabecera_lote(lote)
    if not cabecera:
        return jsonify(ok=False, error='No se encontró el lote'), 404

    try:
        limpios = guardar_procesos(cabecera['id'], lote, fecha, procesos or [])
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudieron guardar los procesos: {e}")
        return jsonify(ok=False, error='No se pudieron guardar los procesos'), 500

    return jsonify(ok=True, procesos=limpios)


@reporte_diario_bp.route('/reporte-diario/procesos/crear', methods=['POST'])
@login_requerido
def crear_proceso_api():
    """Crea un proceso nuevo en el catálogo."""
    datos = request.get_json(silent=True) or {}
    try:
        proceso = crear_proceso(datos.get('nombre'), datos.get('color'))
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudo crear el proceso: {e}")
        return jsonify(ok=False, error='No se pudo crear el proceso'), 500
    return jsonify(ok=True, proceso=proceso)


@reporte_diario_bp.route('/reporte-diario/imprimir')
@login_requerido
def imprimir():
    """Vista imprimible del reporte mensual (PDF desde el navegador)."""
    lote = (request.args.get('lote') or '').strip()
    mes_txt = (request.args.get('mes') or '').strip()

    if not lote:
        return redirect(url_for('reporte_diario.reporte_diario'))

    hoy = date.today()
    anio, mes = hoy.year, hoy.month
    if len(mes_txt) == 7 and mes_txt[4] == '-':
        try:
            anio_tmp = int(mes_txt[:4])
            mes_tmp = int(mes_txt[5:7])
            if 1 <= mes_tmp <= 12 and 2000 <= anio_tmp <= 2100:
                anio, mes = anio_tmp, mes_tmp
        except ValueError:
            pass

    cabecera = cabecera_lote(lote)
    if not cabecera:
        return redirect(url_for('reporte_diario.reporte_diario'))

    aves = cabecera.get('no_aves_encasetadas') or cabecera.get('no_pollitas_recibidas') or 0
    saldo_ap = saldo_inicial(cabecera.get('id'), anio, mes)
    if saldo_ap is None:
        saldo_ap = aves

    filas, totales = listar_mes(cabecera.get('id'), anio, mes, saldo_ap)
    totales['saldo_apertura'] = saldo_ap
    if aves:
        totales['porc_mort'] = round(
            (aves - totales.get('saldo_final', 0)) / aves * 100, 3
        )
    else:
        totales['porc_mort'] = 0.0

    # Resumen: días por proceso y por módulo.
    resumen = {1: {}, 2: {}, 3: {}, 4: {}}
    for fila in filas:
        for p in ((fila.get('datos') or {}).get('procesos') or []):
            for m in p.get('modulos') or []:
                if m in resumen:
                    resumen[m][p['proceso']] = resumen[m].get(p['proceso'], 0) + 1

    todos_procesos = listar_procesos(solo_activos=False)
    colores_procesos = {p['nombre']: p['color'] for p in todos_procesos}

    usados = []
    for m in (1, 2, 3, 4):
        for nombre in resumen[m]:
            if nombre not in usados:
                usados.append(nombre)

    procesos_resumen = [p for p in todos_procesos if p['nombre'] in usados]
    nombres_catalogo = {p['nombre'] for p in todos_procesos}
    for nombre in usados:
        if nombre not in nombres_catalogo:
            procesos_resumen.append({'nombre': nombre, 'color': '#8b97a5'})
            colores_procesos[nombre] = '#8b97a5'

    return render_template(
        'produccion/reporte_diario_imprimir.html',
        lote_seleccionado=lote,
        cabecera=cabecera,
        filas=filas,
        totales=totales,
        aves=aves,
        anio=anio,
        mes=mes,
        mes_nombre=MESES[mes - 1],
        mes_valor=f'{anio:04d}-{mes:02d}',
        resumen=resumen,
        procesos_resumen=procesos_resumen,
        colores_procesos=colores_procesos,
        hoy=hoy,
    )


@reporte_diario_bp.route('/reporte-diario/config-entrada', methods=['POST'])
@login_requerido
def config_entrada():
    """Marca qué módulos tienen la puerta/entrada del galpón."""
    datos = request.get_json(silent=True) or {}
    lote = (datos.get('lote') or '').strip()
    modulos = datos.get('modulos') or []

    if not lote:
        return jsonify(ok=False, error='Falta el lote'), 400
    if not isinstance(modulos, list):
        modulos = [modulos]

    cabecera = cabecera_lote(lote)
    if not cabecera:
        return jsonify(ok=False, error='No se encontró el lote'), 404

    limpios = guardar_modulos_entrada(cabecera['id'], modulos)
    return jsonify(ok=True, modulos=limpios)


@reporte_diario_bp.route('/reporte-diario/desinfectantes', methods=['POST'])
@login_requerido
def crear_desinfectante_api():
    """Agrega un producto al catalogo de desinfectantes."""
    datos = request.get_json(silent=True) or {}
    nombre = (datos.get('nombre') or '').strip()

    if not nombre:
        return jsonify(ok=False, error='Escribe el nombre del producto'), 400

    try:
        producto = crear_desinfectante(nombre)
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudo crear el desinfectante: {e}")
        return jsonify(ok=False, error='No se pudo guardar el producto'), 400

    return jsonify(ok=True, desinfectante=producto)

# ============================================================
# Ventas de aves (columna "Otros" del Reporte Diario)
# ============================================================
def _fecha_iso(texto):
    try:
        return date.fromisoformat(str(texto or '').strip())
    except (TypeError, ValueError):
        return None


def _entero_no_negativo(valor):
    limpio = ''.join(c for c in str(valor if valor is not None else '') if c.isdigit())
    return int(limpio) if limpio else 0


def _sin_tablas_ventas():
    return jsonify(
        ok=False,
        error='Falta ejecutar migraciones/2026_12_19_ventas_aves.sql en la base de datos.',
    ), 400


@reporte_diario_bp.route('/reporte-diario/ventas', methods=['GET'])
@login_requerido
def ventas_dia_api():
    """Ventas y comentarios de la columna Otros para un lote y una fecha."""
    lote = (request.args.get('lote') or '').strip()
    fecha = _fecha_iso(request.args.get('fecha'))
    if not lote or not fecha:
        return jsonify(ok=False, error='Faltan el lote y la fecha'), 400
    cabecera = cabecera_lote(lote)
    if not cabecera:
        return jsonify(ok=False, error='No se encontró el lote'), 404
    if not ventas_tablas_disponibles():
        return _sin_tablas_ventas()

    ventas = listar_ventas_dia(cabecera['id'], fecha)
    return jsonify(
        ok=True,
        lote=lote,
        fecha=fecha.isoformat(),
        otras=otras_del_dia(cabecera['id'], fecha),
        ventas=ventas,
        total_aves=sum(v['aves'] for v in ventas),
        clientes=listar_clientes(False),
    )


@reporte_diario_bp.route('/reporte-diario/ventas', methods=['POST'])
@login_requerido
def guardar_ventas_api():
    """Reemplaza las ventas del día y guarda el valor de la columna otras."""
    datos = request.get_json(silent=True) or {}
    lote = (datos.get('lote') or '').strip()
    fecha = _fecha_iso(datos.get('fecha'))
    if not lote or not fecha:
        return jsonify(ok=False, error='Faltan el lote y la fecha'), 400
    cabecera = cabecera_lote(lote)
    if not cabecera:
        return jsonify(ok=False, error='No se encontró el lote'), 404
    if not ventas_tablas_disponibles():
        return _sin_tablas_ventas()

    ventas = datos.get('ventas')
    if ventas is None:
        ventas = []
    if not isinstance(ventas, list):
        return jsonify(ok=False, error='La lista de ventas no es válida'), 400

    aves = cabecera.get('no_aves_encasetadas') or cabecera.get('no_pollitas_recibidas') or 0
    saldo_ap = saldo_inicial(cabecera['id'], fecha.year, fecha.month)
    if saldo_ap is None:
        saldo_ap = aves

    filas, _ = listar_mes(cabecera['id'], fecha.year, fecha.month, saldo_ap)
    indice = next((i for i, f in enumerate(filas) if f['fecha'] == fecha), None)
    if indice is None:
        return jsonify(ok=False, error='La fecha no pertenece al mes mostrado'), 400
    saldo_previo = filas[indice - 1]['saldo'] if indice > 0 else saldo_ap
    actual = filas[indice]['datos'] or {}

    # Si no llega "otras", se toma la suma de aves de las ventas.
    if datos.get('otras') is None:
        otras = sum(
            _entero_no_negativo(v.get('aves'))
            for v in ventas if isinstance(v, dict)
        )
    else:
        otras = _entero_no_negativo(datos.get('otras'))

    muertas = _entero_no_negativo(actual.get('muertas'))
    afecta = actual.get('afecta_saldo', True)
    total = muertas + (otras if afecta else 0)
    if total > saldo_previo:
        return jsonify(
            ok=False,
            error=f'Las muertes y otros del día ({total:,}) superan el saldo disponible ({saldo_previo:,}).',
        ), 400

    try:
        guardadas = guardar_ventas_dia(
            cabecera['id'], lote, fecha, ventas,
            usuario=session.get('user_nombre'),
        )
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudieron guardar las ventas de aves: {e}")
        return jsonify(ok=False, error='No se pudieron guardar las ventas de aves'), 500

    try:
        guardar_campo(cabecera['id'], lote, fecha.isoformat(), 'otras', otras)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400

    aviso_diario = sincronizar_diario(cabecera['id'], fecha, 'otras', otras, afecta)

    saldos, totales = estado_mes(cabecera['id'], fecha.year, fecha.month, saldo_ap)
    if aves:
        totales['porc_mort'] = round(
            (aves - totales.get('saldo_final', 0)) / aves * 100, 3
        )
    else:
        totales['porc_mort'] = 0.0

    return jsonify(
        ok=True,
        otras=otras,
        total_aves=sum(v['aves'] for v in guardadas),
        ventas=guardadas,
        saldos=saldos,
        totales=totales,
        diario=aviso_diario,
        mort_total=mort_total_de(cabecera['id'], fecha.isoformat()),
    )


@reporte_diario_bp.route('/reporte-diario/ventas/clientes', methods=['GET', 'POST'])
@login_requerido
def ventas_clientes_api():
    """Lista los clientes de venta de aves o crea uno nuevo."""
    if not ventas_tablas_disponibles():
        return _sin_tablas_ventas()
    if request.method == 'GET':
        return jsonify(ok=True, clientes=listar_clientes(False))
    datos = request.get_json(silent=True) or {}
    try:
        cliente = crear_cliente(datos.get('nombre'))
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudo crear el cliente: {e}")
        return jsonify(ok=False, error='No se pudo guardar el cliente'), 500
    return jsonify(ok=True, cliente=cliente)


@reporte_diario_bp.route('/reporte-diario/ventas/clientes/<int:id_cliente>', methods=['POST', 'DELETE'])
@login_requerido
def venta_cliente_item(id_cliente):
    """Renombra, activa/desactiva o elimina un cliente."""
    if not ventas_tablas_disponibles():
        return _sin_tablas_ventas()
    if request.method == 'DELETE':
        try:
            eliminar_cliente(id_cliente)
        except ValueError as e:
            return jsonify(ok=False, error=str(e)), 400
        except Exception as e:
            print(f"[REPORTE DIARIO] No se pudo eliminar el cliente: {e}")
            return jsonify(ok=False, error='No se pudo eliminar el cliente'), 500
        return jsonify(ok=True)
    datos = request.get_json(silent=True) or {}
    nombre = datos.get('nombre') if 'nombre' in datos else None
    activo = datos.get('activo') if 'activo' in datos else None
    try:
        cliente = actualizar_cliente(id_cliente, nombre=nombre, activo=activo)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except Exception as e:
        print(f"[REPORTE DIARIO] No se pudo actualizar el cliente: {e}")
        return jsonify(ok=False, error='No se pudo guardar el cliente'), 500
    return jsonify(ok=True, cliente=cliente)


@reporte_diario_bp.route('/reporte-diario/ventas/consolidado')
@login_requerido
def ventas_consolidado_api():
    """Consolidado de ventas por día: clientes, remisiones y total de aves."""
    if not ventas_tablas_disponibles():
        return _sin_tablas_ventas()
    hoy = date.today()
    anio, mes = hoy.year, hoy.month
    mes_txt = (request.args.get('mes') or '').strip()
    if len(mes_txt) == 7 and mes_txt[4] == '-':
        try:
            anio_tmp = int(mes_txt[:4])
            mes_tmp = int(mes_txt[5:7])
            if 1 <= mes_tmp <= 12 and 2000 <= anio_tmp <= 2100:
                anio, mes = anio_tmp, mes_tmp
        except ValueError:
            pass

    lote = (request.args.get('lote') or '').strip()
    id_lote = None
    if lote:
        cabecera = cabecera_lote(lote)
        if not cabecera:
            return jsonify(ok=False, error='No se encontró el lote'), 404
        id_lote = cabecera['id']

    datos = consolidado_mes(anio, mes, id_lote)
    return jsonify(
        ok=True,
        mes=f'{anio:04d}-{mes:02d}',
        mes_nombre=MESES[mes - 1],
        lote=lote or 'Todos los lotes',
        dias=datos['dias'],
        totales=datos['totales'],
        por_cliente=datos['por_cliente'],
    )
