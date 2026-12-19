// static/js/hisopados.js
// Filas dinamicas de muestras y vista previa de fotos para hisopados de arrastre.
(function () {
  'use strict';

  var cont = document.getElementById('hpMuestras');
  if (!cont) return;
  var tpl = document.getElementById('hpMuestraPlantilla');
  var contador = Date.now();

  function renumerar() {
    var filas = cont.querySelectorAll('.hp-muestra');
    filas.forEach(function (fila, indice) {
      var num = fila.querySelector('.hp-muestra-num');
      if (num) num.textContent = 'Muestra ' + (indice + 1);
    });
  }

  function conectar(scope) {
    scope.querySelectorAll('.hp-muestra-quitar').forEach(function (btn) {
      if (btn.dataset.conectado === '1') return;
      btn.dataset.conectado = '1';
      btn.addEventListener('click', function () {
        var fila = btn.closest('.hp-muestra');
        if (!fila) return;
        var filas = cont.querySelectorAll('.hp-muestra');
        if (filas.length <= 1) {
          // Si es la unica fila, limpia los campos en lugar de quitarla.
          fila.querySelectorAll('input[type="text"], input[type="date"], textarea').forEach(function (input) {
            input.value = '';
          });
          fila.querySelectorAll('select').forEach(function (sel) { sel.value = 'pendiente'; });
          var preview = fila.querySelector('.hp-fotos-preview');
          if (preview) preview.textContent = '';
          return;
        }
        fila.remove();
        renumerar();
      });
    });

    scope.querySelectorAll('input[type="file"]').forEach(function (input) {
      if (input.dataset.conectado === '1') return;
      input.dataset.conectado = '1';
      input.addEventListener('change', function () {
        var fila = input.closest('.hp-muestra');
        var preview = fila ? fila.querySelector('.hp-fotos-preview') : null;
        if (!preview) return;
        var archivos = Array.prototype.slice.call(input.files || []);
        if (!archivos.length) {
          preview.textContent = '';
          return;
        }
        var total = archivos.reduce(function (acc, archivo) { return acc + (archivo.size || 0); }, 0);
        var mb = (total / 1024 / 1024).toFixed(2).replace('.', ',');
        preview.textContent = archivos.length + (archivos.length === 1 ? ' foto seleccionada' : ' fotos seleccionadas') + ' (' + mb + ' MB)';
      });
    });
  }

  function agregarMuestra() {
    if (!tpl) return;
    contador += 1;
    var key = 'n_' + contador;
    var html = tpl.innerHTML.replace(/__KEY__/g, key);
    var wrap = document.createElement('div');
    wrap.innerHTML = html.trim();
    var nodo = wrap.firstElementChild;
    if (!nodo) return;
    cont.appendChild(nodo);
    conectar(nodo);
    renumerar();
    var sitio = nodo.querySelector('input[name="sitio"]');
    if (sitio) sitio.focus();
  }

  var btnAgregar = document.getElementById('hpAgregarMuestra');
  if (btnAgregar) btnAgregar.addEventListener('click', agregarMuestra);
  cont.querySelectorAll('.hp-muestra').forEach(conectar);
  renumerar();
})();
