// static/js/hisopados.js
// Filas dinamicas, zona/proceso y vista previa de fotos para hisopados.
(function () {
  'use strict';

  var cont = document.getElementById('hpMuestras');
  if (!cont) return;

  var tpl = document.getElementById('hpMuestraPlantilla');
  var contador = Date.now();
  var zonaSel = document.getElementById('hpZona');
  var sedeSel = document.getElementById('hpSede');
  var procInput = document.getElementById('hpProceso');
  var procList = document.getElementById('hpProcesosList');
  var config = {};
  var configEl = document.getElementById('hpZonasConfig');
  if (configEl) {
    try { config = JSON.parse(configEl.textContent) || {}; } catch (e) { config = {}; }
  }

  function renumerar() {
    cont.querySelectorAll('.hp-muestra').forEach(function (fila, indice) {
      var num = fila.querySelector('.hp-muestra-num');
      if (num) num.textContent = 'Muestra ' + (indice + 1);
    });
  }

  function aplicarZonaAMuestras() {
    var cfg = (zonaSel && config[zonaSel.value]) || {};
    cont.querySelectorAll('input[name="lugar"]').forEach(function (inp) {
      inp.placeholder = cfg.lugar_placeholder || 'Lugar / sitio';
    });
    cont.querySelectorAll('input[name="punto"]').forEach(function (inp) {
      inp.placeholder = cfg.punto_placeholder || 'Toma de muestra / punto';
      inp.required = !!cfg.punto_obligatorio;
    });
    cont.querySelectorAll('.hp-requerido-punto').forEach(function (span) {
      span.style.display = cfg.punto_obligatorio ? '' : 'none';
    });
  }

  function aplicarZona(inicial) {
    if (!zonaSel) return;
    var cfg = config[zonaSel.value] || {};
    var opciones = cfg.procesos || [];
    if (procList) {
      procList.innerHTML = opciones.map(function (op) {
        return '<option value="' + String(op).replace(/"/g, '&quot;') + '"></option>';
      }).join('');
    }
    if (procInput) {
      var actual = (procInput.value || '').trim();
      if (!actual || (!inicial && opciones.indexOf(actual) === -1)) {
        if (opciones.length) procInput.value = opciones[0];
      }
    }
    if (sedeSel) sedeSel.required = (zonaSel.value === 'galpones');
    aplicarZonaAMuestras();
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
          fila.querySelectorAll('input[type="text"], input[type="number"], textarea').forEach(function (input) {
            input.value = '';
          });
          fila.querySelectorAll('select').forEach(function (sel) { sel.value = ''; });
          fila.querySelectorAll('input[type="checkbox"]').forEach(function (chk) { chk.checked = false; });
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
    aplicarZona(true);
    var lugar = nodo.querySelector('input[name="lugar"]');
    if (lugar) lugar.focus();
  }

  var btnAgregar = document.getElementById('hpAgregarMuestra');
  if (btnAgregar) btnAgregar.addEventListener('click', agregarMuestra);
  if (zonaSel) zonaSel.addEventListener('change', function () { aplicarZona(false); });
  cont.querySelectorAll('.hp-muestra').forEach(conectar);
  renumerar();
  aplicarZona(true);
})();
