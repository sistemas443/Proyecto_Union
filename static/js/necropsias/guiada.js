/* Asistente paso a paso: datos, aves y hallazgos. Guarda un borrador en la tablet. */
(function () {
  const bruto = document.getElementById('datosGuiada');
  if (!bruto) return;
  const DATOS = JSON.parse(bruto.textContent);

  // La página puede venir de la caché del Service Worker con una fecha "hoy"
  // antigua. Para una captura nueva siempre se usa la fecha local real del
  // dispositivo; si hay un borrador, se respeta la fecha guardada en él.
  function fechaHoyLocal() {
    const ahora = new Date();
    const y = ahora.getFullYear();
    const m = String(ahora.getMonth() + 1).padStart(2, '0');
    const d = String(ahora.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + d;
  }
  DATOS.hoy = fechaHoyLocal();
  const HALLAZGOS = [];
  (DATOS.sistemas || []).forEach(function (s) {
    (s.hallazgos || []).forEach(function (h) {
      HALLAZGOS.push({ id: h.id, nombre: h.nombre, sistema: s.nombre });
    });
  });
  const CAUSAS = (DATOS.causas || []).map(function (c) {
    return { id: c.id, nombre: c.nombre };
  });

  const $ = function (id) { return document.getElementById(id); };

  const estado = {
    id: null,
    datos: { lote: '', fecha: DATOS.hoy, id_cuidador: null, id_responsable: null,
             anamnesis: '', observaciones: '' },
    aves: [],
    hallazgos: [],
    causa: null,
    fotos: [],
    paso: 1,
    numero: 1
  };

  /* ---------- utilidades ---------- */
  function normalizar(t) {
    return String(t || '').toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  let temporizador = null;
  function guardarBorrador() {
    clearTimeout(temporizador);
    temporizador = setTimeout(function () {
      if (!window.NecOffline) return;
      NecOffline.guardarBorrador({
        id: estado.id, datos: estado.datos, aves: estado.aves,
        paso: estado.paso, numero: estado.numero,
        hallazgos: estado.hallazgos, causa: estado.causa, fotos: estado.fotos,
        actualizado_en: new Date().toISOString()
      }).catch(function () {});
    }, 350);
  }

  function leerDatos() {
    estado.datos.lote = $('gLote').value;
    estado.datos.fecha = $('gFecha').value;
    estado.datos.id_cuidador = $('gCuidador').value ? Number($('gCuidador').value) : null;
    estado.datos.id_responsable = $('gResponsable').value ? Number($('gResponsable').value) : null;
    estado.datos.anamnesis = $('gAnamnesis').value;
    estado.datos.observaciones = $('gObs').value;
  }

  function pintarDatos() {
    $('gLote').value = estado.datos.lote || '';
    $('gFecha').value = estado.datos.fecha || DATOS.hoy;
    $('gCuidador').value = estado.datos.id_cuidador ? String(estado.datos.id_cuidador) : '';
    $('gResponsable').value = estado.datos.id_responsable ? String(estado.datos.id_responsable) : '';
    $('gAnamnesis').value = estado.datos.anamnesis || '';
    $('gObs').value = estado.datos.observaciones || '';
    // Avisa a los selectores propios (lote, cuidador, responsable) para que
    // refresquen su etiqueta y su chip de color.
    ['gLote', 'gCuidador', 'gResponsable'].forEach(function (id) {
      const el = $(id);
      if (el) el.dispatchEvent(new Event('change'));
    });
  }

  function mostrarPaso(n) {
    estado.paso = n;
    [1, 2, 3].forEach(function (i) {
      $('paso' + i).classList.toggle('activo', i === n);
      const chip = $('chip' + i);
      chip.classList.toggle('on', i === n);
      chip.classList.toggle('hecho', i < n);
    });
    if (n === 2) { $('gTituloAve').textContent = 'Ave ' + estado.numero; }
    if (n === 3) { pintarResumen(); }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function actualizarConteo() {
    const n = estado.aves.length;
    $('gConteo').textContent = n + (n === 1 ? ' ave agregada' : ' aves agregadas');
  }

  /* ---------- hallazgos del ave ---------- */
  function pintarSeleccionados() {
    const caja = $('gSeleccionados');
    caja.innerHTML = '';
    estado.hallazgos.forEach(function (h, i) {
      const item = document.createElement('div');
      item.className = 'g-sel-item';
      const nombre = document.createElement('span');
      nombre.innerHTML = '<b>' + h.nombre + '</b> <span style="color:#5c646d;font-size:.72rem">· ' +
        h.sistema + '</span>';

      const severidad = document.createElement('div');
      severidad.className = 'g-sev';
      [['1', 'Leve'], ['2', 'Moderado'], ['3', 'Grave']].forEach(function (par) {
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.className = 'g-sev-btn n' + par[0] + (String(h.nivel) === par[0] ? ' on' : '');
        boton.textContent = par[1];
        boton.addEventListener('click', function () {
          estado.hallazgos[i].nivel = Number(par[0]);
          pintarSeleccionados();
          guardarBorrador();
        });
        severidad.appendChild(boton);
      });

      const quitar = document.createElement('button');
      quitar.type = 'button';
      quitar.innerHTML = "<i class='bx bx-x'></i>";
      quitar.title = 'Quitar';
      quitar.addEventListener('click', function () {
        estado.hallazgos.splice(i, 1);
        pintarSeleccionados();
        $('gNumHallazgos').textContent = estado.hallazgos.length;
        guardarBorrador();
      });

      item.appendChild(nombre);
      item.appendChild(severidad);
      item.appendChild(quitar);
      caja.appendChild(item);
    });
    $('gNumHallazgos').textContent = estado.hallazgos.length;
  }

  function buscar(texto) {
    const caja = $('gResultados');
    const t = normalizar(texto);
    if (!t || t.length < 2) { caja.style.display = 'none'; caja.innerHTML = ''; return; }
    const usados = estado.hallazgos.map(function (h) { return h.id; });
    const encontrados = HALLAZGOS.filter(function (h) {
      return usados.indexOf(h.id) === -1 &&
        (normalizar(h.nombre).indexOf(t) !== -1 || normalizar(h.sistema).indexOf(t) !== -1);
    }).slice(0, 14);
    caja.innerHTML = '';
    if (!encontrados.length) {
      caja.innerHTML = '<div class="g-resultado" style="cursor:default">Sin coincidencias</div>';
      caja.style.display = '';
      return;
    }
    encontrados.forEach(function (h) {
      const fila = document.createElement('div');
      fila.className = 'g-resultado';
      fila.innerHTML = '<span>' + h.nombre + '</span><span class="sis">' + h.sistema + '</span>';
      fila.addEventListener('click', function () {
        estado.hallazgos.push({ id_hallazgo: h.id, nombre: h.nombre, sistema: h.sistema, nivel: 1 });
        $('gBuscar').value = '';
        caja.style.display = 'none';
        pintarSeleccionados();
        guardarBorrador();
      });
      caja.appendChild(fila);
    });
    caja.style.display = '';
  }

  /* ---------- causa de muerte ---------- */
  function pintarCausa() {
    const caja = $('gCausaSel');
    caja.innerHTML = '';
    if (!estado.causa) return;
    const item = document.createElement('div');
    item.className = 'g-sel-item';
    item.innerHTML = '<span><b>' + estado.causa.nombre + '</b></span>';
    const quitar = document.createElement('button');
    quitar.type = 'button';
    quitar.innerHTML = "<i class='bx bx-x'></i>";
    quitar.title = 'Quitar';
    quitar.addEventListener('click', function () {
      estado.causa = null;
      pintarCausa();
      guardarBorrador();
    });
    item.appendChild(quitar);
    caja.appendChild(item);
  }

  function buscarCausa(texto) {
    const caja = $('gCausaResultados');
    const t = normalizar(texto);
    if (!t || t.length < 2) { caja.style.display = 'none'; caja.innerHTML = ''; return; }
    const encontradas = CAUSAS.filter(function (c) {
      return normalizar(c.nombre).indexOf(t) !== -1;
    }).slice(0, 14);

    caja.innerHTML = '';
    if (!encontradas.length) {
      caja.innerHTML = '<div class="g-resultado" style="cursor:default">Sin coincidencias</div>';
      caja.style.display = '';
      return;
    }
    encontradas.forEach(function (c) {
      const fila = document.createElement('div');
      fila.className = 'g-resultado';
      fila.innerHTML = '<span>' + c.nombre + '</span>';
      fila.addEventListener('click', function () {
        estado.causa = { id: c.id, nombre: c.nombre };
        $('gCausaBuscar').value = '';
        caja.style.display = 'none';
        pintarCausa();
        guardarBorrador();
      });
      caja.appendChild(fila);
    });
    caja.style.display = '';
  }

  /* ---------- fotos del ave ---------- */
  function comprimirArchivo(archivo) {
    return new Promise(function (resolver) {
      const url = URL.createObjectURL(archivo);
      const img = new Image();
      let hecho = false;

      function dibujar() {
        if (hecho) return;
        hecho = true;
        try {
          const max = 1280;
          let w = img.naturalWidth || img.width;
          let h = img.naturalHeight || img.height;
          if (!w || !h) { URL.revokeObjectURL(url); resolver(archivo); return; }
          if (Math.max(w, h) > max) {
            const factor = max / Math.max(w, h);
            w = Math.round(w * factor);
            h = Math.round(h * factor);
          }
          const lienzo = document.createElement('canvas');
          lienzo.width = w;
          lienzo.height = h;
          lienzo.getContext('2d').drawImage(img, 0, 0, w, h);
          lienzo.toBlob(function (blob) {
            URL.revokeObjectURL(url);
            resolver(blob || archivo);
          }, 'image/jpeg', 0.82);
        } catch (e) {
          URL.revokeObjectURL(url);
          resolver(archivo);
        }
      }

      img.onload = dibujar;
      img.onerror = function () { URL.revokeObjectURL(url); resolver(archivo); };
      img.src = url;
      // En Android la foto puede no estar decodificada al disparar onload;
      // decode() garantiza que el canvas no salga en negro.
      if (img.decode) {
        img.decode().then(dibujar).catch(function () {});
      }
    });
  }

  function pintarFotos() {
    const caja = $('gFotos');
    caja.innerHTML = '';
    if (!estado.fotos.length) return;

    const grupos = [];
    estado.fotos.forEach(function (f, indice) {
      const nombre = f.sistema_nombre || 'Sin sistema';
      let grupo = grupos.find(function (g) { return g.nombre === nombre; });
      if (!grupo) { grupo = { nombre: nombre, items: [] }; grupos.push(grupo); }
      grupo.items.push({ foto: f, indice: indice });
    });

    grupos.forEach(function (g) {
      const bloque = document.createElement('div');
      bloque.className = 'g-foto-grupo';

      const titulo = document.createElement('div');
      titulo.className = 'g-foto-titulo';
      const nombre = document.createElement('span');
      nombre.textContent = g.nombre;
      const cuenta = document.createElement('b');
      cuenta.textContent = g.items.length;
      titulo.appendChild(nombre);
      titulo.appendChild(cuenta);

      const fila = document.createElement('div');
      fila.className = 'g-fotos';

      g.items.forEach(function (item) {
        const div = document.createElement('div');
        div.className = 'g-foto';
        const img = document.createElement('img');
        img.src = URL.createObjectURL(item.foto.blob);
        img.alt = 'Foto ' + (item.indice + 1);
        const quitar = document.createElement('button');
        quitar.type = 'button';
        quitar.innerHTML = "<i class='bx bx-x'></i>";
        quitar.title = 'Quitar foto';
        quitar.addEventListener('click', function () {
          estado.fotos.splice(item.indice, 1);
          pintarFotos();
          guardarBorrador();
        });
        div.appendChild(img);
        div.appendChild(quitar);
        fila.appendChild(div);
      });

      bloque.appendChild(titulo);
      bloque.appendChild(fila);
      caja.appendChild(bloque);
    });
  }

  async function agregarFoto(archivo) {
    const sistema = $('gFotoSistema');
    const idSistema = sistema.value ? Number(sistema.value) : null;
    const nombreSistema = idSistema ? sistema.options[sistema.selectedIndex].text : 'Sin sistema';

    const mismoSistema = estado.fotos.filter(function (f) {
      return (f.id_sistema || null) === idSistema;
    }).length;
    if (mismoSistema >= 3) {
      Swal.fire('Límite alcanzado', 'Máximo 3 fotos por sistema en cada ave.', 'warning');
      return;
    }

    const blob = await comprimirArchivo(archivo);
    estado.fotos.push({
      id_sistema: idSistema,
      sistema_nombre: nombreSistema,
      orden: mismoSistema + 1,
      nombre: archivo.name || ('foto-' + Date.now() + '.jpg'),
      blob: blob
    });
    pintarFotos();
    guardarBorrador();
  }

  async function crearCausa() {
    const res = await Swal.fire({
      title: 'Nueva causa de muerte',
      input: 'text',
      inputPlaceholder: 'Nombre de la causa',
      showCancelButton: true,
      confirmButtonText: 'Guardar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#8a5a00',
      inputValidator: function (v) {
        return (!v || !v.trim()) ? 'Escribe el nombre de la causa' : null;
      }
    });
    if (!res.isConfirmed) return;

    const nombre = res.value.trim();
    try {
      const r = await fetch('/api/necropsias/catalogos/causa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nombre: nombre })
      });
      const d = await r.json();
      if (!r.ok || d.status !== 'ok') throw new Error(d.msg || 'No se pudo guardar');
      CAUSAS.push({ id: d.data.id, nombre: d.data.nombre });
      estado.causa = { id: d.data.id, nombre: d.data.nombre };
      pintarCausa();
      guardarBorrador();
      Swal.fire({
        toast: true, position: 'top-end', icon: 'success',
        title: 'Causa agregada', showConfirmButton: false, timer: 1600
      });
    } catch (e) {
      Swal.fire('No se pudo guardar', e.message, 'error');
    }
  }

  /* ---------- ave ---------- */
  function limpiarAve() {
    $('gPeso').value = '';
    $('gCond').value = '';
    $('gCalcio').value = '';
    pintarNivel($('gCond'));
    pintarNivel($('gCalcio'));
    $('gCondAve').value = '';
    $('gDesc').value = '';
    estado.causa = null;
    pintarCausa();
    estado.hallazgos = [];
    pintarSeleccionados();
    estado.fotos = [];
    pintarFotos();
    $('gBuscar').value = '';
    $('gResultados').style.display = 'none';
    $('gCausaBuscar').value = '';
    $('gCausaResultados').style.display = 'none';
  }

  function nivelDe(valor) {
    return valor ? Number(String(valor)[0]) : null;
  }

  /* Colorea el select de nivel: 1 rojo, 2 naranja, 3 verde. */
  function pintarNivel(select) {
    if (!select) return;
    select.classList.remove('nivel-1', 'nivel-2', 'nivel-3');
    const valor = String(select.value || '');
    if (valor.indexOf('1') === 0) select.classList.add('nivel-1');
    else if (valor.indexOf('2') === 0) select.classList.add('nivel-2');
    else if (valor.indexOf('3') === 0) select.classList.add('nivel-3');
  }

  function leerAve() {
    const peso = $('gPeso').value ? Number($('gPeso').value) : null;
    const cond = $('gCond').value || null;
    const calcio = $('gCalcio').value || null;
    const causa = estado.causa ? estado.causa.id : null;
    const condAve = ($('gCondAve').value || '').trim();
    const desc = ($('gDesc').value || '').trim();

    const vacia = !peso && !cond && !calcio && !causa &&
                  !estado.hallazgos.length && !condAve && !desc;
    if (vacia) return null;

    return {
      numero_ave: estado.numero,
      peso: peso,
      condicion: cond,
      condicion_nivel: nivelDe(cond),
      calificacion_calcio: calcio,
      calcio_nivel: nivelDe(calcio),
      id_causa: causa,
      causa_nombre: estado.causa ? estado.causa.nombre : null,
      condicion_ave: condAve || null,
      descripcion: desc || null,
      hallazgos: estado.hallazgos.map(function (h) {
        return { id_hallazgo: h.id_hallazgo, nivel: h.nivel, observacion: null };
      }),
      imagenes: estado.fotos.map(function (f) {
        return {
          id_sistema: f.id_sistema,
          orden: f.orden,
          nombre: f.nombre,
          blob: f.blob
        };
      })
    };
  }

  /* Guarda el ave que está en el formulario. Devuelve true si la agregó. */
  function guardarAveActual() {
    const ave = leerAve();
    if (!ave) return false;
    estado.aves.push(ave);
    estado.numero += 1;
    limpiarAve();
    actualizarConteo();
    $('gTituloAve').textContent = 'Ave ' + estado.numero;
    guardarBorrador();
    return true;
  }

  function agregarAve() {
    if (!guardarAveActual()) {
      Swal.fire('Ave vacía', 'Registra al menos el peso, una condición o un hallazgo.', 'warning');
      return;
    }
    $('gEstado').textContent = 'Ave guardada. Registra la siguiente o termina la captura.';
  }

  function pintarResumen() {
    const caja = $('gResumen');
    caja.innerHTML = '';
    if (!estado.aves.length) {
      caja.innerHTML = '<p style="color:#5c646d;font-size:.85rem">No se registraron aves. ' +
        'Puedes agregarlas después desde el detalle.</p>';
      return;
    }
    estado.aves.forEach(function (a) {
      const div = document.createElement('div');
      div.className = 'g-res-item';
      div.innerHTML = '<b>Ave ' + a.numero_ave + '</b>' +
        '<span>' + (a.peso ? a.peso + ' g' : 'sin peso') + '</span>' +
        '<span>' + (a.condicion || '—') + '</span>' +
        '<span>' + (a.calificacion_calcio ? 'Ca ' + a.calificacion_calcio : 'Ca —') + '</span>' +
        '<span style="flex:1 1 100%;font-size:.76rem;color:#5c646d">' +
          (a.causa_nombre ? 'Causa: ' + a.causa_nombre : 'Sin causa registrada') + '</span>' +
        '<span class="n">' + (a.hallazgos.length ? a.hallazgos.length + ' hallazgo(s)' : 'sin hallazgos') +
          ((a.imagenes && a.imagenes.length) ? ' · ' + a.imagenes.length + ' foto(s)' : '') + '</span>';
      caja.appendChild(div);
    });
  }

  /* ---------- guardado final ---------- */
  async function guardar() {
    leerDatos();
    if (!estado.datos.lote || !estado.datos.fecha) {
      Swal.fire('Faltan datos', 'El lote y la fecha son obligatorios.', 'warning');
      mostrarPaso(1);
      return;
    }

    const boton = $('gGuardar');
    boton.disabled = true;
    try {
      if (!window.NecOffline) throw new Error('Sin almacenamiento local');

      const encolado = await NecOffline.encolar(estado.datos, estado.aves);
      await NecOffline.borrarBorrador(estado.id);

      const resumen = 'Lote <b>' + estado.datos.lote + '</b> · ' +
        estado.aves.length + ' ave(s)';

      if (!navigator.onLine) {
        const r = await Swal.fire({
          icon: 'success',
          title: 'Guardada en la tablet',
          html: resumen + '<br><span style="font-size:.82rem;color:#5c646d">' +
                'Queda en pendientes y se enviará sola al volver la conexión.</span>',
          confirmButtonText: 'Ver pendientes',
          showCancelButton: true,
          cancelButtonText: 'Nueva captura',
          confirmButtonColor: '#8a5a00'
        });
        window.location.href = r.isConfirmed ? '/necropsias/?pendientes=1' : '/necropsias/captura-guiada';
        return;
      }

      const envio = await NecOffline.sincronizar();
      const quedan = await NecOffline.contar();

      if (quedan === 0 && envio.subidos > 0) {
        const enviado = (envio.enviados || []).find(function (e) {
          return e.id_cliente === encolado.id_cliente;
        });
        const idNuevo = (enviado && enviado.id) || null;
        const r = await Swal.fire({
          icon: 'success',
          title: 'Necropsia guardada',
          html: resumen + '<br><span style="font-size:.82rem;color:#5c646d">' +
                'Ya está en el servidor' + (idNuevo ? ' (registro #' + idNuevo + ')' : '') + '.</span>',
          confirmButtonText: 'Ver la necropsia',
          showCancelButton: true,
          cancelButtonText: 'Volver al listado',
          confirmButtonColor: '#8a5a00'
        });
        window.location.href = (r.isConfirmed && idNuevo)
          ? '/necropsias/' + idNuevo
          : '/necropsias/';
        return;
      }

      const r = await Swal.fire({
        icon: 'warning',
        title: 'Guardada, pero sin enviar',
        html: resumen + '<br><span style="font-size:.82rem;color:#5c646d">' +
              'No se pudo enviar al servidor. Queda en pendientes; revisa la conexión ' +
              'o expórtala como respaldo.</span>',
        confirmButtonText: 'Ver pendientes',
        showCancelButton: true,
        cancelButtonText: 'Nueva captura',
        confirmButtonColor: '#8a5a00'
      });
      window.location.href = r.isConfirmed ? '/necropsias/?pendientes=1' : '/necropsias/captura-guiada';
    } catch (e) {
      Swal.fire('No se pudo guardar', e.message || 'Intenta de nuevo.', 'error');
      boton.disabled = false;
    }
  }

  /* ---------- arranque ---------- */
  async function iniciar() {
    estado.id = (window.NecOffline && NecOffline.uuid) ? NecOffline.uuid() : String(Date.now());

    let borrador = null;
    if (window.NecOffline) {
      try { borrador = await NecOffline.leerBorrador(); } catch (e) { borrador = null; }
    }

    if (borrador && (borrador.aves || []).length + (borrador.datos && borrador.datos.lote ? 1 : 0)) {
      const res = await Swal.fire({
        title: 'Captura sin terminar',
        text: 'Hay una necropsia a medio registrar' +
              (borrador.datos && borrador.datos.lote ? ' del lote ' + borrador.datos.lote : '') +
              '. ¿Deseas continuarla?',
        showDenyButton: true,
        confirmButtonText: 'Continuar',
        denyButtonText: 'Empezar de nuevo',
        confirmButtonColor: '#8a5a00'
      });
      if (res.isConfirmed) {
        estado.id = borrador.id;
        estado.datos = borrador.datos || estado.datos;
        estado.aves = borrador.aves || [];
        estado.numero = borrador.numero || (estado.aves.length + 1);
        estado.hallazgos = borrador.hallazgos || [];
        estado.causa = borrador.causa || null;
        estado.fotos = borrador.fotos || [];
        pintarDatos();
        pintarCausa();
        pintarSeleccionados();
        pintarFotos();
        actualizarConteo();
        mostrarPaso(borrador.paso === 3 ? 2 : (borrador.paso || 1));
      } else if (window.NecOffline) {
        await NecOffline.borrarBorrador(borrador.id);
      }
    }

    // Si no se restauró borrador, reemplaza la fecha vieja que pudo quedar
    // en el HTML cacheado por la fecha local actual.
    $('gFecha').value = estado.datos.fecha || DATOS.hoy;
    estado.datos.fecha = $('gFecha').value;

    actualizarConteo();
    pintarSeleccionados();
    pintarCausa();

    ['gLote', 'gFecha', 'gCuidador', 'gResponsable', 'gAnamnesis', 'gObs'].forEach(function (id) {
      $(id).addEventListener('change', function () { leerDatos(); guardarBorrador(); });
      $(id).addEventListener('input', function () { leerDatos(); guardarBorrador(); });
    });

    $('gContinuar').addEventListener('click', function () {
      leerDatos();
      if (!estado.datos.lote || !estado.datos.fecha) {
        Swal.fire('Faltan datos', 'Selecciona el lote y la fecha.', 'warning');
        return;
      }
      mostrarPaso(2);
    });

    $('gAtras').addEventListener('click', function () { mostrarPaso(1); });
    $('gAgregarAve').addEventListener('click', agregarAve);
    $('gTerminar').addEventListener('click', function () {
      // Si el formulario tiene datos, esa ave se incluye al terminar.
      guardarAveActual();

      if (!estado.aves.length) {
        Swal.fire({
          icon: 'warning', title: 'Sin aves registradas',
          text: 'Puedes terminar y agregar las aves después, o registrar al menos una.',
          showCancelButton: true, confirmButtonText: 'Terminar igual',
          cancelButtonText: 'Seguir capturando', confirmButtonColor: '#8a5a00'
        }).then(function (r) { if (r.isConfirmed) mostrarPaso(3); });
        return;
      }
      mostrarPaso(3);
    });
    $('gVolverAves').addEventListener('click', function () { mostrarPaso(2); });
    $('gGuardar').addEventListener('click', guardar);

    $('gBuscar').addEventListener('input', function (e) { buscar(e.target.value); });
    $('gCausaBuscar').addEventListener('input', function (e) { buscarCausa(e.target.value); });
    $('gCausaNueva').addEventListener('click', crearCausa);
    ['gCond', 'gCalcio'].forEach(function (id) {
      const el = $(id);
      if (!el) return;
      el.addEventListener('change', function () { pintarNivel(el); });
      pintarNivel(el);
    });
    $('gFoto').addEventListener('change', async function (e) {
      const archivo = e.target.files && e.target.files[0];
      e.target.value = '';
      if (!archivo) return;
      await agregarFoto(archivo);
    });
  }

  iniciar();
})();
