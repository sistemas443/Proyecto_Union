/* Captura de Consumo de agua — Gestión Ambiental */
(function () {
  'use strict';

  var CAP = window.CAP_CONSUMO || {};
  var form = document.getElementById('formConsumo');
  if (!form) return;

  var alertaEl = document.getElementById('alerta');
  var btn = document.getElementById('btnGuardar');
  var avesInput = document.getElementById('aves');
  var preview = document.getElementById('preview');
  var previewGrid = document.getElementById('previewGrid');
  var previewTotal = document.getElementById('previewTotal');
  var inputs = Array.prototype.slice.call(document.querySelectorAll('[data-clave]'));

  function esc(texto) {
    var div = document.createElement('div');
    div.textContent = texto == null ? '' : texto;
    return div.innerHTML;
  }

  function numero(valor) {
    var n = parseFloat(String(valor == null ? '' : valor).replace(',', '.'));
    return isFinite(n) ? n : null;
  }

  function fmt(n) {
    return Number(n).toLocaleString('es-CO', { maximumFractionDigits: 2 });
  }

  function alerta(mensaje) {
    alertaEl.textContent = mensaje;
    alertaEl.classList.add('visible');
    alertaEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  function ocultarAlerta() {
    alertaEl.classList.remove('visible');
  }

  /* ---------------- Firma ---------------- */
  var canvas = document.getElementById('firma');
  var ctx = canvas ? canvas.getContext('2d') : null;
  var dibujando = false;
  var tieneFirma = false;

  function ajustarCanvas() {
    if (!canvas || !ctx) return;
    var rect = canvas.getBoundingClientRect();
    var dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineWidth = 2.2;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = getComputedStyle(document.documentElement)
      .getPropertyValue('--ga-ink') || '#1b1f23';
    ctx.strokeStyle = document.documentElement.getAttribute('data-bs-theme') === 'dark'
      ? '#e8edf3' : '#1b1f23';
  }

  function punto(ev) {
    var r = canvas.getBoundingClientRect();
    return { x: ev.clientX - r.left, y: ev.clientY - r.top };
  }

  if (canvas && ctx) {
    ajustarCanvas();
    window.addEventListener('resize', ajustarCanvas);

    canvas.addEventListener('pointerdown', function (ev) {
      ev.preventDefault();
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { }
      dibujando = true;
      var p = punto(ev);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
    });

    canvas.addEventListener('pointermove', function (ev) {
      if (!dibujando) return;
      ev.preventDefault();
      var p = punto(ev);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
      tieneFirma = true;
    });

    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (tipo) {
      canvas.addEventListener(tipo, function () { dibujando = false; });
    });

    var limpiar = document.getElementById('limpiarFirma');
    if (limpiar) {
      limpiar.addEventListener('click', function () {
        ctx.save();
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.restore();
        tieneFirma = false;
      });
    }
  }

  /* ---------------- Vista previa ---------------- */
  function actualizarPreview() {
    if (!preview) return;
    var filas = [];
    var total = 0;

    inputs.forEach(function (inp) {
      var actual = numero(inp.value);
      var previo = numero(inp.dataset.ultima);
      if (actual !== null && previo !== null) {
        var diferencia = actual - previo;
        total += diferencia;
        filas.push({ etiqueta: inp.dataset.etiqueta, diferencia: diferencia });
      }
    });

    if (!filas.length) {
      preview.hidden = true;
      return;
    }

    preview.hidden = false;
    previewGrid.innerHTML = filas.map(function (f) {
      return '<div class="cap-preview-item"><span>' + esc(f.etiqueta) +
        '</span><strong>' + fmt(f.diferencia) + ' m³</strong>' +
        '<em>' + fmt(f.diferencia * 1000) + ' L</em></div>';
    }).join('');

    var aves = numero(avesInput ? avesInput.value : null);
    var extra = (aves && aves > 0)
      ? ' · ' + fmt(total * 1000 / aves) + ' L/ave'
      : '';
    previewTotal.textContent = 'Total: ' + fmt(total) + ' m³ · ' +
      fmt(total * 1000) + ' L' + extra;
  }

  inputs.forEach(function (inp) { inp.addEventListener('input', actualizarPreview); });
  if (avesInput) avesInput.addEventListener('input', actualizarPreview);

  /* ---------------- Guardar ---------------- */
  function recolectar() {
    var datos = {
      sede: CAP.sede,
      fecha: document.getElementById('fecha').value,
      aves: avesInput ? avesInput.value : '',
      observacion: (document.getElementById('observacion').value || '').trim()
    };
    var personas = document.getElementById('personas');
    var ganado = document.getElementById('ganado');
    if (personas) datos.personas = personas.value;
    if (ganado) datos.ganado = ganado.value;

    for (var i = 0; i < inputs.length; i++) {
      var inp = inputs[i];
      var valor = numero(inp.value);
      if (inp.required && valor === null) {
        inp.classList.add('invalido');
        inp.focus();
        return { error: 'Falta la lectura de ' + inp.dataset.etiqueta + '.' };
      }
      inp.classList.remove('invalido');
      datos[inp.dataset.clave] = valor === null ? '' : valor;
    }

    if (!datos.fecha) return { error: 'Selecciona la fecha del registro.' };
    if (numero(datos.aves) === null) return { error: 'Indica el número de aves final.' };
    if (!tieneFirma) return { error: 'La firma es obligatoria.' };

    datos.firma = canvas.toDataURL('image/png');
    return { datos: datos };
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    ocultarAlerta();

    var r = recolectar();
    if (r.error) { alerta(r.error); return; }

    var textoOriginal = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<i class="bx bx-loader-alt bx-spin"></i> Guardando…';

    fetch('/ga/api/captura/consumo-agua', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(r.datos)
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data.status === 'ok') {
          if (window.Swal) {
            Swal.fire({
              icon: 'success',
              title: 'Registro guardado',
              text: 'Consumo de agua del ' + r.datos.fecha,
              timer: 1500,
              showConfirmButton: false
            }).then(function () { window.location.reload(); });
          } else {
            window.location.reload();
          }
          return;
        }
        alerta(data.msg || 'No se pudo guardar el registro.');
      })
      .catch(function () {
        alerta('No hay conexión con el servidor. La captura sin internet estará disponible en la próxima fase.');
      })
      .finally(function () {
        btn.disabled = false;
        btn.innerHTML = textoOriginal;
      });
  });

  if (!navigator.onLine) {
    alerta('Sin conexión a internet. Puedes llenar el formulario, pero el guardado offline llega en la próxima fase.');
  }
})();
