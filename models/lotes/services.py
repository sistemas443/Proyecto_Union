# models/lotes/services.py
from models.base import parse_empty, traducir_error, get_db_connection, to_float_safe
from models.lotes import model

# Importamos los gatillos de las otras tablas
from models.diario.services import generar_estructura_diario
from models.clasificacion.services import generar_estructura_clasificacion

# 1. Producción (Carpeta antigua)
from models.semanal.services import (
    generar_estructura_semanal_unificada,
    recalcular_lote_semanal_completo_directo,
)

# 2. Levante (Nuevas carpetas independientes)
from models.semanal_levante.services import (
    generar_estructura_semanal_levante,
    recalcular_lote_semanal_levante_directo,
)

# 3. ¡LA NUEVA DIRECCIÓN DE PRIMERA SEMANA!
from models.primera_semana.services import (
    generar_estructura_primera_semana,
    update_dia_0_desde_formulario,
    recalcular_primera_semana_cascada_interna,
)
from models.primera_semana.dia2_services import recalcular_dia2_si_existe


def _auditar_cabecera(id_lote, campo, accion, usuario_id=None, usuario_nombre=None):
    """Registra en auditoría un cambio de cabecera para refrescar consolidados."""
    try:
        from models.auditoria.services import registrar_cambio
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            registrar_cambio(
                usuario_id=usuario_id,
                usuario_nombre=usuario_nombre or 'Sistema',
                tabla='cabecera_lotes',
                id_registro=id_lote,
                campo=campo,
                valor_anterior=None,
                valor_nuevo='Formulario de lote',
                accion=accion,
                cursor=cur,
            )
            conn.commit()
        finally:
            cur.close()
            conn.close()
    except Exception as e:
        print(f"[AUDITORIA CABECERA] {e}")


def recalcular_lote_completo(id_lote):
    """Recalcula producción, levante y primera semana de un lote.

    Se usa después de editar la cabecera para que los consolidados no queden
    con datos derivados viejos.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT lote, no_pollitas_recibidas FROM cabecera_lotes WHERE id = %s",
            (id_lote,),
        )
        fila = cur.fetchone()
        if not fila:
            return False, "Lote no encontrado."

        lote, pollitas = fila
        aves_iniciales = to_float_safe(pollitas) or 0.0

        recalcular_lote_semanal_completo_directo(id_lote, cur)
        recalcular_lote_semanal_levante_directo(id_lote, cur)
        recalcular_primera_semana_cascada_interna(lote, aves_iniciales, cur)
        recalcular_dia2_si_existe(lote, aves_iniciales, cur)

        conn.commit()
        return True, "Recalculado."
    except Exception as e:
        conn.rollback()
        return False, str(e)
    finally:
        cur.close()
        conn.close()


def recalcular_lote_por_nombre(lote):
    """Resuelve el id del lote y ejecuta recalcular_lote_completo."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (lote,))
        fila = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not fila:
        return False, "Lote no encontrado."
    return recalcular_lote_completo(fila[0])

def get_lotes_distintos():
    """
    Llama al modelo para obtener una lista única de los nombres de los lotes.
    Actúa como un puente directo entre la vista (el controlador) y la base de datos.
    """
    return model.fetch_lotes_distintos()


