/* Evaluacion de sistema digestivo del ave - Semana 6. */
(function () {
  'use strict';

  const cfg = window.DG_CONFIG || { semana: 6, puedeEditar: false, puedeEliminar: false, consultaInicial: '' };
  const SEMANA = cfg.semana;
  const API = `/api/digestivo/semana-${SEMANA}`;
  const BASE_MODULO = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';
  const BASE_SEMANA = `${BASE_MODULO}/semana-${SEMANA}`;
  const BASE_FORMULARIO = `${BASE_SEMANA}/formulario`;
  const BASE_RESULTADO = `${BASE_SEMANA}/resultado`;
  const MODO = cfg.modo === 'formulario' ? 'formulario' : 'lista';

  const MAX_LADO_FOTO = 1600;
  const CALIDAD_FOTO = 0.78;
  const MAX_FOTO_ORIGINAL = 25 * 1024 * 1024;
  const MAX_FOTO_SERVIDOR = 5 * 1024 * 1024;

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

  const TITULO_INCOMPLETA = 'Evaluación incompleta: faltan datos en uno o más registros de ave. '
    + 'Haz clic en Ver o Editar para revisar.';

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
    eliminarId: null,
    guardando: false,
    comprimiendoFoto: false,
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
    if (n >= 2.00 && n < 3.50) return 'red';
    if (n >= 3.50 && n < 4.00) return 'yellow';
    if (n >= 4.00 && n <= 5.50) return 'green';
    return null;
  }

  function claseValor(color) {
    return color ? `dg-val dg-val-${color}` : 'dg-val dg-val-out';
  }

  function valorTabla(valor, decimales = 2, sufijo = '', color = undefined) {
    const n = num(valor);
    if (n == null || n <= 0) {
      if (color !== undefined) {
        return `<span class="dg-val dg-val-out">—${sufijo}</span>`;
      }
      return `—${sufijo}`;
    }
    if (color !== undefined) {
      return `<span class="${claseValor(color)}">${fmt(n, decimales)}${sufijo}</span>`;
    }
    return `${fmt(n, decimales)}${sufijo}`;
  }

  function celdaIncompleta(titulo = TITULO_INCOMPLETA) {
    return `<span class="dg-val dg-val-error" title="${esc(titulo)}" `
      + 'aria-label="Evaluación incompleta"></span>';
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
    let cache = null;
    try {
      cache = window.DigestivoOffline
        ? await window.DigestivoOffline.leerCatalogos(SEMANA)
        : null;
    } catch (e) {
      cache = null;
    }

    function aplicar(datosLotes, datosConsulta, datosEvaluaciones) {
      estado.lotesRegistro = datosLotes || [];
      estado.lotesConsulta = datosConsulta || [];
      estado.evaluaciones = datosEvaluaciones || [];
      renderTablaSemana();
      if (cfg.guardado) toast('Evaluación guardada correctamente.');
      if (cfg.anulado) toast('Evaluación anulada. El lote quedó libre para volver a evaluarlo.');
      if (cfg.consultaInicial) {
        const encontrado = estado.lotesConsulta.find(l => l.lote === cfg.consultaInicial);
        if (encontrado) {
          const select = $('#loteConsulta');
          if (select) {
            select.value = String(encontrado.id_evaluacion);
            if (window.refrescarLotePicker) window.refrescarLotePicker(select);
          }
          seleccionarConsulta(encontrado.id_evaluacion);
        } else {
          mostrarAvisoLote(cfg.consultaInicial);
        }
      }
    }

    try {
      const [registro, consulta, evaluaciones] = await Promise.all([
        api(`${API}/lotes?modo=registro&incluir_peso=1`),
        api(`${API}/lotes?modo=consulta&incluir_peso=1`),
        api(`${API}/evaluaciones`),
      ]);
      const datosCache = {
        lotesRegistro: registro.lotes || [],
        lotesConsulta: consulta.lotes || [],
        evaluaciones: evaluaciones.evaluaciones || [],
      };
      if (window.DigestivoOffline) {
        window.DigestivoOffline.guardarCatalogos(SEMANA, datosCache).catch(() => {});
      }
      aplicar(datosCache.lotesRegistro, datosCache.lotesConsulta, datosCache.evaluaciones);
      window.dispatchEvent(new Event('digestivo:online'));
    } catch (error) {
      if (cache && cache.datos) {
        aplicar(
          cache.datos.lotesRegistro,
          cache.datos.lotesConsulta,
          cache.datos.evaluaciones
        );
        const fecha = (cache.actualizado_en || '').slice(0, 10);
        toast(
          'Sin conexión. Usando datos guardados' +
          (fecha ? ' del ' + fecha : '') + '.',
          false
        );
        window.dispatchEvent(new Event('digestivo:offline'));
      } else {
        toast(error.message, true);
        window.dispatchEvent(new Event('digestivo:offline'));
        renderTablaSemana();
      }
    }
  }

  function renderTablaSemana() {
    const cuerpo = $('#tablaSemanaBody');
    if (!estado.evaluaciones.length) {
      cuerpo.innerHTML = '<tr><td colspan="9" class="dg-empty">Todavía no hay evaluaciones registradas en esta semana.</td></tr>';
      return;
    }
    cuerpo.innerHTML = estado.evaluaciones.map(e => {
      const p = e.promedios || {};
      let acciones = `<button type="button" class="btn btn-sm btn-outline-primary dg-icon-btn"
        data-ver="${e.id}" title="Ver evaluación" aria-label="Ver evaluación">
        <i class="fas fa-eye" aria-hidden="true"></i></button>`;
      if (cfg.puedeEditar) {
        acciones += ` <button type="button" class="btn btn-sm btn-outline-secondary dg-icon-btn"
          data-editar="${e.id}" title="Editar evaluación" aria-label="Editar evaluación">
          <i class="fas fa-pen" aria-hidden="true"></i></button>`;
      }
      if (cfg.puedeEliminar) {
        acciones += ` <button type="button" class="btn btn-sm btn-outline-danger dg-icon-btn"
          data-eliminar="${e.id}" title="Eliminar evaluación" aria-label="Eliminar evaluación">
          <i class="fas fa-trash" aria-hidden="true"></i></button>`;
      }
      const mollejaCelda = e.incompleta
        ? celdaIncompleta()
        : valorTabla(p.porc_molleja, 2, ' %', p.color_molleja);
      const intestinoCelda = e.incompleta
        ? celdaIncompleta()
        : valorTabla(p.ratio_intestino, 2, '', p.color_intestino);
      const fechaCelda = e.desfasada
        ? `<span class="dg-fecha-desfasada" title="Fecha desfasada; no entra en los promedios geométricos${e.fecha_referencia ? ' (semana del lote: ' + esc(e.fecha_referencia) + ')' : ''}">${esc(e.fecha)} <i class="fas fa-triangle-exclamation" aria-hidden="true"></i></span>`
        : esc(e.fecha);
      return `<tr class="${e.desfasada ? 'dg-fila-desfasada' : ''}">
        <td><strong>${esc(e.lote)}</strong></td>
        <td><span class="dg-dot ${dotVariedad(e.variedad)}" style="display:inline-block;margin-right:5px;"></span>${esc(e.variedad || '-')}</td>
        <td>${fechaCelda}</td>
        <td>${e.n_aves}</td>
        <td>${valorTabla(e.peso_prom_g, 0, ' g')}</td>
        <td>${valorTabla(p.indice_bursal, 2)}</td>
        <td>${mollejaCelda}</td>
        <td>${intestinoCelda}</td>
        <td class="dg-acciones">${acciones}</td>
      </tr>`;
    }).join('');

    $$('[data-ver]', cuerpo).forEach(boton => {
      boton.addEventListener('click', () => mostrarDetalle(Number(boton.dataset.ver), true));
    });
    $$('[data-editar]', cuerpo).forEach(boton => {
      boton.addEventListener('click', () => abrirEdicion(Number(boton.dataset.editar)));
    });
    $$('[data-eliminar]', cuerpo).forEach(boton => {
      boton.addEventListener('click', () => abrirEliminar(Number(boton.dataset.eliminar)));
    });
  }

  /* ---------------- Selector de lote ---------------- */

  function aplicarPeso(peso, origen, fecha) {
    estado.peso = { peso: peso, origen: origen || 'tabla', fecha: fecha || '' };
    $('#pesoRegistro').value = `${fmt(peso, 0)} g`;
    $('#pesoOrigen').textContent = `Fuente: semanal levante (${origen === 'real' ? 'peso real' : 'peso tabla'}${fecha ? ' · ' + fecha : ''}).`;
  }

  async function seleccionarLoteRegistro(id) {
    let lote = estado.lotesRegistro.find(l => Number(l.id) === Number(id));
    if (!lote && window.DigestivoOffline) {
      try {
        const cache = await window.DigestivoOffline.leerCatalogos(SEMANA);
        const lotesCache = (cache && cache.datos && cache.datos.lotesRegistro) || [];
        lote = lotesCache.find(l => Number(l.id) === Number(id));
        if (lote) estado.lotesRegistro.push(lote);
      } catch (e) {
        lote = null;
      }
    }
    if (!lote) return;
    estado.lote = lote;
    const cachePeso = lote.peso != null
      ? { peso: lote.peso, origen: lote.peso_origen || 'tabla', fecha: lote.peso_fecha || '' }
      : null;

    if (!navigator.onLine && cachePeso) {
      aplicarPeso(cachePeso.peso, cachePeso.origen, cachePeso.fecha);
      toast('Sin conexión: peso guardado en el dispositivo.', false);
      actualizarEstadoGuardar();
      return;
    }

    try {
      const datos = await api(`${API}/peso/${lote.id}`);
      aplicarPeso(datos.peso.peso, datos.peso.origen, datos.peso.fecha);
    } catch (error) {
      if (cachePeso) {
        aplicarPeso(cachePeso.peso, cachePeso.origen, cachePeso.fecha);
        toast('Sin conexión: usando el último peso guardado.', false);
      } else {
        estado.peso = null;
        $('#pesoRegistro').value = '';
        $('#pesoOrigen').textContent = 'Sin peso disponible en semanal levante.';
        toast(error.message, true);
        window.dispatchEvent(new Event('digestivo:offline'));
      }
    }
    actualizarEstadoGuardar();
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
    const rango = campo === 'longitud_intestino_cm'
      ? ' min="0" max="500" step="0.1"'
      : ' min="0"';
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
        <label class="dg-cell dg-cell-obs">
          <span class="dg-cell-label">Observación</span>
          <input class="form-control form-control-sm" data-observacion="${ave.numero_ave}"
                 maxlength="2000" value="${esc(ave.observacion || '')}"
                 placeholder="Observación (opcional)">
        </label>
      </div>`;
    }).join('');

    enlazarFilas();
    actualizarContadoresFotos();
    actualizarAlertaPocas();
    actualizarEstadoGuardar();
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
          actualizarEstadoGuardar();
        });
      });

      const obsInput = $('[data-observacion]', fila);
      if (obsInput) {
        obsInput.addEventListener('input', () => {
          ave.observacion = obsInput.value;
        });
      }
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
    const filaEliminar = $('#filaEliminarRegistro');
    if (filaEliminar) filaEliminar.style.display = 'none';
    const etiqueta = $('#modalRegistroLabel');
    if (etiqueta) {
      etiqueta.innerHTML = `
        <span class="page-icon dg-chicken-icon" style="width:32px;height:32px;box-shadow:none;">
          <img src="/static/img/digestivo/gallina_digestivo.png" alt="">
        </span> Registrar evaluación · Semana ${SEMANA}`;
    }
    const botonGuardar = $('#btnGuardar');
    if (botonGuardar) botonGuardar.innerHTML = '<i class="fas fa-save" aria-hidden="true"></i>';
    actualizarTituloFormulario(Boolean(cfg.evaluacionId));
    renderAves();
  }

  function actualizarTituloFormulario(editando) {
    const titulo = $('#formTitulo');
    if (titulo) titulo.textContent = `${editando ? 'Editar' : 'Registrar'} evaluación · Semana ${SEMANA}`;
    const crumb = $('#formCrumbAccion');
    if (crumb) crumb.textContent = `${editando ? 'Editar' : 'Registrar'} evaluación`;
    const botonGuardar = $('#btnGuardar');
    if (botonGuardar && editando) {
      botonGuardar.innerHTML = '<i class="fas fa-save" aria-hidden="true"></i>';
    }
  }

  function abrirRegistro() {
    if (!cfg.puedeEditar) {
      toast('No tienes permisos para registrar evaluaciones.', true);
      return;
    }
    window.location.href = BASE_FORMULARIO;
  }

  async function abrirEdicion(idEvaluacion) {
    if (!cfg.puedeEditar) {
      toast('No tienes permisos para editar evaluaciones.', true);
      return;
    }
    window.location.href = `${BASE_FORMULARIO}?id_evaluacion=${encodeURIComponent(idEvaluacion)}`;
  }

  function cargarFormulario(evaluacion) {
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

    // El lote del registro puede no venir en la lista de lotes activos.
    if (!estado.lotesRegistro.some(l => Number(l.id) === Number(evaluacion.id_lote))) {
      estado.lotesRegistro.unshift({
        id: evaluacion.id_lote, lote: evaluacion.lote,
        variedad: evaluacion.variedad, ya_evaluado: true,
      });
    }

    $('#fechaRegistro').value = evaluacion.fecha;
    $('#pesoRegistro').value = `${fmt(evaluacion.peso_prom_g, 0)} g`;
    $('#pesoOrigen').textContent = `Fuente: semanal levante (${evaluacion.peso_prom_origen === 'real' ? 'peso real' : 'peso tabla'}${evaluacion.peso_prom_fecha ? ' · ' + evaluacion.peso_prom_fecha : ''}).`;
    $('#observacionesRegistro').value = evaluacion.observaciones || '';

    const etiqueta = $('#modalRegistroLabel');
    if (etiqueta) {
      etiqueta.innerHTML = `
        <span class="page-icon dg-chicken-icon" style="width:32px;height:32px;box-shadow:none;">
          <img src="/static/img/digestivo/gallina_digestivo.png" alt="">
        </span> Editar evaluación · Semana ${SEMANA}`;
    }
    const filaEliminar = $('#filaEliminarRegistro');
    if (filaEliminar) filaEliminar.style.display = cfg.puedeEliminar ? 'block' : 'none';
    actualizarTituloFormulario(true);
    renderAves();
  }

  function leerAves() {
    return estado.aves.slice(0, estado.numAves).map(ave => {
      const fila = { numero_ave: ave.numero_ave, observacion: ave.observacion || '' };
      for (const campo of CAMPOS_NUMERICOS) fila[campo] = ave[campo];
      return fila;
    });
  }

  function validarFormularioCompleto() {
    const errores = [];
    if (!estado.lote) {
      errores.push('La selección de lote es requerida');
    }
    if (estado.lote && (!estado.peso || num(estado.peso.peso) == null)) {
      errores.push('El lote seleccionado no tiene peso registrado en semanal levante.');
    }
    if (!$('#fechaRegistro').value) {
      errores.push('La fecha de evaluación es requerida.');
    }
    if (!estado.numAves) {
      errores.push('La cantidad de aves es requerida.');
    }

    for (const ave of estado.aves.slice(0, estado.numAves)) {
      const faltantes = [];
      for (const campo of CAMPOS_NUMERICOS) {
        const valor = ave[campo];
        if (valor === '' || valor == null) {
          faltantes.push(ETIQUETAS[campo].toLowerCase());
          continue;
        }
        const numero = num(valor);
        if (numero == null) {
          errores.push(`${ETIQUETAS[campo]} no es un número válido en el ave ${ave.numero_ave}.`);
        } else if (numero < 0) {
          errores.push(`${ETIQUETAS[campo]} no puede ser negativo en el ave ${ave.numero_ave}.`);
        }
      }
      if (faltantes.length) {
        errores.push(
          `Ave ${ave.numero_ave}: falta ${faltantes.join(', ')}. `
          + 'Si deseas omitir un dato, escribe 0.'
        );
        continue;
      }

      const tamano = num(ave.tamano_bolsa);
      if (tamano != null && tamano !== 0) {
        if (!Number.isInteger(tamano)) {
          errores.push(
            `El tamaño de la bolsa debe ser un número entero entre 1 y 8 en el ave ${ave.numero_ave}, `
            + 'o escribe 0 para omitirlo.'
          );
        } else if (!(tamano >= 1 && tamano <= 8)) {
          errores.push(
            `El tamaño de la bolsa debe estar entre 1 y 8 en el ave ${ave.numero_ave}, `
            + 'o escribe 0 para omitirlo.'
          );
        }
      }
      const largoIntestino = num(ave.longitud_intestino_cm);
      if (largoIntestino != null && largoIntestino !== 0 && !(largoIntestino >= 1 && largoIntestino <= 500)) {
        errores.push(
          `La longitud del intestino debe estar entre 1 y 500 cm en el ave ${ave.numero_ave}, `
          + 'o escribe 0 para omitirla.'
        );
      }
      const ratio = calcularRatio(ave);
      if (ratio != null && (ratio < 2.00 || ratio > 5.50)) {
        errores.push(
          `La relación intestino 4 y 5x del ave ${ave.numero_ave} es ${ratio.toFixed(2)} `
          + 'y debe estar entre 2.00 y 5.50. Si deseas omitirla, usa 0 en el intestino '
          + 'o en la longitud del ave.'
        );
      }
      const molleja = calcularMolleja(ave);
      if (molleja != null && (molleja < 2.00 || molleja > 5.50)) {
        errores.push(
          `El % de molleja del ave ${ave.numero_ave} es ${molleja.toFixed(2)} `
          + 'y debe estar entre 2.00 y 5.50. Si deseas omitirlo, usa 0 en el peso '
          + 'de la molleja o del ave.'
        );
      }
    }
    return errores;
  }

  function mostrarErroresFormulario(errores) {
    const caja = $('#erroresFormulario');
    const lista = $('#erroresFormularioLista');
    if (!caja || !lista) {
      toast(errores[0] || 'Revisa los datos.', true);
      return;
    }
    lista.innerHTML = errores.map(error => `<li>${esc(error)}</li>`).join('');
    caja.hidden = false;
    caja.scrollIntoView({ behavior: 'smooth', block: 'center' });
    toast('Revisa los campos obligatorios.', true);
  }

  function ocultarErroresFormulario() {
    const caja = $('#erroresFormulario');
    if (caja) caja.hidden = true;
  }

  function actualizarEstadoGuardar() {
    // El botón Guardar permanece siempre habilitado. La validación se
    // ejecuta al hacer clic y los mensajes se muestran en pantalla.
    const boton = $('#btnGuardar');
    if (boton) boton.disabled = false;
  }

  async function guardar(evento) {
    if (evento && typeof evento.preventDefault === 'function') evento.preventDefault();
    if (estado.guardando) return;

    // Validar siempre antes de activar cualquier estado de carga.
    let errores = [];
    try {
      errores = validarFormularioCompleto();
    } catch (fallo) {
      toast('No se pudo validar el formulario. Revisa los datos.', true);
      return;
    }
    if (errores.length) {
      mostrarErroresFormulario(errores);
      return;
    }
    ocultarErroresFormulario();

    const boton = $('#btnGuardar');
    const htmlOriginal = boton ? boton.innerHTML : '';
    const titleOriginal = boton ? (boton.title || 'Guardar evaluación') : 'Guardar evaluación';
    estado.guardando = true;
    if (boton) {
      // Se mantiene habilitado: el guardia estado.guardando evita duplicados.
      boton.disabled = false;
      boton.setAttribute('aria-busy', 'true');
      boton.setAttribute('aria-label', 'Guardando evaluación');
      boton.title = 'Guardando evaluación…';
      boton.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span>';
    }

    const payload = {
      id_lote: estado.lote.id,
      lote: estado.lote.lote,
      variedad: estado.lote.variedad || '',
      fecha: $('#fechaRegistro').value,
      observaciones: $('#observacionesRegistro').value,
      aves: leerAves(),
    };
    const avesOffline = estado.aves.slice(0, estado.numAves).map(function (ave) {
      return Object.assign({}, ave, {
        fotosPendientes: ave.fotosPendientes || [],
      });
    });

    try {
      if (estado.editando && !navigator.onLine) {
        toast('La edición requiere conexión. Guarda una evaluación nueva offline.', true);
        return;
      }

      if (!navigator.onLine) {
        await guardarOffline(payload, avesOffline);
        await mostrarGuardadoOffline();
        return;
      }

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
      if (window.DigestivoOffline) {
        window.DigestivoOffline.borrarBorrador(SEMANA).catch(function () {});
      }
      const modalRegistro = document.getElementById('modalRegistro');
      if (modalRegistro) bootstrap.Modal.getOrCreateInstance(modalRegistro).hide();
      const codigos = [];
      const textoAvisos = (advertencias || []).join(' ').toLowerCase();
      if (textoAvisos.includes('menos de 3')) codigos.push('pocas_aves');
      if (textoAvisos.includes('fuera del rango')) codigos.push('fuera_rango');
      const aviso = codigos.length ? `?aviso=${codigos.join(',')}` : '';
      window.dispatchEvent(new Event('digestivo:online'));
      window.location.href = `${BASE_RESULTADO}/${idFinal}${aviso}`;
    } catch (fallo) {
      const sinRed = !navigator.onLine ||
        fallo.name === 'TypeError' ||
        /failed to fetch|networkerror|load failed/i.test(fallo.message || '');
      if (!estado.editando && sinRed) {
        window.dispatchEvent(new Event('digestivo:offline'));
        try {
          await guardarOffline(payload, avesOffline);
          await mostrarGuardadoOffline();
          return;
        } catch (errorOffline) {
          toast(errorOffline.message, true);
        }
      }
      toast(fallo.message || 'No se pudo guardar la evaluación.', true);
    } finally {
      estado.guardando = false;
      if (boton) {
        boton.innerHTML = htmlOriginal;
        boton.removeAttribute('aria-busy');
        boton.setAttribute('aria-label', 'Guardar evaluación');
        boton.title = titleOriginal;
        boton.disabled = false;
      }
    }
  }

  async function guardarOffline(payload, aves) {
    const offline = window.DigestivoOffline;
    if (!offline) throw new Error('Sin almacenamiento local disponible.');
    if (estado.lote && estado.lote.ya_evaluado) {
      throw new Error('Este lote ya tiene una evaluación registrada en esta semana.');
    }
    const cache = await offline.leerCatalogos(SEMANA);
    const evaluadas = (cache && cache.datos && cache.datos.evaluaciones) || [];
    if (evaluadas.some(function (e) {
      return Number(e.semana) === Number(SEMANA) &&
        (Number(e.id_lote) === Number(payload.id_lote) ||
         String(e.lote) === String(payload.lote));
    })) {
      throw new Error('Este lote ya tiene una evaluación registrada en esta semana.');
    }
    const duplicado = await offline.existeDuplicado(SEMANA, payload.id_lote);
    if (duplicado) {
      throw new Error(
        'Este lote ya tiene una evaluación pendiente de sincronizar en Semana ' +
        SEMANA + '.');
    }
    await offline.encolar(payload, aves, SEMANA);
  }

  async function mostrarGuardadoOffline() {
    const resumen = 'Lote <b>' + estado.lote.lote + '</b> · Semana ' + SEMANA +
      ' · ' + estado.numAves + ' ave(s)';
    await Swal.fire({
      icon: 'success',
      title: 'Guardada en el dispositivo',
      html: resumen + '<br><span style="font-size:.82rem;color:#5c646d">' +
        'Queda <b>pendiente de sincronizar</b> y se enviará automáticamente al volver la conexión.</span>',
      confirmButtonText: 'Ver todos los lotes',
      confirmButtonColor: '#2c3e50',
      allowOutsideClick: false,
      allowEscapeKey: false,
    });
    window.location.href = BASE_SEMANA;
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

  function actualizarUrlConsulta(valor) {
    try {
      const url = new URL(window.location.href);
      if (valor) url.searchParams.set('consultar', valor);
      else url.searchParams.delete('consultar');
      window.history.replaceState({}, '', url.toString());
    } catch (error) {
      /* La URL es solo una ayuda de navegación. */
    }
  }

  function actualizarSwitchSemana(lote) {
    $$('.dg-week-btn').forEach(boton => {
      if (boton.classList.contains('activo')) return;
      const destino = `${BASE_MODULO}/semana-${boton.dataset.semana}`;
      boton.href = lote ? `${destino}?consultar=${encodeURIComponent(lote)}` : destino;
    });
  }

  function mostrarAvisoLote(lote) {
    const aviso = $('#avisoLoteSemana');
    if (!aviso) return;
    const texto = $('#avisoLoteTexto');
    if (texto) {
      texto.textContent = `El lote ${lote} no tiene evaluación registrada en Semana ${SEMANA}.`;
    }
    const general = $('#vistaGeneral');
    const detalle = $('#vistaDetalle');
    if (general) general.hidden = false;
    if (detalle) detalle.hidden = true;
    const editar = $('#btnEditarConsulta');
    if (editar) editar.style.display = 'none';
    estado.consultaActual = null;
    aviso.hidden = false;
    actualizarSwitchSemana(lote);
  }

  function mostrarVistaGeneral() {
    const general = $('#vistaGeneral');
    const detalle = $('#vistaDetalle');
    if (general) general.hidden = false;
    if (detalle) detalle.hidden = true;
    estado.consultaActual = null;
    const aviso = $('#avisoLoteSemana');
    if (aviso) aviso.hidden = true;
    const editar = $('#btnEditarConsulta');
    if (editar) editar.style.display = 'none';
    const select = $('#loteConsulta');
    if (select && select.value) {
      select.value = '';
      if (window.refrescarLotePicker) window.refrescarLotePicker(select);
    }
    actualizarSwitchSemana('');
    actualizarUrlConsulta('');
  }

  async function mostrarDetalle(idEvaluacion, desplazar = false) {
    if (!idEvaluacion) {
      mostrarVistaGeneral();
      return;
    }
    const select = $('#loteConsulta');
    if (select) {
      select.value = String(idEvaluacion);
      if (window.refrescarLotePicker) window.refrescarLotePicker(select);
    }
    await seleccionarConsulta(idEvaluacion, desplazar);
  }

  async function seleccionarConsulta(idEvaluacion, desplazar = false) {
    if (!idEvaluacion) {
      mostrarVistaGeneral();
      return;
    }
    try {
      const datos = await api(`${API}/evaluacion/${idEvaluacion}`);
      const evaluacion = datos.evaluacion;
      estado.consultaActual = evaluacion;
      estado.eliminarId = evaluacion.id;
      const aviso = $('#avisoLoteSemana');
      if (aviso) aviso.hidden = true;
      const editar = $('#btnEditarConsulta');
      if (editar) {
        editar.href = `${BASE_FORMULARIO}?id_evaluacion=${evaluacion.id}`;
        editar.style.display = 'inline-flex';
      }
      actualizarSwitchSemana(evaluacion.lote);

      const select = $('#loteConsulta');
      if (select && String(select.value) !== String(idEvaluacion)) {
        select.value = String(idEvaluacion);
        if (window.refrescarLotePicker) window.refrescarLotePicker(select);
      }

      const general = $('#vistaGeneral');
      const detalle = $('#vistaDetalle');
      if (general) general.hidden = true;
      if (detalle) detalle.hidden = false;

      const titulo = $('#detalleTitulo');
      if (titulo) titulo.textContent = `Lote ${evaluacion.lote} · Semana ${SEMANA}`;
      const nota = $('#detalleNota');
      if (nota) {
        nota.textContent = `${evaluacion.variedad || 'Sin variedad'} · `
          + `${evaluacion.n_aves} ave(s) · Registro del ${evaluacion.fecha}`;
      }

      const contenedor = $('#consultaContenido');
      const promediosEval = evaluacion.promedios || {};
      let alertaFaltantes = '';
      if (evaluacion.incompleta) {
        const porAve = new Map();
        (evaluacion.faltantes || []).forEach(faltante => {
          if (!porAve.has(faltante.numero_ave)) porAve.set(faltante.numero_ave, []);
          porAve.get(faltante.numero_ave).push(faltante.etiqueta);
        });
        const listaFaltantes = Array.from(porAve.entries())
          .map(([numero, etiquetas]) => `<li>Ave ${numero}: ${etiquetas.map(esc).join(', ')}</li>`)
          .join('');
        alertaFaltantes = `<div class="alert alert-danger py-2 px-3 mt-2" style="font-size:.78rem;">
             <div>
               <i class="fas fa-triangle-exclamation me-1"></i>
               <strong>Evaluación incompleta.</strong> Faltan datos en uno o más registros de ave;
               esta evaluación no se incluye en los promedios geométricos.
             </div>
             <ul class="mb-0 ps-3 mt-1">${listaFaltantes}</ul>
           </div>`;
      } else {
        const faltantes = [];
        if (num(promediosEval.porc_molleja) == null) faltantes.push('% Molleja');
        if (num(promediosEval.ratio_intestino) == null) faltantes.push('Intestino 4 y 5x');
        if (faltantes.length) {
          alertaFaltantes = `<div class="alert alert-warning py-2 px-3 mt-2" style="font-size:.78rem;">
               <i class="fas fa-triangle-exclamation me-1"></i>
               Faltan datos de ${faltantes.join(' e ')}. Esta evaluación no se incluye en los promedios geométricos.
             </div>`;
        }
      }
      contenedor.innerHTML = `
        <div class="dg-consulta-resumen dg-detalle-resumen">
          <div class="dg-consulta-grid">
            <div><span>Lote</span><strong>${esc(evaluacion.lote)}</strong></div>
            <div><span>Peso promedio</span><strong>${fmt(evaluacion.peso_prom_g, 0)} g</strong></div>
            <div><span>Fecha</span><strong>${esc(evaluacion.fecha)}</strong></div>
            <div><span>Aves</span><strong>${evaluacion.n_aves}</strong></div>
          </div>
        </div>
        ${alertaFaltantes}
        <div class="dg-consulta-sub mt-3">Datos registrados</div>
        <div class="dg-scroll">${tablaHtml(evaluacion)}</div>
        <div class="dg-general mt-2">
          <strong>Observaciones generales:</strong>
          ${observacionHtml(evaluacion.observaciones, 'Observaciones generales')}
        </div>
        <div class="dg-legend">
          <span><span class="dg-dot" style="background:#e06666;"></span>2.00 – 3.49</span>
          <span><span class="dg-dot" style="background:#e0c24a;"></span>3.50 – 3.99</span>
          <span><span class="dg-dot" style="background:#6aa84f;"></span>4.00 – 5.50</span>
          <span class="text-muted">Solo % Molleja e Intestino 4 y 5x llevan color condicional.</span>
        </div>
        <div class="dg-consulta-sub mt-3">Fotos del registro</div>
        ${galeriaHtml(evaluacion)}`;
      enlazarObservacionesLectura(contenedor);
      $$('[data-foto-grande]', contenedor).forEach(elemento => {
        elemento.addEventListener('click', () => abrirFotoGrande(elemento.dataset.fotoGrande, elemento.dataset.titulo));
      });
      $('#btnAnularConsulta').style.display = cfg.puedeEliminar ? 'inline-flex' : 'none';
      actualizarUrlConsulta(evaluacion.lote);
      if (desplazar) {
        const selectorCard = $('.dg-card-consulta');
        if (selectorCard) selectorCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    } catch (error) {
      toast(error.message, true);
      mostrarVistaGeneral();
    }
  }

  function observacionHtml(texto, titulo, limite = 80) {
    if (!texto) return '<span class="text-muted">Sin observaciones</span>';
    const valor = String(texto);
    if (valor.length <= limite) {
      return `<span class="dg-obs-preview">${esc(valor)}</span>`;
    }
    return `<span class="dg-obs-preview">${esc(valor.slice(0, limite))}…</span>
      <button type="button" class="dg-obs-link" data-obs-titulo="${esc(titulo)}" data-obs-texto="${esc(valor)}">Ver más</button>`;
  }

  function abrirObservacionLectura(boton) {
    const modalEl = document.getElementById('modalVerObservacion');
    if (!modalEl) return;
    const titulo = boton.dataset.obsTitulo || 'Observaciones';
    const texto = boton.dataset.obsTexto || '';
    $('#modalVerObservacionLabel').textContent = titulo;
    $('#modalVerObservacionTexto').textContent = texto;
    bootstrap.Modal.getOrCreateInstance(modalEl).show();
  }

  function enlazarObservacionesLectura(raiz) {
    $$('.dg-obs-link', raiz || document).forEach(function (boton) {
      if (boton.dataset.obsListo === '1') return;
      boton.dataset.obsListo = '1';
      boton.addEventListener('click', function () {
        abrirObservacionLectura(boton);
      });
    });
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
        <td class="dg-obs-cell">${observacionHtml(ave.observacion, 'Observación del ave ' + ave.numero_ave)}</td>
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
          <td>Promedio</td><td>${valorTabla(p.peso_ave_g, 1)}</td><td>${valorTabla(p.longitud_ave_cm, 1)}</td>
          <td>${valorTabla(p.longitud_patas_cm, 1)}</td><td>${valorTabla(p.peso_bolsa_g, 2)}</td>
          <td>${valorTabla(p.indice_bursal, 2)}</td><td>${valorTabla(p.tamano_bolsa, 1)}</td>
          <td>${valorTabla(p.peso_bazo_g, 2)}</td><td>${valorTabla(p.longitud_intestino_cm, 1)}</td>
          <td>${valorTabla(p.peso_molleja_g, 2)}</td>
          <td>${valorTabla(p.porc_molleja, 2, ' %', p.color_molleja)}</td>
          <td>${valorTabla(p.ratio_intestino, 2, '', p.color_intestino)}</td>
          <td class="dg-obs-cell">-</td>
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
        <button type="button" class="dg-thumb-x" data-borrar-foto="${f.id}"
                title="Quitar foto" aria-label="Quitar foto">
          <i class="fas fa-xmark" aria-hidden="true"></i></button>
      </div>`),
      ...pendientes.map((f, indice) => `<div class="dg-thumb">
        <img src="${f.preview}" alt="Foto pendiente">
        <button type="button" class="dg-thumb-x" data-borrar-pendiente="${indice}"
                title="Quitar foto" aria-label="Quitar foto">
          <i class="fas fa-xmark" aria-hidden="true"></i></button>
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

  function mostrarProcesandoFoto(activo, texto = 'Comprimiendo imagen…') {
    const caja = $('#fotoProcesando');
    if (!caja) return;
    const etiqueta = $('#fotoProcesandoTexto');
    if (etiqueta) etiqueta.textContent = texto;
    caja.hidden = !activo;
  }

  function cargarImagen(archivo) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(archivo);
      const imagen = new Image();
      imagen.onload = () => {
        URL.revokeObjectURL(url);
        resolve(imagen);
      };
      imagen.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error('No se pudo leer la imagen.'));
      };
      imagen.src = url;
    });
  }

  async function comprimirImagen(archivo) {
    if (!archivo || !/^image\//i.test(archivo.type || '')) return archivo;
    // Los GIF se dejan intactos para no perder la animación.
    if (archivo.type === 'image/gif') return archivo;
    if (archivo.size <= 350 * 1024) return archivo;
    if (archivo.size > MAX_FOTO_ORIGINAL) {
      throw new Error('La imagen original supera los 25 MB. Usa una foto más liviana.');
    }

    let fuente = null;
    let ancho = 0;
    let alto = 0;
    if (window.createImageBitmap) {
      try {
        fuente = await createImageBitmap(archivo, { imageOrientation: 'from-image' });
        ancho = fuente.width;
        alto = fuente.height;
      } catch (error) {
        fuente = null;
      }
    }
    if (!fuente) {
      fuente = await cargarImagen(archivo);
      ancho = fuente.naturalWidth || fuente.width;
      alto = fuente.naturalHeight || fuente.height;
    }
    if (!ancho || !alto) {
      throw new Error('La imagen no tiene dimensiones válidas.');
    }

    const escala = Math.min(1, MAX_LADO_FOTO / Math.max(ancho, alto));
    const destinoAncho = Math.max(1, Math.round(ancho * escala));
    const destinoAlto = Math.max(1, Math.round(alto * escala));
    const canvas = document.createElement('canvas');
    canvas.width = destinoAncho;
    canvas.height = destinoAlto;
    const contexto = canvas.getContext('2d');
    if (!contexto) {
      throw new Error('El navegador no pudo procesar la imagen.');
    }
    contexto.fillStyle = '#ffffff';
    contexto.fillRect(0, 0, destinoAncho, destinoAlto);
    contexto.drawImage(fuente, 0, 0, destinoAncho, destinoAlto);
    if (typeof fuente.close === 'function') fuente.close();

    const blob = await new Promise(resolve => {
      canvas.toBlob(resolve, 'image/jpeg', CALIDAD_FOTO);
    });
    if (!blob) {
      throw new Error('No se pudo comprimir la imagen.');
    }
    if (blob.size >= archivo.size && archivo.size <= MAX_FOTO_SERVIDOR) {
      return archivo;
    }
    const nombre = `${(archivo.name || 'foto').replace(/\.[^.]+$/, '')}.jpg`;
    return new File([blob], nombre, { type: 'image/jpeg', lastModified: Date.now() });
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
    if (estado.comprimiendoFoto) {
      toast('Espera a que termine de procesar la imagen anterior.', true);
      return;
    }

    estado.comprimiendoFoto = true;
    mostrarProcesandoFoto(true, 'Comprimiendo imagen…');
    let archivoFinal = archivo;
    try {
      archivoFinal = await comprimirImagen(archivo);
    } catch (error) {
      console.warn('[DIGESTIVO] No se pudo comprimir la foto:', error);
      if (archivo.size > MAX_FOTO_SERVIDOR) {
        toast(error.message || 'No se pudo comprimir la imagen y supera 5 MB.', true);
        estado.comprimiendoFoto = false;
        mostrarProcesandoFoto(false);
        return;
      }
      toast('No se pudo comprimir; se usará la imagen original.', true);
    }

    if (archivoFinal.size > MAX_FOTO_SERVIDOR) {
      toast('La imagen comprimida sigue superando 5 MB. Intenta con otra foto.', true);
      estado.comprimiendoFoto = false;
      mostrarProcesandoFoto(false);
      return;
    }
    if (archivoFinal !== archivo && archivoFinal.size < archivo.size) {
      const antes = Math.max(1, Math.round(archivo.size / 1024));
      const despues = Math.max(1, Math.round(archivoFinal.size / 1024));
      toast(`Imagen comprimida: ${antes} KB → ${despues} KB.`);
    }

    if (!ave.id) {
      ave.fotosPendientes.push({
        item,
        file: archivoFinal,
        preview: URL.createObjectURL(archivoFinal),
      });
      renderFotos();
      actualizarContadoresFotos();
      estado.comprimiendoFoto = false;
      mostrarProcesandoFoto(false);
      return;
    }

    mostrarProcesandoFoto(true, 'Subiendo foto…');
    const formulario = new FormData();
    formulario.append('id_ave', ave.id);
    formulario.append('item', item);
    formulario.append('archivo', archivoFinal);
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
    } finally {
      estado.comprimiendoFoto = false;
      mostrarProcesandoFoto(false);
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
      const modalRegistro = document.getElementById('modalRegistro');
      if (modalRegistro) bootstrap.Modal.getOrCreateInstance(modalRegistro).hide();
      estado.idEvaluacion = null;
      estado.eliminarId = null;
      window.location.href = `${BASE_SEMANA}?anulado=1`;
    } catch (error) {
      toast(error.message, true);
    } finally {
      boton.disabled = false;
    }
  }

  /* ---------------- Eventos ---------------- */

  /* ---------------- Arranque ---------------- */

  function enlazarFotos() {
    const manejarFoto = evento => {
      const archivo = evento.target.files && evento.target.files[0];
      agregarFoto(archivo);
      evento.target.value = '';
    };
    $('#fotoGaleria')?.addEventListener('change', manejarFoto);
    $('#fotoCamara')?.addEventListener('change', manejarFoto);
  }

  function enlazarLoteRegistro() {
    $('#loteRegistro')?.addEventListener('change', evento => {
      if (evento.target.value) {
        seleccionarLoteRegistro(Number(evento.target.value));
      } else {
        estado.lote = null;
        estado.peso = null;
        $('#pesoRegistro').value = '';
        $('#pesoOrigen').textContent = 'Fuente: semanal levante.';
        actualizarEstadoGuardar();
      }
    });
  }

  function lotesDelSelect() {
    const select = $('#loteRegistro');
    if (!select) return [];
    return $$('option', select).filter(function (op) {
      return op.value;
    }).map(function (op) {
      return {
        id: Number(op.value),
        lote: op.dataset.etiqueta || op.textContent.split(' · ')[0].trim(),
        variedad: op.dataset.variedad || '',
        estado: op.dataset.estado || 'ACTIVO',
        ya_evaluado: op.dataset.yaEvaluado === '1',
        peso: op.dataset.peso ? Number(op.dataset.peso) : null,
        peso_origen: op.dataset.pesoOrigen || null,
        peso_fecha: op.dataset.pesoFecha || null,
      };
    });
  }

  async function guardarCatalogoFormulario(lista) {
    if (!window.DigestivoOffline || !lista || !lista.length) return;
    try {
      const previo = await window.DigestivoOffline.leerCatalogos(SEMANA);
      const datosPrevios = (previo && previo.datos) || {};
      await window.DigestivoOffline.guardarCatalogos(SEMANA, {
        lotesRegistro: lista,
        lotesConsulta: datosPrevios.lotesConsulta || [],
        evaluaciones: datosPrevios.evaluaciones || []
      });
    } catch (e) {}
  }

  async function marcarPendientesOffline() {
    if (!window.DigestivoOffline || !window.DigestivoOffline.pendientes) return;
    let pendientes = [];
    try {
      pendientes = await window.DigestivoOffline.pendientes();
    } catch (e) {
      return;
    }
    const ids = new Set(
      pendientes
        .filter(function (p) { return Number(p.semana) === Number(SEMANA); })
        .map(function (p) { return Number(p.datos && p.datos.id_lote); })
        .filter(function (n) { return !Number.isNaN(n); })
    );
    if (!ids.size) return;
    estado.lotesRegistro.forEach(function (lote) {
      if (ids.has(Number(lote.id))) {
        lote.ya_evaluado = true;
        lote.pendiente_offline = true;
      }
    });
    const select = $('#loteRegistro');
    if (!select) return;
    Array.from(select.options).forEach(function (opt) {
      if (!ids.has(Number(opt.value))) return;
      opt.dataset.yaEvaluado = '1';
      opt.dataset.pendienteOffline = '1';
      if (!/Pendiente offline/i.test(opt.textContent)) {
        opt.textContent = opt.textContent.trim() + ' · Pendiente offline';
      }
    });
    if (select.lpRefrescar) select.lpRefrescar();
  }

  async function iniciarFormulario() {
    if (!cfg.puedeEditar) {
      $$('#formRegistro input, #formRegistro select, #formRegistro textarea').forEach(campo => {
        campo.disabled = true;
      });
    }
    $('#numAves')?.addEventListener('change', evento => cambiarCantidadAves(evento.target.value));
    $('#fechaRegistro')?.addEventListener('input', actualizarEstadoGuardar);
    $('#fechaRegistro')?.addEventListener('change', actualizarEstadoGuardar);
    $('#formRegistro')?.addEventListener('submit', evento => {
      evento.preventDefault();
      guardar(evento);
    });
    $('#formRegistro')?.addEventListener('input', ocultarErroresFormulario);
    $('#formRegistro')?.addEventListener('change', ocultarErroresFormulario);
    $('#formRegistro')?.addEventListener('keydown', evento => {
      if (evento.key === 'Enter' && evento.target.tagName === 'INPUT'
          && !evento.target.closest('.lp-popover')) {
        evento.preventDefault();
        guardar(evento);
      }
    });
    $('#btnEliminarRegistro')?.addEventListener('click', () => {
      if (estado.idEvaluacion) abrirEliminar(estado.idEvaluacion);
    });
    $('#btnConfirmarEliminar')?.addEventListener('click', confirmarEliminar);
    enlazarFotos();
    enlazarLoteRegistro();

    limpiarFormulario();

    try {
      const [lotes, datos] = await Promise.all([
        api(`${API}/lotes?modo=registro&incluir_peso=1`).catch(() => ({ lotes: [] })),
        cfg.evaluacionId ? api(`${API}/evaluacion/${cfg.evaluacionId}`) : Promise.resolve(null),
      ]);
      let lista = lotes.lotes || [];
      if (!lista.length && window.DigestivoOffline) {
        try {
          const cache = await window.DigestivoOffline.leerCatalogos(SEMANA);
          lista = (cache && cache.datos && cache.datos.lotesRegistro) || [];
        } catch (e) {
          lista = [];
        }
      }
      estado.lotesRegistro = lista.length ? lista : lotesDelSelect();
      await guardarCatalogoFormulario(estado.lotesRegistro);
      await marcarPendientesOffline();
      if (datos && datos.evaluacion) {
        cargarFormulario(datos.evaluacion);
      } else if (cfg.loteInicial) {
        const select = $('#loteRegistro');
        if (select) {
          select.value = String(cfg.loteInicial);
          if (window.refrescarLotePicker) window.refrescarLotePicker(select);
          seleccionarLoteRegistro(Number(cfg.loteInicial));
        }
      }
    } catch (error) {
      let cache = null;
      try {
        cache = window.DigestivoOffline
          ? await window.DigestivoOffline.leerCatalogos(SEMANA)
          : null;
      } catch (e) {
        cache = null;
      }
      estado.lotesRegistro = (cache && cache.datos && cache.datos.lotesRegistro) ||
        lotesDelSelect();
      await marcarPendientesOffline();
      if (cfg.loteInicial) {
        const select = $('#loteRegistro');
        if (select) {
          select.value = String(cfg.loteInicial);
          if (window.refrescarLotePicker) window.refrescarLotePicker(select);
          seleccionarLoteRegistro(Number(cfg.loteInicial));
        }
      }
      toast('Sin conexión: usando los lotes guardados en el dispositivo.', false);
      window.dispatchEvent(new Event('digestivo:offline'));
    }
  }

  function iniciar() {
    if (MODO === 'formulario') {
      iniciarFormulario();
      return;
    }

    $('#btnNuevoRegistro')?.addEventListener('click', abrirRegistro);
    $('#btnAnularConsulta')?.addEventListener('click', () => {
      if (estado.consultaActual) abrirEliminar(estado.consultaActual.id);
    });
    $('#btnConfirmarEliminar')?.addEventListener('click', confirmarEliminar);
    $('#btnTodosLotes')?.addEventListener('click', mostrarVistaGeneral);
    $('#btnAvisoTodos')?.addEventListener('click', mostrarVistaGeneral);
    enlazarFotos();

    $('#loteConsulta')?.addEventListener('change', evento => {
      if (!evento.target.value) {
        mostrarVistaGeneral();
        return;
      }
      mostrarDetalle(Number(evento.target.value));
    });

    cargarTodo();
  }

  document.addEventListener('DOMContentLoaded', iniciar);
})();
