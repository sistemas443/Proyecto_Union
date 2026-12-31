from flask import Flask, flash, jsonify, request, redirect, url_for, session
from config import Config
import gzip
import werkzeug.serving

# Importación de Blueprints
from routes.routes import bp
from routes.planta_alimentos.catalogo_a import planta_bp
from routes.planta_alimentos.tablas_nutricionales import tn_bp
from routes.primera_semana.vistas import primera_semana_bp
from routes.semanal_levante.vistas import semanal_levante_bp
from routes.semanal.vistas import semanal_bp
from routes.diario.vistas import diario_bp
from routes.reporte_diario.vistas import reporte_diario_bp
from routes.clasificacion.vistas import clasificacion_bp
from routes.lotes.vistas import lotes_bp
from routes.calificacion_lotes.vistas import calificacion_bp
from routes.eventualidades.vistas import eventualidades_bp
from routes.catalogos.api import catalogos_bp
from routes.consolidados.vistas import consolidados_bp
from routes.digestivo.vistas import digestivo_bp
from routes.produccion_iconos import produccion_iconos_bp
from routes.carga_datos.vistas import carga_datos_bp
from routes.talento_humano.vistas import talento_humano_bp  # NUEVO: Talento Humano
from routes.gestion_ambiental.vistas import gestion_ambiental_bp  # NUEVO: Gestion Ambiental
from routes.necropsias.api import necropsias_bp  # NUEVO: Necropsias y mortalidad (API)
from routes.hisopados.vistas import hisopados_bp  # Hisopados de arrastre (Procedimientos Lotes)
from routes.archivos import archivos_bp  # Archivos centralizados (/archivos/...)

# --- INICIO DEL FILTRO INFALIBLE PARA OCULTAR GET ---
class ManejadorSilencioso(werkzeug.serving.WSGIRequestHandler):
    def log_request(self, code='-', size='-'):
        if 'GET' in self.requestline:
            return  # Oculta peticiones GET en la consola
        super().log_request(code, size)
# --- FIN DEL FILTRO ---

def registrar_errores_globales(app):
    """
    Guarda en el historial de auditoría cualquier excepción no atrapada por las rutas.
    Se registra con tabla 'sistema' y con la ruta que se estaba atendiendo como contexto.
    """
    from flask import jsonify, request, session
    from werkzeug.exceptions import HTTPException
    from models.auditoria.services import registrar_error

    @app.errorhandler(413)
    def peticion_demasiado_grande(error):
        if request.path.startswith(
            ('/api/digestivo/', '/api/consolidados/sistema-digestivo')
        ):
            return jsonify({
                'status': 'error',
                'msg': 'El archivo o la petición supera el tamaño máximo permitido.',
            }), 413
        return error

    @app.errorhandler(Exception)
    def error_no_controlado(error):
        es_error_cliente = isinstance(error, HTTPException) and error.code < 500

        # Los errores del cliente (404, 401, etc.) no son fallos del sistema, no se registran
        if not es_error_cliente:
            try:
                registrar_error(
                    tabla='sistema',
                    contexto=f'{request.method} {request.path}'[:100],
                    mensaje=f'{type(error).__name__}: {error}',
                    usuario_id=session.get('user_id'),
                    usuario_nombre=session.get('user_nombre', 'Sistema'),
                )
            except Exception as e:
                print(f"[ERROR REGISTRANDO EXCEPCIÓN GLOBAL]: {e}")

        # Las excepciones HTTP (404, 401, etc.) se responden tal cual
        if isinstance(error, HTTPException):
            return error

        app.logger.exception('Excepción no controlada')
        return 'Error interno del servidor. El fallo quedó registrado en el historial.', 500