def get_lotes_agrupados(rol=None):
    """Lotes agrupados en ACTIVOS y CONCLUIDOS, del más joven al más viejo.

    Con el rol PRODUCCION se aplica la misma visibilidad de /lotes: solo lotes
    de SAN MARTIN o externos con levante externo = SI.
    """
    from models.lotes.clasificacion import fetch_clasificacion_lotes
    from models.permisos_roles import normalizar_rol, es_veterinario

    info = fetch_clasificacion_lotes()
    es_produccion = normalizar_rol(rol) == 'produccion' or es_veterinario(rol)
    grupos = {'ACTIVO': [], 'CONCLUIDO': []}
    for lote, datos in info.items():
        empresa = (datos.get('empresa') or '').strip().upper()
        visible = (not es_produccion) or empresa == 'SAN MARTIN' or bool(datos.get('levante_externo'))
        if not visible:
            continue
        fecha = datos.get('fecha_recepcion')
        fecha_iso = fecha.isoformat() if hasattr(fecha, 'isoformat') else (str(fecha) if fecha else '')
        estado = datos.get('estado') or 'ACTIVO'
        grupos.setdefault(estado, []).append({
            'nombre': lote,
            'fecha': fecha_iso,
            'variedad': datos.get('variedad') or '',
        })

    for lista in grupos.values():
        lista.sort(key=lambda l: l['fecha'], reverse=True)

    # Dentro de cada estado, subgrupos por abreviatura (69, 70, 72...).
    resultado = []
    for estado, titulo in (('ACTIVO', 'ACTIVOS'), ('CONCLUIDO', 'CONCLUIDOS')):
        subgrupos = {}
        for lote in grupos.get(estado, []):
            nombre = lote['nombre']
            prefijo = nombre.split('-')[0] if '-' in nombre else 'Otros'
            subgrupos.setdefault(prefijo, []).append(lote)
        for prefijo, lotes in subgrupos.items():
            resultado.append({
                'id': f'{estado}-{prefijo}',
                'titulo': f'{titulo} · {prefijo}',
                'estado': estado,
                'prefijo': prefijo,
                'lotes': lotes,
            })
    return resultado


def get_todos_los_lotes(cur=None):
    """
    Obtiene la lista completa de lotes y realiza una "inyección" inteligente de datos.
    Busca específicamente la fila del "Día 0" en la tabla 'primera_semana' para cada lote
    y fusiona esos valores al diccionario principal. 
    Uso común: Es fundamental para que, al presionar el botón de "Editar", 
    los campos del Día 0 en el formulario web aparezcan ya llenos.
    """
    lotes = model.fetch_todos_los_lotes(cur)

    from models.base import get_db_connection
    import psycopg2.extras

    propio = cur is None
    conn = get_db_connection() if propio else None
    cur_bd = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) if propio else cur

    # Si el cursor del llamador no devuelve diccionarios, se normaliza aqui
    if lotes and not isinstance(lotes[0], dict):
        columnas = [d[0] for d in cur_bd.description]
        lotes = [dict(zip(columnas, fila)) for fila in lotes]

    try:
        # Una sola consulta trae el Día 0 de todos los lotes (antes era una por lote)
        cur_bd.execute("""
            SELECT 
                lote,
                mortalidad AS dia0_mortalidad, 
                sel AS dia0_sel,
                consumo_kg AS dia0_consumo_kg, 
                cons_k_acum AS dia0_cons_k_acum,
                peso_tabla AS dia0_peso_tabla, 
                peso_real AS dia0_peso_real,
                unif_10_menos AS dia0_unif_10_menos, 
                porc_uniformidad AS dia0_porc_uniformidad,
                unif_10_mas AS dia0_unif_10_mas, 
                coef_variacion AS dia0_coef_variacion
            FROM primera_semana_activa
            WHERE semana = '0'
        """)
        columnas_dia0 = [
            'dia0_mortalidad', 'dia0_sel', 'dia0_consumo_kg', 'dia0_cons_k_acum',
            'dia0_peso_tabla', 'dia0_peso_real', 'dia0_unif_10_menos',
            'dia0_porc_uniformidad', 'dia0_unif_10_mas', 'dia0_coef_variacion',
        ]
        dia0_por_lote = {}
        for fila in cur_bd.fetchall():
            if isinstance(fila, dict):
                datos = dict(fila)
                nombre_lote = datos.pop('lote')
            else:
                nombre_lote = fila[0]
                datos = dict(zip(columnas_dia0, fila[1:]))
            dia0_por_lote[nombre_lote] = datos

        for lote in lotes:
            lote_nombre = lote.get('lote')
            if lote_nombre and lote_nombre in dia0_por_lote:
                lote.update(dict(dia0_por_lote[lote_nombre]))
    except Exception as e:
        print(f"[ERROR FETCH DÍA 0 PARA EDICIÓN]: {e}")
    finally:
        if propio:
            cur_bd.close()
            conn.close()

    return lotes
        
    return lotes

