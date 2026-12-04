/* Selector propio para catálogos (cuidador / responsable).
   Muestra el galpón o el cargo como etiqueta de color y permite buscar. */
(function () {
  function iniciar() {
    document.querySelectorAll('select[data-catalogo]').forEach(crear);
  }

  function crear(select) {
    if (select.dataset.csListo === '1') return;
    select.dataset.csListo = '1';

    const contenedor = select.closest('.nec-select-acciones') || select.parentElement;
    if (!contenedor) return;

    const tipo = select.dataset.catalogo;
    select.classList.add('cs-native');

    const caja = document.createElement('div');
    caja.className = 'cs';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'cs-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.innerHTML = '<span class="cs-valor"></span><i class="bx bx-chevron-down"></i>';

    const pop = document.createElement('div');
    pop.className = 'cs-pop';
    pop.hidden = true;
    pop.innerHTML =
      '<div class="cs-buscar"><i class="bx bx-search"></i>' +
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
          nombre: o.dataset.nombre || o.textContent,
          detalle: o.dataset.detalle || ''
        };
      }).filter(function (o) { return o.valor; });
    }

    function pintarValor() {
      const op = select.options[select.selectedIndex];
      if (!select.value || !op) {
        valorEl.textContent = 'Sin asignar';
        valorEl.className = 'cs-valor cs-placeholder';
        return;
      }
      valorEl.className = 'cs-valor';
      valorEl.innerHTML = '';
      const nombre = document.createElement('span');
      nombre.textContent = op.dataset.nombre || op.textContent;
      valorEl.appendChild(nombre);
      if (op.dataset.detalle) {
        const chip = document.createElement('span');
        chip.className = 'cs-chip' + (tipo === 'cuidador' ? ' cs-galpon' : ' cs-cargo');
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
          chip.className = 'cs-chip' + (tipo === 'cuidador' ? ' cs-galpon' : ' cs-cargo');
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
      if (abierto) return;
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
    input.addEventListener('input', function () { termino = input.value; pintarLista(); });
    document.addEventListener('click', function (e) {
      if (abierto && !caja.contains(e.target)) cerrar();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && abierto) cerrar(true);
    });
    window.addEventListener('resize', function () { if (abierto) posicionar(); });
    window.addEventListener('scroll', function () { if (abierto) posicionar(); }, true);

    // Cambios externos (nuevo registro desde el +, borrador restaurado).
    select.addEventListener('change', pintarValor);

    pintarValor();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
