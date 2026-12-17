/* Alta y edición rápida de cuidadores de aves y responsables de necropsia. */
(function () {
  const PAGINA = document.querySelector('[data-catalogo-pagina="1"]');
  const API = (PAGINA && PAGINA.dataset.catalogoApi) || '/api/necropsias/catalogos/';
  const ORIGEN = (PAGINA && PAGINA.dataset.catalogoOrigen) || 'necropsias';

  const CAMPOS = {
    cuidador: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 },
      { id: 'galpon', label: 'Galpón (opcional)', tipo: 'number', min: 0 }
    ],
    responsable: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 },
      { id: 'cargo', label: 'Cargo (opcional)', tipo: 'text', max: 120, placeholder: 'Líder de producción' }
    ],
    quien_diligencia: [
      { id: 'nombre', label: 'Nombre completo', tipo: 'text', requerido: true, max: 150 }
    ],
    causa: [
      { id: 'nombre', label: 'Nombre de la causa', tipo: 'text', requerido: true, max: 120,
        placeholder: 'Ej: PERITONITIS' }
    ]
  };

  const TITULOS = {
    cuidador: 'cuidador de aves',
    responsable: ORIGEN === 'digestivo' ? 'responsable de evaluación' : 'responsable de necropsia',
    quien_diligencia: 'quién diligencia la evaluación',
    causa: 'causa de muerte'
  };

  function escapar(texto) {
    return String(texto).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
  }

  function htmlFormulario(tipo, valores) {
    return CAMPOS[tipo].map(function (c) {
      const valor = valores && valores[c.id] != null ? escapar(valores[c.id]) : '';
      const req = c.requerido ? ' required' : '';
      const min = c.min != null ? ' min="' + c.min + '"' : '';
      const max = c.max ? ' maxlength="' + c.max + '"' : '';
      const ph = c.placeholder ? ' placeholder="' + c.placeholder + '"' : '';
      return '<label style="display:block;text-align:left;font-size:.78rem;font-weight:600;margin:8px 0 3px">' +
        c.label + '</label>' +
        '<input id="cat-' + c.id + '" class="swal2-input" style="width:100%;margin:0" type="' +
        c.tipo + '" value="' + valor + '"' + req + min + max + ph + '>';
    }).join('');
  }

  function pedirDatos(tipo, titulo, valores) {
    return Swal.fire({
      title: titulo,
      html: '<div style="text-align:left">' + htmlFormulario(tipo, valores) + '</div>',
      width: 420,
      focusConfirm: false,
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#8a5a00',
      preConfirm: function () {
        const datos = {};
        for (const c of CAMPOS[tipo]) {
          const el = document.getElementById('cat-' + c.id);
          const v = (el.value || '').trim();
          if (c.requerido && !v) {
            Swal.showValidationMessage('Completa ' + c.label.toLowerCase() + '.');
            return false;
          }
          datos[c.id] = v || null;
        }
        return datos;
      }
    }).then(function (res) {
      return res.isConfirmed ? res.value : null;
    });
  }

  async function enviar(url, datos) {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(datos)
    });
    let d = {};
    try { d = await r.json(); } catch (e) { d = {}; }
    if (!r.ok || d.status !== 'ok') {
      throw new Error(d.msg || d.error || 'No se pudo guardar.');
    }
    return d;
  }

  function etiqueta(tipo, d) {
    if (tipo === 'cuidador') {
      return d.nombre + (d.galpon != null && d.galpon !== ''
        ? ' · galpón ' + d.galpon : '');
    }
    if (tipo === 'responsable') {
      return d.nombre + (d.cargo ? ' · ' + d.cargo : '');
    }
    return d.nombre;
  }

  function agregarOpcion(tipo, d) {
    const select = document.querySelector('select[data-catalogo="' + tipo + '"]');
    if (!select) return;
    const opt = document.createElement('option');
    opt.value = d.id;
    opt.textContent = etiqueta(tipo, d);
    opt.dataset.nombre = d.nombre || '';
    if (tipo === 'cuidador') {
      opt.dataset.detalle = d.galpon != null && d.galpon !== ''
        ? 'galpón ' + d.galpon : '';
    } else if (tipo === 'responsable') {
      opt.dataset.detalle = d.cargo || '';
    } else {
      opt.dataset.detalle = '';
    }
    select.appendChild(opt);
    select.value = String(d.id);
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }

  const enGestion = Boolean(PAGINA) || document.body.dataset.catalogoPagina === '1';

  document.addEventListener('click', async function (ev) {
    const nuevo = ev.target.closest('[data-catalogo-nuevo]');
    if (nuevo) {
      ev.preventDefault();
      const tipo = nuevo.dataset.catalogoNuevo;
      try {
        const datos = await pedirDatos(tipo, 'Nuevo ' + TITULOS[tipo], null);
        if (!datos) return;
        const d = await enviar(API + tipo, datos);
        if (enGestion) { location.reload(); return; }
        agregarOpcion(tipo, d.data);
        Swal.fire({
          toast: true, position: 'top-end', icon: 'success',
          title: 'Agregado', showConfirmButton: false, timer: 1600
        });
      } catch (err) {
        Swal.fire('No se pudo guardar', err.message, 'error');
      }
      return;
    }

    const editar = ev.target.closest('[data-catalogo-editar]');
    if (editar) {
      ev.preventDefault();
      const tipo = editar.dataset.catalogoEditar;
      const valores = {
        nombre: editar.dataset.nombre,
        galpon: editar.dataset.galpon,
        cargo: editar.dataset.cargo
      };
      try {
        const datos = await pedirDatos(tipo, 'Editar ' + TITULOS[tipo], valores);
        if (!datos) return;
        const res = await enviar(API + tipo + '/' + editar.dataset.id, datos);
        const n = res.data && (res.data.actualizados
          || res.data.lotes_actualizados) || 0;
        if (n > 0) {
          let detalle = ' registro(s) que usaban el nombre anterior.';
          if (tipo === 'responsable') detalle = ' lote(s) que usaban el nombre anterior.';
          if (tipo === 'quien_diligencia') detalle = ' evaluación(es) que usaban el nombre anterior.';
          await Swal.fire({
            icon: 'success',
            title: 'Registro actualizado',
            text: 'También se actualizaron ' + n + detalle,
            confirmButtonColor: '#8a5a00'
          });
        }
        location.reload();
      } catch (err) {
        Swal.fire('No se pudo actualizar', err.message, 'error');
      }
      return;
    }

    const estado = ev.target.closest('[data-catalogo-estado]');
    if (estado) {
      ev.preventDefault();
      const tipo = estado.dataset.catalogoEstado;
      const activo = estado.dataset.activo !== '1';
      try {
        await enviar(API + tipo + '/' + estado.dataset.id + '/estado', { activo: activo });
        location.reload();
      } catch (err) {
        Swal.fire('No se pudo cambiar', err.message, 'error');
      }
      return;
    }

    const eliminar = ev.target.closest('[data-catalogo-eliminar]');
    if (eliminar) {
      ev.preventDefault();
      const tipo = eliminar.dataset.catalogoEliminar;
      const nombre = eliminar.dataset.nombre || '';
      const res = await Swal.fire({
        icon: 'warning',
        title: '¿Eliminar el registro?',
        html: 'Se eliminará <b>' + nombre + '</b> del catálogo.<br><br>' +
              'Solo se permite si no está referenciado en necropsias o evaluaciones digestivas. ' +
              'Si está en uso, inactívalo para conservar el historial. ' +
              '<b>Esta acción no se puede deshacer.</b>',
        showCancelButton: true,
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: '#b02a37'
      });
      if (!res.isConfirmed) return;
      try {
        await enviar(API + tipo + '/' + eliminar.dataset.id + '/eliminar', {});
        location.reload();
      } catch (err) {
        Swal.fire('No se pudo eliminar', err.message, 'error');
      }
    }
  });
})();