def requiere_datos_encasetamiento(datos) -> bool:
    """
    Indica si el lote exige fecha de recepción, pollitas y aves encasetadas.

    Solo se eximen cuando la empresa es distinta de SAN MARTIN y el levante
    externo está en NO. Sin empresa asignada se mantienen obligatorios.
    """
    levante = str(datos.get('levante_externo') or 'NO').strip().upper()
    if levante == 'SI':
        return True

    empresa_id = parse_empty(datos.get('empresa_id'))
    if empresa_id is None:
        return True

    nombre = model.nombre_empresa(empresa_id)
    if not nombre:
        return True

    return nombre.strip().upper() == 'SAN MARTIN'


def generar_estructuras_pendientes(lote_nombre, id_lote):
    """
    Genera las estructuras que falten cuando el lote ya tiene fecha de recepción.

    Se usa al editar: un lote registrado sin gestión (terceros sin levante) nace
    solo con la cabecera y completa sus tablas cuando se llena la fecha.
    Cada generador es idempotente: si ya existen filas, no hace nada.
    """
    if not lote_nombre or not id_lote:
        return

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT fecha_recepcion, fecha_encasetamiento FROM cabecera_lotes WHERE id = %s",
            (id_lote,),
        )
        fila = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if not fila or not fila[0]:
        return

    fecha_recepcion, fecha_encasetamiento = fila
    generar_estructura_diario(lote_nombre, id_lote, fecha_recepcion)
    generar_estructura_semanal_unificada(lote_nombre, fecha_encasetamiento, id_lote)
    generar_estructura_clasificacion(lote_nombre, id_lote)
    generar_estructura_primera_semana(lote_nombre, fecha_recepcion)
    generar_estructura_semanal_levante(lote_nombre, fecha_recepcion, id_lote)


