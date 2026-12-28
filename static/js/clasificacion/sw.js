/* Service Worker de Clasificación (operarios).
   Cachea la pantalla del kiosco, el respaldo local y los estáticos.
   Las capturas sin conexión viven en IndexedDB (offline.js). */
const VERSION = 'clasif-v3';
const CACHE = VERSION;

const PRECACHE = [
  '/clasificacion/registro',
  '/clasificacion/respaldo-local',
  '/static/js/clasificacion/offline.js',
  '/static/manifest_clasificacion.webmanifest',
  '/static/css/style.css',
  '/static/css/style.css?v=20261218',
  '/static/css/theme.css',
  '/static/css/responsive.css',
  '/static/js/main.js',
  '/static/js/theme.js',
  '/static/js/lote_select.js?v=21',
  '/static/js/tabla_fs.js?v=20261216',
  '/static/js/tabla_navegacion.js',
  '/static/img/LOGO_AVICOLA_SAN_MARTIN_SAS.png',
  '/static/img/pwa/icon-192.png',
  '/static/img/pwa/icon-512.png',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://unpkg.com/boxicons@2.1.4/css/boxicons.min.css',
  'https://unpkg.com/boxicons@2.1.4/fonts/boxicons.woff2',
  'https://unpkg.com/boxicons@2.1.4/fonts/boxicons.woff',
  'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/css/tom-select.bootstrap5.min.css',
  'https://cdn.jsdelivr.net/npm/tom-select@2.2.2/dist/js/tom-select.complete.min.js',
  'https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js',
  'https://cdn.jsdelivr.net/npm/sweetalert2@11'
];

function esRutaDinamica(url) {
  return url.pathname.startsWith('/clasificacion/registro/offline/') ||
         url.pathname === '/clasificacion/registro/estado' ||
         url.pathname.startsWith('/clasificacion/kiosk/') ||
         url.pathname === '/clasificacion/sw.js' ||
         url.pathname.startsWith('/api/') ||
         url.pathname.startsWith('/archivos/') ||
         url.pathname.startsWith('/logout');
}

function esPaginaClasificacion(url) {
  return url.origin === self.location.origin && (
    url.pathname === '/clasificacion/registro' ||
    url.pathname === '/clasificacion/respaldo-local'
  );
}

async function precachear(cache, ruta) {
  try {
    const esExterno = ruta.indexOf('http://') === 0 || ruta.indexOf('https://') === 0;
    if (esExterno && ruta.indexOf(self.location.origin) !== 0) {
      const resp = await fetch(ruta, { mode: 'cors', credentials: 'omit' });
      if (resp && resp.ok) await cache.put(ruta, resp.clone());
      return;
    }
    const req = new Request(ruta, { cache: 'reload', credentials: 'same-origin' });
    const resp = await fetch(req);
    if (resp && resp.ok) {
      const destino = resp.url ? new URL(resp.url) : null;
      const esperado = new URL(ruta, self.location.origin);
      if (!destino || (destino.origin === esperado.origin && destino.pathname === esperado.pathname)) {
        if (ruta.indexOf('/clasificacion/') === 0) {
          const html = await resp.clone().text();
          if (html.indexOf('name="clasif-offline"') < 0) return;
        }
        await cache.put(req.url, resp.clone());
      }
    }
  } catch (e) { /* si un recurso falla, el resto sigue */ }
}

self.addEventListener('install', (evento) => {
  self.skipWaiting();
  evento.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (const ruta of PRECACHE) {
      await precachear(cache, ruta);
    }
  })());
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil((async () => {
    const nombres = await caches.keys();
    await Promise.all(nombres.map((nombre) => {
      if (nombre !== CACHE && nombre.indexOf('clasif-') === 0) return caches.delete(nombre);
      return null;
    }));
    await self.clients.claim();
  })());
});

function htmlSinConexion() {
  return new Response(
    '<!doctype html><html lang="es"><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>Sin conexión</title>' +
    '<body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f6f0e3;color:#2b2114;margin:0;padding:24px">' +
    '<div style="max-width:420px;margin:30px auto;background:#fff;border:1px solid #e2d6c1;border-radius:16px;padding:22px;text-align:center">' +
    '<h1 style="font-size:1.1rem;margin:0 0 8px">Pantalla no disponible sin conexión</h1>' +
    '<p style="font-size:.9rem;color:#6b5a3b;margin:0 0 16px">Abre el módulo una vez con internet para dejarlo guardado en este dispositivo.</p>' +
    '<a href="/clasificacion/registro" style="display:inline-block;background:#97271c;color:#fff;text-decoration:none;font-weight:700;padding:11px 16px;border-radius:10px">Ir al registro</a>' +
    '</div></body></html>',
    { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
  );
}

function respuestaDesdeCache(cached) {
  const headers = new Headers(cached.headers);
  // Permite que la página sepa que recibió una copia local y aplique su respaldo.
  headers.set('X-Clasif-Cache', '1');
  return new Response(cached.body, {
    status: cached.status,
    statusText: cached.statusText,
    headers: headers
  });
}

async function manejarPagina(evento, url) {
  const req = evento.request;
  const cache = await caches.open(CACHE);
  try {
    const resp = await fetch(req);
    const destino = resp && resp.url ? new URL(resp.url) : null;
    if (resp && resp.ok && resp.type === 'basic' && destino &&
        destino.origin === url.origin && destino.pathname === url.pathname) {
      // Solo se guarda la pantalla real del módulo (no login ni otros roles).
      const html = await resp.clone().text();
      if (html.indexOf('name="clasif-offline"') >= 0) {
        await cache.put(req.url, resp.clone());
      }
    }
    return resp;
  } catch (e) {
    let cached = await cache.match(req, { ignoreSearch: false });
    if (!cached && url.pathname === '/clasificacion/respaldo-local') {
      cached = await cache.match('/clasificacion/respaldo-local');
    }
    if (!cached && url.pathname === '/clasificacion/registro' && !url.search) {
      cached = await cache.match('/clasificacion/registro');
    }
    if (cached) return respuestaDesdeCache(cached);
    if (req.mode === 'navigate') return htmlSinConexion();
    return new Response('', { status: 504, statusText: 'Sin conexión' });
  }
}

self.addEventListener('fetch', (evento) => {
  const req = evento.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (esRutaDinamica(url)) return;

  if (esPaginaClasificacion(url)) {
    // Páginas del kiosco: red primero (también para peticiones AJAX) y caché
    // como respaldo cuando no hay conexión.
    evento.respondWith(manejarPagina(evento, url));
    return;
  }

  if (req.mode === 'navigate') {
    evento.respondWith((async () => {
      try { return await fetch(req); } catch (e) { return htmlSinConexion(); }
    })());
    return;
  }

  // Estáticos y CDN: cache-first con actualización en segundo plano
  evento.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(req);
    if (cached) return cached;
    try {
      const resp = await fetch(req);
      if (resp && (resp.ok || resp.type === 'opaque')) cache.put(req, resp.clone());
      return resp;
    } catch (e) {
      return new Response('', { status: 504, statusText: 'Sin conexión' });
    }
  })());
});
