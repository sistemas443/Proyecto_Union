import os
from dotenv import load_dotenv
import psycopg2

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    APP_VERSION = '1.0.0'

    # Entorno de ejecucion. En 'local' la aplicacion solo arranca si la conexion
    # apunta a una base de pruebas local terminada en _test. Asi se evita que una
    # prueba de escritura llegue por error a la base de produccion.
    ENTORNO = os.environ.get('ENTORNO', 'produccion').strip().lower()
    ES_ENTORNO_LOCAL = ENTORNO in ('local', 'dev', 'development', 'pruebas', 'test')

    DB_HOST = os.environ.get('DB_HOST', '136.114.241.97')
    DB_NAME = os.environ.get('DB_NAME', 'data_vargas')
    DB_USER = os.environ.get('DB_USER', 'admin_app')
    DB_PASSWORD = os.environ.get('DB_PASSWORD')
    DB_PORT = os.environ.get('DB_PORT', '5432')

    if ES_ENTORNO_LOCAL:
        _host_local = DB_HOST in ('127.0.0.1', 'localhost', '::1')
        if not _host_local or not DB_NAME.endswith('_test'):
            raise RuntimeError(
                'ENTORNO local exige una base de pruebas local terminada en _test. '
                f'Configuracion actual: {DB_HOST}/{DB_NAME}. '
                'Corrige .env antes de arrancar.'
            )

    # PIN de desbloqueo del modo kiosco de operarios de Clasificación.
    # Solo lo conoce el Superadmin; se puede cambiar en .env.
    CLASIFICACION_KIOSK_PIN = os.environ.get('CLASIFICACION_KIOSK_PIN', '2580')

    # Segunda base (seguridad y salud en el trabajo). Reutiliza las credenciales
    # principales salvo que se definan variables MASTER_SST_* propias.
    MASTER_SST_HOST = os.environ.get('MASTER_SST_HOST', DB_HOST)
    MASTER_SST_PORT = os.environ.get('MASTER_SST_PORT', DB_PORT)
    MASTER_SST_NAME = os.environ.get('MASTER_SST_DB_NAME', 'master_sst')
    MASTER_SST_USER = os.environ.get('MASTER_SST_USER', DB_USER)
    MASTER_SST_PASSWORD = os.environ.get('MASTER_SST_PASSWORD', DB_PASSWORD)

    # Tercera base (gestion ambiental). Contiene los datos migrados de los
    # aplicativos de AppSheet (sedes Lourdes y Vargas).
    GA_DB_HOST = os.environ.get('GA_DB_HOST', DB_HOST)
    GA_DB_PORT = os.environ.get('GA_DB_PORT', DB_PORT)
    GA_DB_NAME = os.environ.get('GA_DB_NAME', 'master_ga')
    GA_DB_USER = os.environ.get('GA_DB_USER', DB_USER)
    GA_DB_PASSWORD = os.environ.get('GA_DB_PASSWORD', DB_PASSWORD)

try:
    conn = psycopg2.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        dbname=Config.DB_NAME,
        connect_timeout=5
    )

    # --- INICIO DE SILENCIO DE BASE DE DATOS ---
    # Comentamos las siguientes líneas para que la terminal no se llene de texto 
    # cada vez que el servidor se reinicia o detecta un cambio.
    # print("✅ Conectado correctamente a PostgreSQL")
    # print(f"Host: {Config.DB_HOST}")
    # print(f"Base de datos: {Config.DB_NAME}")
    # print(f"Usuario: {Config.DB_USER}")
    # --- FIN DE SILENCIO ---

    conn.close()

except Exception as e:
    # Se evita cualquier carácter especial: si la consola no está en UTF-8, un emoji
    # rompería el arranque con UnicodeEncodeError y ocultaría el error real.
    print("[ERROR] No se pudo conectar con la base de datos:")
    print(str(e).encode('ascii', 'replace').decode('ascii'))