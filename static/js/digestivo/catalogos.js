/* Selectores de catalogo y alta rapida para evaluacion digestiva. */
(function () {
  'use strict';

  const API = '/api/digestivo/catalogos/';

  const CAMPOS = {
    cuidador: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 },
      { id: 'galpon', label: 'Galpón (opcional)', tipo: 'number', min: 0 },
    ],
    responsable: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 },
      {
        id: 'cargo', label: 'Cargo (opcional)', tipo: 'text', max: 120,
        placeholder: 'Líder de producción',
      },
    ],
    quien_diligencia: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 },
    ],
  };

  const TITULOS = {
    cuidador: 'Nuevo cuidador de aves',
    responsable: 'Nuevo responsable de evaluación',
    quien_diligencia: 'Nueva opción de quién diligencia',
  };

  const TITULOS_EDICION = {
    cuidador: 'Editar cuidador de aves',
    responsable: 'Editar responsable de evaluación',
    quien_diligencia: 'Editar quién diligencia la evaluación',
  };

  const TITULOS_ELECCION = {
    cuidador: 'Elegir cuidador de aves',
    responsable: 'Elegir responsable de evaluación',
    quien_diligencia: 'Elegir quién diligencia la evaluación',
  };

  const NOMBRES_CATALOGO = {
    cuidador: 'cuidadores de aves',
    responsable: 'responsables de evaluación',
    quien_diligencia: 'opciones de quién diligencia',
  };

  function escapar(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;').replace(/"/g, '&quot;')
      .replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function obtenerSelect(boton, tipo) {
    const destino = boton.dataset.catalogoDestino || '';
    return document.getElementById(destino)
      || document.querySelector('select[data-catalogo-digestivo="' + tipo + '"]');
  }

  function iniciar() {
    document.querySelectorAll('select[data-catalogo-digestivo]').forEach(crear);
  }

  function crear(select) {
    if (select.dataset.csListo === '1') return;
    select.dataset.csListo = '1';

    const contenedor = select.closest('.dg-catalogo-acciones') || select.parentElement;
    if (!contenedor) return;

    const tipo = select.dataset.catalogoDigestivo;
    select.classList.add('cs-native');

    const caja = document.createElement('div');
    caja.className = 'cs';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'cs-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.innerHTML = '<span class="cs-valor"></span><i class="fas fa-chevron-down"></i>';

    const pop = document.createElement('div');
    pop.className = 'cs-pop';
    pop.hidden = true;
    pop.innerHTML =
      '<div class="cs-buscar"><i class="fas fa-search"></i>' +
      '<input type="search" placeholder="Buscar…" aria-label="Buscar"></div>' +
      '<div class="cs-lista" role="listbox"></div>' +
      '<div class="cs-vacio" hidden>Sin coincidencias.</div>';

    caja.appendChild(trigger);
    caja.appendChild(pop);
    contenedor.insertBefore(caja, select);
    contenedor.appendChild(select);

    const valorEl = trigger.querySelector('.cs-valor');
    const input = pop.querySelector('.cs-buscar input');
    const lista = pop.querySelector('.cs-lista');
    const vacio = pop.querySelector('.cs-vacio');
    let abierto = false;
    let termino = '';

    function opciones() {
      return Array.from(select.options).map(function (o) {
        return {
          valor: o.value,
          nombre: o.dataset.nombre || o.textContent.trim(),
          detalle: o.dataset.detalle || '',
        };
      }).filter(function (o) { return o.valor; });
    }

    function pintarValor() {
      const op = select.options[select.selectedIndex];
      if (!select.value || !op) {
        valorEl.textContent = 'Seleccione una opción';
        valorEl.className = 'cs-valor cs-placeholder';
        return;
      }
      valorEl.className = 'cs-valor';
      valorEl.innerHTML = '';
      const nombre = document.createElement('span');
      nombre.textContent = op.dataset.nombre || op.textContent.trim();
      valorEl.appendChild(nombre);
      if (op.dataset.detalle) {
        const chip = document.createElement('span');
        chip.className = 'cs-chip ' + (tipo === 'cuidador' ? 'cs-galpon' : 'cs-cargo');
        chip.textContent = op.dataset.detalle;
        valorEl.appendChild(chip);
      }
    }

    function pintarLista() {
      const t = termino.trim().toLowerCase();
      const items = opciones().filter(function (o) {
        if (!t) return true;
        return (o.nombre + ' ' + o.detalle).toLowerCase().indexOf(t) !== -1;
      });

      lista.innerHTML = '';
      items.forEach(function (o) {
        const fila = document.createElement('button');
        fila.type = 'button';
        fila.className = 'cs-item' + (o.valor === select.value ? ' on' : '');
        fila.setAttribute('role', 'option');
        fila.dataset.valor = o.valor;

        const nombre = document.createElement('span');
        nombre.className = 'cs-nombre';
        nombre.textContent = o.nombre;
        fila.appendChild(nombre);

        if (o.detalle) {
          const chip = document.createElement('span');
          chip.className = 'cs-chip ' + (tipo === 'cuidador' ? 'cs-galpon' : 'cs-cargo');
          chip.textContent = o.detalle;
          fila.appendChild(chip);
        }

        fila.addEventListener('click', function () {
          select.value = o.valor;
          select.dispatchEvent(new Event('change', { bubbles: true }));
          pintarValor();
          cerrar(true);
        });
        lista.appendChild(fila);
      });
      vacio.hidden = items.length > 0;
    }

    function posicionar() {
      const r = trigger.getBoundingClientRect();
      const ancho = Math.max(r.width, 280);
      let left = Math.min(r.left, window.innerWidth - ancho - 12);
      left = Math.max(12, left);
      const top = Math.min(r.bottom + 6, window.innerHeight - 160);
      pop.style.width = ancho + 'px';
      pop.style.left = left + 'px';
      pop.style.top = top + 'px';
      pop.style.maxHeight = Math.max(220, window.innerHeight - top - 12) + 'px';
    }

    function abrir() {
      if (abierto || select.disabled) return;
      abierto = true;
      pop.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      input.value = '';
      termino = '';
      pintarLista();
      posicionar();
      setTimeout(function () { input.focus(); }, 30);
    }

    function cerrar(devolverFoco) {
      if (!abierto) return;
      abierto = false;
      pop.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      if (devolverFoco) trigger.focus();
    }

    trigger.addEventListener('click', function (e) {
      e.stopPropagation();
      if (abierto) cerrar(); else abrir();
    });
    input.addEventListener('input', function () {
      termino = input.value;
      pintarLista();
    });
    document.addEventListener('click', function (e) {
      if (abierto && !caja.contains(e.target)) cerrar();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && abierto) cerrar(true);
    });
    window.addEventListener('resize', function () { if (abierto) posicionar(); });
    window.addEventListener('scroll', function () { if (abierto) posicionar(); }, true);

    // Cambios externos (nuevo registro desde +, edicion, borrador).
    select.addEventListener('change', function () {
      pintarValor();
      trigger.disabled = select.disabled;
    });

    pintarValor();
  }

  function htmlFormulario(tipo, valores) {
    return CAMPOS[tipo].map(function (c) {
      const req = c.requerido ? ' required' : '';
      const min = c.min != null ? ' min="' + c.min + '"' : '';
      const max = c.max ? ' maxlength="' + c.max + '"' : '';
      const ph = c.placeholder ? ' placeholder="' + c.placeholder + '"' : '';
      const valor = valores && valores[c.id] != null ? escapar(valores[c.id]) : '';
      return '<label style="display:block;text-align:left;font-size:.78rem;font-weight:600;margin:8px 0 3px">' +
        c.label + '</label>' +
        '<input id="dg-cat-' + c.id + '" class="swal2-input" style="width:100%;margin:0" type="' +
        c.tipo + '" value="' + valor + '"' + req + min + max + ph + '>';
    }).join('');
  }

  async function pedirDatos(tipo, titulo, valores) {
    const tituloFinal = titulo || TITULOS[tipo];
    if (!window.Swal) {
      const nombre = window.prompt(tituloFinal,
        valores && valores.nombre ? valores.nombre : '');
      if (nombre === null) return null;
      const limpio = nombre.trim();
      if (!limpio) {
        window.alert('El nombre es obligatorio.');
        return null;
      }
      const datos = { nombre: limpio };
      if (tipo === 'cuidador') {
        const galpon = window.prompt('Galpón (opcional)',
          valores && valores.galpon != null ? valores.galpon : '');
        if (galpon === null) return null;
        datos.galpon = galpon.trim() || null;
      }
      if (tipo === 'responsable') {
        const cargo = window.prompt('Cargo (opcional)',
          valores && valores.cargo ? valores.cargo : '');
        if (cargo === null) return null;
        datos.cargo = cargo.trim() || null;
      }
      return datos;
    }
    const res = await Swal.fire({
      title: tituloFinal,
      html: '<div style="text-align:left">' + htmlFormulario(tipo, valores) + '</div>',
      width: 420,
      focusConfirm: false,
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#2c3e50',
      preConfirm: function () {
        const datos = {};
        for (const c of CAMPOS[tipo]) {
          const el = document.getElementById('dg-cat-' + c.id);
          const v = (el && el.value || '').trim();
          if (c.requerido && !v) {
            Swal.showValidationMessage('Completa ' + c.label.toLowerCase() + '.');
            return false;
          }
          datos[c.id] = v || null;
        }
        return datos;
      },
    });
    return res.isConfirmed ? res.value : null;
  }

  async function enviar(tipo, datos, id) {
    const url = API + encodeURIComponent(tipo)
      + (id != null ? '/' + encodeURIComponent(id) : '');
    const respuesta = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(datos),
    });
    let cuerpo = {};
    try { cuerpo = await respuesta.json(); } catch (e) { cuerpo = {}; }
    if (!respuesta.ok || cuerpo.status !== 'ok') {
      throw new Error(cuerpo.msg || cuerpo.error ||
        (id != null ? 'No se pudo actualizar.' : 'No se pudo guardar.'));
    }
    return cuerpo.data;
  }

  function etiqueta(tipo, datos) {
    if (tipo === 'cuidador') {
      return datos.nombre + (datos.galpon != null && datos.galpon !== ''
        ? ' · galpón ' + datos.galpon : '');
    }
    if (tipo === 'responsable') {
      return datos.nombre + (datos.cargo ? ' · ' + datos.cargo : '');
    }
    return datos.nombre;
  }

  function aplicarDatosOpcion(opt, tipo, datos) {
    opt.textContent = etiqueta(tipo, datos);
    opt.dataset.nombre = datos.nombre || '';
    opt.dataset.detalle = datos.detalle != null ? datos.detalle : '';
    if (tipo === 'cuidador') {
      opt.dataset.galpon = datos.galpon != null && datos.galpon !== ''
        ? String(datos.galpon) : '';
    }
    if (tipo === 'responsable') {
      opt.dataset.cargo = datos.cargo || '';
    }
  }

  function agregarOpcion(boton, tipo, datos) {
    const select = obtenerSelect(boton, tipo);
    if (!select) return;
    const opt = document.createElement('option');
    opt.value = String(datos.id);
    aplicarDatosOpcion(opt, tipo, datos);
    select.appendChild(opt);
    select.value = String(datos.id);
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function actualizarOpcion(select, tipo, id, datos) {
    if (!select) return;
    const opt = Array.from(select.options).find(function (o) {
      return o.value === String(id);
    });
    if (!opt) return;
    aplicarDatosOpcion(opt, tipo, datos);
    select.value = String(id);
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function valoresOpcion(tipo, opt) {
    return {
      nombre: opt.dataset.nombre || opt.textContent.trim(),
      galpon: tipo === 'cuidador' ? (opt.dataset.galpon || '') : '',
      cargo: tipo === 'responsable' ? (opt.dataset.cargo || '') : '',
    };
  }

  async function elegirRegistro(tipo, select) {
    const opciones = Array.from(select.options).filter(function (o) {
      return o.value;
    });
    if (select.value && opciones.some(function (o) { return o.value === select.value; })) {
      return select.value;
    }
    if (!opciones.length) {
      const mensaje = 'No hay ' + NOMBRES_CATALOGO[tipo] +
        ' para editar. Usa el botón + para agregar uno.';
      if (window.Swal) await Swal.fire('Sin registros', mensaje, 'info');
      else window.alert(mensaje);
      return null;
    }
    if (!window.Swal) {
      const ids = opciones.map(function (o) { return o.value; }).join(', ');
      const elegido = window.prompt(
        'ID del registro a editar (' + ids + '):', opciones[0].value);
      if (!elegido) return null;
      const limpio = elegido.trim();
      return opciones.some(function (o) { return o.value === limpio; })
        ? limpio : null;
    }
    const html = '<label style="display:block;text-align:left;font-size:.78rem;font-weight:600;margin:0 0 4px">' +
      'Selecciona el registro a editar</label>' +
      '<select id="dg-cat-elegir" class="swal2-select" style="display:block;width:100%;margin:0">' +
      opciones.map(function (o) {
        const nombre = o.dataset.nombre || o.textContent.trim();
        const detalle = o.dataset.detalle ? ' · ' + o.dataset.detalle : '';
        return '<option value="' + escapar(o.value) + '">' +
          escapar(nombre + detalle) + '</option>';
      }).join('') + '</select>';
    const res = await Swal.fire({
      title: TITULOS_ELECCION[tipo] || 'Elegir registro',
      html: html,
      width: 420,
      focusConfirm: false,
      showCancelButton: true,
      confirmButtonText: 'Editar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#2c3e50',
      preConfirm: function () {
        const el = document.getElementById('dg-cat-elegir');
        if (!el || !el.value) {
          Swal.showValidationMessage('Selecciona un registro.');
          return false;
        }
        return el.value;
      },
    });
    return res.isConfirmed ? res.value : null;
  }

  document.addEventListener('click', async function (ev) {
    const nuevo = ev.target.closest('[data-catalogo-digestivo-nuevo]');
    if (nuevo) {
      ev.preventDefault();
      const tipo = nuevo.dataset.catalogoDigestivoNuevo;
      if (!CAMPOS[tipo]) return;
      try {
        const datos = await pedirDatos(tipo);
        if (!datos) return;
        const creado = await enviar(tipo, datos);
        agregarOpcion(nuevo, tipo, creado || {});
        if (window.Swal) {
          Swal.fire({
            toast: true, position: 'top-end', icon: 'success',
            title: 'Agregado', showConfirmButton: false, timer: 1600,
          });
        }
      } catch (error) {
        if (window.Swal) {
          Swal.fire('No se pudo guardar', error.message || 'Error al guardar.', 'error');
        } else {
          window.alert(error.message || 'Error al guardar.');
        }
      }
      return;
    }

    const editar = ev.target.closest('[data-catalogo-digestivo-editar]');
    if (!editar) return;
    ev.preventDefault();
    const tipo = editar.dataset.catalogoDigestivoEditar;
    if (!CAMPOS[tipo]) return;
    const select = obtenerSelect(editar, tipo);
    if (!select) return;
    try {
      const id = await elegirRegistro(tipo, select);
      if (!id) return;
      const opt = Array.from(select.options).find(function (o) {
        return o.value === String(id);
      });
      if (!opt) return;
      const datos = await pedirDatos(
        tipo, TITULOS_EDICION[tipo], valoresOpcion(tipo, opt));
      if (!datos) return;
      const actualizado = await enviar(tipo, datos, id);
      actualizarOpcion(select, tipo, id, actualizado || datos);
      if (window.Swal) {
        Swal.fire({
          toast: true, position: 'top-end', icon: 'success',
          title: 'Actualizado', showConfirmButton: false, timer: 1600,
        });
      }
    } catch (error) {
      if (window.Swal) {
        Swal.fire('No se pudo actualizar', error.message || 'Error al actualizar.', 'error');
      } else {
        window.alert(error.message || 'Error al actualizar.');
      }
    }
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
