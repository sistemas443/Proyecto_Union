/* ==========================================================================
   Pantalla completa para tablas
   Botones: .js-tabla-fs (opcional data-tabla="#selector")
   ========================================================================== */
(function () {
  'use strict';

  function contenedorDe(boton) {
    const selector = boton.getAttribute('data-tabla');
    if (selector) {
      const directo = document.querySelector(selector);
      if (directo) return directo;
    }
    const barra = boton.closest('.cons-tabla-barra');
    if (barra && barra.nextElementSibling
        && barra.nextElementSibling.classList.contains('contenedor-matriz')) {
      return barra.nextElementSibling;
    }
    return document.querySelector('.tabla-scroll');
  }

  function estaActivo(contenedor) {
    return document.fullscreenElement === contenedor
      || document.webkitFullscreenElement === contenedor
      || contenedor.classList.contains('tabla-fs-fallback');
  }

  function pintar(boton, contenedor) {
    const activo = estaActivo(contenedor);
    const icono = boton.querySelector('i');
    const texto = boton.querySelector('span');
    if (icono) icono.className = 'fas ' + (activo ? 'fa-compress' : 'fa-expand');
    if (texto) texto.textContent = activo ? 'Salir' : 'Pantalla completa';
    boton.title = activo ? 'Salir de pantalla completa' : 'Ver la tabla en pantalla completa';
    boton.setAttribute('aria-pressed', activo ? 'true' : 'false');
    const salir = contenedor.querySelector('.tabla-fs-salir');
    if (salir) salir.style.display = activo ? 'inline-flex' : 'none';
  }

  function salir(contenedor) {
    const apiSalir = document.exitFullscreen
      || document.webkitExitFullscreen
      || document.msExitFullscreen;
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      if (apiSalir) apiSalir.call(document);
      return;
    }
    if (contenedor.classList.contains('tabla-fs-fallback')) {
      contenedor.classList.remove('tabla-fs-fallback');
      document.body.classList.remove('tabla-fs-abierta');
      moverExtras(contenedor, false);
    }
  }

  function barraExistente(contenedor) {
    const hijos = contenedor.children;
    for (let i = 0; i < hijos.length; i++) {
      if (hijos[i].classList.contains('tabla-fs-cabecera')) return hijos[i];
    }
    return null;
  }

  function barraCabecera(contenedor) {
    const existente = barraExistente(contenedor);
    if (existente) return existente;
    const barra = document.createElement('div');
    barra.className = 'tabla-fs-cabecera';
    contenedor.insertBefore(barra, contenedor.firstChild);
    return barra;
  }

  function medirCabecera(contenedor) {
    const barra = barraExistente(contenedor);
    const alto = barra ? Math.round(barra.getBoundingClientRect().height) : 0;
    contenedor.style.setProperty('--fs-cabecera-alto', alto + 'px');
  }

  function observarCabecera(contenedor) {
    const barra = barraExistente(contenedor);
    if (!barra || barra._fsObs) return;
    if (!window.ResizeObserver) return;
    barra._fsObs = new ResizeObserver(function () {
      if (estaActivo(contenedor)) medirCabecera(contenedor);
    });
    barra._fsObs.observe(barra);
  }

  function desconectarCabecera(barra) {
    if (barra && barra._fsObs) {
      barra._fsObs.disconnect();
      barra._fsObs = null;
    }
  }

  function moverElemento(contenedor, el, activo) {
    if (activo) {
      if (contenedor.contains(el)) return;
      el._origenFs = { padre: el.parentNode, siguiente: el.nextSibling };
      barraCabecera(contenedor).appendChild(el);
      return;
    }
    if (!el._origenFs || !contenedor.contains(el)) return;
    const origen = el._origenFs;
    delete el._origenFs;
    origen.padre.insertBefore(el, origen.siguiente);
  }

  function moverPanel(contenedor, activo) {
    const panel = document.getElementById('panelSeleccion');
    if (!panel) return;

    if (activo) {
      if (contenedor.contains(panel)) return;
      moverElemento(contenedor, panel, true);
      panel.classList.add('ps-seleccion-fs');
      return;
    }

    if (!contenedor.contains(panel)) return;
    moverElemento(contenedor, panel, false);
    panel.classList.remove('ps-seleccion-fs');
  }

  function moverBuscador(contenedor, activo) {
    const buscador = document.querySelector('.ps-buscar-obs');
    if (!buscador) return;

    if (activo) {
      if (contenedor.contains(buscador)) return;
      moverElemento(contenedor, buscador, true);
      buscador.classList.add('ps-buscar-fs');
      return;
    }

    if (!contenedor.contains(buscador)) return;
    moverElemento(contenedor, buscador, false);
    buscador.classList.remove('ps-buscar-fs');
  }

  function moverExtras(contenedor, activo) {
    moverBuscador(contenedor, activo);
    moverPanel(contenedor, activo);
    const barra = barraExistente(contenedor);
    if (barra && !barra.children.length) {
      desconectarCabecera(barra);
      barra.remove();
    }
    medirCabecera(contenedor);
    observarCabecera(contenedor);
    window.requestAnimationFrame(function () {
      medirCabecera(contenedor);
    });
  }

  function activarRespaldo(contenedor) {
    contenedor.classList.add('tabla-fs-fallback');
    document.body.classList.add('tabla-fs-abierta');
    moverExtras(contenedor, true);
  }

  function iniciar() {
    const botones = document.querySelectorAll('.js-tabla-fs');
    if (!botones.length) return;

    botones.forEach(function (boton) {
      if (boton.dataset.fsListo === '1') return;
      const contenedor = contenedorDe(boton);
      if (!contenedor) return;
      boton.dataset.fsListo = '1';

      if (!contenedor.querySelector('.tabla-fs-salir')) {
        const salirBtn = document.createElement('button');
        salirBtn.type = 'button';
        salirBtn.className = 'btn btn-sm tabla-fs-salir';
        salirBtn.innerHTML = '<i class="fas fa-compress"></i> Salir';
        salirBtn.title = 'Salir de pantalla completa';
        salirBtn.addEventListener('click', function () {
          salir(contenedor);
          pintar(boton, contenedor);
        });
        contenedor.appendChild(salirBtn);
      }

      boton.addEventListener('click', function () {
        if (estaActivo(contenedor)) {
          salir(contenedor);
          return;
        }
        const pedir = contenedor.requestFullscreen
          || contenedor.webkitRequestFullscreen
          || contenedor.msRequestFullscreen;
        if (!pedir) {
          activarRespaldo(contenedor);
          pintar(boton, contenedor);
          return;
        }
        try {
          const promesa = pedir.call(contenedor);
          if (promesa && promesa.catch) {
            promesa.catch(function () {
              activarRespaldo(contenedor);
              pintar(boton, contenedor);
            });
          }
        } catch (e) {
          activarRespaldo(contenedor);
          pintar(boton, contenedor);
          return;
        }
        // Si el navegador no responde a la API, se usa el modo de respaldo
        setTimeout(function () {
          if (!document.fullscreenElement && !document.webkitFullscreenElement
              && !contenedor.classList.contains('tabla-fs-fallback')) {
            activarRespaldo(contenedor);
            pintar(boton, contenedor);
          }
        }, 900);
      });

      function actualizar() {
        contenedor.classList.remove('tabla-fs-fallback');
        document.body.classList.remove('tabla-fs-abierta');
        moverExtras(contenedor, estaActivo(contenedor));
        pintar(boton, contenedor);
      }
      document.addEventListener('fullscreenchange', actualizar);
      document.addEventListener('webkitfullscreenchange', actualizar);

      window.addEventListener('resize', function () {
        if (estaActivo(contenedor)) medirCabecera(contenedor);
      });
      if (window.ResizeObserver) {
        const observador = new ResizeObserver(function () {
          if (estaActivo(contenedor)) medirCabecera(contenedor);
        });
        observador.observe(contenedor);
      }

      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && contenedor.classList.contains('tabla-fs-fallback')) {
          salir(contenedor);
          actualizar();
        }
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
