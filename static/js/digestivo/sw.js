/* Service worker del modulo de evaluacion de sistema digestivo.
   Alcance limitado a /proceso-seguimiento-lotes/evaluacion-sistema-digestivo. */
const VERSION = 'digestivo-v9';
const CACHE = VERSION;
const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';

const PRECACHE = [
  BASE + '/semana-6',
  BASE + '/semana-6/formulario',
  BASE + '/semana-12',
  BASE + '/semana-12/formulario',
  '/static/js/digestivo.js',
  '/static/js/digestivo/offline.js',
  '/static/js/digestivo/pwa.js',
  '/static/js/digestivo/pendientes.js',
  '/static/js/lote_select.js',
  '/static/css/digestivo.css',
  '/static/img/digestivo/gallina_digestivo.png',
  '/static/img/pwa/icon-192.png',
  '/static/img/pwa/icon-512.png',
  '/static/manifest_digestivo.webmanifest',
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
          '<title>Pantalla no disponible sin conexión</title>' +
          '<body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;' +
          'background:#f2f4f7;color:#1f2430;margin:0;padding:28px">' +
          '<div style="max-width:460px;margin:40px auto;background:#fff;border:1px solid #e6e2d8;' +
          'border-radius:14px;padding:22px">' +
          '<h1 style="font-size:1.1rem;margin:0 0 8px">Esta pantalla aún no está guardada</h1>' +
          '<p style="font-size:.9rem;color:#5c646d;margin:0 0 16px">' +
          'Para usarla sin conexión hay que abrirla una vez con internet. ' +
          'Conéctate, entra al formulario y desde ahí quedará disponible sin red.</p>' +
          '<a href="' + BASE + '/semana-6" style="display:inline-block;background:#2c3e50;' +
          'color:#fff;text-decoration:none;font-weight:700;padding:11px 16px;border-radius:9px">' +
          'Volver al módulo</a></div></body>',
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
