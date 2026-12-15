/*
 * tabla_relleno.js
 * Relleno tipo Excel para las tablas editables de producción.
 *
 * - Al enfocar una celda editable aparece un asa en su esquina inferior derecha.
 * - Al arrastrarla se selecciona un rectángulo y, al soltar, se rellena.
 * - Números y fechas se autoincrementan (+1 por paso); el texto se copia igual.
 * - Cada celda tocada dispara el evento "change" que ya usa cada módulo para
 *   guardar, de modo que se conserva la auditoría y el recálculo existentes.
 * - Ctrl+C / Ctrl+V copia y pega el valor de una celda tal cual.
 * - Ctrl+Z deshace el último relleno o pegado y vuelve a guardar.
 * - Funciona con mouse y con tacto (pointer events).
 */
(function () {
  'use strict';

  var CLASE_DESTINO = 'celda-arrastre';
  var CLASE_ASA = 'tabla-relleno-asa';
  var TAM_ASA = 10;
  var MAX_DESHACER = 30;

  var asa = null;
  var ancla = null;          // { input, td, tr, row, col }
  var arrastrando = false;
  var rectangulo = null;     // { row1, row2, col1, col2 }
  var pilaDeshacer = [];
  var portapapeles = null;
  var cuadroPendiente = false;
  var resaltadas = [];
  var ultimoMovimiento = 0;

  // ------------------------------------------------------------------
  // Utilidades de la tabla
  // ------------------------------------------------------------------
  function esEditable(input) {
    return !!input && input.tagName === 'INPUT' && !input.readOnly && !input.disabled;
  }

  function tablaDe(nodo) {
    var tabla = nodo && nodo.closest ? nodo.closest('table') : null;
    if (!tabla || !tabla.closest('.tabla-scroll')) return null;
    return tabla;
  }

  function infoCelda(input) {
    if (!esEditable(input)) return null;
    var td = input.closest('td');
    var tr = input.closest('tr');
    if (!td || !tr || !tr.closest('tbody')) return null;
    return { input: input, td: td, tr: tr, row: tr.rowIndex, col: td.cellIndex };
  }

  function filasConDatos(tabla) {
    var filas = [];
    Array.prototype.forEach.call(tabla.tBodies, function (tbody) {
      Array.prototype.forEach.call(tbody.rows, function (tr) {
        if (tr.querySelector('input')) filas.push(tr);
      });
    });
    return filas;
  }

  function celdasEnRectangulo(tabla, a, row1, row2, col1, col2) {
    var salida = [];
    filasConDatos(tabla).forEach(function (tr) {
      if (tr.rowIndex < row1 || tr.rowIndex > row2) return;
      Array.prototype.forEach.call(tr.cells, function (td) {
        if (td.cellIndex < col1 || td.cellIndex > col2) return;
        var input = td.querySelector('input');
        if (esEditable(input)) {
          salida.push({ input: input, td: td, tr: tr, row: tr.rowIndex, col: td.cellIndex });
        }
      });
    });
    return salida;
  }

  // ------------------------------------------------------------------
  // Asa (cuadro de arrastre)
  // ------------------------------------------------------------------
  function crearAsa() {
    if (asa) return;
    asa = document.createElement('div');
    asa.className = CLASE_ASA;
    asa.setAttribute('role', 'button');
    asa.setAttribute('aria-label', 'Arrastrar para rellenar celdas');
    asa.title = 'Arrastrar para rellenar';
    asa.addEventListener('pointerdown', iniciarArrastre);
    document.body.appendChild(asa);

    window.addEventListener('scroll', programarPosicion, true);
    window.addEventListener('resize', programarPosicion);
    document.addEventListener('fullscreenchange', programarPosicion);
    document.addEventListener('webkitfullscreenchange', programarPosicion);
  }

  function mostrarAsa() {
    if (!asa || !ancla) return;
    var r = ancla.td.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) { ocultarAsa(); return; }
    if (r.bottom < 0 || r.top > window.innerHeight || r.right < 0 || r.left > window.innerWidth) {
      ocultarAsa();
      return;
    }
    asa.style.display = 'block';
    asa.style.left = (r.right - TAM_ASA / 2) + 'px';
    asa.style.top = (r.bottom - TAM_ASA / 2) + 'px';
  }

  function programarPosicion() {
    if (cuadroPendiente) return;
    cuadroPendiente = true;
    window.requestAnimationFrame(function () {
      cuadroPendiente = false;
      if (arrastrando) return;
      mostrarAsa();
    });
  }

  function ocultarAsa() {
    if (asa) asa.style.display = 'none';
  }

  // El asa debe vivir dentro del contenedor de la tabla: en pantalla completa
  // solo se pinta el elemento en fullscreen y sus descendientes.
  function moverAsaAContenedor(input) {
    if (!asa) return;
    var cont = input.closest('.tabla-scroll');
    if (cont && asa.parentNode !== cont) {
      cont.appendChild(asa);
    }
  }

  // ------------------------------------------------------------------
  // Selección y arrastre
  // ------------------------------------------------------------------
  function iniciarArrastre(ev) {
    if (!ancla) return;
    ev.preventDefault();
    ev.stopPropagation();
    arrastrando = true;
    rectangulo = { row1: ancla.row, row2: ancla.row, col1: ancla.col, col2: ancla.col };
    try { asa.setPointerCapture(ev.pointerId); } catch (e) { }
    document.addEventListener('pointermove', moverArrastre);
    document.addEventListener('pointerup', terminarArrastre);
    document.addEventListener('pointercancel', terminarArrastre);
  }

  function celdaEnPunto(x, y) {
    var el = document.elementFromPoint(x, y);
    if (!el) return null;
    var input = el.closest ? el.closest('input') : null;
    if (esEditable(input)) return infoCelda(input);
    var td = el.closest ? el.closest('td') : null;
    if (td) {
      var dentro = td.querySelector('input');
      if (esEditable(dentro)) return infoCelda(dentro);
    }
    return null;
  }

  function moverArrastre(ev) {
    if (!arrastrando) return;
    ev.preventDefault();
    var ahora = Date.now();
    if (ahora - ultimoMovimiento < 16) return;
    ultimoMovimiento = ahora;
    var info = celdaEnPunto(ev.clientX, ev.clientY);
    if (!info) return;
    if (tablaDe(info.tr) !== tablaDe(ancla.tr)) return;
    rectangulo = {
      row1: Math.min(ancla.row, info.row),
      row2: Math.max(ancla.row, info.row),
      col1: Math.min(ancla.col, info.col),
      col2: Math.max(ancla.col, info.col)
    };
    pintarDestino();
    autoScroll(ev.clientY);
  }

  function pintarDestino() {
    limpiarDestino();
    var tabla = tablaDe(ancla.tr);
    if (!tabla || !rectangulo) return;
    celdasEnRectangulo(tabla, ancla, rectangulo.row1, rectangulo.row2,
      rectangulo.col1, rectangulo.col2).forEach(function (c) {
        if (c.td !== ancla.td) {
          c.td.classList.add(CLASE_DESTINO);
          resaltadas.push(c.td);
        }
      });
  }

  function limpiarDestino() {
    for (var i = 0; i < resaltadas.length; i++) {
      resaltadas[i].classList.remove(CLASE_DESTINO);
    }
    resaltadas = [];
  }

  function autoScroll(y) {
    var cont = ancla && ancla.td.closest('.tabla-scroll');
    if (!cont) return;
    var r = cont.getBoundingClientRect();
    if (y < r.top + 36) cont.scrollTop -= 14;
    else if (y > r.bottom - 36) cont.scrollTop += 14;
  }

  function terminarArrastre() {
    if (!arrastrando) return;
    arrastrando = false;
    document.removeEventListener('pointermove', moverArrastre);
    document.removeEventListener('pointerup', terminarArrastre);
    document.removeEventListener('pointercancel', terminarArrastre);
    limpiarDestino();

    if (rectangulo) aplicarRelleno(rectangulo);
    rectangulo = null;
    mostrarAsa();
  }

  // ------------------------------------------------------------------
  // Valores: número, fecha o texto
  // ------------------------------------------------------------------
  function limpiarNumero(texto) {
    return String(texto == null ? '' : texto).replace(/[,\s]/g, '');
  }

  function esFechaISO(texto) {
    return /^\d{4}-\d{2}-\d{2}$/.test(texto);
  }

  function analizarValor(input) {
    var texto = String(input.value == null ? '' : input.value).trim();
    if (texto === '') return { tipo: 'vacio' };

    var original = input.getAttribute('data-fecha-original');
    if (input.type === 'date' && esFechaISO(texto)) {
      return { tipo: 'fecha', fecha: new Date(texto + 'T00:00:00') };
    }
    if (original && esFechaISO(original)) {
      return { tipo: 'fecha', fecha: new Date(original + 'T00:00:00') };
    }
    if (esFechaISO(texto)) {
      return { tipo: 'fecha', fecha: new Date(texto + 'T00:00:00') };
    }

    var limpio = limpiarNumero(texto);
    if (/^-?\d+(\.\d+)?$/.test(limpio)) {
      return { tipo: 'numero', numero: Number(limpio) };
    }
    return { tipo: 'texto', texto: input.value };
  }

  function pasoEntre(dfila, dcol) {
    if (dfila === 0 && dcol === 0) return 0;
    if (dfila === 0) return dcol;
    if (dcol === 0) return dfila;
    return Math.abs(dcol) >= Math.abs(dfila) ? dcol : dfila;
  }

  function formatearNumero(numero, input) {
    var redondeado = Math.round(numero * 10000) / 10000;
    if (input.dataset.miles !== undefined && typeof window.formatearMiles === 'function') {
      var decimales = parseInt(input.dataset.miles || '0', 10);
      return window.formatearMiles(String(redondeado), decimales);
    }
    return String(redondeado);
  }

  function sumarDias(fecha, dias) {
    var nueva = new Date(fecha.getTime());
    nueva.setDate(nueva.getDate() + dias);
    var anio = nueva.getFullYear();
    var mes = String(nueva.getMonth() + 1).padStart(2, '0');
    var dia = String(nueva.getDate()).padStart(2, '0');
    return anio + '-' + mes + '-' + dia;
  }

  function valorRelleno(base, paso, destino) {
    if (base.tipo === 'numero') return formatearNumero(base.numero + paso, destino);
    if (base.tipo === 'fecha') return sumarDias(base.fecha, paso);
    if (base.tipo === 'texto') return base.texto;
    return destino.value;
  }

  function aplicarRelleno(rect) {
    if (!ancla) return;
    var tabla = tablaDe(ancla.tr);
    if (!tabla) return;

    var base = analizarValor(ancla.input);
    if (base.tipo === 'vacio') return;

    var celdas = celdasEnRectangulo(tabla, ancla, rect.row1, rect.row2, rect.col1, rect.col2);
    var lote = [];

    celdas.forEach(function (c) {
      if (c.input === ancla.input) return;
      var paso = pasoEntre(c.row - ancla.row, c.col - ancla.col);
      lote.push({
        input: c.input,
        anterior: c.input.value,
        nuevo: valorRelleno(base, paso, c.input)
      });
    });

    ejecutarLote(lote);
  }

  // ------------------------------------------------------------------
  // Guardado, deshacer y portapapeles
  // ------------------------------------------------------------------
  function fijarValor(input, valor) {
    input.value = valor;
    if (input.hasAttribute('data-fecha-original')) {
      input.setAttribute('data-fecha-original', valor);
    }
  }

  function ejecutarLote(lote) {
    var cambios = [];
    lote.forEach(function (c) {
      if (c.nuevo === null || c.nuevo === undefined) return;
      if (c.input.value === c.nuevo) return;
      fijarValor(c.input, c.nuevo);
      c.input.dispatchEvent(new Event('input', { bubbles: true }));
      c.input.dispatchEvent(new Event('change', { bubbles: true }));
      cambios.push({ input: c.input, anterior: c.anterior });
    });

    if (cambios.length) {
      pilaDeshacer.push(cambios);
      if (pilaDeshacer.length > MAX_DESHACER) pilaDeshacer.shift();
    }
  }

  function deshacer() {
    var lote = pilaDeshacer.pop();
    if (!lote) return false;
    lote.forEach(function (c) {
      fijarValor(c.input, c.anterior);
      c.input.dispatchEvent(new Event('input', { bubbles: true }));
      c.input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    return true;
  }

  function textoPegado(ev) {
    if (ev.clipboardData) {
      var texto = ev.clipboardData.getData('text');
      if (texto !== '') return texto.split(/\r?\n/)[0];
    }
    return portapapeles;
  }

  function enTablaEditable(nodo) {
    // Solo celdas de la tabla: en pantalla completa el buscador también vive
    // dentro de .tabla-scroll, pero no debe tratarse como celda editable.
    return !!(nodo && nodo.closest && nodo.closest('.tabla-scroll')
      && nodo.closest('td') && esEditable(nodo));
  }

  // ------------------------------------------------------------------
  // Eventos globales
  // ------------------------------------------------------------------
  function activar() {
    crearAsa();

    document.addEventListener('focusin', function (ev) {
      var input = ev.target;
      if (!enTablaEditable(input)) return;
      var info = infoCelda(input);
      if (!info) return;
      ancla = info;
      moverAsaAContenedor(input);
      mostrarAsa();
    });

    document.addEventListener('focusout', function () {
      if (arrastrando) return;
      window.setTimeout(function () {
        var activo = document.activeElement;
        if (activo && (activo === asa || enTablaEditable(activo))) return;
        ocultarAsa();
      }, 150);
    });

    document.addEventListener('keydown', function (ev) {
      var input = ev.target;
      if (!enTablaEditable(input)) return;
      var tecla = (ev.key || '').toLowerCase();

      if ((ev.ctrlKey || ev.metaKey) && tecla === 'z') {
        if (deshacer()) ev.preventDefault();
        return;
      }

      if ((ev.ctrlKey || ev.metaKey) && tecla === 'c') {
        portapapeles = input.value;
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(input.value);
          }
        } catch (e) { }
      }
    });

    document.addEventListener('paste', function (ev) {
      var input = ev.target;
      if (!enTablaEditable(input)) return;
      var texto = textoPegado(ev);
      if (texto === null || texto === undefined || texto === '') return;
      ev.preventDefault();
      ejecutarLote([{ input: input, anterior: input.value, nuevo: texto }]);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', activar);
  } else {
    activar();
  }

  // API mínima para pruebas automatizadas
  window.TablaRelleno = {
    aplicar: function (inputOrigen, rect) {
      var info = infoCelda(inputOrigen);
      if (!info) return false;
      ancla = info;
      aplicarRelleno(rect);
      return true;
    },
    deshacer: deshacer,
    analizar: analizarValor,
    valor: valorRelleno
  };
})();
