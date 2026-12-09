/* Registro del service worker e indicador offline del modulo digestivo. */
(function () {
  const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';
  const SW = BASE + '/sw.js';

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(SW, { scope: BASE })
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

  function guiaInstalacion() {
    const bloque = function (titulo, pasos) {
      return '<div style="text-align:left;margin-top:12px">' +
        '<strong style="color:#2c3e50">' + titulo + '</strong>' +
        '<ol style="margin:6px 0 0 18px;padding:0;font-size:.9rem;line-height:1.5">' +
        pasos.map(function (p) { return '<li>' + p + '</li>'; }).join('') +
        '</ol></div>';
    };
    let html = '<p style="margin:0 0 4px;font-size:.92rem;color:#475569">' +
      'El acceso directo abre la evaluación del sistema digestivo y, después de la primera carga, funciona sin conexión. ' +
      'Usa la sección que corresponda a tu dispositivo.</p>';
    html += bloque('Windows / macOS (Chrome o Edge)', [
      'Usa el icono de <strong>instalar</strong> de la barra de direcciones o el menú del navegador.',
      'Elige <strong>Instalar</strong>.',
      'La app se abrirá como ventana independiente.'
    ]);
    html += bloque('Android (Chrome)', [
      'Abre el menú <strong>⋮</strong>.',
      'Elige <strong>Instalar aplicación</strong> o <strong>Añadir a pantalla de inicio</strong>.',
      'Confirma la instalación.'
    ]);
    html += bloque('iPad / iPhone (Safari)', [
      'Toca el botón <strong>Compartir</strong>.',
      'Elige <strong>Añadir a pantalla de inicio</strong>.',
      'Confirma con <strong>Añadir</strong>.'
    ]);
    html += '<div style="text-align:left;margin-top:12px;padding:9px 11px;border-radius:9px;' +
      'background:#f1f5f9;color:#475569;font-size:.82rem">' +
      'Si tu navegador no muestra la opción de instalar, abre el módulo en Chrome o Edge y repite el proceso.</div>';
    html += '<div style="text-align:left;margin-top:8px;padding:9px 11px;border-radius:9px;' +
      'background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;font-size:.82rem">' +
      '<strong>Modo offline:</strong> el navegador exige <strong>HTTPS o localhost</strong> para instalar la PWA. ' +
      'En <code>http://192.168.1.135:5000</code> la guía está disponible, pero la instalación y el modo offline ' +
      'requieren servir el módulo por HTTPS.</div>';
    if (typeof Swal !== 'undefined') {
      Swal.fire({
        title: 'Instalar acceso directo',
        html: html,
        icon: 'info',
        confirmButtonText: 'Entendido',
        confirmButtonColor: '#2c3e50',
        width: 580
      });
    } else {
      alert('Para instalar: usa el menú del navegador y elige "Instalar aplicación" o "Añadir a pantalla de inicio".');
    }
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
        guiaInstalacion();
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
    if (typeof Swal !== 'undefined') {
      Swal.fire({
        icon: 'success',
        title: 'Acceso directo instalado',
        text: 'La evaluación del sistema digestivo ya está disponible como app.',
        confirmButtonColor: '#2c3e50'
      });
    }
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
