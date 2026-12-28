/* Administración interna de Quién diligencia y Técnico dentro de Serologías. */
(function () {
  'use strict';

  const modal = document.getElementById('serModalPersonas');
  if (!modal) return;

  const api = modal.dataset.urlPersonas || '/api/serologias/personas';
  const $ = function (selector, scope) { return (scope || modal).querySelector(selector); };
  const $$ = function (selector, scope) { return Array.from((scope || modal).querySelectorAll(selector)); };

  const TIPOS = {
    quien_diligencia: {
      etiqueta: 'Quién diligencia',
      singular: 'quién diligencia',
      placeholder: 'Nombre de quien diligencia'
    },
    responsable: {
      etiqueta: 'Técnico',
      singular: 'técnico',
      placeholder: 'Nombre del técnico'
    }
  };

  const estado = {
    tipo: 'quien_diligencia',
    personas: { quien_diligencia: [], responsable: [] },
    editando: null,
    abierto: false,
    cargando: false,
    guardando: false,
    opener: null
  };

  const formNuevo = document.getElementById('serPersonasNuevoForm');
  const inputNuevo = document.getElementById('serPersonaNuevoNombre');
  const btnNuevo = document.getElementById('serPersonaNuevoBtn');
  const labelNuevo = document.getElementById('serPersonaNuevoLabel');
  const listado = document.getElementById('serPersonasListado');
  const mensaje = document.getElementById('serPersonasMensaje');
  const resumen = document.getElementById('serPersonasResumen');
  const titulo = document.getElementById('serPersonasTitulo');

  function escapar(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normalizarTipo(tipo) {
    const clave = String(tipo || '').trim().toLowerCase();
    if (clave === 'responsable' || clave === 'responsables' || clave === 'tecnico' || clave === 'técnico') {
      return 'responsable';
    }
    return 'quien_diligencia';
  }

  function tipoDeSelect(select) {
    if (!select) return '';
    const nombre = String(select.name || '').trim();
    const catalogo = String(select.dataset ? select.dataset.catalogo || '' : '').trim();
    if (nombre === 'id_quien_diligencia' || catalogo === 'quien_diligencia') return 'quien_diligencia';
    if (nombre === 'id_tecnico' || catalogo === 'responsable' || catalogo === 'tecnico') return 'responsable';
    return '';
  }

  function mostrarMensaje(texto, tipo) {
    if (!mensaje) return;
    mensaje.textContent = texto || '';
    mensaje.className = 'ser-personas-msg' + (tipo ? ' is-' + tipo : '');
    if (!texto) mensaje.classList.remove('is-ok', 'is-error');
  }

  function limpiarMensaje() {
    mostrarMensaje('');
  }

  function itemsTipo(tipo) {
    return (estado.personas && estado.personas[tipo]) || [];
  }

  function actualizarCabecera() {
    const def = TIPOS[estado.tipo] || TIPOS.quien_diligencia;
    if (titulo) titulo.textContent = 'Administrar ' + def.etiqueta.toLowerCase();
    if (labelNuevo) labelNuevo.textContent = 'Agregar ' + def.singular;
    if (inputNuevo) inputNuevo.placeholder = def.placeholder;
    $$('.ser-personas-tab').forEach(function (tab) {
      const activo = tab.dataset.personaTab === estado.tipo;
      tab.classList.toggle('is-active', activo);
      tab.setAttribute('aria-selected', activo ? 'true' : 'false');
    });
  }

  function renderLista() {
    if (!listado) return;
    const items = itemsTipo(estado.tipo);
    if (resumen) {
      const activos = items.filter(function (item) { return item.activo; }).length;
      const inactivos = items.length - activos;
      resumen.textContent = items.length
        ? items.length + ' registro(s) · ' + activos + ' activo(s)' +
          (inactivos ? ' · ' + inactivos + ' inactivo(s)' : '')
        : 'Sin registros en este catálogo.';
    }
    if (estado.cargando) {
      listado.innerHTML = '<div class="ser-personas-vacio">Cargando…</div>';
      return;
    }
    if (!items.length) {
      listado.innerHTML = '<div class="ser-personas-vacio">Aún no hay nombres en ' +
        escapar((TIPOS[estado.tipo] || {}).etiqueta || '') + '. Agrega el primero arriba.</div>';
      return;
    }
    listado.innerHTML = items.map(function (item) {
      const id = String(item.id);
      const nombre = String(item.nombre || '');
      const cargo = estado.tipo === 'responsable' ? String(item.cargo || '') : '';
      if (String(estado.editando) === id) {
        return '<div class="ser-persona-row is-editing" data-id="' + escapar(id) + '" role="listitem">' +
          '<div class="ser-persona-row-main">' +
            '<input type="text" class="form-control form-control-sm ser-persona-edit-input" maxlength="150" ' +
              'value="' + escapar(nombre) + '" aria-label="Editar nombre de ' + escapar(nombre) + '">' +
          '</div>' +
          '<div class="ser-persona-row-actions">' +
            '<button type="button" class="ser-btn ser-btn-primary ser-btn-xs js-persona-guardar-edicion">' +
              '<i class="bx bx-check" aria-hidden="true"></i> Guardar</button>' +
            '<button type="button" class="ser-btn ser-btn-ghost ser-btn-xs js-persona-cancelar-edicion">Cancelar</button>' +
          '</div>' +
        '</div>';
      }
      return '<div class="ser-persona-row' + (item.activo ? '' : ' is-inactivo') + '" data-id="' + escapar(id) + '" role="listitem">' +
        '<div class="ser-persona-row-main">' +
          '<span class="ser-persona-nombre">' + escapar(nombre) + '</span>' +
          (cargo ? '<span class="ser-persona-cargo">' + escapar(cargo) + '</span>' : '') +
          '<span class="ser-persona-badge ' + (item.activo ? 'is-activo' : 'is-inactivo') + '">' +
            (item.activo ? 'Activo' : 'Inactivo') + '</span>' +
        '</div>' +
        '<div class="ser-persona-row-actions">' +
          '<button type="button" class="ser-btn ser-btn-ghost ser-btn-xs js-persona-editar" data-id="' + escapar(id) + '">' +
            '<i class="bx bx-pencil" aria-hidden="true"></i> Editar</button>' +
          '<button type="button" class="ser-btn ' + (item.activo ? 'ser-btn-danger-ghost' : 'ser-btn-ghost') + ' ser-btn-xs js-persona-estado" ' +
            'data-id="' + escapar(id) + '" data-activo="' + (item.activo ? '1' : '0') + '">' +
            (item.activo ? 'Desactivar' : 'Activar') + '</button>' +
        '</div>' +
      '</div>';
    }).join('');
  }

  async function peticionJson(url, opciones) {
    const respuesta = await fetch(url, Object.assign({
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-Requested-With': 'XMLHttpRequest'
      }
    }, opciones || {}));
    let data = {};
    try { data = await respuesta.json(); } catch (error) { data = {}; }
    if (!respuesta.ok || data.status !== 'ok') {
      let detalle = data.msg || data.error || 'No se pudo guardar el registro.';
      if (data.errores && typeof data.errores === 'object') {
        const extras = Object.values(data.errores).filter(Boolean);
        if (extras.length && extras[0] !== detalle) detalle = extras.join(' ');
      }
      const error = new Error(detalle);
      error.status = respuesta.status;
      throw error;
    }
    return data;
  }

  async function cargarPersonas() {
    estado.cargando = true;
    renderLista();
    try {
      const respuesta = await fetch(api, {
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        throw new Error(data.msg || 'No se pudieron cargar los catálogos.');
      }
      const personas = data.personas || {};
      estado.personas = {
        quien_diligencia: Array.isArray(personas.quien_diligencia) ? personas.quien_diligencia : [],
        responsable: Array.isArray(personas.responsable) ? personas.responsable : []
      };
    } catch (error) {
      mostrarMensaje(error.message || 'No se pudieron cargar los catálogos.', 'error');
    } finally {
      estado.cargando = false;
      renderLista();
    }
  }

  function sincronizarSelectores(tipoDestino, nuevoId) {
    document.querySelectorAll('select').forEach(function (select) {
      const campo = tipoDeSelect(select);
      if (!campo) return;
      const actual = (nuevoId && campo === tipoDestino)
        ? String(nuevoId)
        : String(select.value || '');
      const items = itemsTipo(campo);
      select.innerHTML = '';
      select.add(new Option('Sin asignar', ''));
      items.forEach(function (item) {
        const valor = String(item.id);
        if (!item.activo && valor !== actual) return;
        const texto = String(item.nombre || '') +
          (item.cargo ? ' · ' + item.cargo : '') +
          (!item.activo ? ' (inactivo)' : '');
        const option = new Option(texto, valor, false, valor === actual);
        option.dataset.nombre = String(item.nombre || '');
        option.dataset.detalle = String(item.cargo || '');
        select.add(option);
      });
      const existe = Array.from(select.options).some(function (option) {
        return option.value === actual;
      });
      select.value = existe ? actual : '';
      select.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }

  async function guardarNueva() {
    if (estado.guardando) return;
    const nombre = (inputNuevo.value || '').trim();
    if (!nombre) {
      mostrarMensaje('Escribe el nombre antes de agregar.', 'error');
      inputNuevo.focus();
      return;
    }
    if (nombre.length > 150) {
      mostrarMensaje('El nombre no puede superar 150 caracteres.', 'error');
      inputNuevo.focus();
      return;
    }
    estado.guardando = true;
    if (btnNuevo) btnNuevo.disabled = true;
    limpiarMensaje();
    try {
      const data = await peticionJson(api + '/' + estado.tipo, {
        method: 'POST',
        body: JSON.stringify({ nombre: nombre })
      });
      inputNuevo.value = '';
      await cargarPersonas();
      const creadoId = data.data && data.data.id ? data.data.id : null;
      sincronizarSelectores(estado.tipo, creadoId);
      const etiqueta = (TIPOS[estado.tipo] || {}).singular || 'registro';
      mostrarMensaje('“' + nombre + '” se agregó como ' + etiqueta + ' y quedó disponible en los selectores.', 'ok');
    } catch (error) {
      mostrarMensaje(error.message || 'No se pudo agregar el registro.', 'error');
    } finally {
      estado.guardando = false;
      if (btnNuevo) btnNuevo.disabled = false;
    }
  }

  async function guardarEdicion(id) {
    if (estado.guardando) return;
    const fila = listado ? listado.querySelector('.ser-persona-row[data-id="' + String(id) + '"]') : null;
    const input = fila ? fila.querySelector('.ser-persona-edit-input') : null;
    const nombre = input ? String(input.value || '').trim() : '';
    if (!nombre) {
      mostrarMensaje('El nombre es obligatorio.', 'error');
      if (input) input.focus();
      return;
    }
    if (nombre.length > 150) {
      mostrarMensaje('El nombre no puede superar 150 caracteres.', 'error');
      if (input) input.focus();
      return;
    }
    estado.guardando = true;
    limpiarMensaje();
    try {
      await peticionJson(api + '/' + estado.tipo + '/' + encodeURIComponent(String(id)), {
        method: 'POST',
        body: JSON.stringify({ nombre: nombre })
      });
      estado.editando = null;
      await cargarPersonas();
      sincronizarSelectores(estado.tipo, null);
      mostrarMensaje('Nombre actualizado correctamente en el catálogo y en los selectores.', 'ok');
    } catch (error) {
      mostrarMensaje(error.message || 'No se pudo actualizar el registro.', 'error');
    } finally {
      estado.guardando = false;
    }
  }

  async function cambiarEstado(id, activoActual) {
    if (estado.guardando) return;
    estado.guardando = true;
    limpiarMensaje();
    try {
      const data = await peticionJson(
        api + '/' + estado.tipo + '/' + encodeURIComponent(String(id)) + '/estado',
        {
          method: 'POST',
          body: JSON.stringify({ activo: !activoActual })
        }
      );
      await cargarPersonas();
      sincronizarSelectores(estado.tipo, null);
      const activo = data.data ? Boolean(data.data.activo) : !activoActual;
      mostrarMensaje(activo ? 'Registro activado correctamente.' : 'Registro desactivado; se conserva en el historial y se actualizaron los selectores.', 'ok');
    } catch (error) {
      mostrarMensaje(error.message || 'No se pudo cambiar el estado.', 'error');
    } finally {
      estado.guardando = false;
    }
  }

  function enfocarEdicion() {
    if (!listado) return;
    const input = listado.querySelector('.ser-persona-edit-input');
    if (input) {
      input.focus();
      try { input.select(); } catch (error) { /* selección no disponible */ }
    }
  }

  function abrir(tipo, opener) {
    estado.tipo = normalizarTipo(tipo);
    estado.opener = opener || document.activeElement;
    estado.editando = null;
    estado.abierto = true;
    limpiarMensaje();
    actualizarCabecera();
    renderLista();
    modal.hidden = false;
    document.body.classList.add('ser-personas-abierto');
    const dialogo = $('.ser-personas-dialog');
    if (dialogo) {
      try { dialogo.focus({ preventScroll: true }); } catch (error) { dialogo.focus(); }
    }
    cargarPersonas();
  }

  function cerrar() {
    if (!estado.abierto) return;
    estado.abierto = false;
    estado.editando = null;
    estado.guardando = false;
    modal.hidden = true;
    document.body.classList.remove('ser-personas-abierto');
    limpiarMensaje();
    const opener = estado.opener;
    estado.opener = null;
    if (opener && typeof opener.focus === 'function' && document.body.contains(opener)) {
      try { opener.focus({ preventScroll: true }); } catch (error) { opener.focus(); }
    }
  }

  function enfocables() {
    return $$('button,input,select,textarea,[tabindex]:not([tabindex="-1"])', modal)
      .filter(function (el) {
        return !el.disabled && !el.hidden && el.offsetParent !== null;
      });
  }

  document.addEventListener('click', function (evento) {
    const boton = evento.target.closest ? evento.target.closest('.js-ser-admin-personas') : null;
    if (!boton) return;
    evento.preventDefault();
    evento.stopPropagation();
    abrir(boton.dataset.tipo || 'quien_diligencia', boton);
  }, true);

  modal.addEventListener('click', function (evento) {
    evento.stopPropagation();
    if (evento.target === modal) {
      cerrar();
      return;
    }
    const cerrarBtn = evento.target.closest('.js-personas-cerrar');
    if (cerrarBtn) {
      cerrar();
      return;
    }
    const tab = evento.target.closest('[data-persona-tab]');
    if (tab) {
      estado.tipo = normalizarTipo(tab.dataset.personaTab);
      estado.editando = null;
      limpiarMensaje();
      actualizarCabecera();
      renderLista();
      return;
    }
    const editarBtn = evento.target.closest('.js-persona-editar');
    if (editarBtn) {
      estado.editando = String(editarBtn.dataset.id || '');
      limpiarMensaje();
      renderLista();
      enfocarEdicion();
      return;
    }
    const guardarBtn = evento.target.closest('.js-persona-guardar-edicion');
    if (guardarBtn) {
      const fila = guardarBtn.closest('.ser-persona-row');
      if (fila) guardarEdicion(fila.dataset.id);
      return;
    }
    const cancelarBtn = evento.target.closest('.js-persona-cancelar-edicion');
    if (cancelarBtn) {
      estado.editando = null;
      renderLista();
      return;
    }
    const estadoBtn = evento.target.closest('.js-persona-estado');
    if (estadoBtn) {
      cambiarEstado(estadoBtn.dataset.id, estadoBtn.dataset.activo === '1');
    }
  });

  modal.addEventListener('keydown', function (evento) {
    evento.stopPropagation();
    const inputEdit = evento.target.closest ? evento.target.closest('.ser-persona-edit-input') : null;
    if (inputEdit && evento.key === 'Enter') {
      evento.preventDefault();
      const fila = inputEdit.closest('.ser-persona-row');
      if (fila) guardarEdicion(fila.dataset.id);
      return;
    }
    if (inputEdit && evento.key === 'Escape') {
      evento.preventDefault();
      estado.editando = null;
      renderLista();
      return;
    }
    if (evento.key === 'Escape') {
      evento.preventDefault();
      cerrar();
      return;
    }
    if (evento.key === 'Tab') {
      const lista = enfocables();
      if (!lista.length) return;
      const primero = lista[0];
      const ultimo = lista[lista.length - 1];
      if (evento.shiftKey && document.activeElement === primero) {
        evento.preventDefault();
        ultimo.focus();
      } else if (!evento.shiftKey && document.activeElement === ultimo) {
        evento.preventDefault();
        primero.focus();
      }
    }
  });

  if (formNuevo) {
    formNuevo.addEventListener('submit', function (evento) {
      evento.preventDefault();
      evento.stopPropagation();
      guardarNueva();
    });
  }
  if (inputNuevo) {
    inputNuevo.addEventListener('input', function () { limpiarMensaje(); });
  }
  // Si los selectores cambian por acciones externas (por ejemplo, modal inline),
  // los listeners existentes del formulario siguen funcionando tras el dispatch.
})();
