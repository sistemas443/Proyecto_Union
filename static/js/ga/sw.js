/* Service worker de Gestion Ambiental.
   Alcance limitado a /ga. Cachea pantallas del modulo, formularios,
   estaticos y librerias CDN; las capturas sin red se guardan en IndexedDB. */
const VERSION = 'ga-v9';
const CACHE = VERSION;
const BASE = '/ga';

const FORMULARIOS = [
  BASE + '/registros/residuos-produccion',
  BASE + '/registros/residuos-levante',
  BASE + '/registros/combustible-produccion',
  BASE + '/registros/agua-insitu-produccion',
  BASE + '/registros/agua-insitu-levante',
  BASE + '/registros/pollinaza-traz-levante',
  BASE + '/registros/combustible-levante',
  BASE + '/registros/gallinaza-produccion',
  BASE + '/registros/agua-lab-levante',
  BASE + '/registros/agua-residual-levante',
  BASE + '/registros/pollinaza-lab-levante',
  BASE + '/registros/agua-lab-produccion',
  BASE + '/registros/agua-residual-produccion',
  BASE + '/registros/abono-lab-produccion',
  BASE + '/captura/consumo-agua?sede=lourdes',
  BASE + '/captura/consumo-agua?sede=vargas'
];

const PRECACHE = [
  BASE,
  BASE + '/general',
  BASE + '/general/hoja-vida-equipos',
  BASE + '/produccion',
  BASE + '/produccion/capturacion',
  BASE + '/huella-carbono?linea=produccion',
  BASE + '/levante',
  BASE + '/levante/capturacion',
  BASE + '/huella-carbono?linea=levante',
  BASE + '/expedientes-ambientales?linea=produccion',
  BASE + '/expedientes-ambientales?linea=levante',
  ...FORMULARIOS,
  '/static/manifest_gestion_ambiental.webmanifest',
  '/static/css/ga.css',
  '/static/css/ga_offline.css',
  '/static/css/ga_hoja_vida_equipos.css',
  '/static/css/style.css',
  '/static/css/theme.css',
  '/static/css/responsive.css',
  '/static/js/ga/offline.js',
  '/static/js/ga/pwa.js',
  '/static/js/ga_captura_registros.js',
  '/static/js/ga_captura_consumo.js',
  '/static/js/ga_historico_registros.js',
  '/static/js/ga_hoja_vida_equipos.js',
  '/static/js/ga.js',
  '/static/js/ga-transitions.js',
  '/static/js/main.js',
  '/static/js/theme.js',
  '/static/img/LOGO_AVICOLA_SAN_MARTIN_SAS.png',
  '/static/img/equipos/sin_foto.svg',
  '/static/img/pwa/icon-192.png',
  '/static/img/pwa/icon-512.png',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://cdn.jsdelivr.net/npm/sweetalert2@11',
  'https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css',
  'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/css/tom-select.bootstrap5.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/js/tom-select.complete.min.js',
  'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js',
  'https://cdn.jsdelivr.net/npm/chartjs-plugin-datalabels@2.2.0/dist/chartjs-plugin-datalabels.min.js'
];

function excluido(url) {
  return url.pathname.startsWith('/ga/api/') ||
         url.pathname.startsWith('/api/') ||
         url.pathname.startsWith('/logout') ||
         url.pathname.startsWith('/archivos/') ||
         url.pathname.startsWith('/static/uploads/ga/firmas/');
}

self.addEventListener('install', (evento) => {
  self.skipWaiting();
  evento.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (const ruta of PRECACHE) {
      try {
        await cache.add(new Request(ruta, { cache: 'reload' }));
      } catch (e) {
        /* Algun recurso puede fallar si el usuario no tiene permiso o la
           sesion expiro; el resto de la cache sigue disponible. */
      }
    }
  })());
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil((async () => {
    const nombres = await caches.keys();
    await Promise.all(nombres.map((nombre) => {
      if (nombre !== CACHE && nombre.indexOf('ga-') === 0) return caches.delete(nombre);
      return null;
    }));
    await self.clients.claim();
  })());
});

function respuestaSinConexion() {
  return new Response(
    '<!doctype html><html lang="es"><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>Pantalla no disponible sin conexion</title>' +
    '<body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;' +
    'background:#f2f4f7;color:#1f2430;margin:0;padding:28px">' +
    '<div style="max-width:480px;margin:40px auto;background:#fff;border:1px solid #e6e2d8;' +
    'border-radius:14px;padding:22px">' +
    '<h1 style="font-size:1.1rem;margin:0 0 8px">Esta pantalla aun no esta guardada</h1>' +
    '<p style="font-size:.9rem;color:#5c646d;margin:0 0 16px">' +
    'Para usarla sin conexion hay que abrirla una vez con internet. ' +
    'Los formularios de captura si quedan disponibles despues de la primera visita.</p>' +
    '<a href="/ga" style="display:inline-block;background:#96650b;color:#fff;' +
    'text-decoration:none;font-weight:700;padding:11px 16px;border-radius:9px">' +
    'Volver a Gestion Ambiental</a></div></body></html>',
    { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
  );
}

self.addEventListener('fetch', (evento) => {
  const peticion = evento.request;
  if (peticion.method !== 'GET') return;

  const url = new URL(peticion.url);
  if (excluido(url)) return;

  if (peticion.mode === 'navigate') {
    evento.respondWith((async () => {
      try {
        const respuesta = await fetch(peticion);
        if (respuesta && respuesta.ok && !respuesta.redirected) {
          const cache = await caches.open(CACHE);
          cache.put(peticion, respuesta.clone()).catch(() => {});
        }
        return respuesta;
      } catch (e) {
        let guardado = await caches.match(peticion);
        if (!guardado && url.pathname !== '/ga/captura/consumo-agua') {
          guardado = await caches.match(peticion, { ignoreSearch: true });
        }
        return guardado || respuestaSinConexion();
      }
    })());
    return;
  }

  evento.respondWith((async () => {
    let guardado = await caches.match(peticion);
    if (!guardado && url.origin === self.location.origin) {
      guardado = await caches.match(peticion, { ignoreSearch: true });
    }
    if (guardado) return guardado;
    try {
      const respuesta = await fetch(peticion);
      if (respuesta && (respuesta.ok || respuesta.type === 'opaque')) {
        const cache = await caches.open(CACHE);
        cache.put(peticion, respuesta.clone()).catch(() => {});
      }
      return respuesta;
    } catch (e) {
      return guardado || Response.error();
    }
  })());
});
