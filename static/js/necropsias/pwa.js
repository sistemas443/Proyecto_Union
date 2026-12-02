/* Registro del service worker e instalación en la tablet. */
(function () {
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/necropsias/sw.js', { scope: '/necropsias/' })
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
})();
