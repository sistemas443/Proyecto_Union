/* Service worker del módulo de mortalidad.
   Alcance: /necropsias/ . No toca el resto del portal. */
const VERSION = 'necropsias-v23';
const CACHE = VERSION;

const PRECACHE = [
  '/necropsias/',
  '/necropsias',
  '/necropsias/nueva',
  '/necropsias/captura-guiada',
  '/necropsias/rescate',
  '/static/js/necropsias/catalogos.js',
  '/static/js/necropsias/catalogo_select.js',
  '/static/js/necropsias/offline.js',
  '/static/js/necropsias/guiada.js',
  '/static/js/necropsias/pendientes.js',
  '/static/js/necropsias/pwa.js',
  '/static/manifest_necropsias.webmanifest',
  '/static/img/pwa/icon-192.png',
  '/static/img/pwa/icon-512.png'
];

/* Nunca se cachean: datos en vivo y archivos privados. */
function excluido(url) {
  return url.pathname.startsWith('/api/') ||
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

  // Navegación dentro del módulo: red primero, caché si no hay conexión.
  if (peticion.mode === 'navigate') {
    evento.respondWith((async () => {
      try {
        const respuesta = await fetch(peticion);
        const cache = await caches.open(CACHE);
        cache.put(peticion, respuesta.clone()).catch(() => {});
        return respuesta;
      } catch (e) {
        const guardado = await caches.match(peticion);
        if (guardado) return guardado;
        // La pantalla pedida no está guardada: se avisa en vez de mostrar otra.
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
          '<a href="/necropsias/" style="display:inline-block;background:#8a5a00;color:#fff;' +
          'text-decoration:none;font-weight:700;padding:11px 16px;border-radius:9px">' +
          'Volver al listado</a></div></body>',
          { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
        );
      }
    })());
    return;
  }

  // Recursos estáticos (propios y de CDN): caché primero.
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
