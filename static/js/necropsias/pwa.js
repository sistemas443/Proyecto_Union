/* Registro del service worker e instalación en la tablet. */
(function () {
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/necropsias/sw.js', { scope: '/necropsias' })
        .then(function (reg) {
          // Si hay una versión nueva, se activa sola.
          reg.addEventListener('updatefound', function () {
            const nuevo = reg.installing;
            if (!nuevo) return;
            nuevo.addEventListener('statechange', function () {
              if (nuevo.state === 'installed' && navigator.serviceWorker.controller) {
                console.log('[PWA] Versión nueva lista para la próxima visita.');
              }
            });
          });
        })
        .catch(function (e) {
          console.warn('[PWA] No se pudo registrar el service worker:', e);
        });
    });
  }

  let prompt = null;
  const boton = document.getElementById('btnInstalar');

  function mostrar() {
    if (boton) boton.style.display = '';
  }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    prompt = e;
    mostrar();
  });

  if (boton) {
    boton.addEventListener('click', async function () {
      if (!prompt) {
        alert('Para instalar: abre el menú de Chrome y elige "Agregar a pantalla de inicio".');
        return;
      }
      prompt.prompt();
      try { await prompt.userChoice; } catch (e) {}
      prompt = null;
      boton.style.display = 'none';
    });
  }

  window.addEventListener('appinstalled', function () {
    if (boton) boton.style.display = 'none';
  });

  /* Indicador discreto del estado del modo offline. */
  function crearIndicador() {
    if (document.getElementById('pwaEstado')) return null;
    const caja = document.createElement('div');
    caja.id = 'pwaEstado';
    caja.style.cssText = [
      'position:fixed', 'right:12px', 'bottom:12px', 'z-index:2147483000',
      'display:flex', 'align-items:center', 'gap:6px',
      'padding:6px 11px', 'border-radius:999px',
      'font:600 12px system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
      'box-shadow:0 2px 8px rgba(16,24,40,.18)', 'pointer-events:none',
      'opacity:.95'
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
    if (navigator.onLine) {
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

  window.addEventListener('online', pintarEstado);
  window.addEventListener('offline', pintarEstado);
  window.addEventListener('load', function () {
    pintarEstado();
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.ready.then(pintarEstado).catch(function () {});
    }
  });

  /* Aviso si se intenta abrir una pantalla que aún no está guardada. */
  let formularioGuardado = false;
  if ('caches' in window) {
    caches.match('/necropsias/captura-guiada').then(function (r) {
      formularioGuardado = !!r;
    }).catch(function () {});
    document.addEventListener('click', function (ev) {
      if (navigator.onLine || formularioGuardado) return;
      const enlace = ev.target.closest('a[href="/necropsias/captura-guiada"]');
      if (!enlace) return;
      ev.preventDefault();
      Swal.fire({
        icon: 'warning',
        title: 'Pantalla sin guardar',
        text: 'El formulario todavía no está disponible sin conexión. ' +
              'Conéctate una vez, ábrelo y desde ahí quedará guardado en la tablet.',
        confirmButtonColor: '#8a5a00'
      });
    });
  }
})();
