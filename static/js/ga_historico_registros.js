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
  var staticUrl = modalEl.dataset.staticUrl || '/static/';

  var cuerpo = document.getElementById('modalRegCuerpo');
  var cabecera = document.getElementById('modalRegCabecera');
  var subtitulo = document.getElementById('modalRegSubtitulo');
  var btnGuardar = document.getElementById('modalRegGuardar');

  // El modal debe vivir directo en <body>: si queda dentro de un contenedor
  // con contexto de apilamiento, el backdrop desenfocado lo tapa.
  if (modalEl.parentElement !== document.body) {
    document.body.appendChild(modalEl);
  }

  var modal = new bootstrap.Modal(modalEl);
  var actual = null;

  var CAMPOS = {};
  CONFIG.campos.forEach(function (c) { CAMPOS[c.col] = c; });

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
    var paso = campo.tipo === 'entero' ? '1' : '0.01';
    var modo = campo.tipo === 'entero' ? 'numeric' : 'decimal';
    return '<input type="number" step="' + paso + '" inputmode="' + modo + '" min="0"' +
      ' class="reg-input" data-campo="' + esc(campo.col) + '"' +
      ' value="' + esc(texto) + '"' + req + '>';
  }

  function firmaHtml(fila) {
    var enlace = capturaUrl
      ? ' <a class="reg-link-firma" href="' + esc(capturaUrl + '?fecha=' +
          encodeURIComponent(fila.fecha_iso || '')) + '"><i class="bx bx-edit"></i> Cambiar firma</a>'
      : '';
    if (fila.firma_url) {
      return '<a href="' + esc(staticUrl + fila.firma_url) + '" target="_blank" rel="noopener">' +
        '<img class="reg-firma" src="' + esc(staticUrl + fila.firma_url) + '" alt="Firma"></a>' + enlace;
    }
    if (fila.firma_texto === 'No disponible') {
      return '<span class="hist-firma-nodisponible"><i class="bx bx-error-circle"></i> Firma no disponible</span>' + enlace;
    }
    if (fila.firma_texto === 'AppSheet') {
      return '<span class="hist-firma-appsheet"><i class="bx bx-cloud"></i> En AppSheet</span>' + enlace;
    }
    return '<span class="hist-vacio">&mdash;</span>' + enlace;
  }

  function pintar(fila) {
    actual = fila;

    var esComponente = {};
    (CONFIG.componentes || []).forEach(function (c) { esComponente[c.titulo] = true; });
    var componentesMostrados = 0;

    var html = '<table class="reg-tabla"><tbody>';
    CONFIG.grupos.forEach(function (grupo) {
      if (!grupo.cols.length) return;
      if (esComponente[grupo.titulo]) {
        var conDatos = grupo.cols.some(function (col) {
          var v = fila.valores ? fila.valores[col] : null;
          return v !== null && v !== undefined && v !== '';
        });
        if (!conDatos) return;
        componentesMostrados += 1;
      }
      html += '<tr class="reg-grupo"><th colspan="2">' + esc(grupo.titulo) + '</th></tr>';
      grupo.cols.forEach(function (col) {
        var campo = CAMPOS[col];
        if (!campo) return;
        var valor = fila.valores ? fila.valores[col] : null;
        html += '<tr><th scope="row">' + esc(campo.etiqueta) +
          (campo.requerido ? ' <b>*</b>' : '') + '</th><td>' +
          inputPara(campo, valor) + '</td></tr>';
      });
    });

    if (CONFIG.calculos.length) {
      html += '<tr class="reg-grupo"><th colspan="2">Calculados</th></tr>';
      CONFIG.calculos.forEach(function (calc) {
        var texto = fila[calc.col + '_txt'];
        html += '<tr><th scope="row">' + esc(calc.etiqueta) + '</th><td class="reg-calc">' +
          esc(texto === undefined || texto === null ? '\u2014' : texto) + '</td></tr>';
      });
    }

    if ((CONFIG.componentes || []).length && !componentesMostrados) {
      html += '<tr><td colspan="2" class="reg-sin-componentes">' +
        'No se reportaron componentes en este análisis.</td></tr>';
    }

    html += '<tr class="reg-grupo"><th colspan="2">Observación y firma</th></tr>';
    html += '<tr><th scope="row">Observación</th><td>' +
      '<textarea class="reg-input reg-textarea" id="regObservacion" rows="2">' +
      esc(fila.observacion || '') + '</textarea></td></tr>';
    html += '<tr><th scope="row">Firma</th><td>' + firmaHtml(fila) + '</td></tr>';
    if (!fila.firma_ruta) {
      html += '<tr><td colspan="2" class="reg-sin-firma">' +
        'Este registro no tiene firma guardada. Usa "Cambiar firma / observación" ' +
        'para agregarla y guardar.</td></tr>';
    }
    html += '</tbody></table>';

    cuerpo.innerHTML = html;
    cabecera.innerHTML =
      '<span><i class="bx bx-calendar"></i> Registro del <strong>' +
      esc(fechaLarga(fila.fecha_iso)) + '</strong></span>';
    subtitulo.textContent = 'Revisa o edita los datos y guarda los cambios.';
    btnGuardar.disabled = !fila.firma_ruta;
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
    fetch(guardarUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(datos)
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data.status !== 'ok') {
          if (window.Swal) Swal.fire('No se pudo guardar', data.msg || '', 'error');
          return;
        }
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
      })
      .catch(function () {
        if (window.Swal) Swal.fire('Error', 'No hay conexión con el servidor.', 'error');
      })
      .finally(function () { btnGuardar.disabled = false; });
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
})();
