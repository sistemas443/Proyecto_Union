/* Service worker del modulo de evaluacion de sistema digestivo.
   Alcance limitado a /proceso-seguimiento-lotes/evaluacion-sistema-digestivo. */
const VERSION = 'digestivo-v11';
const CACHE = VERSION;
const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';

const PRECACHE = [
  BASE + '/semana-6',
  BASE + '/semana-6/formulario',
  BASE + '/semana-12',
  BASE + '/semana-12/formulario',
  '/static/js/digestivo.js',
  '/static/js/digestivo/offline.js',
  '/static/js/digestivo/pwa.js?v=11',
  '/static/js/digestivo/pendientes.js',
  '/static/js/lote_select.js',
  '/static/js/main.js',
  '/static/js/theme.js',
  '/static/js/tabla_fs.js?v=20261130',
  '/static/js/tabla_navegacion.js',
  '/static/js/consolidados_live.js',
  '/static/css/digestivo.css',
  '/static/css/style.css',
  '/static/css/theme.css',
  '/static/css/responsive.css',
  '/static/img/digestivo/gallina_digestivo.png',
  '/static/img/LOGO_AVICOLA_SAN_MARTIN_SAS.png',
  '/static/img/pwa/icon-192.png',
  '/static/img/pwa/icon-512.png',
  '/static/manifest_digestivo.webmanifest?v=11',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://cdn.jsdelivr.net/npm/sweetalert2@11',
  'https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css',
  'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/css/tom-select.bootstrap5.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/js/tom-select.complete.min.js'
];

function excluido(url) {
  return url.pathname.startsWith('/api/') ||
         url.pathname.startsWith('/static/uploads/') ||
         url.pathname.startsWith('/archivos/') ||
         url.pathname.startsWith('/logout');
}

self.addEventListener('install', (evento) => {
  self.skipWaiting();
  evento.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (const ruta of PRECACHE) {
      try { await cache.add(new Request(ruta, { cache: 'reload' })); } catch (e) { /* opcional */ }
    }
  })());
});

async function precachear(urls) {
  const cache = await caches.open(CACHE);
  let guardados = 0;
  await Promise.all((urls || []).map(async (ruta) => {
    try {
      await cache.add(new Request(ruta, { cache: 'reload' }));
      guardados += 1;
    } catch (e) { /* opcional */ }
  }));
  return guardados;
}

self.addEventListener('message', (evento) => {
  if (!evento.data || evento.data.type !== 'DIGESTIVO_PRECACHE') return;
  const urls = evento.data.urls || [];
  evento.waitUntil((async () => {
    const guardados = await precachear(urls);
    if (evento.ports && evento.ports[0]) {
      evento.ports[0].postMessage({ ok: guardados > 0, guardados: guardados, total: urls.length });
    }
  })());
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil((async () => {
    const nombres = await caches.keys();
    await Promise.all(nombres.map((n) => (n === CACHE ? null : caches.delete(n))));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (evento) => {
  const peticion = evento.request;
  if (peticion.method !== 'GET') return;

  const url = new URL(peticion.url);
  if (excluido(url)) return;

  if (peticion.mode === 'navigate') {
    evento.respondWith((async () => {
      try {
        const respuesta = await fetch(peticion);
        const cache = await caches.open(CACHE);
        cache.put(peticion, respuesta.clone()).catch(() => {});
        return respuesta;
      } catch (e) {
        const guardado = await caches.match(peticion, { ignoreSearch: true });
        if (guardado) return guardado;
        return new Response(
          '<!doctype html><meta charset="utf-8">' +
          '<meta name="viewport" content="width=device-width, initial-scale=1">' +
          '<title>Pantalla no disponible sin conexiÃ³n</title>' +
          '<body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;' +
          'background:#f2f4f7;color:#1f2430;margin:0;padding:28px">' +
          '<div style="max-width:460px;margin:40px auto;background:#fff;border:1px solid #e6e2d8;' +
          'border-radius:14px;padding:22px">' +
          '<h1 style="font-size:1.1rem;margin:0 0 8px">Esta pantalla aÃºn no estÃ¡ guardada</h1>' +
          '<p style="font-size:.9rem;color:#5c646d;margin:0 0 16px">' +
          'Para usarla sin conexiÃ³n hay que abrirla una vez con internet. ' +
          'ConÃ©ctate, entra al formulario y desde ahÃ­ quedarÃ¡ disponible sin red.</p>' +
          '<a href="' + BASE + '/semana-6" style="display:inline-block;background:#2c3e50;' +
          'color:#fff;text-decoration:none;font-weight:700;padding:11px 16px;border-radius:9px">' +
          'Volver al mÃ³dulo</a></div></body>',
          { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
        );
      }
    })());
    return;
  }

  evento.respondWith((async () => {
    const guardado = await caches.match(peticion);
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
