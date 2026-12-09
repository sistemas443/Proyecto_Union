/* Registro del service worker, instalación en tablet e indicador offline. */
(function () {
  const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';
  const SW = BASE + '/sw.js';

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(SW, { scope: BASE })
        .then(function (reg) {
          reg.addEventListener('updatefound', function () {
            const nuevo = reg.installing;
            if (!nuevo) return;
            nuevo.addEventListener('statechange', function () {
              if (nuevo.state === 'installed' && navigator.serviceWorker.controller) {
                console.log('[DIGESTIVO PWA] Versión nueva lista para la próxima visita.');
              }
            });
          });
        })
        .catch(function (e) {
          console.warn('[DIGESTIVO PWA] No se pudo registrar el service worker:', e);
        });
    });
  }

  let promptInstalacion = null;
  const botonInstalar = document.getElementById('btnInstalarDigestivo');
  const standalone = window.matchMedia('(display-mode: standalone)').matches ||
    window.navigator.standalone === true;

  function mostrarBotonInstalar() {
    if (botonInstalar && !standalone) botonInstalar.style.display = '';
  }

  function ocultarBotonInstalar() {
    if (botonInstalar) botonInstalar.style.display = 'none';
  }

  if (standalone) {
    ocultarBotonInstalar();
  } else {
    mostrarBotonInstalar();
  }

  window.addEventListener('beforeinstallprompt', function (evento) {
    evento.preventDefault();
    promptInstalacion = evento;
    mostrarBotonInstalar();
  });

  if (botonInstalar) {
    botonInstalar.addEventListener('click', async function () {
      if (!promptInstalacion) {
        alert('Para instalar: abre el menú de Chrome y elige "Agregar a pantalla de inicio".');
        return;
      }
      promptInstalacion.prompt();
      try { await promptInstalacion.userChoice; } catch (e) {}
      promptInstalacion = null;
      ocultarBotonInstalar();
    });
  }

  window.addEventListener('appinstalled', function () {
    ocultarBotonInstalar();
  });

  let forzadoOffline = false;

  function crearIndicador() {
    const existente = document.getElementById('dgPwaEstado');
    if (existente) return existente;
    const caja = document.createElement('div');
    caja.id = 'dgPwaEstado';
    caja.style.cssText = [
      'position:fixed', 'right:12px', 'bottom:12px', 'z-index:2147483000',
      'display:flex', 'align-items:center', 'gap:6px',
      'padding:6px 11px', 'border-radius:999px',
      'font:600 12px system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
      'box-shadow:0 2px 8px rgba(16,24,40,.18)', 'pointer-events:none',
      'opacity:.95',
    ].join(';');
    document.body.appendChild(caja);
    return caja;
  }

  function pintarEstado() {
    const caja = crearIndicador();
    if (!caja) return;
    const controlado = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (!controlado) {
      caja.style.display = 'none';
      return;
    }
    caja.style.display = 'flex';
    if (!forzadoOffline && navigator.onLine) {
      caja.textContent = '● Offline listo';
      caja.style.background = '#e8f5ee';
      caja.style.color = '#157347';
      caja.style.border = '1px solid #bfe3cf';
    } else {
      caja.textContent = '● Sin conexión';
      caja.style.background = '#fdecee';
      caja.style.color = '#b02a37';
      caja.style.border = '1px solid #f5c2c7';
    }
  }

  function marcarOffline() {
    forzadoOffline = true;
    pintarEstado();
  }

  function marcarOnline() {
    forzadoOffline = false;
    pintarEstado();
  }

  window.addEventListener('digestivo:offline', marcarOffline);
  window.addEventListener('digestivo:online', marcarOnline);

  window.addEventListener('online', function () {
    forzadoOffline = false;
    pintarEstado();
  });
  window.addEventListener('offline', function () {
    forzadoOffline = true;
    pintarEstado();
  });
  window.addEventListener('load', function () {
    pintarEstado();
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.ready.then(pintarEstado).catch(function () {});
    }
  });

  window.DigestivoPWA = {
    marcarOffline: marcarOffline,
    marcarOnline: marcarOnline,
    pintarEstado: pintarEstado,
    mostrarInstalar: mostrarBotonInstalar,
  };
})();