def configurar_compresion(app):
    """
    Comprime con gzip las respuestas de texto (HTML, CSS, JS, JSON, SVG).

    No toca imagenes, Excel ni archivos descargables: solo cambia como viaja
    el contenido por la red, el navegador lo descomprime y recibe exactamente
    lo mismo que antes.
    """
    TIPOS_COMPRIMIBLES = (
        'text/',
        'application/json',
        'application/javascript',
        'application/xml',
        'image/svg+xml',
    )
    TAMANO_MINIMO = 500  # bytes

    @app.after_request
    def comprimir(respuesta):
        # Respuestas que no se deben tocar
        if respuesta.direct_passthrough:
            return respuesta
        if respuesta.status_code < 200 or respuesta.status_code >= 300:
            return respuesta
        if respuesta.status_code == 204:
            return respuesta
        if respuesta.headers.get('Content-Encoding'):
            return respuesta

        codificaciones = (request.headers.get('Accept-Encoding') or '').lower()
        if 'gzip' not in codificaciones:
            return respuesta

        tipo = respuesta.mimetype or ''
        if not tipo.startswith(TIPOS_COMPRIMIBLES):
            return respuesta

        datos = respuesta.get_data()
        if len(datos) < TAMANO_MINIMO:
            return respuesta

        comprimido = gzip.compress(datos, 6)
        if len(comprimido) >= len(datos):
            return respuesta

        respuesta.set_data(comprimido)
        respuesta.headers['Content-Encoding'] = 'gzip'
        respuesta.headers['Content-Length'] = str(len(comprimido))
        respuesta.vary.add('Accept-Encoding')
        return respuesta


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # --- FILTROS PERSONALIZADOS JINJA2 ---
    def tiempo_transcurrido(fecha_ingreso):
        """Calcula años, meses y días desde fecha_ingreso hasta hoy"""
        if not fecha_ingreso:
            return "—"
        from datetime import date
        hoy = date.today()
        # Si fecha_ingreso es string, convertir a date
        if isinstance(fecha_ingreso, str):
            try:
                fecha_ingreso = date.fromisoformat(fecha_ingreso)
            except ValueError:
                return "—"
        elif not hasattr(fecha_ingreso, 'year'):
            return "—"

        años = hoy.year - fecha_ingreso.year
        meses = hoy.month - fecha_ingreso.month
        dias = hoy.day - fecha_ingreso.day

        if dias < 0:
            meses -= 1
            # Días del mes anterior
            import calendar
            mes_anterior = hoy.month - 1 if hoy.month > 1 else 12
            año_mes_anterior = hoy.year if hoy.month > 1 else hoy.year - 1
            dias += calendar.monthrange(año_mes_anterior, mes_anterior)[1]

        if meses < 0:
            años -= 1
            meses += 12

        partes = []
        if años > 0:
            partes.append(f"{años}a")
        if meses > 0:
            partes.append(f"{meses}m")
        if dias > 0 or not partes:
            partes.append(f"{dias}d")

        return " ".join(partes)

    app.jinja_env.filters['tiempo_transcurrido'] = tiempo_transcurrido

    def numero_lat(valor, decimales=0):
        """Formatea un número como 1.019,67: miles con punto y decimales con coma."""
        if valor is None:
            return ''
        try:
            texto = f'{float(valor):,.{int(decimales)}f}'
        except (TypeError, ValueError):
            return ''
        return texto.replace(',', 'X').replace('.', ',').replace('X', '.')

    app.jinja_env.filters['numero_lat'] = numero_lat

    def formato_decimal(valor, decimales=2):
        """Devuelve el número con decimales fijos y punto decimal (para inputs)."""
        if valor is None or str(valor).strip() == '':
            return ''
        try:
            numero = float(str(valor).strip().replace(',', '.'))
            return f'{numero:.{int(decimales)}f}'
        except (TypeError, ValueError):
            return ''

    app.jinja_env.filters['formato_decimal'] = formato_decimal

    def miles(valor, decimales=0):
        """Formatea un número con separador de miles y decimales fijos."""
        if valor is None or str(valor).strip() == '':
            return ''
        try:
            numero = float(str(valor).strip().replace(',', ''))
            return f'{numero:,.{int(decimales)}f}'
        except (TypeError, ValueError):
            return ''

    app.jinja_env.filters['miles'] = miles

    def pct(valor, decimales=2):
        """Porcentaje con coma decimal: 0,04 %."""
        if valor is None or str(valor).strip() == '':
            return ''
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            return ''
        return f'{numero:.{int(decimales)}f}'.replace('.', ',') + ' %'

    app.jinja_env.filters['pct'] = pct

    def fecha_dmy(valor):
        """Fecha ISO (AAAA-MM-DD) a DD/MM/AAAA."""
        if not valor:
            return '—'
        texto = str(valor)[:10]
        partes = texto.split('-')
        if len(partes) == 3:
            return f'{partes[2]}/{partes[1]}/{partes[0]}'
        return texto

    app.jinja_env.filters['fecha_dmy'] = fecha_dmy

    def color_variedad(variedad):
        """Clase de color del punto según la variedad del lote."""
        v = (variedad or '').upper()
        if 'LOHMANN' in v:
            return 'azul'
        if 'HY' in v:
            return 'naranja'
        return 'gris'

    app.jinja_env.filters['color_variedad'] = color_variedad

    def corta_variedad(variedad):
        v = (variedad or '').upper()
        if 'LOHMANN' in v:
            return 'Lohmann'
        if 'HY' in v:
            return 'Hy-Line'
        return 'Sin variedad'

    app.jinja_env.filters['corta_variedad'] = corta_variedad

    def nivel_clase(valor):
        """Clase de color para Condición corporal y Calificación calcio."""
        v = str(valor or '').strip()
        if v.startswith('1'):
            return 'bajo'
        if v.startswith('2'):
            return 'regular'
        if v.startswith('3'):
            return 'alto'
        return ''

    app.jinja_env.filters['nivel_clase'] = nivel_clase

    def clase_variedad(variedad):
        """Clase CSS del encabezado de lote según la variedad."""
        v = (variedad or '').upper()
        if 'LOHMANN' in v:
            return 'lote-lohmann'
        if 'HY LINE' in v:
            return 'lote-hyline'
        return ''

    app.jinja_env.filters['clase_variedad'] = clase_variedad
    # ---------------------------------------

    app.config.from_object(Config)

    # Registro de TODOS los Blueprints del proyecto
    app.register_blueprint(bp)                    # Blueprint principal (main)
    app.register_blueprint(planta_bp)              # Blueprint modular de planta de alimentos
    app.register_blueprint(tn_bp)                  # Tablas Nutricionales (Planta de Alimentos)
    app.register_blueprint(primera_semana_bp)      # Blueprint modular de primera semana
    app.register_blueprint(semanal_levante_bp)     # Blueprint modular de semanal levante
    app.register_blueprint(semanal_bp)             # Blueprint modular de semanal producción (+ gráficos)
    app.register_blueprint(diario_bp)              # Blueprint modular de diario
    app.register_blueprint(reporte_diario_bp)       # Reporte Diario (captura diaria por lote)
    app.register_blueprint(clasificacion_bp)       # Blueprint modular de clasificación
    app.register_blueprint(lotes_bp)               # Blueprint modular de lotes (+ cabecera)
    app.register_blueprint(calificacion_bp)        # Calificación de lotes vs tabla genética
    app.register_blueprint(eventualidades_bp)      # Eventualidades por lote (notas en gráficos)
    app.register_blueprint(catalogos_bp)           # Blueprint de catálogos con foto (Superadmin)
    app.register_blueprint(consolidados_bp)         # Blueprint de consolidados L+P
    app.register_blueprint(digestivo_bp)            # Evaluacion de sistema digestivo del ave
    app.register_blueprint(produccion_iconos_bp)   # Iconos personalizados de los encabezados de Produccion
    app.register_blueprint(carga_datos_bp)         # Blueprint modular de carga masiva de datos
    app.register_blueprint(talento_humano_bp)      # NUEVO: Talento Humano
    app.register_blueprint(gestion_ambiental_bp)   # NUEVO: Gestion Ambiental (master_ga)
    app.register_blueprint(necropsias_bp)          # NUEVO: Necropsias y mortalidad
    app.register_blueprint(hisopados_bp)           # Hisopados de arrastre (Procedimientos Lotes)
    app.register_blueprint(archivos_bp)            # Archivos centralizados fuera del código

    # --- CANDADO GLOBAL: el rol Gestion Ambiental solo puede navegar su modulo ---
    @app.before_request
    def _restringir_rol_gestion_ambiental():
        if session.get('user_rol') != 'Gestion Ambiental':
            return None
        endpoint = request.endpoint or ''
        if (endpoint.startswith('gestion_ambiental.')
                or endpoint.startswith('static')
                or endpoint.startswith('archivos.')):
            return None
        if endpoint in ('main.logout', 'main.login', 'main.login_page',
                        'main.foto_usuario', 'main.estado_sesion',
                        'main.pantalla_principal', 'main.revertir_suplantacion'):
            return None
        if request.path == '/favicon.ico':
            return None
        if request.path.startswith('/api/'):
            return {'status': 'error', 'msg': 'Acceso restringido.'}, 403
        return redirect(url_for('gestion_ambiental.inicio'))
    # ---------------------------------------------------------------------------

    # --- CANDADO: roles de Clasificación (Etapa 1) solo navegan su módulo ---
    @app.before_request
    def _restringir_roles_clasificacion():
        rol = session.get('user_rol')
        roles_clasificacion = (
            'Supervisor Clasificación', 'Líder de Clasificación',
            'Operador Pre producción', 'Operador Post producción',
            'Operador Reporte máquina y físico',
        )
        if rol not in roles_clasificacion:
            return None
        endpoint = request.endpoint or ''
        if endpoint.startswith('clasificacion.') and endpoint != 'clasificacion.clas_prod':
            return None
        if endpoint.startswith('static') or endpoint.startswith('archivos.'):
            return None
        if endpoint in ('main.logout', 'main.login', 'main.login_page',
                        'main.foto_usuario', 'main.estado_sesion',
                        'main.revertir_suplantacion'):
            return None
        if request.path == '/favicon.ico':
            return None
        if request.path.startswith('/api/'):
            return {'status': 'error', 'msg': 'Acceso restringido.'}, 403
        return redirect(url_for('clasificacion.registro_clasificacion'))
    # ---------------------------------------------------------------------------

    # --- REGISTRO DE ERRORES NO ESPERADOS EN EL HISTORIAL DE AUDITORÍA ---
    # --- CANDADO GLOBAL: rol Veterinario (solo lectura, modulos de Produccion) ---
    PREFIJOS_PRODUCCION_VET = (
        'lotes.', 'reporte_diario.', 'calificacion_lotes.', 'consolidados.',
        'necropsias.', 'digestivo.', 'hisopados.', 'diario.', 'semanal.',
        'semanal_levante.', 'primera_semana.', 'eventualidades.', 'catalogos.',
    )
    ENDPOINTS_LECTURA_VET = {
        'static', 'archivos.ver', 'produccion_iconos.icono_ver',
        'clasificacion.clas_prod', 'clasificacion.service_worker_clasificacion',
        'main.pantalla_principal', 'main.index', 'main.logout', 'main.login',
        'main.login_page', 'main.foto_usuario', 'main.estado_sesion',
        'main.revertir_suplantacion', 'main.solicitar_pin',
        'main.solicitar_recuperacion', 'main.validar_pin',
        'main.verificar_pin_page', 'main.cambiar_clave_pin',
        'main.cancelar_recuperacion',
    }
    ENDPOINTS_POST_LECTURA_VET = {
        'diario.diario', 'reporte_diario.reporte_diario',
        'semanal.semanal', 'semanal.grafico_general', 'semanal.grafico_conversion',
        'semanal_levante.semanal_levante', 'semanal_levante.grafico_semanal_levante',
        'primera_semana.primera_semana', 'primera_semana.grafico_primera_semana',
        'clasificacion.clas_prod', 'main.login', 'main.solicitar_pin',
        'main.solicitar_recuperacion', 'main.validar_pin', 'main.cambiar_clave_pin',
    }

    def _respuesta_modo_lectura_vet(mensaje):
        endpoint = request.endpoint or ''
        es_api = (request.path.startswith('/api/') or '/api/' in request.path
                  or request.is_json
                  or request.accept_mimetypes.best == 'application/json'
                  or endpoint.startswith((
                      'reporte_diario.', 'necropsias.', 'eventualidades.',
                      'catalogos.', 'diario.', 'semanal.', 'primera_semana.',
                  )))
        if es_api:
            return jsonify({'ok': False, 'status': 'error',
                            'error': mensaje, 'msg': mensaje}), 403
        flash(mensaje, 'warning')
        return redirect(request.referrer or url_for('main.pantalla_principal'))

    @app.before_request
    def _restringir_rol_veterinario():
        from models.permisos_roles import es_veterinario
        if not es_veterinario():
            return None
        if request.path in ('/favicon.ico', '/robots.txt'):
            return None
        endpoint = request.endpoint or ''
        if request.path.startswith('/static/'):
            return None

        es_lectura_web = endpoint in ENDPOINTS_LECTURA_VET or \
            any(endpoint.startswith(p) for p in PREFIJOS_PRODUCCION_VET)

        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            if es_lectura_web:
                return None
            return _respuesta_modo_lectura_vet(
                'Acceso restringido: el rol Veterinario solo puede ver los módulos de Producción.')

        if endpoint in ENDPOINTS_POST_LECTURA_VET:
            return None
        return _respuesta_modo_lectura_vet(
            'Modo lectura: el rol Veterinario no puede agregar, editar ni eliminar registros.')
    # ---------------------------------------------------------------------------

    registrar_errores_globales(app)
    # ------------------------------------

    # --- COMPRESION GZIP DE LAS RESPUESTAS DE TEXTO ---
    configurar_compresion(app)
    # --------------------------------------------------

    # --- ARCHIVOS CENTRALIZADOS (URL autenticada) ---
    @app.context_processor
    def _inyectar_archivo_url():
        from models import archivos

        def archivo_url(ruta_bd):
            if not ruta_bd:
                return ''
            canonica = archivos.ruta_publica_desde_bd(ruta_bd)
            if not canonica:
                return ''
            return url_for('archivos.ver', ruta=canonica)

        return {'archivo_url': archivo_url}
    # ------------------------------------------------

    # --- ICONOS PERSONALIZADOS DE LOS ENCABEZADOS DE PRODUCCION ---
    # Se incrustan en el HTML para que el encabezado no pida imagenes al cargar.
    @app.context_processor
    def _inyectar_produccion_iconos():
        try:
            if not session.get('user_id'):
                return {'produccion_iconos': {}}
            if session.get('user_rol') == 'Talento humano':
                return {'produccion_iconos': {}}
            from models.produccion_iconos import iconos_inline
            return {'produccion_iconos': iconos_inline()}
        except Exception as e:
            print(f"[PRODUCCION ICONOS] Contexto no disponible: {e}")
            return {'produccion_iconos': {}}
    # ----------------------------------------------------

    @app.context_processor
    def _inyectar_permisos_rol():
        from models.permisos_roles import es_rol_solo_lectura, es_veterinario
        return {
            'rol_solo_lectura': es_rol_solo_lectura(),
            'rol_veterinario': es_veterinario(),
        }

    # Detras de nginx con HTTPS: respeta X-Forwarded-Proto/For/Host para que
    # los enlaces y redirecciones se generen con https.
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # El despliegue no ejecuta migraciones: asegura las tablas del modulo
    # digestivo de forma idempotente antes de recibir trafico.
    try:
        from models.digestivo.model import asegurar_esquema
        asegurar_esquema()
    except Exception as error:
        print(f'[DIGESTIVO] No se pudo verificar el esquema: {error}')

    try:
        from models.hisopados.model import asegurar_esquema as asegurar_esquema_hisopados
        asegurar_esquema_hisopados()
    except Exception as error:
        print(f'[HISOPADOS] No se pudo verificar el esquema: {error}')

    # Etapa 1 de Clasificación de huevo: tablas y roles idempotentes
    try:
        from models.clasificacion_etapa1.services import asegurar_esquema as asegurar_esquema_clasificacion
        asegurar_esquema_clasificacion()
    except Exception as error:
        print(f'[CLASIFICACION ETAPA 1] No se pudo verificar el esquema: {error}')

    # Talento Humano: historial de exámenes médicos ocupacionales (idempotente)
    try:
        from models.talento_humano.salud_ocupacional import asegurar_esquema as asegurar_esquema_salud_oc
        asegurar_esquema_salud_oc()
    except Exception as error:
        print(f'[SALUD OCUPACIONAL] No se pudo verificar el esquema: {error}')

    return app

# Instancia global (usada por run.py y servidores WSGI)
app = create_app()

if __name__ == '__main__':
    # Ejecutamos con el manejador silencioso
    app.run(host='0.0.0.0', port=5000, debug=True, request_handler=ManejadorSilencioso)