def guardar_nuevo_lote(datos, usuario_id=None, usuario_nombre=None):
    """
    Orquesta la creación de un lote completamente nuevo en el sistema.
    1. Valida que el nombre no esté duplicado.
    2. Guarda la información en la tabla principal (Cabecera).
    3. Dispara todos los "gatillos" para generar las plantillas vacías en las tablas de diario, semanal, etc.
    """
    from models.auditoria.services import registrar_error

    lote_nombre = parse_empty(datos.get('lote'))

    # Campos obligatorios para poder crear el lote. Los lotes de terceros sin
    # levante externo (empresa distinta de SAN MARTIN y levante_externo = NO)
    # no exigen datos de encasetamiento.
    if requiere_datos_encasetamiento(datos):
        campos_requeridos = {
            'fecha_recepcion': 'Fecha de recepción',
            'no_pollitas_recibidas': 'Número de pollitas recibidas',
            'no_aves_encasetadas': 'Número de aves encasetadas',
        }
    else:
        campos_requeridos = {}

    faltantes = [etiqueta for campo, etiqueta in campos_requeridos.items()
                 if parse_empty(datos.get(campo)) is None]

    if not lote_nombre:
        return False, "El nombre del lote no puede estar vacío."

    if faltantes:
        mensaje = f"Los siguientes campos son obligatorios: {', '.join(faltantes)}."
        registrar_error(
            tabla='cabecera_lotes',
            contexto='Crear lote',
            mensaje=f"'{lote_nombre}': {mensaje}",
            usuario_id=usuario_id,
            usuario_nombre=usuario_nombre,
        )
        return False, mensaje

    # Verificación de seguridad para evitar duplicados
    if model.check_lote_exists(lote_nombre):
        return False, f"Ya existe un lote registrado como '{lote_nombre}'."

    try:
        # 1. Guardar en BD (Cabecera) y obtener el ID recién creado
        id_lote = model.insert_lote(datos, lote_nombre, parse_empty)

        # Lote de terceros sin levante externo: se registra solo la cabecera.
        # Las estructuras se generan cuando se complete la fecha de recepción.
        if not requiere_datos_encasetamiento(datos):
            _auditar_cabecera(id_lote, 'formulario', 'INSERT', usuario_id, usuario_nombre)
            return True, (
                "Lote registrado. Complete la fecha de recepción desde Editar "
                "para generar las tablas de producción."
            )
        
        # 2. Empaquetamos los datos del Día 0 recibidos del formulario HTML
        # Esto sirve para enviarlos directamente a la tabla de Primera Semana
        datos_dia_0 = {
            'sel': datos.get('dia0_sel'),
            'peso_tabla': datos.get('dia0_peso_tabla'),
            'peso_real': datos.get('dia0_peso_real'),
            'unif_10_menos': datos.get('dia0_unif_10_menos'),
            'porc_uniformidad': datos.get('dia0_porc_uniformidad'),
            'unif_10_mas': datos.get('dia0_unif_10_mas'),
            'coef_variacion': datos.get('dia0_coef_variacion'),
            'mortalidad': datos.get('dia0_mortalidad'),
            'consumo_kg': datos.get('dia0_consumo_kg'),
            'cons_k_acum': datos.get('dia0_cons_k_acum'),
            'consumo_gr_a_d': datos.get('dia0_consumo_gr_a_d')
        }
        
        # 3. GATILLOS: Crear los esqueletos de las tablas dependientes
        # Al ejecutar esto, el lote nace con todas sus filas vacías preparadas
        generar_estructura_diario(lote_nombre, id_lote, datos.get('fecha_recepcion'))
        generar_estructura_semanal_unificada(lote_nombre, datos.get('fecha_recepcion'), id_lote)
        generar_estructura_clasificacion(lote_nombre, id_lote)
        
        # Gatillo Nuevo: Primera Semana con los datos inyectados del Día 0
        generar_estructura_primera_semana(lote_nombre, datos.get('fecha_recepcion'), datos_dia_0=datos_dia_0)
        
        # Gatillo Nuevo: Estructura exclusiva de Levante
        generar_estructura_semanal_levante(lote_nombre, datos.get('fecha_recepcion'), id_lote)

        # Eco/PRO: todo lote nuevo nace con la tabla base nutricional
        try:
            from models.planta_alimentos.tablas_nutricionales import TablaNutricional
            TablaNutricional.sembrar_eco_pro(lote_nombre)
        except Exception as e:
            print(f"[AVISO ECO/PRO {lote_nombre}]: {e}")

        _auditar_cabecera(id_lote, 'formulario', 'INSERT', usuario_id, usuario_nombre)

        return True, "Lote creado exitosamente"
    except Exception as e:
        registrar_error(
            tabla='cabecera_lotes',
            contexto='Crear lote',
            mensaje=f"'{lote_nombre}': {type(e).__name__}: {e}",
            usuario_id=usuario_id,
            usuario_nombre=usuario_nombre,
        )
        return False, traducir_error(str(e))


