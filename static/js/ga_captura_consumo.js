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
  var registroExistente = null;
  var solicitudFecha = 0;

  function esc(texto) {
    var div = document.createElement('div');
    div.textContent = texto == null ? '' : texto;
    return div.innerHTML;
  }

  function numero(valor) {
    var texto = String(valor == null ? '' : valor).trim().replace(/\s+/g, '');
    if (!texto) return null;
    // Acepta coma o punto decimal; si vienen ambos, el punto es de miles.
    if (texto.indexOf(',') !== -1 && texto.indexOf('.') !== -1) {
      texto = texto.replace(/\./g, '').replace(',', '.');
    } else {
      texto = texto.replace(',', '.');
    }
    if (!/^-?(\d+(\.\d*)?|\.\d+)$/.test(texto)) return null;
    var n = parseFloat(texto);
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
    registroExistente = registro;

    inputs.forEach(function (inp) {
      var valor = registro.valores ? registro.valores[inp.dataset.clave] : null;
      inp.value = (valor === null || valor === undefined) ? '' : valor;
      inp.classList.remove('invalido');
    });

    if (avesInput) {
      avesInput.value = (registro.aves === null || registro.aves === undefined)
        ? '' : registro.aves;
    }

    ['personas', 'ganado'].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var valor = registro[id];
      el.value = (valor === null || valor === undefined) ? '' : valor;
    });

    var observacion = document.getElementById('observacion');
    if (observacion) observacion.value = registro.observacion || '';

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
    if (firmaPie) {
      var ayuda = firmaPie.querySelector('small');
      if (ayuda) {
        ayuda.textContent = 'Firma actual guardada. Dibuja aquí solo si deseas cambiarla.';
      }
    }

    avisoExistente.hidden = false;
    actualizarPreview();
  }

  function desactivarRevision(limpiar) {
    if (!revisionActiva) return;
    revisionActiva = false;
    registroExistente = null;

    inputs.forEach(function (inp) { inp.readOnly = false; });
    if (avesInput) avesInput.readOnly = false;
    ['personas', 'ganado'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.readOnly = false;
    });
    var observacion = document.getElementById('observacion');
    if (observacion) observacion.readOnly = false;

    if (firmaExistente) firmaExistente.hidden = true;
    if (firmaPie) {
      var ayuda = firmaPie.querySelector('small');
      if (ayuda) ayuda.textContent = 'Firma con el dedo o el mouse.';
    }
    avisoExistente.hidden = true;

    if (limpiar) limpiarFormulario();
    actualizarPreview();
  }

  function verificarFecha() {
    if (!fechaInput || !CAP.existenteUrl) return;
    var fecha = fechaInput.value;
    if (!fecha) return;
    if (!navigator.onLine) return;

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
          var habia = !!registroExistente;
          desactivarRevision(habia);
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
      var texto = (inp.value || '').trim();
      var valor = numero(texto);
      if (texto === '' && inp.required) {
        inp.classList.add('invalido');
        inp.focus();
        return { error: 'Falta la lectura de ' + inp.dataset.etiqueta + '.' };
      }
      if (texto !== '' && (valor === null || valor < 0)) {
        inp.classList.add('invalido');
        inp.focus();
        return {
          error: 'Lectura inválida en ' + inp.dataset.etiqueta +
            '. Escribe solo números y usa coma o punto para los decimales.'
        };
      }
      inp.classList.remove('invalido');
      datos[inp.dataset.clave] = valor === null ? '' : valor;
    }

    if (!datos.fecha) return { error: 'Selecciona la fecha del registro.' };
    if (numero(datos.aves) === null) return { error: 'Indica el número de aves final.' };

    var firmaGuardada = registroExistente && registroExistente.firma;
    if (!tieneFirma && !firmaGuardada) {
      return { error: 'La firma es obligatoria.' };
    }

    datos.firma = tieneFirma ? canvas.toDataURL('image/png') : '';
    datos.actualizar = !!registroExistente;
    return { datos: datos };
  }

  function avisarGuardadoOfflineConsumo(datos) {
    if (window.GAOffline && window.GAOffline.notificar) window.GAOffline.notificar();
    if (window.Swal) {
      Swal.fire({
        icon: 'success',
        title: 'Guardado sin conexión',
        html: 'El consumo de agua del <strong>' + fechaCorta(datos.fecha) +
          '</strong> quedó pendiente y se enviará automáticamente al recuperar internet.',
        confirmButtonText: 'Entendido',
        confirmButtonColor: '#96650b'
      });
    } else {
      alerta('Guardado sin conexión. Se enviará al recuperar internet.');
    }
  }

  function encolarOfflineConsumo(datos) {
    if (!window.GAOffline) {
      alerta('No hay almacenamiento offline disponible en este navegador.');
      return Promise.resolve(false);
    }
    var copia;
    try { copia = JSON.parse(JSON.stringify(datos)); } catch (e) { copia = datos; }
    return window.GAOffline.encolarConsumoAgua(CAP.sede, copia).then(function () {
      if (fechaInput) fechaInput.dataset.gaFechaAjustada = '1';
      if (revisionActiva) desactivarRevision(true);
      else limpiarFormulario();
      avisarGuardadoOfflineConsumo(copia);
      return true;
    }).catch(function (error) {
      alerta('No se pudo guardar en el dispositivo: ' +
        (error && error.message ? error.message : 'error de almacenamiento.'));
      return false;
    });
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    ocultarAlerta();

    var r = recolectar();
    if (r.error) { alerta(r.error); return; }

    function enviar() {
      var textoOriginal = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<i class="bx bx-loader-alt bx-spin"></i> Guardando…';

      function terminar() {
        btn.disabled = false;
        btn.innerHTML = textoOriginal;
      }

      function irOffline() {
        encolarOfflineConsumo(r.datos).then(terminar);
      }

      if (!navigator.onLine) {
        irOffline();
        return;
      }

      fetch('/ga/api/captura/consumo-agua', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(r.datos)
      })
        .then(function (res) {
          return res.text().then(function (txt) {
            var data = {};
            try { data = JSON.parse(txt); } catch (e) { data = {}; }
            return { ok: res.ok, status: res.status, data: data };
          });
        })
        .then(function (resultado) {
          var data = resultado.data || {};
          if (resultado.ok && data.status === 'ok') {
            terminar();
            if (window.Swal) {
              Swal.fire({
                icon: 'success',
                title: data.msg || 'Registro guardado',
                text: 'Consumo de agua del ' + fechaCorta(r.datos.fecha),
                timer: 1600,
                showConfirmButton: false
              }).then(function () { window.location.reload(); });
            } else {
              window.location.reload();
            }
            return;
          }
          if ((resultado.status === 502 || resultado.status === 503 ||
               resultado.status === 504) && !data.msg) {
            irOffline();
            return;
          }
          terminar();
          alerta(data.msg || 'No se pudo guardar el registro.');
        })
        .catch(function () {
          irOffline();
        });
    }

    if (r.datos.actualizar) {
      var fechaTxt = fechaCorta(r.datos.fecha);
      if (window.Swal) {
        Swal.fire({
          icon: 'warning',
          title: '¿Actualizar el registro?',
          html: 'Ya existe un registro para el <strong>' + fechaTxt +
            '</strong>.<br>Se reemplazarán los datos guardados.',
          showCancelButton: true,
          confirmButtonText: 'Sí, actualizar',
          cancelButtonText: 'Cancelar',
          confirmButtonColor: '#96650b'
        }).then(function (res) {
          if (res.isConfirmed) enviar();
        });
      } else if (window.confirm('¿Actualizar el registro del ' + fechaTxt +
                                 '? Se reemplazarán los datos guardados.')) {
        enviar();
      }
      return;
    }

    enviar();
  });

  if (fechaInput) {
    fechaInput.addEventListener('change', verificarFecha);
  }
  verificarFecha();

  if (!navigator.onLine && !window.GAOffline) {
    alerta('Sin conexión a internet y sin almacenamiento offline disponible en este navegador.');
  }
})();
