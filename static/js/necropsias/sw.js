/* Service worker del módulo de mortalidad.
   Alcance: /necropsias/ . No toca el resto del portal. */
const VERSION = 'necropsias-v5';
const CACHE = VERSION;

const PRECACHE = [
  '/necropsias/',
  '/necropsias',
  '/necropsias/nueva',
  '/necropsias/captura-guiada',
  '/static/js/necropsias/catalogos.js',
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
        const inicio = (await caches.match('/necropsias/')) ||
                       (await caches.match('/necropsias'));
        if (inicio) return inicio;
        return new Response(
          '<!doctype html><meta charset="utf-8"><title>Sin conexión</title>' +
          '<body style="font-family:system-ui;padding:24px">' +
          '<h1>Sin conexión</h1><p>Abre el módulo una vez con internet para ' +
          'poder usarlo sin red.</p></body>',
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
