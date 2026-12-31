// Selector de lote propio: submenús por abreviatura (69, 70...), cerrados al abrir.
// Mantiene el <select> original como fuente del valor para que el formulario siga funcionando.
document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('select[data-lote-picker]').forEach(function (select) {
    crearPicker(select);
  });

  window.inicializarLotePicker = crearPicker;

  function crearPicker(select) {
    if (select.dataset.lpListo === '1') return;
    select.dataset.lpListo = '1';

    const contenedor = select.closest('.lote-picker') || select.parentElement;
    if (!contenedor) return;
    contenedor.classList.add('lp');
    const mostrarIndicador = select.dataset.loteIndicador === '1';
    const placeholderMultiple = select.dataset.lotePlaceholder || 'Todos los lotes';
    const mostrarOpcionTodos = select.dataset.loteOpcionTodos !== '0';
    const accionesSerologias = select.dataset.loteAcciones === 'serologias';

    // Modo múltiple: clic en un lote lo marca/desmarca sin cerrar el panel.
    const multiple = select.multiple || select.dataset.loteMultiple === '1';

    function leerOpciones() {
      const lista = [];
      Array.from(select.options).forEach(function (opt) {
        if (!opt.value) return;
        lista.push({
          valor: opt.value,
          etiqueta: opt.dataset.etiqueta || opt.value,
          estado: opt.dataset.estado || 'ACTIVO',
          prefijo: opt.dataset.prefijo || 'Otros',
          fecha: opt.dataset.fecha || '',
          variedad: opt.dataset.variedad || '',
          evaluado: opt.dataset.yaEvaluado === '1',
          pendienteOffline: opt.dataset.pendienteOffline === '1',
          puedeRegistrar: opt.dataset.puedeRegistrar !== '0',
          opcion: opt
        });
      });
      return lista;
    }

    let opciones = leerOpciones();

    let estado = opciones.some(function (o) { return o.estado === 'ACTIVO'; })
      ? 'ACTIVO'
      : (opciones[0] ? opciones[0].estado : 'ACTIVO');
    let busqueda = '';
    let abierto = false;

    select.classList.add('lp-native');
    select.tabIndex = -1;

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'lp-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.innerHTML = '<span class="lp-valor"></span>' +
      '<span class="lp-dot lp-dot-otro lp-dot-trigger" hidden></span>' +
      '<i class="bx bx-chevron-down lp-chevron" aria-hidden="true"></i>';

    const pop = document.createElement('div');
    pop.className = 'lp-popover';
    pop.hidden = true;
    const textoVacio = (select.options[0] && select.options[0].value === '')
      ? select.options[0].textContent.trim()
      : '';
    const mostrarTodos = select.dataset.loteTodos === '1' && textoVacio;
    pop.innerHTML = [
      mostrarTodos
        ? '<button type="button" class="lp-todos">' +
          '<i class="bx bx-list-ul" aria-hidden="true"></i>' +
          '<span>' + textoVacio + '</span>' +
          '<i class="bx bx-check lp-check" aria-hidden="true"></i>' +
          '</button>'
        : '',
      '<div class="lp-tabs" role="tablist">',
      '<button type="button" class="lp-tab activo" role="tab" aria-selected="true" data-estado="ACTIVO">ACTIVOS <span class="lp-cuenta"></span></button>',
      '<button type="button" class="lp-tab" role="tab" aria-selected="false" data-estado="CONCLUIDO">CONCLUIDOS <span class="lp-cuenta"></span></button>',
      '</div>',
      '<div class="lp-buscar">',
      '<i class="bx bx-search" aria-hidden="true"></i>',
      '<input type="search" placeholder="Buscar lote…" aria-label="Buscar lote">',
      '</div>',
      '<div class="lp-lista" role="listbox" aria-label="Lotes"></div>',
      '<div class="lp-vacio" hidden>Sin lotes que coincidan.</div>'
    ].join('');

    contenedor.appendChild(trigger);
    contenedor.appendChild(pop);

    const valorEl = trigger.querySelector('.lp-valor');
    const dotEl = trigger.querySelector('.lp-dot-trigger');
    const btnTodos = pop.querySelector('.lp-todos');
    const input = pop.querySelector('.lp-buscar input');
    const lista = pop.querySelector('.lp-lista');
    const vacio = pop.querySelector('.lp-vacio');
    const tabs = Array.prototype.slice.call(pop.querySelectorAll('.lp-tab'));
    tabs.forEach(function (tab) {
      const activo = tab.dataset.estado === estado;
      tab.classList.toggle('activo', activo);
      tab.setAttribute('aria-selected', activo ? 'true' : 'false');
    });

    function formatearFecha(iso) {
      if (!iso) return '';
      const partes = String(iso).slice(0, 10).split('-');
      if (partes.length !== 3) return iso;
      const meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
                     'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
      return partes[2] + ' ' + (meses[parseInt(partes[1], 10) - 1] || partes[1]) +
        ' ' + String(partes[0]).slice(2);
    }

    function claseVariedad(variedad) {
      const v = (variedad || '').toUpperCase();
      if (v.indexOf('LOHMANN') !== -1) return 'lp-dot-lohmann';
      if (v.indexOf('HY LINE') !== -1) return 'lp-dot-hyline';
      return 'lp-dot-otro';
    }

    function opcionesElegidas() {
      return opciones.filter(function (o) { return o.opcion.selected; });
    }

    function actualizarAccionesGlobales() {
      if (!accionesSerologias) return;
      const checkTodos = lista.querySelector('[data-lp-todos-global]');
      if (!checkTodos) return;
      const seleccionables = opciones.filter(function (o) {
        return !o.opcion.disabled;
      });
      const total = seleccionables.length;
      const marcados = seleccionables.filter(function (o) {
        return o.opcion.selected;
      }).length;
      const todos = total > 0 && marcados === total;
      const algunos = marcados > 0 && !todos;
      checkTodos.checked = todos;
      checkTodos.indeterminate = algunos;
      const fila = checkTodos.closest('.lp-sel-fila');
      if (fila) fila.classList.toggle('seleccionada', todos);
      checkTodos.title = todos
        ? 'Deseleccionar todos los lotes'
        : (algunos
          ? 'Selección parcial: clic para marcar todos los lotes'
          : 'Seleccionar todos los lotes');
    }

    function actualizarValor() {
      if (multiple) {
        const elegidas = opcionesElegidas();
        valorEl.classList.toggle('lp-placeholder', !elegidas.length);
        if (!elegidas.length) {
          valorEl.textContent = placeholderMultiple;
        } else if (elegidas.length === 1) {
          valorEl.textContent = 'LOTE ' + elegidas[0].etiqueta;
        } else {
          valorEl.textContent = elegidas.length + ' lotes seleccionados';
        }
        if (dotEl) {
          dotEl.hidden = elegidas.length !== 1;
          dotEl.className = 'lp-dot lp-dot-trigger ' +
            claseVariedad(elegidas.length === 1 ? elegidas[0].variedad : '');
        }
        trigger.title = elegidas.length
          ? elegidas.map(function (o) { return 'LOTE ' + o.valor; }).join(', ')
          : placeholderMultiple;
        return;
      }

      const valor = select.value;
      const opcion = opciones.find(function (o) { return o.valor === valor; });
      valorEl.textContent = valor
        ? 'LOTE ' + (opcion ? opcion.etiqueta : valor)
        : (textoVacio || '-- Seleccione --');
      valorEl.classList.toggle('lp-placeholder', !valor);
      if (btnTodos) btnTodos.classList.toggle('seleccionada', !valor);

      if (dotEl) {
        dotEl.hidden = !opcion;
        dotEl.className = 'lp-dot lp-dot-trigger ' +
          claseVariedad(opcion ? opcion.variedad : '');
      }
    }

    function refrescar() {
      actualizarValor();
      contar();
      pintar();
    }
    select.addEventListener('change', refrescar);
    select.addEventListener('lp:actualizar', refrescar);
    if (btnTodos) {
      btnTodos.addEventListener('click', function () {
        select.value = '';
        select.dispatchEvent(new Event('change', { bubbles: true }));
        actualizarValor();
        cerrar(true);
      });
    }
    window.refrescarLotePicker = function (elemento) {
      if (elemento) elemento.dispatchEvent(new Event('lp:actualizar'));
    };
    select.lpRefrescar = function () {
      opciones = leerOpciones();
      if (opciones.length && !opciones.some(function (o) { return o.estado === estado; })) {
        estado = opciones.some(function (o) { return o.estado === 'ACTIVO'; })
          ? 'ACTIVO' : opciones[0].estado;
        tabs.forEach(function (tab) {
          const activo = tab.dataset.estado === estado;
          tab.classList.toggle('activo', activo);
          tab.setAttribute('aria-selected', activo ? 'true' : 'false');
        });
      }
      contar();
      pintar();
      actualizarValor();
    };

    function contar() {
      const activos = opciones.filter(function (o) { return o.estado === 'ACTIVO'; }).length;
      tabs[0].querySelector('.lp-cuenta').textContent = activos;
      tabs[1].querySelector('.lp-cuenta').textContent = opciones.length - activos;
    }

    function pintar() {
      const termino = busqueda.trim().toUpperCase();
      const items = opciones.filter(function (o) {
        if (o.estado !== estado) return false;
        return !termino || o.etiqueta.toUpperCase().indexOf(termino) !== -1;
      });

      const grupos = [];
      items.forEach(function (o) {
        let grupo = grupos.find(function (g) { return g.prefijo === o.prefijo; });
        if (!grupo) {
          grupo = { prefijo: o.prefijo, items: [] };
          grupos.push(grupo);
        }
        grupo.items.push(o);
      });

      const expandido = Boolean(termino);
      let html = '';

      // Serologias: casilla unica "Todos los lotes" al inicio de la lista.
      if (accionesSerologias) {
        html += '<label class="lp-opcion lp-sel-fila" data-lp-global="1">' +
          '<input type="checkbox" class="lp-sel-check" data-lp-todos-global="1" ' +
          'aria-label="Todos los lotes">' +
          '<span class="lp-opcion-nombre lp-sel-texto">Todos los lotes</span>' +
          '</label>';
      }

      // En modo múltiple: opción para limpiar y no filtrar por lote.
      if (multiple && mostrarOpcionTodos && !termino) {
        const sinLote = !opciones.some(function (o) { return o.opcion.selected; });
        html += '<button type="button" class="lp-opcion lp-opcion-todos' +
          (sinLote ? ' seleccionada' : '') + '" data-todos="1">' +
          '<span class="lp-opcion-nombre">Todos los lotes</span>' +
          '<i class="bx bx-check lp-check" aria-hidden="true"></i>' +
          '</button>';
      }

      grupos.forEach(function (grupo) {
        // Al abrir, se despliegan los grupos que ya tienen lotes marcados.
        const abiertoGrupo = expandido || (multiple && grupo.items.some(function (o) {
          return o.opcion.selected;
        }));
        html += '<div class="lp-grupo">';
        html += '<button type="button" class="lp-grupo-toggle" aria-expanded="' +
          (abiertoGrupo ? 'true' : 'false') + '">' +
          '<span class="lp-grupo-nombre">' + grupo.prefijo + '</span>' +
          '<span class="lp-grupo-cuenta">' + grupo.items.length + '</span>' +
          '<i class="bx bx-chevron-down lp-grupo-flecha" aria-hidden="true"></i>' +
          '</button>';
        html += '<div class="lp-grupo-body' + (abiertoGrupo ? '' : ' oculto') + '">';
        grupo.items.forEach(function (o) {
          const seleccionada = multiple ? o.opcion.selected : (o.valor === select.value);
          const bloqueada = o.evaluado || o.pendienteOffline || !o.puedeRegistrar;
          const etiquetaEstado = o.pendienteOffline
            ? 'Pendiente offline'
            : (!o.puedeRegistrar ? 'No elegible'
              : (!mostrarIndicador ? '' : (o.evaluado ? 'Con evaluación' : 'Sin evaluación')));
          const claseEstado = (o.evaluado || o.pendienteOffline || !o.puedeRegistrar)
            ? ' lp-estado-con'
            : ' lp-estado-sin';
          html += '<button type="button" class="lp-opcion' +
            (seleccionada ? ' seleccionada' : '') +
            (bloqueada ? ' lp-opcion-evaluada' : '') +
            '" role="option" aria-selected="' +
            (seleccionada ? 'true' : 'false') + '" data-valor="' + o.valor + '"' +
            (bloqueada ? ' disabled aria-disabled="true"' : '') + '>' +
            '<span class="lp-opcion-nombre">' + o.etiqueta + '</span>' +
            (etiquetaEstado ? '<span class="lp-opcion-estado' + claseEstado + '">' + etiquetaEstado + '</span>' : '') +
            '<span class="lp-opcion-fecha">' + formatearFecha(o.fecha) + '</span>' +
            '<span class="lp-dot ' + claseVariedad(o.variedad) + '" title="' +
            (o.variedad || 'Sin variedad') + '"></span>' +
            '<i class="bx bx-check lp-check" aria-hidden="true"></i>' +
            '</button>';
        });
        html += '</div></div>';
      });

      lista.innerHTML = html;
      vacio.hidden = items.length > 0;

      const checkTodos = lista.querySelector('[data-lp-todos-global]');
      if (checkTodos) {
        checkTodos.addEventListener('change', function (evento) {
          evento.stopPropagation();
          const seleccionables = opciones.filter(function (o) {
            return !o.opcion.disabled;
          });
          if (!seleccionables.length) return;
          const marcar = Boolean(checkTodos.checked);
          seleccionables.forEach(function (o) {
            o.opcion.selected = marcar;
          });
          select.dispatchEvent(new Event('change', { bubbles: true }));
          actualizarValor();
          pintar();
        });
      }

      lista.querySelectorAll('.lp-grupo-toggle').forEach(function (boton) {
        boton.addEventListener('click', function () {
          const estaba = boton.getAttribute('aria-expanded') === 'true';
          boton.setAttribute('aria-expanded', estaba ? 'false' : 'true');
          const cuerpo = boton.nextElementSibling;
          if (cuerpo) cuerpo.classList.toggle('oculto', estaba);
        });
      });

      const todosBtn = lista.querySelector('[data-todos]');
      if (todosBtn) {
        todosBtn.addEventListener('click', function (evento) {
          evento.stopPropagation();
          opciones.forEach(function (o) { o.opcion.selected = false; });
          select.dispatchEvent(new Event('change', { bubbles: true }));
          actualizarValor();
          pintar();
        });
      }

      lista.querySelectorAll('.lp-opcion[data-valor]').forEach(function (opcion) {
        opcion.addEventListener('click', function (evento) {
          evento.stopPropagation();
          if (multiple) {
            const dato = opciones.find(function (o) {
              return o.valor === opcion.dataset.valor;
            });
            if (!dato) return;
            dato.opcion.selected = !dato.opcion.selected;
            select.dispatchEvent(new Event('change', { bubbles: true }));
            actualizarValor();
            pintar();
            return;
          }
          select.value = opcion.dataset.valor;
          select.dispatchEvent(new Event('change', { bubbles: true }));
          actualizarValor();
          cerrar(true);
        });
      });
      actualizarAccionesGlobales();
    }

    function posicionar() {
      const r = trigger.getBoundingClientRect();
      const ancho = Math.max(r.width, 300);
      let left = Math.min(r.left, window.innerWidth - ancho - 12);
      left = Math.max(12, left);
      const top = Math.min(r.bottom + 6, window.innerHeight - 160);
      pop.style.width = ancho + 'px';
      pop.style.left = left + 'px';
      pop.style.top = top + 'px';
      pop.style.maxHeight = Math.max(240, window.innerHeight - top - 12) + 'px';
    }

    function abrir() {
      if (abierto) return;
      abierto = true;
      pop.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      input.value = '';
      busqueda = '';
      contar();
      pintar();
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
      if (abierto) cerrar();
      else abrir();
    });

    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () {
        estado = tab.dataset.estado;
        tabs.forEach(function (t) {
          const activo = t === tab;
          t.classList.toggle('activo', activo);
          t.setAttribute('aria-selected', activo ? 'true' : 'false');
        });
        pintar();
      });
    });

    input.addEventListener('input', function () {
      busqueda = input.value;
      pintar();
    });

    document.addEventListener('click', function (e) {
      if (abierto && !contenedor.contains(e.target)) cerrar();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && abierto) cerrar(true);
    });

    window.addEventListener('resize', function () { if (abierto) posicionar(); });
    window.addEventListener('scroll', function () { if (abierto) posicionar(); }, true);

    // Si el valor cambia por código (borrador restaurado, otro script),
    // el texto y el punto de variedad se actualizan.
    select.addEventListener('change', actualizarValor);

    actualizarValor();
    contar();
    pintar();
  }
});
