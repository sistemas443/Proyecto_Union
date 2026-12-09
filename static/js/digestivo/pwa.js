/* Registro del service worker e indicador offline del modulo digestivo. */
(function () {
  const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';
  const SW = BASE + '/sw.js';
  const API = '/api/digestivo';
  const SEMANAS = [6, 12];
  const CACHE_URLS = [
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

  async function jsonFetch(url) {
    const respuesta = await fetch(url, { cache: 'no-store', credentials: 'same-origin' });
    if (!respuesta.ok) throw new Error('No se pudo actualizar el catÃ¡logo (' + respuesta.status + ')');
    const datos = await respuesta.json();
    if (datos.status && datos.status !== 'ok') throw new Error(datos.msg || 'Respuesta invÃ¡lida del servidor');
    return datos;
  }

  async function guardarCatalogoSemana(semana) {
    const base = API + '/semana-' + semana;
    const [registro, consulta, evaluaciones] = await Promise.all([
      jsonFetch(base + '/lotes?modo=registro&incluir_peso=1'),
      jsonFetch(base + '/lotes?modo=consulta&incluir_peso=1'),
      jsonFetch(base + '/evaluaciones')
    ]);
    if (!window.DigestivoOffline) return false;
    await window.DigestivoOffline.guardarCatalogos(semana, {
      lotesRegistro: registro.lotes || [],
      lotesConsulta: consulta.lotes || [],
      evaluaciones: evaluaciones.evaluaciones || []
    });
    return true;
  }

  async function precargarCatalogos() {
    const guardadas = [];
    for (const semana of SEMANAS) {
      try {
        if (await guardarCatalogoSemana(semana)) guardadas.push(semana);
      } catch (e) {
        console.warn('[DIGESTIVO PWA] No se pudo precargar la semana ' + semana + ':', e);
      }
    }
    return guardadas;
  }

  async function precargarServiceWorker() {
    if (!('serviceWorker' in navigator)) return false;
    try {
      const listo = await Promise.race([
        navigator.serviceWorker.ready,
        new Promise(function (resolver) { setTimeout(function () { resolver(null); }, 4000); })
      ]);
      if (!listo) return false;
      const worker = listo.active || navigator.serviceWorker.controller;
      if (!worker) return false;
      if (typeof MessageChannel === 'undefined') {
        worker.postMessage({ type: 'DIGESTIVO_PRECACHE', urls: CACHE_URLS });
        return true;
      }
      const canal = new MessageChannel();
      const respuesta = new Promise(function (resolver) {
        const temporizador = setTimeout(function () { resolver(null); }, 12000);
        canal.port1.onmessage = function (evento) {
          clearTimeout(temporizador);
          resolver(evento.data);
        };
      });
      worker.postMessage({ type: 'DIGESTIVO_PRECACHE', urls: CACHE_URLS }, [canal.port2]);
      const resultado = await respuesta;
      return !!(resultado && resultado.ok);
    } catch (e) {
      return false;
    }
  }

  async function precargarOffline() {
    const catalogos = await precargarCatalogos();
    const cache = await precargarServiceWorker();
    return { catalogos: catalogos, cache: cache };
  }

  function guiaInstalacion(prep) {
    const bloque = function (titulo, pasos) {
      return '<div style="text-align:left;margin-top:12px">' +
        '<strong style="color:#2c3e50">' + titulo + '</strong>' +
        '<ol style="margin:6px 0 0 18px;padding:0;font-size:.9rem;line-height:1.5">' +
        pasos.map(function (p) { return '<li>' + p + '</li>'; }).join('') +
        '</ol></div>';
    };
    let html = '<p style="margin:0 0 4px;font-size:.92rem;color:#475569">' +
      'La app en la tablet abre directamente la evaluaciÃ³n del sistema digestivo y, ' +
      'despuÃ©s de la primera carga, funciona sin conexiÃ³n.</p>';
    if (prep && prep.catalogos && prep.catalogos.length === SEMANAS.length) {
      html += '<div style="text-align:left;margin-top:10px;padding:8px 10px;border-radius:8px;' +
        'background:#e8f5ee;color:#157347;font-size:.84rem">' +
        'CatÃ¡logo actualizado: Semana 6 y Semana 12.</div>';
    } else {
      html += '<div style="text-align:left;margin-top:10px;padding:8px 10px;border-radius:8px;' +
        'background:#fdecee;color:#b02a37;font-size:.84rem">' +
        'No se pudo actualizar todo el catÃ¡logo. Verifica la conexiÃ³n e intÃ©ntalo de nuevo.</div>';
    }
    if (prep && prep.cache) {
      html += '<div style="text-align:left;margin-top:6px;padding:8px 10px;border-radius:8px;' +
        'background:#e8f5ee;color:#157347;font-size:.84rem">' +
        'Vistas, scripts y estilos guardados en cachÃ© para uso sin conexiÃ³n.</div>';
    }
    html += bloque('Android (Chrome en tablet)', [
      'Abre el menÃº <strong>â‹®</strong>.',
      'Elige <strong>Instalar aplicaciÃ³n</strong> o <strong>AÃ±adir a pantalla de inicio</strong>.',
      'Confirma la instalaciÃ³n.'
    ]);
    html += bloque('iPad (Safari)', [
      'Toca el botÃ³n <strong>Compartir</strong>.',
      'Elige <strong>AÃ±adir a pantalla de inicio</strong>.',
      'Confirma con <strong>AÃ±adir</strong>.'
    ]);
    html += '<div style="text-align:left;margin-top:12px;padding:9px 11px;border-radius:9px;' +
      'background:#f1f5f9;color:#475569;font-size:.82rem">' +
      'Si no aparece la opciÃ³n, actualiza Chrome o Safari en la tablet y vuelve a intentarlo.</div>';
    html += '<div style="text-align:left;margin-top:8px;padding:9px 11px;border-radius:9px;' +
      'background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;font-size:.82rem">' +
      '<strong>Modo offline:</strong> el navegador de la tablet exige <strong>HTTPS o localhost</strong> para instalar la PWA. ' +
      'En <code>http://192.168.1.135:5000</code> la guÃ­a estÃ¡ disponible, pero la instalaciÃ³n y el modo offline ' +
      'requieren servir el mÃ³dulo por HTTPS.</div>';
    if (typeof Swal !== 'undefined') {
      Swal.fire({
        title: 'Descargar en tablet',
        html: html,
        icon: 'info',
        confirmButtonText: 'Entendido',
        confirmButtonColor: '#2c3e50',
        width: 540
      });
    } else {
      alert('Para instalar en la tablet: usa el menÃº del navegador y elige "Instalar aplicaciÃ³n" o "AÃ±adir a pantalla de inicio".');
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
      if (botonInstalar.dataset.ocupado === '1') return;

      /* Mismo comportamiento que /necropsias/: si el navegador ya disparÃ³
         beforeinstallprompt, ejecutar prompt() directamente. */
      if (promptInstalacion) {
        const deferredPrompt = promptInstalacion;
        promptInstalacion = null;
        botonInstalar.dataset.ocupado = '1';
        deferredPrompt.prompt();
        let aceptado = false;
        try {
          const eleccion = await deferredPrompt.userChoice;
          aceptado = !!(eleccion && eleccion.outcome === 'accepted');
        } catch (e) {}
        botonInstalar.dataset.ocupado = '';
        if (aceptado) ocultarBotonInstalar();

        // La precarga se hace en segundo plano para no bloquear la instalaciÃ³n.
        precargarOffline().then(function (prep) {
          if (prep.catalogos.length === SEMANAS.length && typeof Swal !== 'undefined') {
            Swal.fire({
              toast: true,
              position: 'top-end',
              icon: 'success',
              title: 'CatÃ¡logo de Semana 6 y 12 guardado',
              showConfirmButton: false,
              timer: 2600,
              timerProgressBar: true
            });
          }
        }).catch(function () {});
        return;
      }

      /* Respaldo para iPad/Safari o navegadores sin beforeinstallprompt. */
      botonInstalar.dataset.ocupado = '1';
      const htmlOriginal = botonInstalar.innerHTML;
      botonInstalar.disabled = true;
      botonInstalar.innerHTML = '<span class="spinner-border spinner-border-sm me-1" ' +
        'role="status" aria-hidden="true"></span> Preparando...';
      let prep = { catalogos: [], cache: false };
      try { prep = await precargarOffline(); } catch (e) {}
      botonInstalar.disabled = false;
      botonInstalar.innerHTML = htmlOriginal;
      botonInstalar.dataset.ocupado = '';
      guiaInstalacion(prep);
    });
  }

  window.addEventListener('appinstalled', function () {
    ocultarBotonInstalar();
    if (typeof Swal !== 'undefined') {
      Swal.fire({
        icon: 'success',
        title: 'Instalada en la tablet',
        text: 'La evaluaciÃ³n del sistema digestivo ya estÃ¡ disponible como app.',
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
      caja.textContent = 'â— Offline listo';
      caja.style.background = '#e8f5ee';
      caja.style.color = '#157347';
      caja.style.border = '1px solid #bfe3cf';
    } else {
      caja.textContent = 'â— Sin conexiÃ³n';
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
