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

  var fechaInput = document.getElementById('fecha');
  var avisoExistente = document.getElementById('avisoExistente');
  var firmaExistente = document.getElementById('firmaExistente');
  var firmaExistenteImg = document.getElementById('firmaExistenteImg');
  var firmaExistenteTexto = document.getElementById('firmaExistenteTexto');
  var firmaPie = document.getElementById('firmaPie');
  var revisionActiva = false;
  var textoGuardar = btn.innerHTML;
  var solicitudFecha = 0;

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

  function limpiarCanvas() {
    if (!canvas || !ctx) return;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    tieneFirma = false;
  }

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
      limpiar.addEventListener('click', limpiarCanvas);
    }
  }

  /* ---------------- Fecha ya registrada ---------------- */
  function fechaCorta(iso) {
    if (!iso) return '';
    var p = String(iso).slice(0, 10).split('-');
    return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso;
  }

  function actualizarUltima(anterior) {
    var valores = anterior && anterior.valores ? anterior.valores : {};
    inputs.forEach(function (inp) {
      var previo = valores[inp.dataset.clave];
      var hay = previo !== null && previo !== undefined;
      inp.dataset.ultima = hay ? previo : '';
      var small = inp.parentElement.querySelector('small');
      if (small) {
        small.textContent = hay
          ? 'Última: ' + fmt(previo) +
            (anterior.fecha ? ' · ' + fechaCorta(anterior.fecha) : '')
          : 'Sin lectura anterior';
      }
    });
  }

  function limpiarFormulario() {
    inputs.forEach(function (inp) {
      inp.value = '';
      inp.classList.remove('invalido');
    });
    if (avesInput) avesInput.value = '';
    ['personas', 'ganado'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.value = '';
    });
    var observacion = document.getElementById('observacion');
    if (observacion) observacion.value = '';
    limpiarCanvas();
    ocultarAlerta();
  }

  function activarRevision(registro) {
    revisionActiva = true;
    form.classList.add('cap-revision');

    inputs.forEach(function (inp) {
      var valor = registro.valores ? registro.valores[inp.dataset.clave] : null;
      inp.value = (valor === null || valor === undefined) ? '' : valor;
      inp.readOnly = true;
      inp.classList.remove('invalido');
    });

    if (avesInput) {
      avesInput.value = (registro.aves === null || registro.aves === undefined)
        ? '' : registro.aves;
      avesInput.readOnly = true;
    }

    ['personas', 'ganado'].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var valor = registro[id];
      el.value = (valor === null || valor === undefined) ? '' : valor;
      el.readOnly = true;
    });

    var observacion = document.getElementById('observacion');
    if (observacion) {
      observacion.value = registro.observacion || '';
      observacion.readOnly = true;
    }

    if (firmaExistente) {
      firmaExistente.hidden = false;
      if (registro.firma_url) {
        firmaExistenteImg.src = registro.firma_url;
        firmaExistenteImg.hidden = false;
        firmaExistenteTexto.hidden = true;
      } else {
        firmaExistenteImg.hidden = true;
        firmaExistenteImg.removeAttribute('src');
        firmaExistenteTexto.hidden = false;
      }
    }
    if (canvas) canvas.hidden = true;
    if (firmaPie) firmaPie.hidden = true;
    if (preview) preview.hidden = true;

    avisoExistente.hidden = false;
    btn.disabled = true;
    btn.innerHTML = '<i class="bx bx-lock-alt"></i> Registro ya existe';
  }

  function desactivarRevision(limpiar) {
    if (!revisionActiva) return;
    revisionActiva = false;
    form.classList.remove('cap-revision');

    inputs.forEach(function (inp) { inp.readOnly = false; });
    if (avesInput) avesInput.readOnly = false;
    ['personas', 'ganado'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.readOnly = false;
    });
    var observacion = document.getElementById('observacion');
    if (observacion) observacion.readOnly = false;

    if (firmaExistente) firmaExistente.hidden = true;
    if (canvas) {
      canvas.hidden = false;
      ajustarCanvas();
    }
    if (firmaPie) firmaPie.hidden = false;
    avisoExistente.hidden = true;
    btn.disabled = false;
    btn.innerHTML = textoGuardar;

    if (limpiar) limpiarFormulario();
    actualizarPreview();
  }

  function verificarFecha() {
    if (!fechaInput || !CAP.existenteUrl) return;
    var fecha = fechaInput.value;
    if (!fecha) return;

    var solicitud = ++solicitudFecha;
    var url = CAP.existenteUrl + '?sede=' + encodeURIComponent(CAP.sede) +
      '&fecha=' + encodeURIComponent(fecha);

    fetch(url, { headers: { 'Accept': 'application/json' } })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (solicitud !== solicitudFecha || data.status !== 'ok') return;
        actualizarUltima(data.anterior);
        if (data.existe) {
          activarRevision(data);
        } else {
          desactivarRevision(revisionActiva);
          actualizarPreview();
        }
      })
      .catch(function () {
        // Si falla la consulta se deja el formulario editable; el backend
        // también rechaza fechas duplicadas al guardar.
      });
  }

  /* ---------------- Vista previa ---------------- */
  function actualizarPreview() {
    if (!preview) return;
    if (revisionActiva) { preview.hidden = true; return; }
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
    if (revisionActiva) {
      return { error: 'Ya existe un registro para esta fecha. El guardado está bloqueado.' };
    }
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

    if (revisionActiva) {
      alerta('Ya existe un registro para esta fecha. Cambia la fecha para capturar otro día.');
      return;
    }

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

  if (fechaInput) {
    fechaInput.addEventListener('change', verificarFecha);
  }
  verificarFecha();

  if (!navigator.onLine) {
    alerta('Sin conexión a internet. Puedes llenar el formulario, pero el guardado offline llega en la próxima fase.');
  }
})();
