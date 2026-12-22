/* Registro del service worker de Gestion Ambiental, indicador offline y panel
   de registros pendientes de sincronizar. */
(function () {
  'use strict';

  const BASE = '/ga';
  const SW = BASE + '/sw.js';
  let panelAbierto = false;
  let sincronizando = false;
  let uiCreada = false;

  function esc(texto) {
    return String(texto == null ? '' : texto).replace(/[&<>"']/g, function (c) {
      return {
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
      }[c];
    });
  }

  function hoyLocalIso() {
    const d = new Date();
    const dos = function (n) { return String(n).padStart(2, '0'); };
    return d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate());
  }

  function ajustarFechaLocal() {
    const input = document.getElementById('fecha');
    if (!input || input.type !== 'date') return;
    const params = new URLSearchParams(location.search);
    if (params.get('fecha')) return;
    if (input.dataset.gaFechaAjustada === '1') return;
    input.value = hoyLocalIso();
    input.dataset.gaFechaAjustada = '1';
  }

  function fechaCorta(iso) {
    if (!iso) return '';
    const p = String(iso).slice(0, 10).split('-');
    return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso;
  }

  function asegurarUI() {
    if (uiCreada) return;
    uiCreada = true;
    const boton = document.createElement('button');
    boton.type = 'button';
    boton.id = 'gaPwaEstado';
    boton.className = 'ga-pwa-estado is-preparando';
    boton.textContent = 'Preparando offline...';
    boton.addEventListener('click', abrirPanel);
    document.body.appendChild(boton);

    const overlay = document.createElement('div');
    overlay.id = 'gaOfflineOverlay';
    overlay.className = 'ga-offline-overlay';
    overlay.hidden = true;
    overlay.innerHTML =
      '<div class="ga-offline-panel" role="dialog" aria-modal="true" aria-labelledby="gaOfflineTitulo">' +
        '<div class="ga-offline-head">' +
          '<div>' +
            '<h2 id="gaOfflineTitulo">Registros pendientes</h2>' +
            '<p id="gaOfflineSubtitulo">Se enviaran automaticamente al recuperar internet.</p>' +
          '</div>' +
          '<button type="button" class="ga-offline-cerrar" data-ga-offline-cerrar aria-label="Cerrar">&times;</button>' +
        '</div>' +
        '<div class="ga-offline-lista" id="gaOfflineLista"></div>' +
        '<div class="ga-offline-acciones">' +
          '<button type="button" class="ga-offline-btn" id="gaOfflineSincronizar">Sincronizar ahora</button>' +
          '<button type="button" class="ga-offline-btn is-warn" id="gaOfflineForzar" hidden>Forzar conflictos</button>' +
          '<button type="button" class="ga-offline-btn" id="gaOfflineExportar">Exportar respaldo</button>' +
          '<button type="button" class="ga-offline-btn" data-ga-offline-cerrar>Cerrar</button>' +
        '</div>' +
      '</div>';
    overlay.addEventListener('click', function (ev) {
      if (ev.target === overlay) { cerrarPanel(); return; }
      const cerrar = ev.target.closest('[data-ga-offline-cerrar]');
      if (cerrar) { cerrarPanel(); return; }
      const descartar = ev.target.closest('[data-ga-offline-descartar]');
      if (descartar) {
        const id = descartar.getAttribute('data-ga-offline-descartar');
        if (id && window.confirm('¿Descartar este registro pendiente? Se perdera la copia local.')) {
          if (window.GAOffline) {
            window.GAOffline.eliminar(id).then(function () {
              return pintarPendientes();
            });
          }
        }
        return;
      }
    });
    document.body.appendChild(overlay);

    const btnSincronizar = document.getElementById('gaOfflineSincronizar');
    const btnForzar = document.getElementById('gaOfflineForzar');
    const btnExportar = document.getElementById('gaOfflineExportar');
    if (btnSincronizar) {
      btnSincronizar.addEventListener('click', function () { sincronizarAhora({}); });
    }
    if (btnForzar) {
      btnForzar.addEventListener('click', function () {
        if (window.confirm('Al forzar los conflictos se reemplazaran los registros que ya existen en el servidor. ¿Continuar?')) {
          sincronizarAhora({ forzar: true });
        }
      });
    }
    if (btnExportar) {
      btnExportar.addEventListener('click', function () {
        if (window.GAOffline) window.GAOffline.exportar();
      });
    }
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && panelAbierto) cerrarPanel();
    });
  }

  function abrirPanel() {
    asegurarUI();
    panelAbierto = true;
    const overlay = document.getElementById('gaOfflineOverlay');
    if (overlay) overlay.hidden = false;
    pintarPendientes();
  }

  function cerrarPanel() {
    panelAbierto = false;
    const overlay = document.getElementById('gaOfflineOverlay');
    if (overlay) overlay.hidden = true;
  }

  async function pintarPendientes() {
    if (!document.getElementById('gaOfflineLista')) return;
    if (!window.GAOffline) return;
    let lista = [];
    try { lista = await window.GAOffline.pendientes(); } catch (e) { lista = []; }
    const listaEl = document.getElementById('gaOfflineLista');
    const subtitulo = document.getElementById('gaOfflineSubtitulo');
    const btnForzar = document.getElementById('gaOfflineForzar');
    if (!listaEl) return;
    if (!lista.length) {
      listaEl.innerHTML = '<div class="ga-offline-vacio">No hay registros pendientes.</div>';
      if (subtitulo) subtitulo.textContent = navigator.onLine
        ? 'Todo quedo sincronizado en el servidor.'
        : 'Cuando recuperes internet podras guardar y sincronizar.';
      if (btnForzar) btnForzar.hidden = true;
      return;
    }
    let hayConflictos = false;
    listaEl.innerHTML = lista.map(function (item) {
      const estado = item.estado === 'conflicto' ? 'Conflicto' :
        item.estado === 'error' ? 'Error' : 'Pendiente';
      const clase = item.estado === 'conflicto' ? 'is-conflicto' :
        item.estado === 'error' ? 'is-error' : 'is-pendiente';
      if (item.estado === 'conflicto') hayConflictos = true;
      const nombre = window.GAOffline.etiqueta ? window.GAOffline.etiqueta(item) : item.referencia;
      const detalle = item.error
        ? '<p class="ga-offline-error">' + esc(item.error) + '</p>'
        : '';
      return '<article class="ga-offline-item">' +
        '<div class="ga-offline-item-top">' +
          '<strong>' + esc(nombre) + '</strong>' +
          '<span class="ga-offline-tag ' + clase + '">' + estado + '</span>' +
        '</div>' +
        '<div class="ga-offline-meta">' +
          '<span>' + (item.fecha ? 'Fecha: ' + esc(fechaCorta(item.fecha)) : 'Accion pendiente') + '</span>' +
          '<span>Intentos: ' + esc(item.intentos || 0) + '</span>' +
        '</div>' +
        detalle +
        '<button type="button" class="ga-offline-descartar" data-ga-offline-descartar="' +
          esc(item.id_cliente) + '">Descartar</button>' +
      '</article>';
    }).join('');
    if (subtitulo) {
      subtitulo.textContent = navigator.onLine
        ? 'Hay ' + lista.length + ' registro(s) guardado(s) en este dispositivo.'
        : 'Sin conexion: estos registros se enviaran al recuperar internet.';
    }
    if (btnForzar) btnForzar.hidden = !hayConflictos;
  }

  async function actualizarUI() {
    asegurarUI();
    const boton = document.getElementById('gaPwaEstado');
    if (!boton) return;
    let total = 0;
    if (window.GAOffline) {
      try { total = await window.GAOffline.contar(); } catch (e) { total = 0; }
    }
    const controlado = navigator.serviceWorker && navigator.serviceWorker.controller;
    const offline = !navigator.onLine;
    boton.classList.remove('is-offline', 'is-pending', 'is-ready', 'is-preparando');
    if (total > 0) {
      boton.classList.add('is-pending');
      boton.textContent = offline
        ? 'Sin conexion · ' + total + ' pendiente' + (total === 1 ? '' : 's')
        : total + ' pendiente' + (total === 1 ? '' : 's') + ' de sincronizar';
    } else if (offline) {
      boton.classList.add('is-offline');
      boton.textContent = 'Sin conexion';
    } else if (controlado) {
      boton.classList.add('is-ready');
      boton.textContent = 'Offline listo';
    } else {
      boton.classList.add('is-preparando');
      boton.textContent = 'Preparando offline...';
    }
    if (panelAbierto) pintarPendientes();
  }

  async function sincronizarAhora(opciones) {
    if (sincronizando || !window.GAOffline) return null;
    if (!navigator.onLine) {
      await actualizarUI();
      return { subidos: 0, fallidos: 0, conflictos: 0, pendientes: await window.GAOffline.contar() };
    }
    sincronizando = true;
    try {
      const r = await window.GAOffline.sincronizar(opciones || {});
      if (r && r.subidos) {
        if (window.Swal) {
          Swal.fire({
            toast: true, position: 'top-end', icon: 'success',
            title: r.subidos + ' registro(s) sincronizado(s)',
            showConfirmButton: false, timer: 2600
          });
        }
      }
      await actualizarUI();
      return r;
    } catch (e) {
      await actualizarUI();
      return null;
    } finally {
      sincronizando = false;
    }
  }

  function registrarSW() {
    if (!('serviceWorker' in navigator)) return;
    navigator.serviceWorker.register(SW, { scope: BASE })
      .then(function (reg) {
        reg.addEventListener('updatefound', function () {
          const nuevo = reg.installing;
          if (!nuevo) return;
          nuevo.addEventListener('statechange', function () {
            if (nuevo.state === 'installed' && navigator.serviceWorker.controller) {
              console.log('[GA PWA] Version nueva lista para la proxima visita.');
            }
          });
        });
        actualizarUI();
      })
      .catch(function (e) {
        console.warn('[GA PWA] No se pudo registrar el service worker:', e);
      });
    if (navigator.serviceWorker) {
      navigator.serviceWorker.addEventListener('controllerchange', actualizarUI);
    }
  }

  /* La fecha del formulario se ajusta al dia local antes de que corran los
     scripts de captura; asi una pagina cacheada no conserva una fecha vieja. */
  ajustarFechaLocal();

  function iniciar() {
    ajustarFechaLocal();
    asegurarUI();
    registrarSW();
    actualizarUI();
    if (navigator.onLine) sincronizarAhora({});
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }

  window.addEventListener('online', function () {
    actualizarUI();
    sincronizarAhora({});
  });
  window.addEventListener('offline', actualizarUI);
  window.addEventListener('ga:offline-cambio', actualizarUI);
  window.addEventListener('load', function () {
    actualizarUI();
    if (navigator.serviceWorker) {
      navigator.serviceWorker.ready.then(actualizarUI).catch(function () {});
    }
  });

  window.GAPWA = {
    actualizar: actualizarUI,
    sincronizar: sincronizarAhora,
    abrirPanel: abrirPanel
  };
})();
