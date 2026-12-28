/* Histórico y modal de edición — captura genérica de Gestión Ambiental */
(function () {
  'use strict';

  var modalEl = document.getElementById('modalRegistro');
  var datosEl = document.getElementById('histRegistrosJson');
  if (!modalEl || !datosEl || !window.bootstrap) return;

  var filas = (JSON.parse(datosEl.textContent) || {}).filas || [];
  var CONFIG = window.MODAL_REGISTRO || { campos: [], grupos: [], calculos: [] };
  var capturaUrl = modalEl.dataset.capturaUrl || '';
  var guardarUrl = modalEl.dataset.guardarUrl || '';
  var eliminarUrl = modalEl.dataset.eliminarUrl || '';
  var staticUrl = modalEl.dataset.staticUrl || '/static/';
  var claveModulo = modalEl.dataset.clave || '';
  if (!claveModulo) {
    var partesUrl = String(guardarUrl || '').split('/').filter(Boolean);
    if (partesUrl.length >= 4) claveModulo = decodeURIComponent(partesUrl[3]);
  }

  var cuerpo = document.getElementById('modalRegCuerpo');
  var cabecera = document.getElementById('modalRegCabecera');
  var subtitulo = document.getElementById('modalRegSubtitulo');
  var btnGuardar = document.getElementById('modalRegGuardar');
  var btnEliminar = document.getElementById('modalRegEliminar');

  // El modal debe vivir directo en <body>: si queda dentro de un contenedor
  // con contexto de apilamiento, el backdrop desenfocado lo tapa.
  if (modalEl.parentElement !== document.body) {
    document.body.appendChild(modalEl);
  }

  var modal = new bootstrap.Modal(modalEl);
  var actual = null;

  var CAMPOS = {};
  CONFIG.campos.forEach(function (c) { if (!CAMPOS[c.col]) CAMPOS[c.col] = c; });

  function esc(texto) {
    var div = document.createElement('div');
    div.textContent = texto == null ? '' : String(texto);
    return div.innerHTML;
  }

  function fechaCorta(iso) {
    if (!iso) return '';
    var p = String(iso).slice(0, 10).split('-');
    return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso;
  }

  function inputPara(campo, valor) {
    var texto = (valor === null || valor === undefined) ? '' : String(valor);
    var req = campo.requerido ? ' required' : '';
    if (campo.tipo === 'galpon') {
      var galpones = CONFIG.opcionesGalpon || ['10', '11', '7', '12', '13', '14'];
      var actualG = texto;
      var htmlG = '<option value="">Seleccione…</option>';
      var encontradoG = false;
      galpones.forEach(function (opcion) {
        if (opcion === actualG) encontradoG = true;
        htmlG += '<option value="' + opcion + '"' +
          (opcion === actualG ? ' selected' : '') + '>' + opcion + '</option>';
      });
      if (!encontradoG && texto) {
        htmlG += '<option value="' + esc(texto) + '" selected>' + esc(texto) + '</option>';
      }
      return '<select class="reg-input" data-campo="' + esc(campo.col) + '"' + req + '>' +
        htmlG + '</select>';
    }
    if (campo.tipo === 'opciones') {
      var lista = ['SIN TRATAR', 'TRATADA', 'ACUEDUCTO'];
      var actual = texto.toUpperCase();
      var opcionesHtml = '<option value="">Seleccione…</option>';
      var encontrado = false;
      lista.forEach(function (opcion) {
        if (opcion === actual) encontrado = true;
        opcionesHtml += '<option value="' + opcion + '"' +
          (opcion === actual ? ' selected' : '') + '>' + opcion + '</option>';
      });
      if (!encontrado && texto) {
        opcionesHtml += '<option value="' + esc(texto) + '" selected>' + esc(texto) + '</option>';
      }
      return '<select class="reg-input" data-campo="' + esc(campo.col) + '"' + req + '>' +
        opcionesHtml + '</select>';
    }
    if (campo.tipo === 'presencia') {
      var valoresP = ['PRESENCIA', 'AUSENCIA'];
      var actualP = texto.toUpperCase();
      var htmlP = '<option value="">Seleccione…</option>';
      var halladoP = false;
      valoresP.forEach(function (opcion) {
        if (opcion === actualP) halladoP = true;
        htmlP += '<option value="' + opcion + '"' +
          (opcion === actualP ? ' selected' : '') + '>' + opcion + '</option>';
      });
      if (!halladoP && texto) {
        htmlP += '<option value="' + esc(texto) + '" selected>' + esc(texto) + '</option>';
      }
      return '<select class="reg-input" data-campo="' + esc(campo.col) + '"' + req + '>' +
        htmlP + '</select>';
    }
    if (campo.tipo === 'positivo_negativo') {
      var actualPN = texto.trim().toUpperCase();
      if (actualPN === '0' || actualPN === 'NEGATIVE' || actualPN === 'AUSENCIA') actualPN = 'NEGATIVO';
      if (actualPN === '1' || actualPN === 'POSITIVE' || actualPN === 'PRESENCIA') actualPN = 'POSITIVO';
      var htmlPN = '<option value="">Seleccione…</option>' +
        '<option value="POSITIVO"' + (actualPN === 'POSITIVO' ? ' selected' : '') + '>Positivo</option>' +
        '<option value="NEGATIVO"' + (actualPN === 'NEGATIVO' ? ' selected' : '') + '>Negativo</option>';
      return '<select class="reg-input" data-campo="' + esc(campo.col) + '"' + req + '>' +
        htmlPN + '</select>';
    }
    if (campo.tipo === 'foto') {
      return '<input type="text" class="reg-input" data-campo="' + esc(campo.col) + '"' +
        ' value="' + esc(texto) + '" readonly placeholder="Foto (se cambia en la captura)">';
    }
    if (campo.tipo === 'simbolo') {
      return '<select class="reg-input" data-campo="' + esc(campo.col) + '"' + req + '>' +
        '<option value="">—</option>' +
        '<option value="<"' + (texto === '<' ? ' selected' : '') + '>&lt;</option>' +
        '<option value=">"' + (texto === '>' ? ' selected' : '') + '>&gt;</option>' +
        '</select>';
    }
    if (campo.tipo === 'texto') {
      return '<input type="text" class="reg-input" data-campo="' + esc(campo.col) + '"' +
        ' value="' + esc(texto) + '"' + req + '>';
    }
    if (campo.tipo === 'fecha') {
      return '<input type="date" class="reg-input" data-campo="' + esc(campo.col) + '"' +
        ' value="' + esc(texto.slice(0, 10)) + '"' + req + '>';
    }
    if (campo.tipo === 'hora') {
      return '<input type="time" class="reg-input" data-campo="' + esc(campo.col) + '"' +
        ' value="' + esc(texto.slice(0, 5)) + '"' + req + '>';
    }
    var paso = campo.tipo === 'entero' ? '1' : '0.01';
    var modo = campo.tipo === 'entero' ? 'numeric' : 'decimal';
    return '<input type="number" step="' + paso + '" inputmode="' + modo + '" min="0"' +
      ' class="reg-input" data-campo="' + esc(campo.col) + '"' +
      ' value="' + esc(texto) + '"' + req + '>';
  }

  function urlArchivo(ruta) {
    ruta = String(ruta || '');
    if (/^(data:|blob:|https?:|\/)/i.test(ruta)) return ruta;
    if (ruta.indexOf('uploads/') === 0) return '/archivos/' + ruta;
    if (ruta.indexOf('digestivo/') === 0 || ruta.indexOf('hisopados/') === 0) {
      return '/archivos/uploads/' + ruta;
    }
    return '/archivos/uploads/' + ruta;
  }

  function firmaHtml(fila) {
    var enlace = capturaUrl
      ? ' <a class="reg-link-firma" href="' + esc(capturaUrl + '?fecha=' +
          encodeURIComponent(fila.fecha_iso || '')) + '"><i class="bx bx-edit"></i> Cambiar firma</a>'
      : '';
    if (fila.firma_url) {
      var url = urlArchivo(fila.firma_url);
      return '<a href="' + esc(url) + '" target="_blank" rel="noopener">' +
        '<img class="reg-firma" src="' + esc(url) + '" alt="Firma"></a>' + enlace;
    }
    if (fila.firma_texto === 'No disponible') {
      return '<span class="hist-firma-nodisponible"><i class="bx bx-error-circle"></i> Firma no disponible</span>' + enlace;
    }
    if (fila.firma_texto === 'AppSheet') {
      return '<span class="hist-firma-appsheet"><i class="bx bx-cloud"></i> En AppSheet</span>' + enlace;
    }
    return '<span class="hist-vacio">&mdash;</span>' + enlace;
  }

  function esSimboloCampo(campo) {
    if (!campo) return false;
    if (campo.tipo === 'simbolo') return true;
    var col = campo.col || '';
    return col.slice(-8) === '_simbolo' || col.indexOf('simbolo_') === 0;
  }

  function esNumericoCampo(campo) {
    return !!campo && (campo.tipo === 'num' || campo.tipo === 'entero');
  }

  function valorDe(fila, col) {
    return fila.valores ? fila.valores[col] : null;
  }

  function campoHtml(campo, valor) {
    var req = campo.requerido ? ' <em>*</em>' : '';
    return '<label class="reg-field"><span class="reg-field-label">' +
      esc(campo.etiqueta) + req + '</span>' +
      inputPara(campo, valor) + '</label>';
  }

  function grupoEsPar(campos) {
    if (campos.length !== 2) return false;
    var a = campos[0];
    var b = campos[1];
    if (esSimboloCampo(a) && esNumericoCampo(b)) return true;
    if (esSimboloCampo(b) && esNumericoCampo(a)) return true;
    return false;
  }

  function cardHtml(titulo, contenido, full, extraClase) {
    return '<section class="reg-card' + (full ? ' reg-card-full' : '') +
      (extraClase ? ' ' + extraClase : '') + '">' +
      '<div class="reg-card-head">' + esc(titulo) + '</div>' +
      '<div class="reg-card-body">' + contenido + '</div></section>';
  }

  function pintar(fila) {
    actual = fila;

    var esComponente = {};
    (CONFIG.componentes || []).forEach(function (c) { esComponente[c.titulo] = true; });
    var componentesMostrados = 0;

    var html = '<div class="reg-contenido">';
    CONFIG.grupos.forEach(function (grupo) {
      var vistos = {};
      var campos = [];
      (grupo.cols || []).forEach(function (col) {
        if (vistos[col]) return;
        vistos[col] = true;
        if (CAMPOS[col]) campos.push(CAMPOS[col]);
      });
      if (!campos.length) return;

      if (esComponente[grupo.titulo]) {
        var conDatos = campos.some(function (c) {
          var v = valorDe(fila, c.col);
          return v !== null && v !== undefined && v !== '';
        });
        if (!conDatos) return;
        componentesMostrados += 1;
      }

      var full = grupo.titulo === 'Datos generales' || campos.length > 2;
      var contenido = '';

      if (grupoEsPar(campos)) {
        var sim = esSimboloCampo(campos[0]) ? campos[0] : campos[1];
        var num = sim === campos[0] ? campos[1] : campos[0];
        contenido =
          '<div class="reg-medida">' +
            '<label class="reg-medida-item reg-medida-sim">' +
              '<span class="reg-mini">Símbolo</span>' +
              inputPara(sim, valorDe(fila, sim.col)) +
            '</label>' +
            '<label class="reg-medida-item reg-medida-num">' +
              '<span class="reg-mini">Valor</span>' +
              inputPara(num, valorDe(fila, num.col)) +
            '</label>' +
          '</div>';
      } else if (full) {
        contenido = '<div class="reg-campos">' + campos.map(function (c) {
          return campoHtml(c, valorDe(fila, c.col));
        }).join('') + '</div>';
      } else if (campos.length === 1) {
        var solo = campos[0];
        var caption = esNumericoCampo(solo) ? 'Valor'
          : (esSimboloCampo(solo) ? 'Símbolo' : '');
        contenido = '<div class="reg-field">' +
          (caption ? '<span class="reg-mini">' + caption + '</span>' : '') +
          inputPara(solo, valorDe(fila, solo.col)) + '</div>';
      } else {
        contenido = '<div class="reg-campos">' + campos.map(function (c) {
          return campoHtml(c, valorDe(fila, c.col));
        }).join('') + '</div>';
      }

      html += cardHtml(grupo.titulo, contenido, full,
        esComponente[grupo.titulo] ? 'reg-card-param' : '');
    });

    if (CONFIG.calculos.length) {
      var calcHtml = '<div class="reg-calculos">';
      CONFIG.calculos.forEach(function (calc) {
        var texto = fila[calc.col + '_txt'];
        calcHtml += '<div class="reg-calc-item"><span>' + esc(calc.etiqueta) +
          '</span><strong>' +
          esc(texto === undefined || texto === null ? '\u2014' : texto) +
          '</strong></div>';
      });
      calcHtml += '</div>';
      html += cardHtml('Calculados', calcHtml, true, 'reg-card-calc');
    }

    if ((CONFIG.componentes || []).length && !componentesMostrados) {
      html += '<div class="reg-aviso"><i class="bx bx-info-circle"></i> ' +
        'No se reportaron componentes en este análisis.</div>';
    }

    var obsHtml =
      '<label class="reg-field">' +
        '<span class="reg-field-label">Observación</span>' +
        '<textarea class="reg-input reg-textarea" id="regObservacion" rows="2">' +
        esc(fila.observacion || '') + '</textarea>' +
      '</label>' +
      '<div class="reg-firma-wrap">' +
        '<span class="reg-mini">Firma</span>' +
        '<div class="reg-firma-valor">' + firmaHtml(fila) + '</div>' +
      '</div>' +
      (!fila.firma_ruta ? '<div class="reg-sin-firma">' +
        '<i class="bx bx-info-circle"></i> Este registro no tiene firma guardada. ' +
        'Usa "Cambiar firma" para agregarla y guardar.</div>' : '');
    html += cardHtml('Observación y firma', obsHtml, true, 'reg-card-obs');

    html += '</div>';

    cuerpo.innerHTML = html;
    cabecera.innerHTML =
      '<span class="reg-chip"><i class="bx bx-calendar"></i> Registro del <strong>' +
      esc(fechaLarga(fila.fecha_iso)) + '</strong></span>';
    subtitulo.textContent = 'Edita los datos del registro y guarda los cambios.';
    btnGuardar.disabled = !fila.firma_ruta;
    if (btnEliminar) {
      btnEliminar.disabled = (fila.id === undefined || fila.id === null ||
                              fila.id === '');
    }
  }

  function fechaLarga(iso) {
    var corta = fechaCorta(iso);
    return corta;
  }

  function abrir(idx) {
    var fila = filas[idx];
    if (!fila) return;
    pintar(fila);
    modal.show();
  }

  function guardar() {
    if (!actual) return;

    var datos = {
      fecha: actual.fecha_iso,
      actualizar: true,
      observacion: (document.getElementById('regObservacion') || {}).value || ''
    };
    var faltan = [];

    CONFIG.campos.forEach(function (campo) {
      var el = cuerpo.querySelector('[data-campo="' + campo.col + '"]');
      if (!el) return;
      if (campo.requerido && (el.value || '').trim() === '') {
        el.classList.add('invalido');
        faltan.push(campo.etiqueta);
        return;
      }
      el.classList.remove('invalido');
      if (el.type === 'number') {
        datos[campo.col] = el.value === '' ? '' : parseFloat(el.value);
      } else {
        datos[campo.col] = (el.value || '').trim();
      }
    });

    if (faltan.length) {
      if (window.Swal) Swal.fire('Faltan datos', faltan.join(', '), 'warning');
      return;
    }

    btnGuardar.disabled = true;
    var fechaHtml = esc(fechaLarga(actual.fecha_iso));

    function avisoOffline(titulo, html) {
      if (window.Swal) {
        Swal.fire({
          icon: 'success',
          title: titulo,
          html: html,
          confirmButtonText: 'Entendido',
          confirmButtonColor: '#96650b'
        }).then(function () { modal.hide(); });
      } else {
        modal.hide();
      }
    }

    function guardarOffline() {
      if (!window.GAOffline || !claveModulo) {
        btnGuardar.disabled = false;
        if (window.Swal) Swal.fire('Sin conexión', 'No hay almacenamiento offline disponible.', 'error');
        return;
      }
      window.GAOffline.encolarRegistro(claveModulo, datos).then(function () {
        btnGuardar.disabled = false;
        avisoOffline('Cambios guardados sin conexión',
          'El registro del <strong>' + fechaHtml +
          '</strong> se actualizará automáticamente al recuperar internet.');
      }).catch(function (error) {
        btnGuardar.disabled = false;
        if (window.Swal) {
          Swal.fire('Sin conexión', 'No se pudo guardar en el dispositivo: ' +
            (error && error.message ? error.message : 'error de almacenamiento.'), 'error');
        }
      });
    }

    if (!navigator.onLine) {
      guardarOffline();
      return;
    }

    fetch(guardarUrl, {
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
          if (window.Swal) {
            Swal.fire({
              icon: 'success',
              title: data.msg || 'Registro actualizado',
              timer: 1400,
              showConfirmButton: false
            }).then(function () { window.location.reload(); });
          } else {
            window.location.reload();
          }
          return;
        }
        if ((resultado.status === 502 || resultado.status === 503 ||
             resultado.status === 504) && !data.msg) {
          guardarOffline();
          return;
        }
        btnGuardar.disabled = false;
        if (window.Swal) Swal.fire('No se pudo guardar', data.msg || '', 'error');
      })
      .catch(function () {
        guardarOffline();
      });
  }

  function eliminar() {
    if (!actual || actual.id === undefined || actual.id === null ||
        actual.id === '' || !eliminarUrl) return;

    function ejecutar() {
      btnEliminar.disabled = true;
      btnGuardar.disabled = true;
      var fechaHtml = esc(fechaLarga(actual.fecha_iso));

      function restaurar() {
        btnEliminar.disabled = false;
        btnGuardar.disabled = !actual || !actual.firma_ruta;
      }

      function mostrarErrorEliminar(mensaje) {
        if (window.Swal) {
          Swal.fire('No se pudo eliminar', mensaje || '', 'error');
        } else {
          window.alert(mensaje || 'No se pudo eliminar el registro.');
        }
      }

      function eliminarOffline() {
        if (!window.GAOffline || !claveModulo) {
          restaurar();
          mostrarErrorEliminar('No hay almacenamiento offline disponible.');
          return;
        }
        window.GAOffline.encolarEliminarRegistro(claveModulo, actual.id)
          .then(function () {
            restaurar();
            if (window.Swal) {
              Swal.fire({
                icon: 'success',
                title: 'Eliminación pendiente sin conexión',
                html: 'El registro del <strong>' + fechaHtml +
                  '</strong> se eliminará automáticamente al recuperar internet.',
                confirmButtonText: 'Entendido',
                confirmButtonColor: '#96650b'
              }).then(function () { modal.hide(); });
            } else {
              modal.hide();
            }
          })
          .catch(function (error) {
            restaurar();
            mostrarErrorEliminar('No se pudo guardar en el dispositivo: ' +
              (error && error.message ? error.message : 'error de almacenamiento.'));
          });
      }

      if (!navigator.onLine) {
        eliminarOffline();
        return;
      }

      fetch(eliminarUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: actual.id })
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
            if (window.Swal) {
              Swal.fire({
                icon: 'success',
                title: data.msg || 'Registro eliminado',
                timer: 1300,
                showConfirmButton: false
              }).then(function () { window.location.reload(); });
            } else {
              window.location.reload();
            }
            return;
          }
          if ((resultado.status === 502 || resultado.status === 503 ||
               resultado.status === 504) && !data.msg) {
            eliminarOffline();
            return;
          }
          restaurar();
          mostrarErrorEliminar(data.msg || '');
        })
        .catch(function () {
          eliminarOffline();
        });
    }

    if (window.Swal) {
      Swal.fire({
        icon: 'warning',
        title: '¿Eliminar este registro?',
        html: 'Se eliminará definitivamente el registro del <strong>' +
          esc(fechaLarga(actual.fecha_iso)) + '</strong>.<br>' +
          'Esta acción no se puede deshacer.',
        showCancelButton: true,
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: '#b3261e'
      }).then(function (res) {
        if (res.isConfirmed) ejecutar();
      });
    } else if (window.confirm('¿Eliminar definitivamente este registro?')) {
      ejecutar();
    }
  }

  document.querySelectorAll('tr.hist-fila').forEach(function (tr) {
    tr.addEventListener('click', function (ev) {
      if (ev.target.closest('a')) return;
      abrir(parseInt(tr.dataset.idx, 10));
    });
    tr.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        abrir(parseInt(tr.dataset.idx, 10));
      }
    });
  });

  if (btnGuardar) btnGuardar.addEventListener('click', guardar);
  if (btnEliminar) btnEliminar.addEventListener('click', eliminar);
})();
