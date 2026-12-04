/* Evaluacion de sistema digestivo del ave - Semana 6. */
(function () {
  'use strict';

  const cfg = window.DG_CONFIG || { semana: 6, puedeEditar: false, puedeEliminar: false, consultaInicial: '' };
  const SEMANA = cfg.semana;
  const API = `/api/digestivo/semana-${SEMANA}`;
  const BASE_RESULTADO = `/consolidados/evaluaciones-ave/semana-${SEMANA}/resultado`;

  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

  const CAMPOS_NUMERICOS = [
    'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm', 'peso_bolsa_g',
    'tamano_bolsa', 'peso_bazo_g', 'longitud_intestino_cm', 'peso_molleja_g',
  ];

  const ETIQUETAS = {
    peso_ave_g: 'Peso del ave', longitud_ave_cm: 'Longitud del ave',
    longitud_patas_cm: 'Longitud con patas', peso_bolsa_g: 'Peso de la bolsa',
    tamano_bolsa: 'Tamaño de la bolsa', peso_bazo_g: 'Peso del bazo',
    longitud_intestino_cm: 'Longitud del intestino', peso_molleja_g: 'Peso de la molleja',
  };

  const ITEMS = {
    bolsa: 'Bolsa', bazo: 'Bazo', molleja: 'Molleja', intestino: 'Intestino',
  };

  const estado = {
    lotesRegistro: [],
    lotesConsulta: [],
    evaluaciones: [],
    aves: [],
    numAves: 5,
    lote: null,
    peso: null,
    idEvaluacion: null,
    editando: false,
    fotos: { numero: null, item: null },
    observacion: { numero: null },
    eliminarId: null,
    guardando: false,
  };

  /* ---------------- Utilidades ---------------- */

  function esc(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function num(valor) {
    if (valor === '' || valor == null) return null;
    const n = parseFloat(String(valor).replace(',', '.'));
    return Number.isFinite(n) ? n : null;
  }

  function fmt(valor, decimales = 2) {
    const n = num(valor);
    if (n == null) return '—';
    return n.toFixed(decimales);
  }

  function colorRegla(valor) {
    const n = num(valor);
    if (n == null) return null;
    if (n >= 2.00 && n <= 3.45) return 'red';
    if (n >= 3.50 && n <= 3.99) return 'yellow';
    if (n >= 4.00 && n <= 5.50) return 'green';
    return null;
  }

  function claseValor(color) {
    return color ? `dg-val dg-val-${color}` : 'dg-val dg-val-neutral';
  }

  function claseRatio(valor) {
    if (num(valor) == null) return 'dg-val dg-val-neutral';
    const color = colorRegla(valor);
    return color ? `dg-val dg-val-${color}` : 'dg-val dg-val-out';
  }

  function dotVariedad(variedad) {
    const v = String(variedad || '').toUpperCase();
    if (v.includes('HY')) return 'dg-dot-hyline';
    if (v.includes('LOHMANN')) return 'dg-dot-lohmann';
    return 'dg-dot-otro';
  }

  function hoy() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  let toastTimer = null;
  function toast(mensaje, error = false) {
    const el = $('#dgToast');
    if (!el) return;
    el.innerHTML = `<i class="fas ${error ? 'fa-circle-exclamation' : 'fa-circle-check'} me-1"></i> ${esc(mensaje)}`;
    el.classList.toggle('is-error', !!error);
    el.style.display = 'block';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.style.display = 'none'; }, error ? 6500 : 3800);
  }

  async function api(url, opciones = {}) {
    const respuesta = await fetch(url, opciones);
    let datos = {};
    try { datos = await respuesta.json(); } catch (e) { datos = {}; }
    if (!respuesta.ok || datos.status === 'error') {
      throw new Error(datos.msg || 'No se pudo completar la operación.');
    }
    return datos;
  }

  function modal(id) {
    return bootstrap.Modal.getOrCreateInstance(document.getElementById(id));
  }

  /* ---------------- Carga de datos ---------------- */

  async function cargarTodo() {
    try {
      const [registro, consulta, evaluaciones] = await Promise.all([
        api(`${API}/lotes?modo=registro`),
        api(`${API}/lotes?modo=consulta`),
        api(`${API}/evaluaciones`),
      ]);
      estado.lotesRegistro = registro.lotes || [];
      estado.lotesConsulta = consulta.lotes || [];
      estado.evaluaciones = evaluaciones.evaluaciones || [];
      renderTablaSemana();
      renderResumen();
      if (cfg.consultaInicial) {
        const encontrado = estado.lotesConsulta.find(l => l.lote === cfg.consultaInicial);
        if (encontrado) {
          abrirConsulta();
          const select = $('#loteConsulta');
          if (select) {
            select.value = String(encontrado.id_evaluacion);
            if (window.refrescarLotePicker) window.refrescarLotePicker(select);
          }
          seleccionarConsulta(encontrado.id_evaluacion);
        }
      }
    } catch (error) {
      toast(error.message, true);
    }
  }

  function renderResumen() {
    const total = estado.evaluaciones.length;
    const aves = estado.evaluaciones.reduce((suma, e) => suma + Number(e.n_aves || 0), 0);
    const fechas = estado.evaluaciones.map(e => e.fecha).sort();
    $('#resumenTotal').textContent = total;
    $('#resumenAves').textContent = aves;
    $('#resumenFecha').textContent = fechas.length ? fechas[fechas.length - 1] : '—';
    $('#resumenEstado').textContent = total ? 'Con registros' : 'Sin registros';
  }

  function renderTablaSemana() {
    const cuerpo = $('#tablaSemanaBody');
    if (!estado.evaluaciones.length) {
      cuerpo.innerHTML = '<tr><td colspan="10" class="dg-empty">Todavía no hay evaluaciones registradas en esta semana.</td></tr>';
      return;
    }
    cuerpo.innerHTML = estado.evaluaciones.map(e => {
      const p = e.promedios || {};
      return `<tr>
        <td><strong>${esc(e.lote)}</strong></td>
        <td><span class="dg-dot ${dotVariedad(e.variedad)}" style="display:inline-block;margin-right:5px;"></span>${esc(e.variedad || '—')}</td>
        <td>${esc(e.fecha)}</td>
        <td>${e.n_aves}</td>
        <td>${fmt(e.peso_prom_g, 0)} g</td>
        <td>${fmt(p.indice_bursal, 2)}</td>
        <td><span class="${claseValor(p.color_molleja)}">${fmt(p.porc_molleja, 2)} %</span></td>
        <td><span class="${claseValor(p.color_intestino)}">${fmt(p.ratio_intestino, 2)}</span></td>
        <td><span class="dg-eval-badge">${esc(e.estado_lote)}</span></td>
        <td><button type="button" class="btn btn-sm btn-outline-primary" data-ver="${e.id}">
          <i class="fas fa-eye me-1"></i>Ver</button></td>
      </tr>`;
    }).join('');

    $$('[data-ver]', cuerpo).forEach(boton => {
      boton.addEventListener('click', () => {
        abrirConsulta();
        seleccionarConsulta(Number(boton.dataset.ver));
      });
    });
  }

  /* ---------------- Selector de lote ---------------- */

  async function seleccionarLoteRegistro(id) {
    const lote = estado.lotesRegistro.find(l => Number(l.id) === Number(id));
    if (!lote) return;
    estado.lote = lote;
    try {
      const datos = await api(`${API}/peso/${lote.id}`);
      estado.peso = datos.peso;
      $('#pesoRegistro').value = `${fmt(datos.peso.peso, 0)} g`;
      $('#pesoOrigen').textContent = `Fuente: semanal levante (${datos.peso.origen === 'real' ? 'peso real' : 'peso tabla'}${datos.peso.fecha ? ' · ' + datos.peso.fecha : ''}).`;
    } catch (error) {
      estado.peso = null;
      $('#pesoRegistro').value = '';
      $('#pesoOrigen').textContent = 'Sin peso disponible en semanal levante.';
      toast(error.message, true);
    }
  }

  /* ---------------- Formulario de aves ---------------- */

  function aveVacia(numero) {
    return {
      numero_ave: numero, peso_ave_g: '', longitud_ave_cm: '', longitud_patas_cm: '',
      peso_bolsa_g: '', tamano_bolsa: '', peso_bazo_g: '', longitud_intestino_cm: '',
      peso_molleja_g: '', observacion: '', fotos: [], fotosPendientes: [],
    };
  }

  function celdaNumerica(ave, campo, etiqueta, itemFoto) {
    const rango = campo === 'longitud_intestino_cm' ? ' min="1" max="500" step="0.1"' : '';
    const input = `<input class="form-control form-control-sm" inputmode="decimal"${rango}
      data-campo="${campo}" data-numero="${ave.numero_ave}" value="${esc(ave[campo] ?? '')}">`;
    const botonFoto = itemFoto
      ? `<button type="button" class="dg-foto-btn" data-foto="${itemFoto}" title="Fotos de ${etiqueta}">
           <i class="fas fa-camera"></i><span class="dg-foto-count"></span></button>`
      : '';
    return `<label class="dg-cell"><span class="dg-cell-label">${etiqueta}</span>
      ${itemFoto ? `<span class="dg-input-foto">${input}${botonFoto}</span>` : input}</label>`;
  }

  function renderAves() {
    const contenedor = $('#avesBody');
    const visibles = estado.aves.slice(0, estado.numAves);
    contenedor.innerHTML = visibles.map(ave => {
      const bursal = calcularBursal(ave);
      const molleja = calcularMolleja(ave);
      const ratio = calcularRatio(ave);
      const obs = ave.observacion ? esc(ave.observacion) : '';
      return `<div class="dg-bird-row" data-numero="${ave.numero_ave}">
        <div class="dg-ave">
          <span class="dg-ave-num">${ave.numero_ave}</span>
        </div>
        ${celdaNumerica(ave, 'peso_ave_g', 'Peso ave (g)', null)}
        ${celdaNumerica(ave, 'longitud_ave_cm', 'Longitud ave (cm)', null)}
        ${celdaNumerica(ave, 'longitud_patas_cm', 'Longitud de ave con patas (cm)', null)}
        ${celdaNumerica(ave, 'peso_bolsa_g', 'Peso bolsa (g)', 'bolsa')}
        <label class="dg-cell"><span class="dg-cell-label">Índice bursal</span>
          <input class="form-control form-control-sm" readonly data-derivado="indice_bursal" value="${bursal == null ? '' : bursal.toFixed(2)}"></label>
        ${celdaNumerica(ave, 'tamano_bolsa', 'Tamaño bolsa (1-8)', null)}
        ${celdaNumerica(ave, 'peso_bazo_g', 'Peso bazo (g)', 'bazo')}
        ${celdaNumerica(ave, 'longitud_intestino_cm', 'Longitud intestino (cm)', 'intestino')}
        ${celdaNumerica(ave, 'peso_molleja_g', 'Peso molleja (g)', 'molleja')}
        <label class="dg-cell"><span class="dg-cell-label">% Molleja</span>
          <input class="form-control form-control-sm ${claseRegla(molleja)}" readonly data-derivado="porc_molleja" value="${molleja == null ? '' : molleja.toFixed(2)}"></label>
        <label class="dg-cell"><span class="dg-cell-label">Intestino 4 y 5x</span>
          <input class="form-control form-control-sm ${claseReglaInput(ratio)}" readonly data-derivado="ratio_intestino" value="${ratio == null ? '' : ratio.toFixed(2)}"></label>
        <div class="dg-cell dg-cell-obs">
          <button type="button" class="dg-obs-btn ${obs ? '' : 'sin-texto'}" data-obs="${ave.numero_ave}">
            <i class="fas fa-comment-dots"></i>${obs || 'Sin observación'}
          </button>
        </div>
      </div>`;
    }).join('');

    enlazarFilas();
    actualizarContadoresFotos();
    actualizarAlertaPocas();
  }

  function claseRegla(valor) {
    const color = colorRegla(valor);
    return color ? `dg-rule-${color === 'red' ? 'red' : color === 'yellow' ? 'yellow' : 'green'}` : '';
  }

  function claseReglaInput(valor) {
    if (num(valor) == null) return '';
    return claseRegla(valor) || 'dg-rule-out';
  }

  function calcularBursal(ave) {
    const bolsa = num(ave.peso_bolsa_g);
    const peso = num(ave.peso_ave_g);
    if (!bolsa || !peso) return null;
    return bolsa / peso * 1000;
  }

  function calcularMolleja(ave) {
    const molleja = num(ave.peso_molleja_g);
    const peso = num(ave.peso_ave_g);
    if (!molleja || !peso) return null;
    return molleja / peso * 100;
  }

  function calcularRatio(ave) {
    const intestino = num(ave.longitud_intestino_cm);
    const largo = num(ave.longitud_ave_cm);
    if (!intestino || !largo) return null;
    return intestino / largo;
  }

  function enlazarFilas() {
    $$('#avesBody .dg-bird-row').forEach(fila => {
      const numero = Number(fila.dataset.numero);
      const ave = estado.aves.find(a => a.numero_ave === numero);
      $$('input[data-campo]', fila).forEach(input => {
        input.addEventListener('input', () => {
          ave[input.dataset.campo] = input.value;
          const bursal = calcularBursal(ave);
          const molleja = calcularMolleja(ave);
          const ratio = calcularRatio(ave);
          $('[data-derivado="indice_bursal"]', fila).value = bursal == null ? '' : bursal.toFixed(2);

          const inputMolleja = $('[data-derivado="porc_molleja"]', fila);
          inputMolleja.value = molleja == null ? '' : molleja.toFixed(2);
          inputMolleja.className = `form-control form-control-sm ${claseRegla(molleja)}`;

          const inputRatio = $('[data-derivado="ratio_intestino"]', fila);
          inputRatio.value = ratio == null ? '' : ratio.toFixed(2);
          inputRatio.className = `form-control form-control-sm ${claseReglaInput(ratio)}`;
        });
      });

      const obs = $('[data-obs]', fila);
      if (obs) obs.addEventListener('click', () => abrirObservacion(numero));
      $$('[data-foto]', fila).forEach(boton => {
        boton.addEventListener('click', () => abrirFotos(numero, boton.dataset.foto));
      });
    });
  }

  function actualizarContadoresFotos() {
    $$('#avesBody .dg-bird-row').forEach(fila => {
      const numero = Number(fila.dataset.numero);
      const ave = estado.aves.find(a => a.numero_ave === numero);
      if (!ave) return;
      $$('[data-foto]', fila).forEach(boton => {
        const item = boton.dataset.foto;
        const total = (ave.fotos || []).filter(f => f.item === item).length
          + (ave.fotosPendientes || []).filter(f => f.item === item).length;
        const contador = $('.dg-foto-count', boton);
        if (contador) contador.textContent = total ? total : '';
        boton.classList.toggle('has-fotos', total > 0);
      });
    });
  }

  function actualizarAlertaPocas() {
    const alerta = $('#alertaPocas');
    if (alerta) alerta.style.display = estado.numAves < 3 ? 'block' : 'none';
  }

  function asegurarAves(cantidad) {
    while (estado.aves.length < cantidad) {
      estado.aves.push(aveVacia(estado.aves.length + 1));
    }
  }

  function cambiarCantidadAves(cantidad) {
    const numero = Math.max(1, Math.min(8, parseInt(cantidad, 10) || 1));
    estado.numAves = numero;
    asegurarAves(numero);
    renderAves();
  }

  /* ---------------- Registro / edicion ---------------- */

  function limpiarFormulario() {
    estado.lote = null;
    estado.peso = null;
    estado.idEvaluacion = null;
    estado.editando = false;
    estado.numAves = 5;
    estado.aves = [];
    asegurarAves(5);

    const selectorAves = $('#numAves');
    if (selectorAves) selectorAves.value = '5';

    const selectLote = $('#loteRegistro');
    if (selectLote) {
      selectLote.value = '';
      if (window.refrescarLotePicker) window.refrescarLotePicker(selectLote);
    }
    $('#fechaRegistro').value = hoy();
    $('#pesoRegistro').value = '';
    $('#pesoOrigen').textContent = 'Fuente: semanal levante.';
    $('#observacionesRegistro').value = '';
    $('#filaEliminarRegistro').style.display = 'none';
    $('#modalRegistroLabel').innerHTML = `
      <span class="page-icon dg-chicken-icon" style="width:32px;height:32px;box-shadow:none;">
        <img src="/static/img/digestivo/gallina_digestivo.png" alt="">
      </span> Registrar evaluación · Semana ${SEMANA}`;
    $('#btnGuardar').innerHTML = '<i class="fas fa-save me-1"></i> Guardar evaluación';
    renderAves();
  }

  function abrirRegistro() {
    if (!cfg.puedeEditar) {
      toast('No tienes permisos para registrar evaluaciones.', true);
      return;
    }
    limpiarFormulario();
    modal('modalRegistro').show();
  }

  async function abrirEdicion(idEvaluacion) {
    if (!cfg.puedeEditar) {
      toast('No tienes permisos para editar evaluaciones.', true);
      return;
    }
    try {
      const datos = await api(`${API}/evaluacion/${idEvaluacion}`);
      const evaluacion = datos.evaluacion;
      modal('modalConsulta').hide();

      estado.editando = true;
      estado.idEvaluacion = evaluacion.id;
      estado.lote = { id: evaluacion.id_lote, lote: evaluacion.lote, variedad: evaluacion.variedad, ya_evaluado: true };
      estado.peso = { peso: evaluacion.peso_prom_g, origen: evaluacion.peso_prom_origen, fecha: evaluacion.peso_prom_fecha };
      estado.aves = (evaluacion.aves || []).map(ave => ({
        ...ave,
        observacion: ave.observacion || '',
        fotos: ave.fotos || [],
        fotosPendientes: [],
      }));
      estado.numAves = Math.max(1, Math.min(8, Number(evaluacion.n_aves) || estado.aves.length || 1));
      asegurarAves(estado.numAves);
      const selectorAves = $('#numAves');
      if (selectorAves) selectorAves.value = String(estado.numAves);

      const selectLote = $('#loteRegistro');
      if (selectLote) {
        selectLote.value = String(evaluacion.id_lote);
        if (window.refrescarLotePicker) window.refrescarLotePicker(selectLote);
      }
      estado.lote = {
        id: evaluacion.id_lote, lote: evaluacion.lote,
        variedad: evaluacion.variedad, ya_evaluado: true,
      };
      estado.peso = {
        peso: evaluacion.peso_prom_g, origen: evaluacion.peso_prom_origen,
        fecha: evaluacion.peso_prom_fecha,
      };
      $('#fechaRegistro').value = evaluacion.fecha;
      $('#pesoRegistro').value = `${fmt(evaluacion.peso_prom_g, 0)} g`;
      $('#pesoOrigen').textContent = `Fuente: semanal levante (${evaluacion.peso_prom_origen === 'real' ? 'peso real' : 'peso tabla'}${evaluacion.peso_prom_fecha ? ' · ' + evaluacion.peso_prom_fecha : ''}).`;
      $('#observacionesRegistro').value = evaluacion.observaciones || '';
      $('#modalRegistroLabel').innerHTML = `
        <span class="page-icon dg-chicken-icon" style="width:32px;height:32px;box-shadow:none;">
          <img src="/static/img/digestivo/gallina_digestivo.png" alt="">
        </span> Editar evaluación · Semana ${SEMANA}`;
      $('#btnGuardar').innerHTML = '<i class="fas fa-save me-1"></i> Guardar cambios';
      $('#filaEliminarRegistro').style.display = cfg.puedeEliminar ? 'block' : 'none';

      renderAves();
      modal('modalRegistro').show();
    } catch (error) {
      toast(error.message, true);
    }
  }

  function leerAves() {
    return estado.aves.slice(0, estado.numAves).map(ave => {
      const fila = { numero_ave: ave.numero_ave, observacion: ave.observacion || '' };
      for (const campo of CAMPOS_NUMERICOS) fila[campo] = ave[campo];
      return fila;
    });
  }

  function validarFormulario() {
    if (!estado.lote) return 'Selecciona un lote.';
    if (!$('#fechaRegistro').value) return 'Selecciona la fecha de la evaluación.';
    if (!estado.numAves) return 'Selecciona la cantidad de aves.';
    for (const ave of estado.aves.slice(0, estado.numAves)) {
      for (const campo of CAMPOS_NUMERICOS) {
        if (ave[campo] === '' || ave[campo] == null) {
          return `Falta ${ETIQUETAS[campo].toLowerCase()} en el ave ${ave.numero_ave}.`;
        }
        if (!(num(ave[campo]) > 0)) {
          return `${ETIQUETAS[campo]} debe ser mayor que cero en el ave ${ave.numero_ave}.`;
        }
      }
      const tamano = num(ave.tamano_bolsa);
      if (!(tamano >= 1 && tamano <= 8)) {
        return `El tamaño de la bolsa debe estar entre 1 y 8 en el ave ${ave.numero_ave}.`;
      }
      const largoIntestino = num(ave.longitud_intestino_cm);
      if (!(largoIntestino >= 1 && largoIntestino <= 500)) {
        return `La longitud del intestino debe estar entre 1 y 500 cm en el ave ${ave.numero_ave}.`;
      }
    }
    return null;
  }

  async function guardar(evento) {
    evento.preventDefault();
    if (estado.guardando) return;

    const error = validarFormulario();
    if (error) {
      toast(error, true);
      return;
    }

    const payload = {
      id_lote: estado.lote.id,
      fecha: $('#fechaRegistro').value,
      observaciones: $('#observacionesRegistro').value,
      aves: leerAves(),
    };

    const boton = $('#btnGuardar');
    const textoOriginal = boton.innerHTML;
    estado.guardando = true;
    boton.disabled = true;
    boton.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Guardando…';

    try {
      let idFinal = estado.idEvaluacion;
      let advertencias = [];
      if (estado.editando) {
        const datos = await api(`${API}/${estado.idEvaluacion}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        advertencias = datos.advertencias || [];
      } else {
        const datos = await api(API, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        idFinal = datos.id;
        await subirPendientes(idFinal);
        advertencias = datos.advertencias || [];
      }
      modal('modalRegistro').hide();
      const codigos = [];
      const textoAvisos = (advertencias || []).join(' ').toLowerCase();
      if (textoAvisos.includes('menos de 3')) codigos.push('pocas_aves');
      if (textoAvisos.includes('fuera del rango')) codigos.push('fuera_rango');
      const aviso = codigos.length ? `?aviso=${codigos.join(',')}` : '';
      window.location.href = `${BASE_RESULTADO}/${idFinal}${aviso}`;
    } catch (fallo) {
      toast(fallo.message, true);
    } finally {
      estado.guardando = false;
      boton.disabled = false;
      boton.innerHTML = textoOriginal;
    }
  }

  async function subirPendientes(idEvaluacion) {
    const pendientes = [];
    estado.aves.slice(0, estado.numAves).forEach(ave => {
      (ave.fotosPendientes || []).forEach(foto => pendientes.push({ ...foto, numero: ave.numero_ave }));
    });
    if (!pendientes.length) return;

    const datos = await api(`${API}/evaluacion/${idEvaluacion}`);
    const mapa = {};
    (datos.evaluacion.aves || []).forEach(ave => { mapa[ave.numero_ave] = ave.id; });

    for (const foto of pendientes) {
      const idAve = mapa[foto.numero];
      if (!idAve) continue;
      const formulario = new FormData();
      formulario.append('id_ave', idAve);
      formulario.append('item', foto.item);
      formulario.append('archivo', foto.file);
      try {
        await api(`/api/digestivo/evaluacion/${idEvaluacion}/fotos`, { method: 'POST', body: formulario });
      } catch (error) {
        toast(`No se pudo subir una foto: ${error.message}`, true);
      }
    }
  }

  /* ---------------- Consulta ---------------- */

  function abrirConsulta() {
    if (!estado.lotesConsulta.length) {
      toast('Todavía no hay lotes con evaluación registrada.', true);
      cfg.consultaInicial = '';
      return;
    }
    $('#consultaContenido').innerHTML = '<div class="dg-empty">Selecciona un lote para ver su evaluación.</div>';
    $('#btnEditarConsulta').disabled = true;
    $('#btnAnularConsulta').style.display = 'none';
    const selectConsulta = $('#loteConsulta');
    if (selectConsulta) {
      selectConsulta.value = '';
      if (window.refrescarLotePicker) window.refrescarLotePicker(selectConsulta);
    }
    estado.consultaActual = null;
    modal('modalConsulta').show();
  }

  async function seleccionarConsulta(idEvaluacion) {
    if (!idEvaluacion) return;
    try {
      const datos = await api(`${API}/evaluacion/${idEvaluacion}`);
      const evaluacion = datos.evaluacion;
      estado.consultaActual = evaluacion;

      const select = $('#loteConsulta');
      if (select && String(select.value) !== String(idEvaluacion)) {
        select.value = String(idEvaluacion);
        if (window.refrescarLotePicker) window.refrescarLotePicker(select);
      }

      $('#consultaContenido').innerHTML = `
        <div class="dg-consulta-resumen">
          <div class="dg-consulta-grid">
            <div><span>Lote</span><strong>${esc(evaluacion.lote)}</strong></div>
            <div><span>Fecha</span><strong>${esc(evaluacion.fecha)}</strong></div>
            <div><span>Aves</span><strong>${evaluacion.n_aves}</strong></div>
            <div><span>Estado</span><strong>${esc(evaluacion.estado_lote)}</strong></div>
          </div>
        </div>
        <div class="dg-consulta-sub mt-3">Datos registrados</div>
        <div class="dg-scroll">${tablaHtml(evaluacion)}</div>
        ${evaluacion.observaciones ? `<div class="dg-general mt-2"><strong>Observaciones generales:</strong> ${esc(evaluacion.observaciones)}</div>` : ''}
        <div class="dg-legend">
          <span><span class="dg-dot" style="background:#e06666;"></span>2.00 – 3.45</span>
          <span><span class="dg-dot" style="background:#e0c24a;"></span>3.50 – 3.99</span>
          <span><span class="dg-dot" style="background:#6aa84f;"></span>4.00 – 5.50</span>
          <span class="text-muted">Fuera de rango se marca con borde punteado.</span>
        </div>
        <div class="dg-consulta-sub mt-3">Fotos del registro</div>
        ${galeriaHtml(evaluacion)}`;
      $$('[data-foto-grande]').forEach(elemento => {
        elemento.addEventListener('click', () => abrirFotoGrande(elemento.dataset.fotoGrande, elemento.dataset.titulo));
      });
      $('#btnEditarConsulta').disabled = !cfg.puedeEditar;
      $('#btnAnularConsulta').style.display = cfg.puedeEliminar ? 'inline-flex' : 'none';
      estado.eliminarId = evaluacion.id;
    } catch (error) {
      toast(error.message, true);
    }
  }

  function tablaHtml(evaluacion) {
    const filas = (evaluacion.aves || []).map(ave => {
      const fotos = (ave.fotos || []).length ? '<i class="fas fa-camera dg-photo-dot"></i>' : '';
      return `<tr>
        <td><span class="dg-ave-num">${ave.numero_ave}</span></td>
        <td>${fmt(ave.peso_ave_g, 0)}</td>
        <td>${fmt(ave.longitud_ave_cm, 1)}</td>
        <td>${fmt(ave.longitud_patas_cm, 1)}</td>
        <td>${fmt(ave.peso_bolsa_g, 2)}</td>
        <td>${fmt(ave.indice_bursal, 2)}</td>
        <td>${fmt(ave.tamano_bolsa, 0)}</td>
        <td>${fmt(ave.peso_bazo_g, 2)}</td>
        <td>${fmt(ave.longitud_intestino_cm, 1)}</td>
        <td>${fmt(ave.peso_molleja_g, 2)}</td>
        <td><span class="${claseValor(ave.color_molleja)}">${fmt(ave.porc_molleja, 2)}</span></td>
        <td><span class="${claseRatio(ave.ratio_intestino)}">${fmt(ave.ratio_intestino, 2)}</span>${fotos}</td>
        <td class="dg-obs-cell">${esc(ave.observacion || '—')}</td>
      </tr>`;
    }).join('');

    const p = evaluacion.promedios || {};
    return `<table class="table dg-table">
      <thead><tr>
        <th>Ave</th><th>Peso ave (g)</th><th>Longitud ave (cm)</th><th>Longitud de ave con patas (cm)</th>
        <th>Peso bolsa (g)</th><th>Índice bursal</th><th>Tamaño bolsa (1-8)</th><th>Peso bazo (g)</th>
        <th>Longitud intestino (cm)</th><th>Peso molleja (g)</th><th>% Molleja</th>
        <th>Intestino 4 y 5x</th><th>Observación</th>
      </tr></thead>
      <tbody>${filas}
        <tr class="dg-total">
          <td>Promedio</td><td>${fmt(p.peso_ave_g, 1)}</td><td>${fmt(p.longitud_ave_cm, 1)}</td>
          <td>${fmt(p.longitud_patas_cm, 1)}</td><td>${fmt(p.peso_bolsa_g, 2)}</td>
          <td>${fmt(p.indice_bursal, 2)}</td><td>${fmt(p.tamano_bolsa, 1)}</td>
          <td>${fmt(p.peso_bazo_g, 2)}</td><td>${fmt(p.longitud_intestino_cm, 1)}</td>
          <td>${fmt(p.peso_molleja_g, 2)}</td>
          <td><span class="${claseValor(p.color_molleja)}">${fmt(p.porc_molleja, 2)}</span></td>
          <td><span class="${claseRatio(p.ratio_intestino)}">${fmt(p.ratio_intestino, 2)}</span></td>
          <td class="dg-obs-cell">—</td>
        </tr>
      </tbody>
    </table>`;
  }

  function galeriaHtml(evaluacion) {
    const items = [];
    (evaluacion.aves || []).forEach(ave => {
      (ave.fotos || []).forEach(foto => {
        items.push({ ...foto, numero: ave.numero_ave });
      });
    });
    if (!items.length) {
      return '<div class="dg-empty">Sin fotos cargadas en esta evaluación.</div>';
    }
    const ordenItem = { bolsa: 1, bazo: 2, molleja: 3, intestino: 4 };
    items.sort((a, b) => (a.numero - b.numero)
      || ((ordenItem[a.item] || 9) - (ordenItem[b.item] || 9))
      || (a.orden - b.orden));
    return `<div class="dg-galeria">${items.map(foto => `
      <figure class="dg-galeria-item" data-foto-grande="${foto.id}"
              data-titulo="Ave ${foto.numero} · ${ITEMS[foto.item] || foto.item}">
        <img src="/api/digestivo/fotos/${foto.id}" alt="${esc(foto.nombre_original || 'Foto')}" loading="lazy">
        <figcaption>Ave ${foto.numero} · ${ITEMS[foto.item] || foto.item}</figcaption>
      </figure>`).join('')}</div>`;
  }

  function abrirFotoGrande(id, titulo) {
    const imagen = $('#fotoGrandeImg');
    if (!imagen) return;
    $('#modalFotoGrandeLabel').textContent = titulo || 'Foto';
    imagen.src = `/api/digestivo/fotos/${id}`;
    modal('modalFotoGrande').show();
  }

  /* ---------------- Fotos ---------------- */

  function abrirFotos(numero, item) {
    const ave = estado.aves.find(a => a.numero_ave === numero);
    if (!ave) return;
    estado.fotos = { numero, item };
    $('#modalFotosLabel').textContent = `Fotos de ${ITEMS[item]} · Ave ${numero}`;
    renderFotos();
    $('#fotoGaleria').value = '';
    $('#fotoCamara').value = '';
    modal('modalFotos').show();
  }

  function renderFotos() {
    const { numero, item } = estado.fotos;
    const ave = estado.aves.find(a => a.numero_ave === numero);
    if (!ave) return;
    const existentes = (ave.fotos || []).filter(f => f.item === item);
    const pendientes = (ave.fotosPendientes || []).filter(f => f.item === item);

    const html = [
      ...existentes.map(f => `<div class="dg-thumb">
        <img src="/api/digestivo/fotos/${f.id}" alt="${esc(f.nombre_original || item)}">
        <button type="button" class="dg-thumb-x" data-borrar-foto="${f.id}" title="Quitar foto">&times;</button>
      </div>`),
      ...pendientes.map((f, indice) => `<div class="dg-thumb">
        <img src="${f.preview}" alt="Foto pendiente">
        <button type="button" class="dg-thumb-x" data-borrar-pendiente="${indice}" title="Quitar foto">&times;</button>
      </div>`),
    ];
    $('#fotosLista').innerHTML = html.length ? html.join('') : '<div class="dg-empty">Sin fotos todavía.</div>';
    const total = existentes.length + pendientes.length;
    $('#fotosNota').textContent = total >= 3
      ? 'Máximo alcanzado: 3 fotos por ítem.'
      : `Puedes agregar ${3 - total} foto(s) más. ${ave.id ? '' : 'Las fotos se guardarán al registrar la evaluación.'}`;

    $$('[data-borrar-foto]', $('#fotosLista')).forEach(boton => {
      boton.addEventListener('click', () => borrarFoto(Number(boton.dataset.borrarFoto)));
    });
    $$('[data-borrar-pendiente]', $('#fotosLista')).forEach(boton => {
      boton.addEventListener('click', () => {
        const indice = Number(boton.dataset.borrarPendiente);
        const itemActual = estado.fotos.item;
        const lista = ave.fotosPendientes.filter(f => f.item === itemActual);
        const objetivo = lista[indice];
        ave.fotosPendientes = ave.fotosPendientes.filter(f => f !== objetivo);
        renderFotos();
        actualizarContadoresFotos();
      });
    });
  }

  async function agregarFoto(archivo) {
    const { numero, item } = estado.fotos;
    const ave = estado.aves.find(a => a.numero_ave === numero);
    if (!ave || !archivo) return;
    const total = (ave.fotos || []).filter(f => f.item === item).length
      + (ave.fotosPendientes || []).filter(f => f.item === item).length;
    if (total >= 3) {
      toast('Ya hay 3 fotos de este ítem para el ave.', true);
      return;
    }
    if (archivo.size > 5 * 1024 * 1024) {
      toast('La imagen supera el máximo de 5 MB.', true);
      return;
    }

    if (!ave.id) {
      ave.fotosPendientes.push({ item, file: archivo, preview: URL.createObjectURL(archivo) });
      renderFotos();
      actualizarContadoresFotos();
      return;
    }

    const formulario = new FormData();
    formulario.append('id_ave', ave.id);
    formulario.append('item', item);
    formulario.append('archivo', archivo);
    try {
      const datos = await api(`/api/digestivo/evaluacion/${estado.idEvaluacion}/fotos`, {
        method: 'POST', body: formulario,
      });
      ave.fotos.push({ ...datos.foto, item });
      renderFotos();
      actualizarContadoresFotos();
      toast('Foto agregada.');
    } catch (error) {
      toast(error.message, true);
    }
  }

  async function borrarFoto(idFoto) {
    try {
      await api(`/api/digestivo/fotos/${idFoto}`, { method: 'DELETE' });
      const { numero, item } = estado.fotos;
      const ave = estado.aves.find(a => a.numero_ave === numero);
      if (ave) ave.fotos = (ave.fotos || []).filter(f => Number(f.id) !== Number(idFoto) || f.item !== item);
      renderFotos();
      actualizarContadoresFotos();
      toast('Foto eliminada.');
    } catch (error) {
      toast(error.message, true);
    }
  }

  /* ---------------- Observacion por ave ---------------- */

  function abrirObservacion(numero) {
    const ave = estado.aves.find(a => a.numero_ave === numero);
    if (!ave) return;
    estado.observacion.numero = numero;
    $('#modalObservacionLabel').textContent = `Observación del ave ${numero}`;
    $('#textoObservacion').value = ave.observacion || '';
    modal('modalObservacion').show();
  }

  function aplicarObservacion() {
    const numero = estado.observacion.numero;
    const ave = estado.aves.find(a => a.numero_ave === numero);
    if (!ave) return;
    ave.observacion = $('#textoObservacion').value.trim();
    modal('modalObservacion').hide();
    renderAves();
  }

  /* ---------------- Eliminar ---------------- */

  function abrirEliminar(idEvaluacion) {
    estado.eliminarId = idEvaluacion;
    $('#motivoEliminar').value = '';
    modal('modalEliminar').show();
  }

  async function confirmarEliminar() {
    if (!estado.eliminarId) return;
    const boton = $('#btnConfirmarEliminar');
    boton.disabled = true;
    try {
      await api(`${API}/${estado.eliminarId}`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ motivo: $('#motivoEliminar').value }),
      });
      modal('modalEliminar').hide();
      modal('modalRegistro').hide();
      modal('modalConsulta').hide();
      estado.idEvaluacion = null;
      estado.eliminarId = null;
      toast('Evaluación anulada. El lote quedó libre para volver a evaluarlo.');
      setTimeout(() => window.location.reload(), 900);
    } catch (error) {
      toast(error.message, true);
    } finally {
      boton.disabled = false;
    }
  }

  /* ---------------- Eventos ---------------- */

  function iniciar() {
    if (!cfg.puedeEditar) {
      $('#numAves').disabled = true;
      $('#btnGuardar').disabled = true;
    }

    $('#btnNuevoRegistro')?.addEventListener('click', abrirRegistro);
    $('#btnAbrirConsulta')?.addEventListener('click', abrirConsulta);
    $('#numAves')?.addEventListener('change', evento => cambiarCantidadAves(evento.target.value));
    $('#btnGuardar')?.addEventListener('click', guardar);
    $('#formRegistro')?.addEventListener('submit', evento => {
      evento.preventDefault();
      guardar(evento);
    });
    $('#formRegistro')?.addEventListener('keydown', evento => {
      if (evento.key === 'Enter' && evento.target.tagName === 'INPUT') {
        evento.preventDefault();
        guardar(evento);
      }
    });
    $('#btnEditarConsulta')?.addEventListener('click', () => {
      if (estado.consultaActual) abrirEdicion(estado.consultaActual.id);
    });
    $('#btnAnularConsulta')?.addEventListener('click', () => {
      if (estado.consultaActual) abrirEliminar(estado.consultaActual.id);
    });
    $('#btnEliminarRegistro')?.addEventListener('click', () => {
      if (estado.idEvaluacion) abrirEliminar(estado.idEvaluacion);
    });
    $('#btnConfirmarEliminar')?.addEventListener('click', confirmarEliminar);
    $('#btnGuardarObservacion')?.addEventListener('click', aplicarObservacion);
    const manejarFoto = evento => {
      const archivo = evento.target.files && evento.target.files[0];
      agregarFoto(archivo);
      evento.target.value = '';
    };
    $('#fotoGaleria')?.addEventListener('change', manejarFoto);
    $('#fotoCamara')?.addEventListener('change', manejarFoto);

    $('#loteRegistro')?.addEventListener('change', evento => {
      if (evento.target.value) {
        seleccionarLoteRegistro(Number(evento.target.value));
      } else {
        estado.lote = null;
        estado.peso = null;
        $('#pesoRegistro').value = '';
        $('#pesoOrigen').textContent = 'Fuente: semanal levante.';
      }
    });
    $('#loteConsulta')?.addEventListener('change', evento => {
      if (evento.target.value) seleccionarConsulta(Number(evento.target.value));
    });

    cargarTodo();
  }

  document.addEventListener('DOMContentLoaded', iniciar);
})();