def actualizar_lote(id_lote, datos, usuario_id=None, usuario_nombre=None):
    """
    Coordina la modificación de un lote que ya existe en el sistema.
    INCLUYE RENOMBRAMIENTO MASIVO: Si el nombre del lote cambia, actualiza todas las tablas satélite.
    Sobreescribe la cabecera y sincroniza cambios del "Día 0".
    """
    try:
        # Importamos la herramienta para conectarnos directo a la base de datos
        from models.base import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        
        # PASO 1: Descubrimos cómo se llamaba el lote antes de que el usuario lo editara
        cur.execute("SELECT lote FROM cabecera_lotes WHERE id = %s", (id_lote,))
        resultado = cur.fetchone()
        
        if not resultado:
            return False, "El lote que intentas editar ya no existe en la base de datos."
            
        lote_viejo = resultado[0] # Guardamos el nombre antiguo
        lote_nuevo = parse_empty(datos.get('lote')) # Extraemos el nombre que viene del formulario
        
        # PASO 2: Verificamos si realmente hubo un cambio de nombre
        if lote_nuevo and lote_viejo != lote_nuevo:
            
            # Medida de seguridad: Validar que el nuevo nombre no se lo hayan puesto ya a otro lote distinto
            cur.execute("SELECT id FROM cabecera_lotes WHERE lote = %s", (lote_nuevo,))
            if cur.fetchone():
                return False, f"No puedes renombrarlo a '{lote_nuevo}' porque ya existe otro lote con ese nombre."
            
            # --- INICIO DEL RENOMBRAMIENTO EN CASCADA ---
            # Le cambiamos el nombre en la tabla principal (Cabecera)
            cur.execute("UPDATE cabecera_lotes SET lote = %s WHERE id = %s", (lote_nuevo, id_lote))
            
            # Actualizamos las tablas que guardan el nombre como texto para no perder el enlace de datos
            cur.execute("UPDATE primera_semana SET lote = %s WHERE lote = %s", (lote_nuevo, lote_viejo))
            cur.execute("UPDATE primera_semana_dia2 SET lote = %s WHERE lote = %s", (lote_nuevo, lote_viejo))
            
            # Actualizamos las tablas asociadas (si tienen columna 'lote' además del id_lote)
            cur.execute("UPDATE data_diario SET lote = %s WHERE id_lote = %s", (lote_nuevo, id_lote))
            
            # --- LÍNEA CORREGIDA CON LA TABLA CORRECTA ---
            cur.execute("UPDATE bd_vargas SET lote = %s WHERE id_lote = %s", (lote_nuevo, id_lote))
            
            cur.execute("UPDATE semanal_levante SET lote = %s WHERE id_lote = %s", (lote_nuevo, id_lote))
            cur.execute("UPDATE clasificacion_produccion SET lote = %s WHERE id_lote = %s", (lote_nuevo, id_lote))
            # --- FIN DEL RENOMBRAMIENTO EN CASCADA ---
            
            # Confirmamos y guardamos permanentemente este cambio en la BD
            conn.commit()
            
        # Cerramos los puentes a la base de datos por seguridad y rendimiento
        cur.close()
        conn.close()

        # PASO 3: Ejecutamos la actualización normal de los demás campos 
        # (Granjas, fechas, cantidades, etc.) usando el modelo habitual
        model.update_lote(id_lote, datos, parse_empty)

        # Si el lote acaba de completar su fecha de recepcion, se crean las
        # estructuras que faltaban (lotes registrados sin gestion).
        generar_estructuras_pendientes(lote_nuevo or lote_viejo, id_lote)
        
        # PASO 4: MAGIA FINAL - Mandamos los datos nuevos a la tabla Primera Semana (Día 0)
        if lote_nuevo:
            update_dia_0_desde_formulario(lote_nuevo, datos, usuario_id=usuario_id, usuario_nombre=usuario_nombre)

        # PASO 5: Recalcular las tablas derivadas para que consolidados vea los cambios
        rec_ok, rec_msg = recalcular_lote_completo(id_lote)
        _auditar_cabecera(id_lote, 'formulario', 'UPDATE', usuario_id, usuario_nombre)

        if not rec_ok:
            from models.auditoria.services import registrar_error
            registrar_error(
                tabla='cabecera_lotes',
                contexto='Recalcular lote',
                mensaje=rec_msg,
                id_lote=id_lote,
                usuario_id=usuario_id,
                usuario_nombre=usuario_nombre,
            )
            return True, "Lote actualizado, pero no se pudo recalcular: " + rec_msg

        return True, "Lote actualizado exitosamente"
        
    except Exception as e:
        from models.auditoria.services import registrar_error
        registrar_error(
            tabla='cabecera_lotes',
            contexto='Editar lote',
            mensaje=f"{type(e).__name__}: {e}",
            id_lote=id_lote,
            usuario_id=usuario_id,
            usuario_nombre=usuario_nombre,
        )
        return False, traducir_error(str(e))

def borrar_lote(id_lote):
    """
    Puente que comunica la orden de borrar un lote al modelo.
    Desencadenará el borrado profundo (en cascada) de todas las tablas relacionadas.
    """
    return model.delete_lote(id_lote)

def get_opciones_dinamicas(cur=None):
    """
    Llama al modelo para obtener el diccionario de autocompletados (ciudades, marcas, etc.).
    Sirve para enviar estos datos al HTML y facilitar la digitación del usuario.
    """
    return model.fetch_opciones_dinamicas(cur)