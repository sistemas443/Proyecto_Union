/* Captura genérica de registros — Gestión Ambiental */
(function () {
  'use strict';

  var CAP = window.CAP_REGISTRO || {};
  var form = document.getElementById('formRegistro');
  if (!form) return;

  var fechaInput = document.getElementById('fecha');
  var alertaEl = document.getElementById('alerta');
  var btn = document.getElementById('btnGuardar');
  var avisoExistente = document.getElementById('avisoExistente');
  var firmaExistente = document.getElementById('firmaExistente');
  var firmaExistenteImg = document.getElementById('firmaExistenteImg');
  var firmaExistenteTexto = document.getElementById('firmaExistenteTexto');
  var firmaAyuda = document.getElementById('firmaAyuda');
  var observacion = document.getElementById('observacion');
  var COMPONENTES = CAP.componentes || [];
  var tsComponentes = null;

  var registroExistente = null;
  var solicitudFecha = 0;
  var FOTOS = {};

  function todosLosInputs() {
    return Array.prototype.slice.call(document.querySelectorAll('[data-col]'));
  }

  function alerta(mensaje) {
    alertaEl.textContent = mensaje;
    alertaEl.classList.add('visible');
    alertaEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  function ocultarAlerta() {
    alertaEl.classList.remove('visible');
  }

  /* ---------------- Calculados en vivo ---------------- */
  var CALCULOS = CAP.calculos || [];
  var temporizadorCalc = null;

  function formatearCalculo(valor) {
    if (valor === null || valor === undefined || valor === '') return '—';
    var n = Number(valor);
    if (!isFinite(n)) return String(valor);
    return n.toLocaleString('es-CO', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
  }

  function pintarCalculos(valores) {
    CALCULOS.forEach(function (calc) {
      var el = document.querySelector('[data-calc="' + calc.col + '"]');
      if (!el) return;
      el.textContent = formatearCalculo(valores ? valores[calc.col] : null);
    });
  }

  function datosParaCalculo() {
    var datos = { fecha: fechaInput ? fechaInput.value : '' };
    todosLosInputs().forEach(function (inp) {
      if (inp.type === 'number') {
        datos[inp.dataset.col] = inp.value === '' ? '' : numero(inp.value);
      } else {
        datos[inp.dataset.col] = (inp.value || '').trim();
      }
    });
    return datos;
  }

  function marcarCalculosOffline() {
    CALCULOS.forEach(function (calc) {
      var el = document.querySelector('[data-calc="' + calc.col + '"]');
      if (el) el.textContent = 'Al sincronizar';
    });
  }

  function refrescarCalculos() {
    if (!CALCULOS.length || !CAP.previewUrl) return;
    if (!navigator.onLine) {
      marcarCalculosOffline();
      return;
    }
    fetch(CAP.previewUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(datosParaCalculo())
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data && data.status === 'ok') pintarCalculos(data.calculos);
      })
      .catch(function () {
        marcarCalculosOffline();
      });
  }

  function programarCalculos() {
    if (!CALCULOS.length || !CAP.previewUrl) return;
    clearTimeout(temporizadorCalc);
    temporizadorCalc = setTimeout(refrescarCalculos, 350);
  }

  /* ---------------- Componentes del análisis (laboratorio) ---------------- */
  function componenteAgregado(titulo) {
    var tarjetas = document.querySelectorAll('.cap-componente');
    for (var i = 0; i < tarjetas.length; i++) {
      if (tarjetas[i].dataset.componente === titulo) return true;
    }
    return false;
  }

  function refrescarOpciones() {
    var disponibles = COMPONENTES.filter(function (c) {
      return !componenteAgregado(c.titulo);
    });

    if (tsComponentes) {
      tsComponentes.clearOptions();
      disponibles.forEach(function (c) {
        tsComponentes.addOption({ value: c.titulo, text: c.titulo });
      });
      tsComponentes.refreshOptions(false);
      tsComponentes.clear(true);
      return;
    }

    var select = document.getElementById('componenteSelect');
    if (!select) return;
    select.innerHTML = '<option value="">Seleccione un componente…</option>';
    disponibles.forEach(function (c) {
      var opt = document.createElement('option');
      opt.value = c.titulo;
      opt.textContent = c.titulo;
      select.appendChild(opt);
    });
  }

  function quitarComponente(tarjeta) {
    tarjeta.remove();
    refrescarOpciones();
  }

  function agregarComponente(titulo, valores) {
    var comp = null;
    COMPONENTES.forEach(function (c) {
      if (c.titulo === titulo) comp = c;
    });
    if (!comp || componenteAgregado(titulo)) return;

    var tarjeta = document.createElement('div');
    tarjeta.className = 'cap-componente';
    tarjeta.dataset.componente = titulo;

    var cabecera = document.createElement('div');
    cabecera.className = 'cap-componente-head';
    var nombre = document.createElement('strong');
    nombre.textContent = titulo;
    var quitar = document.createElement('button');
    quitar.type = 'button';
    quitar.className = 'cap-componente-quitar';
    quitar.title = 'Quitar componente';
    quitar.innerHTML = '&times;';
    quitar.addEventListener('click', function () { quitarComponente(tarjeta); });
    cabecera.appendChild(nombre);
    cabecera.appendChild(quitar);

    var grid = document.createElement('div');
    grid.className = 'cap-campos';
    comp.campos.forEach(function (campo) {
      var etiqueta = document.createElement('label');
      etiqueta.className = 'cap-campo';
      var texto = document.createElement('span');
      texto.textContent = campo.etiqueta;
      etiqueta.appendChild(texto);

      var input;
      if (campo.tipo === 'opciones') {
        input = document.createElement('select');
        input.className = 'cap-input';
        input.innerHTML = '<option value="">Seleccione…</option>' +
          '<option value="SIN TRATAR">SIN TRATAR</option>' +
          '<option value="TRATADA">TRATADA</option>' +
          '<option value="ACUEDUCTO">ACUEDUCTO</option>';
      } else if (campo.tipo === 'presencia') {
        input = document.createElement('select');
        input.className = 'cap-input';
        input.innerHTML = '<option value="">Seleccione…</option>' +
          '<option value="PRESENCIA">PRESENCIA</option>' +
          '<option value="AUSENCIA">AUSENCIA</option>';
      } else if (campo.tipo === 'positivo_negativo') {
        input = document.createElement('select');
        input.className = 'cap-input';
        input.innerHTML = '<option value="">Seleccione…</option>' +
          '<option value="POSITIVO">Positivo</option>' +
          '<option value="NEGATIVO">Negativo</option>';
      } else if (campo.tipo === 'simbolo') {
        input = document.createElement('select');
        input.className = 'cap-input';
        input.innerHTML = '<option value="">—</option>' +
          '<option value="<">&lt;</option><option value=">">&gt;</option>';
      } else {
        input = document.createElement('input');
        input.className = 'cap-input';
        if (campo.tipo === 'texto') {
          input.type = 'text';
        } else {
          input.type = 'number';
          input.step = campo.tipo === 'entero' ? '1' : '0.01';
          input.min = '0';
          input.inputMode = campo.tipo === 'entero' ? 'numeric' : 'decimal';
        }
      }
      input.dataset.col = campo.col;
      input.dataset.etiqueta = campo.etiqueta;
      input.id = 'campo_' + campo.col;

      var valor = valores ? valores[campo.col] : null;
      if (campo.tipo === 'positivo_negativo' && valor !== null && valor !== undefined) {
        var vpn = String(valor).trim().toUpperCase();
        if (vpn === '0' || vpn === 'NEGATIVE' || vpn === 'AUSENCIA') valor = 'NEGATIVO';
        else if (vpn === '1' || vpn === 'POSITIVE' || vpn === 'PRESENCIA') valor = 'POSITIVO';
      }
      if (valor !== null && valor !== undefined) input.value = valor;

      etiqueta.appendChild(input);
      grid.appendChild(etiqueta);
    });

    tarjeta.appendChild(cabecera);
    tarjeta.appendChild(grid);
    document.getElementById('componentesLista').appendChild(tarjeta);
  }

  function limpiarComponentes() {
    var lista = document.getElementById('componentesLista');
    if (lista) lista.innerHTML = '';
    refrescarOpciones();
  }

  function iniciarComponentes() {
    if (!COMPONENTES.length) return;
    refrescarOpciones();

    var select = document.getElementById('componenteSelect');
    if (window.TomSelect && select) {
      tsComponentes = new TomSelect(select, {
        maxOptions: 300,
        openOnFocus: true,
        closeAfterSelect: true,
        placeholder: 'Buscar componente…',
        searchField: ['text'],
        sortField: { field: 'text', direction: 'asc' }
      });
    }

    var boton = document.getElementById('btnAgregarComponente');
    if (boton) {
      boton.addEventListener('click', function () {
        var valor = tsComponentes ? tsComponentes.getValue() : (select ? select.value : '');
        if (!valor) {
          if (window.Swal) Swal.fire('Componente', 'Selecciona un componente para agregar.', 'info');
          return;
        }
        agregarComponente(valor, null);
        refrescarOpciones();
      });
    }
  }

  /* ---------------- Firma ---------------- */
  var canvas = document.getElementById('firma');
  var ctx = canvas ? canvas.getContext('2d') : null;
  var dibujando = false;
  var tieneFirma = false;

  function colorTinta() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark'
      ? '#e8edf3' : '#1b1f23';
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
    ctx.strokeStyle = colorTinta();
  }

  function limpiarCanvas() {
    if (!canvas || !ctx) return;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    tieneFirma = false;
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
    if (limpiar) limpiar.addEventListener('click', limpiarCanvas);
  }

  /* ---------------- Fecha ya registrada ---------------- */
  function fechaCorta(iso) {
    if (!iso) return '';
    var p = String(iso).slice(0, 10).split('-');
    return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso;
  }

  function limpiarFotos() {
    FOTOS = {};
    document.querySelectorAll('.cap-foto-preview').forEach(function (img) {
      img.hidden = true;
      img.removeAttribute('src');
    });
    document.querySelectorAll('input[type="file"][data-col]').forEach(function (inp) {
      inp.value = '';
    });
  }

  function limpiarFormulario() {
    limpiarFotos();
    todosLosInputs().forEach(function (inp) {
      inp.value = '';
      inp.classList.remove('invalido');
    });
    if (observacion) observacion.value = '';
    limpiarCanvas();
    limpiarComponentes();
    registroExistente = null;
    if (firmaExistente) firmaExistente.hidden = true;
    if (avisoExistente) avisoExistente.hidden = true;
    if (firmaAyuda) firmaAyuda.textContent = 'Firma con el dedo o el mouse.';
    ocultarAlerta();
    programarCalculos();
  }

  function prellenar(datos) {
    registroExistente = datos;
    limpiarFotos();

    if (COMPONENTES.length) {
      limpiarComponentes();
      COMPONENTES.forEach(function (comp) {
        var alguno = comp.campos.some(function (c) {
          var v = datos.valores ? datos.valores[c.col] : null;
          return v !== null && v !== undefined && v !== '';
        });
        if (alguno) agregarComponente(comp.titulo, datos.valores);
      });
      refrescarOpciones();
    }

    todosLosInputs().forEach(function (inp) {
      if (inp.type === 'file') {
        inp.classList.remove('invalido');
        return;
      }
      var valor = datos.valores ? datos.valores[inp.dataset.col] : null;
      var texto = (valor === null || valor === undefined) ? '' : String(valor);

      if (inp.tagName === 'SELECT' && texto !== '') {
        var encontrado = '';
        Array.prototype.some.call(inp.options, function (o) {
          if (o.value.toUpperCase() === texto.toUpperCase()) {
            encontrado = o.value;
            return true;
          }
        });
        if (!encontrado) {
          var opt = document.createElement('option');
          opt.value = texto;
          opt.textContent = texto;
          inp.appendChild(opt);
          encontrado = texto;
        }
        inp.value = encontrado;
      } else {
        inp.value = texto;
      }
      inp.classList.remove('invalido');
    });
    if (observacion) observacion.value = datos.observacion || '';

    if (firmaExistente) {
      firmaExistente.hidden = false;
      if (datos.firma) {
        firmaExistenteImg.src = datos.firma;
        firmaExistenteImg.hidden = false;
        firmaExistenteTexto.hidden = true;
      } else {
        firmaExistenteImg.hidden = true;
        firmaExistenteImg.removeAttribute('src');
        firmaExistenteTexto.hidden = false;
      }
    }
    if (firmaAyuda) {
      firmaAyuda.textContent = datos.firma
        ? 'Firma actual guardada. Dibuja aquí solo si deseas cambiarla.'
        : 'No hay firma guardada: dibuja la firma para guardar.';
    }
    if (avisoExistente) avisoExistente.hidden = false;
  }

  function verificarFecha() {
    if (!fechaInput || !CAP.existenteUrl) return;
    var fecha = fechaInput.value;
    if (!fecha) return;
    if (!navigator.onLine) return;

    var actual = ++solicitudFecha;
    var url = CAP.existenteUrl + '?fecha=' + encodeURIComponent(fecha);

    fetch(url, { headers: { 'Accept': 'application/json' } })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (actual !== solicitudFecha || data.status !== 'ok') return;
        if (data.existe) prellenar(data);
        else limpiarFormulario();
      })
      .catch(function () { });
  }

  /* ---------------- Guardar ---------------- */
  function recolectar() {
    var datos = {
      fecha: fechaInput ? fechaInput.value : '',
      observacion: (observacion ? observacion.value : '').trim()
    };
    if (!datos.fecha) return { error: 'Selecciona la fecha del registro.' };

    var lista = todosLosInputs();
    for (var i = 0; i < lista.length; i++) {
      var inp = lista[i];
      if (inp.type === 'file') {
        inp.classList.remove('invalido');
        datos[inp.dataset.col] = FOTOS[inp.dataset.col] || '';
        continue;
      }
      if (inp.required && (inp.value || '').trim() === '') {
        inp.classList.add('invalido');
        inp.focus();
        return { error: 'Falta completar ' + inp.dataset.etiqueta + '.' };
      }
      inp.classList.remove('invalido');
      if (inp.type === 'number') {
        datos[inp.dataset.col] = inp.value === '' ? '' : numero(inp.value);
      } else {
        datos[inp.dataset.col] = (inp.value || '').trim();
      }
    }

    var firmaGuardada = registroExistente && registroExistente.firma;
    if (!tieneFirma && !firmaGuardada) {
      return { error: 'La firma es obligatoria.' };
    }

    datos.firma = tieneFirma ? canvas.toDataURL('image/png') : '';
    datos.actualizar = !!registroExistente;
    return { datos: datos };
  }

  function numero(valor) {
    var n = parseFloat(String(valor == null ? '' : valor).replace(',', '.'));
    return isFinite(n) ? n : null;
  }

  function avisarGuardadoOffline(datos) {
    if (window.GAOffline && window.GAOffline.notificar) window.GAOffline.notificar();
    if (window.Swal) {
      Swal.fire({
        icon: 'success',
        title: 'Guardado sin conexión',
        html: 'El registro del <strong>' + fechaCorta(datos.fecha) +
          '</strong> quedó pendiente y se enviará automáticamente al recuperar internet.',
        confirmButtonText: 'Entendido',
        confirmButtonColor: '#96650b'
      });
    } else {
      alerta('Guardado sin conexión. Se enviará al recuperar internet.');
    }
  }

  function encolarOffline(datos) {
    if (!window.GAOffline) {
      alerta('No hay almacenamiento offline disponible en este navegador.');
      return Promise.resolve(false);
    }
    var copia;
    try { copia = JSON.parse(JSON.stringify(datos)); } catch (e) { copia = datos; }
    return window.GAOffline.encolarRegistro(CAP.clave, copia).then(function () {
      if (fechaInput) fechaInput.dataset.gaFechaAjustada = '1';
      limpiarFormulario();
      avisarGuardadoOffline(copia);
      return true;
    }).catch(function (error) {
      alerta('No se pudo guardar en el dispositivo: ' +
        (error && error.message ? error.message : 'error de almacenamiento.'));
      return false;
    });
  }

  function enviar(datos) {
    var textoOriginal = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<i class="bx bx-loader-alt bx-spin"></i> Guardando…';

    function terminar() {
      btn.disabled = false;
      btn.innerHTML = textoOriginal;
    }

    function irOffline() {
      encolarOffline(datos).then(terminar);
    }

    if (!navigator.onLine) {
      irOffline();
      return;
    }

    fetch(CAP.guardarUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(datos)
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
              text: 'Registro del ' + fechaCorta(datos.fecha),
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

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    ocultarAlerta();

    var r = recolectar();
    if (r.error) { alerta(r.error); return; }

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
          if (res.isConfirmed) enviar(r.datos);
        });
      } else if (window.confirm('¿Actualizar el registro del ' + fechaTxt + '?')) {
        enviar(r.datos);
      }
      return;
    }

    enviar(r.datos);
  });

  function iniciarFotos() {
    document.querySelectorAll('input[type="file"][data-col]').forEach(function (input) {
      input.addEventListener('change', function () {
        var archivo = input.files && input.files[0];
        var preview = document.getElementById('preview_' + input.dataset.col);
        if (!archivo) {
          delete FOTOS[input.dataset.col];
          if (preview) {
            preview.hidden = true;
            preview.removeAttribute('src');
          }
          return;
        }
        if (archivo.size > 5 * 1024 * 1024) {
          alerta('La foto no puede superar 5 MB.');
          input.value = '';
          return;
        }
        var lector = new FileReader();
        lector.onload = function () {
          FOTOS[input.dataset.col] = lector.result;
          if (preview) {
            preview.src = lector.result;
            preview.hidden = false;
          }
        };
        lector.readAsDataURL(archivo);
      });
    });
  }

  iniciarComponentes();
  iniciarFotos();
  if (fechaInput) fechaInput.addEventListener('change', verificarFecha);
  if (CALCULOS.length) {
    form.addEventListener('input', programarCalculos);
    form.addEventListener('change', programarCalculos);
  }
  verificarFecha();
  refrescarCalculos();
})();
