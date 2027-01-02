/* Listado histórico de Serologías: bloques tipo Excel, gráficos y modales. */
(function () {
  'use strict';

  const pagina = document.getElementById('serPaginaListado');
  if (!pagina) return;

  const apiBase = pagina.dataset.apiMediciones || '/api/serologias/mediciones';
  const puedeEditar = pagina.dataset.puedeEditar === '1';
  const puedeEliminar = pagina.dataset.puedeEliminar === '1';
  const urlEdicionTpl = pagina.dataset.urlEdicionTpl ||
    '/api/serologias/mediciones/0/edicion';
  const pgResaltadoTpl = pagina.dataset.urlPgResaltadoTpl ||
    '/proceso-seguimiento-lotes/serologias/api/mediciones/0/pg-resaltado';
  const resaltadoTpl = pagina.dataset.urlResaltadoTpl ||
    '/proceso-seguimiento-lotes/serologias/api/mediciones/0/resaltado';
  const urlFiltrosDisponibles = pagina.dataset.urlFiltrosDisponibles ||
    '/api/serologias/filtros-disponibles';
  const urlAnalisis = pagina.dataset.urlAnalisis ||
    '/proceso-seguimiento-lotes/serologias/api/analisis-enfermedad-lote';
  const urlXEnfermedad = pagina.dataset.urlXEnfermedad ||
    '/proceso-seguimiento-lotes/serologias/api/serologias-x-enfermedad';
  const urlVistaGeneral = pagina.dataset.urlVistaGeneral ||
    '/proceso-seguimiento-lotes/serologias/api/vista-general';
  const urlExtraerPdf = pagina.dataset.urlExtraerPdf ||
    '/api/serologias/extraer-pdf';
  const urlLoteHistorico = pagina.dataset.urlLoteHistorico ||
    '/api/serologias/lotes/0/historico-reciente';
  const urlVerificarDuplicado = pagina.dataset.urlVerificarDuplicado ||
    '/api/serologias/mediciones/verificar-duplicado';

  let datosVista = { filas: [], bloques: [], grupos: [], pares_enfermedad_kit: 0 };
  const datosEl = document.getElementById('serDatosVista');
  if (datosEl) {
    try {
      datosVista = JSON.parse(datosEl.textContent || '{}');
    } catch (error) {
      datosVista = { filas: [], bloques: [], grupos: [], pares_enfermedad_kit: 0 };
    }
  }
  datosVista.filas = Array.isArray(datosVista.filas) ? datosVista.filas : [];
  datosVista.bloques = Array.isArray(datosVista.bloques) ? datosVista.bloques : [];
  datosVista.grupos = Array.isArray(datosVista.grupos) ? datosVista.grupos : [];

  let filasPorId = new Map();
  let filasPorGrupo = new Map();
  let filasPorBloque = new Map();
  let filasPorLote = new Map();
  let bloquesPorClave = new Map();
  let gruposPorClave = new Map();
  let detallesPorId = new Map();
  let tokenDetalle = 0;
  let observadorLateralGraficos = null;
  let frameOcultarTooltips = 0;
  let inicializarOpcionesDiferidas = null;
  let resumenListadoListo = false;

  function sincronizarMapasDatosVista() {
    filasPorId = new Map();
    filasPorGrupo = new Map();
    filasPorBloque = new Map();
    filasPorLote = new Map();
    (datosVista.filas || []).forEach(function (fila) {
      filasPorId.set(Number(fila.id), fila);
      const grupoClave = String(fila.grupo_clave || '');
      if (grupoClave) {
        if (!filasPorGrupo.has(grupoClave)) filasPorGrupo.set(grupoClave, []);
        filasPorGrupo.get(grupoClave).push(fila);
      }
      const bloqueClave = String(fila.bloque_clave || '');
      if (bloqueClave) {
        if (!filasPorBloque.has(bloqueClave)) filasPorBloque.set(bloqueClave, []);
        filasPorBloque.get(bloqueClave).push(fila);
      }
      const loteId = Number(fila.id_lote || 0);
      if (loteId) {
        if (!filasPorLote.has(loteId)) filasPorLote.set(loteId, []);
        filasPorLote.get(loteId).push(fila);
      }
    });
    bloquesPorClave = new Map();
    (datosVista.bloques || []).forEach(function (bloque) {
      bloquesPorClave.set(String(bloque.clave), bloque);
    });
    gruposPorClave = new Map();
    (datosVista.grupos || []).forEach(function (grupo) {
      gruposPorClave.set(String(grupo.clave), grupo);
    });
    detallesPorId = new Map();
  }
  sincronizarMapasDatosVista();

  const LABELS_HIST = Array.from({ length: 19 }, function (_, i) { return String(i); });
  const AZUL_BARRA = '#2563EB';
  const AZUL_BARRA_BORDE = '#1D4ED8';
  const AZUL_BARRA_HOVER = '#1E40AF';
  const AZUL_PALETA = ['#93C5FD', '#60A5FA', '#3B82F6', '#2563EB', '#1D4ED8', '#1E40AF', '#1E3A8A'];
  const AZUL_COMPARACION = [
    { fondo: AZUL_BARRA, borde: AZUL_BARRA_BORDE, hover: AZUL_BARRA_HOVER }
  ];
  const BREAKPOINT_LATERAL = 1100;
  const ALTURA_LATERAL_MIN = 34;
  const ALTURA_LATERAL_MAX = 340;
  const ALTURA_LATERAL_APILADA = 146;
  const graficos = {
    resumenHist: null,
    resumenEvolucion: null,
    detalle: null,
    bloqueHist: null,
    bloqueEvolucion: null,
    histogramaIndividual: null,
    analisis: null,
    xEnfermedad: null,
    laterales: []
  };
  let estadoDetalle = null;
  let estadoBloque = null;
  let estadoHistograma = null;
  let estadoDetalleEditando = false;
  let datosEdicionDetalle = null;
  let detalleFilaExterna = null;
  let tokenEdicionDetalle = 0;
  let inlineGuardando = false;
  let inlineSemanaAuto = false;
  let inlineExtraccionToken = 0;
  let inlineHistorico = { token: 0, abort: null, idLote: '', datos: null, cargando: false, error: false };
  let inlineDuplicado = {
    token: 0, abort: null, timer: 0,
    bloqueante: false, permitido: false, mensaje: '', existente: null
  };
  let observadorResizeBloques = null;
  let temporizadorAjusteLaterales = null;
  let temporizadorResizeAnalisis = null;
  let popoverPg = null;
  let celdaPgActiva = null;
  const estadoAnalisis = {
    datos: null,
    cargando: false,
    abort: null,
    token: 0,
    enfermedadId: null,
    loteIds: [],
    lotesExplicitos: false,
    kitId: null,
    semanaDesde: null,
    semanaHasta: null,
    metaGrafico: null,
    vistaActual: 'listado',
    reseleccionarTodos: false
  };
  let exportandoPdfVista = false;
  let timerSemanaAnalisis = 0;


  function escaparHtml(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatMiles(valor, decimales) {
    const numero = Number(valor);
    if (!isFinite(numero)) return '—';
    const dec = Number.isInteger(decimales) ? decimales : 0;
    return numero.toLocaleString('en-US', {
      minimumFractionDigits: dec,
      maximumFractionDigits: dec
    });
  }

  function numeroODash(valor, decimales) {
    if (valor == null || valor === '') return '—';
    const numero = Number(valor);
    if (!isFinite(numero)) return '—';
    return formatMiles(numero, decimales);
  }

  function referenciaPromedioAnalisis(refs) {
    if (!refs) return null;
    const valor = refs.ref_promedio != null ? refs.ref_promedio : refs.ref_prom_pg;
    return valor == null ? null : valor;
  }

  function formatoEjeCompacto(valor) {
    const numero = Number(valor);
    if (!isFinite(numero)) return '';
    const absoluto = Math.abs(numero);
    if (absoluto >= 1000) {
      const escalado = numero / 1000;
      const decimales = Math.abs(escalado) >= 100 ? 0 : 1;
      return escalado.toFixed(decimales).replace(/\.0$/, '') + 'k';
    }
    return formatMiles(numero);
  }

  function coloresExcel() {
    return coloresTema();
  }

  function coloresTema() {
    const oscuro = temaOscuro();
    return {
      primary: AZUL_BARRA,
      border: AZUL_BARRA_BORDE,
      hover: AZUL_BARRA_HOVER,
      primarySoft: 'rgba(37, 99, 235, 0.15)',
      min: AZUL_BARRA,
      max: AZUL_BARRA,
      cv: AZUL_BARRA,
      rangeFill: 'rgba(37, 99, 235, 0.14)',
      grid: oscuro ? 'rgba(184, 195, 207, 0.16)' : 'rgba(70, 80, 90, 0.14)',
      text: oscuro ? '#dbe3ea' : '#46505a',
      muted: oscuro ? '#8b97a5' : '#6b7480',
      tooltipBg: oscuro ? '#0f1419' : '#1f2937',
      tooltipInk: '#ffffff'
    };
  }

  const ORDEN_ENFERMEDAD_PRIORIDAD = { IBV: 1, ILT: 2, NDV: 3 };

  function compararEnfermedadesFiltro(a, b) {
    const codigoA = String((a && a.codigo) || '').trim().toUpperCase();
    const codigoB = String((b && b.codigo) || '').trim().toUpperCase();
    const prioridadA = ORDEN_ENFERMEDAD_PRIORIDAD[codigoA] || 4;
    const prioridadB = ORDEN_ENFERMEDAD_PRIORIDAD[codigoB] || 4;
    if (prioridadA !== prioridadB) return prioridadA - prioridadB;
    if (codigoA !== codigoB) return codigoA < codigoB ? -1 : 1;
    const nombreA = String((a && a.nombre) || '').trim().toUpperCase();
    const nombreB = String((b && b.nombre) || '').trim().toUpperCase();
    if (nombreA !== nombreB) return nombreA < nombreB ? -1 : 1;
    return Number((a && a.id) || 0) - Number((b && b.id) || 0);
  }

  function formatearVariedadCorta(variedad) {
    const texto = String(variedad || '').trim();
    if (!texto) return '';
    const upper = texto.toUpperCase();
    if (upper.indexOf('HY LINE') !== -1 || upper.indexOf('HY-LINE') !== -1) return 'Hy-Line';
    if (upper.indexOf('LOHMANN') !== -1) return 'Lohmann';
    return texto.length > 18 ? texto.slice(0, 17).trim() + '?' : texto;
  }

  function crearMapaMetaLotes(data) {
    const mapa = {};
    function agregar(id, obj) {
      if (id == null || id === '') return;
      const clave = String(id);
      const base = mapa[clave] || {};
      if (obj) {
        const variedad = String(obj.variedad || '').trim();
        if (variedad) base.variedad = variedad;
        const galpon = String(obj.galpon || obj.sububicacion_galpon || '').trim();
        if (galpon) base.galpon = galpon;
        if (obj.marca_galpon != null) base.marca_galpon = String(obj.marca_galpon || '').trim();
        if (obj.nombre || obj.lote) base.nombre = String(obj.nombre || obj.lote || '').trim();
        if (obj.fecha_encasetamiento) base.fecha_encasetamiento = String(obj.fecha_encasetamiento).slice(0, 10);
        if (obj.fecha_recepcion) base.fecha_recepcion = String(obj.fecha_recepcion).slice(0, 10);
        if (obj.fecha_base) base.fecha_base = String(obj.fecha_base).slice(0, 10);
      }
      mapa[clave] = base;
    }
    if (data && data.lotes_meta && typeof data.lotes_meta === 'object') {
      Object.keys(data.lotes_meta).forEach(function (clave) {
        agregar(clave, data.lotes_meta[clave]);
      });
    }
    if (data && Array.isArray(data.lotes)) {
      data.lotes.forEach(function (lote) { agregar(lote.id, lote); });
    }
    const seleccion = data && data.seleccion_actual ? data.seleccion_actual : null;
    if (seleccion && Array.isArray(seleccion.lotes_ordenados)) {
      seleccion.lotes_ordenados.forEach(function (lote) { agregar(lote.id, lote); });
    }
    if (seleccion && seleccion.lotes_meta && typeof seleccion.lotes_meta === 'object') {
      Object.keys(seleccion.lotes_meta).forEach(function (clave) {
        agregar(clave, seleccion.lotes_meta[clave]);
      });
    }
    return mapa;
  }

  function fechaCronologicaInfo(info) {
    if (!info) return '';
    return String(
      info.fecha_encasetamiento || info.fecha_recepcion || info.fecha_base || ''
    ).slice(0, 10);
  }

  function compararInfoLotesCronologico(a, b) {
    const infoA = a || {};
    const infoB = b || {};
    const fechaA = fechaCronologicaInfo(infoA);
    const fechaB = fechaCronologicaInfo(infoB);
    if (fechaA && fechaB && fechaA !== fechaB) return fechaA < fechaB ? -1 : 1;
    if (fechaA && !fechaB) return -1;
    if (!fechaA && fechaB) return 1;
    const nombreA = String(infoA.nombre || infoA.lote_nombre || infoA.lote || '');
    const nombreB = String(infoB.nombre || infoB.lote_nombre || infoB.lote || '');
    const natural = compararLotesNatural(nombreA, nombreB);
    if (natural) return natural;
    return (Number(infoA.id || infoA.lote_id || 0)) - (Number(infoB.id || infoB.lote_id || 0));
  }

  function ordenarIdsLotesCronologico(ids, infoMap) {
    const mapa = infoMap instanceof Map
      ? infoMap
      : new Map(Object.entries(infoMap || {}).map(function (par) {
        return [Number(par[0]), par[1]];
      }));
    return (Array.isArray(ids) ? ids : []).slice().sort(function (a, b) {
      const infoA = Object.assign({ id: Number(a) }, mapa.get(Number(a)) || {});
      const infoB = Object.assign({ id: Number(b) }, mapa.get(Number(b)) || {});
      return compararInfoLotesCronologico(infoA, infoB);
    });
  }

  function formatearMortalidadPct(valor) {
    if (valor == null || valor === '') return '—';
    const numero = Number(valor);
    if (!isFinite(numero)) return '—';
    return numero.toLocaleString('en-US', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }) + '%';
  }

  function construirHtmlTooltipMedicion(punto, info) {
    const datos = punto || {};
    const contexto = info || {};
    const meta = contexto.meta || {};
    const lote = String(contexto.loteNombre || datos.lote_nombre || '');
    const semana = contexto.semana != null ? contexto.semana : datos.semana;
    const filas = [
      ['Variedad:', String(meta.variedad || '').trim() || '—'],
      ['Marca galpón:', String(meta.marca_galpon || meta.marcaGalpon || '').trim() || '—'],
      ['MediaG:', numeroODash(datos.media_g, 1)],
      ['Fecha:', String(datos.fecha_display || datos.fecha || '—')],
      ['%CV:', datos.cv_pct != null ? numeroODash(datos.cv_pct, 2) + '%' : '—'],
      ['Mortalidad semanal:', formatearMortalidadPct(datos.mortalidad_semanal)],
      ['Mortalidad acumulada:', formatearMortalidadPct(datos.mortalidad_acumulada)]
    ];
    return '<div class="ser-chart-tip-title">Lote ' + escaparHtml(lote) +
      ' \u00b7 Semana ' + escaparHtml(String(semana == null ? '' : semana)) + '</div>' +
      '<div class="ser-chart-tip-list">' +
      filas.map(function (fila) {
        return '<div class="ser-chart-tip-row"><span>' + escaparHtml(fila[0]) +
          '</span><strong>' + escaparHtml(fila[1]) + '</strong></div>';
      }).join('') +
      '</div>';
  }

  function obtenerMetaLoteVista(idLote, loteNombre) {
    const id = Number(idLote);
    let item = null;
    if (id && Array.isArray(datosVista.lotes)) {
      item = datosVista.lotes.find(function (l) { return Number(l.id_lote) === id; }) || null;
    }
    if (!item && id && datosVista.lotes_meta && datosVista.lotes_meta[String(id)]) {
      item = datosVista.lotes_meta[String(id)];
    }
    if (!item && loteNombre && Array.isArray(datosVista.lotes)) {
      item = datosVista.lotes.find(function (l) {
        return String(l.lote || '') === String(loteNombre);
      }) || null;
    }
    const meta = {};
    if (item) {
      const variedad = String(item.variedad || '').trim();
      if (variedad) meta.variedad = variedad;
      const galpon = String(item.galpon || item.sububicacion_galpon || '').trim();
      if (galpon) meta.galpon = galpon;
    }
    return meta;
  }

  function textoMetaCompacto(meta) {
    if (!meta) return '';
    const partes = [];
    if (meta.galpon) partes.push(String(meta.galpon).trim());
    const variedad = formatearVariedadCorta(meta.variedad);
    if (variedad) partes.push(variedad);
    return partes.filter(Boolean).join(' ? ');
  }

  function textoEtiquetaEjeAnalisis(segmento) {
    const meta = segmento && segmento.meta ? segmento.meta : null;
    const galpon = meta && meta.galpon ? String(meta.galpon).trim() : '';
    if (galpon) return galpon;
    return String(segmento && segmento.loteNombre || '').trim();
  }

  function techoEscalaAnalisis(chart) {
    if (!chart || !chart.data || !Array.isArray(chart.data.datasets)) return 1;
    let maxVisible = 0;
    let hayVisible = false;
    chart.data.datasets.forEach(function (dataset, indice) {
      let visible = true;
      try { visible = chart.isDatasetVisible(indice); } catch (error) { visible = true; }
      if (!visible) return;
      const datos = Array.isArray(dataset.data) ? dataset.data : [];
      datos.forEach(function (valor) {
        if (valor == null || valor === '') return;
        const numero = Number(valor);
        if (!isFinite(numero)) return;
        hayVisible = true;
        if (numero > maxVisible) maxVisible = numero;
      });
    });
    if (!hayVisible || maxVisible <= 0) return 1;
    return maxVisible * 1.03;
  }

  function colorTextoContraste(hex) {
    const limpio = String(hex || '').replace('#', '');
    if (limpio.length !== 6) return '#ffffff';
    const r = parseInt(limpio.slice(0, 2), 16);
    const g = parseInt(limpio.slice(2, 4), 16);
    const b = parseInt(limpio.slice(4, 6), 16);
    const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return lum > 0.62 ? '#111111' : '#ffffff';
  }

  function enRangoSombra(bloque, indice) {
    if (!bloque || bloque.ref_inicio == null || bloque.ref_fin == null) return false;
    const inicio = Number(bloque.ref_inicio);
    const fin = Number(bloque.ref_fin);
    return indice >= inicio && indice <= fin;
  }

  function claseSombraBloque(bloque) {
    if (!bloque || !bloque.ref_tono) return '';
    if (bloque.ref_tono === 'salmon') return ' ser-ref-salmon';
    if (bloque.ref_tono === 'amber') return ' ser-ref-amber';
    return '';
  }

  function miniHistograma(valores, prefijo, ancho, alto) {
    const anchoSvg = Number(ancho) || 104;
    const altoSvg = Number(alto) || 18;
    const lista = (Array.isArray(valores) ? valores : []).map(function (valor) {
      return Math.max(0, Math.trunc(Number(valor) || 0));
    });
    const maxV = lista.reduce(function (maximo, valor) { return valor > maximo ? valor : maximo; }, 0);
    const maxRef = maxV > 0 ? maxV : 1;
    const cantidad = lista.length || 1;
    const pad = 1;
    const area = anchoSvg - (pad * 2);
    const slot = area / cantidad;
    const barW = slot * 0.80;
    const baseY = altoSvg - 1;
    const maxH = altoSvg - 2;
    let svg = '<svg class="ser-mini-hist" width="' + anchoSvg + '" height="' + altoSvg +
      '" viewBox="0 0 ' + anchoSvg + ' ' + altoSvg +
      '" role="img" aria-label="Histograma de grupos 0 a 18">' +
      '<line x1="' + pad + '" y1="' + baseY + '" x2="' + (anchoSvg - pad) +
      '" y2="' + baseY + '" class="ser-mini-hist-base"></line>';
    lista.forEach(function (valor, indice) {
      if (valor > 0) {
        const altura = valor / maxRef * maxH;
        const x = pad + indice * slot + (slot - barW) / 2;
        const y = baseY - altura;
        svg += '<g class="ser-mini-hist-bar"><title>' +
          escaparHtml(String(prefijo || 'g') + indice) + ': ' + valor + ' sueros</title>' +
          '<rect x="' + x.toFixed(2) + '" y="' + y.toFixed(2) + '" width="' + barW.toFixed(2) +
          '" height="' + altura.toFixed(2) + '"></rect></g>';
      }
    });
    return svg + '</svg>';
  }

  function urlEdicionMedicion(id) {
    const tpl = urlEdicionTpl || '/api/serologias/mediciones/0/edicion';
    return tpl.replace(/\/0\/edicion$/, '/' + encodeURIComponent(String(id)) + '/edicion');
  }

  function urlDetalleMedicion(id) {
    return apiBase + '/' + encodeURIComponent(String(id)) + '/detalle';
  }

  function urlAdjunto(idAdjunto) {
    const tpl = pagina.dataset.urlAdjuntoTpl || '';
    return tpl.replace(/\/0$/, '/' + encodeURIComponent(String(idAdjunto)));
  }

  function urlEliminarPdf(idMedicion) {
    const tpl = pagina.dataset.urlEliminarPdfTpl || '';
    return tpl.replace(/\/0\/adjunto$/, '/' + encodeURIComponent(String(idMedicion)) + '/adjunto');
  }

  function temaOscuro() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark';
  }

  function neutralizarChartDestruido(chart) {
    if (!chart) return;
    try { chart.destroy(); } catch (error) { /* grafico ya destruido */ }
    // Evita que el debounce interno de resize de Chart.js actualice un canvas liberado.
    try {
      chart.update = function () {};
      chart.resize = function () {};
    } catch (error) { /* objeto congelado */ }
  }

  function destruirGrafico(clave) {
    if (graficos[clave]) {
      neutralizarChartDestruido(graficos[clave]);
      graficos[clave] = null;
    }
    if (clave === 'resumenHist') ocultarTooltipExterno('resumenHist');
    if (clave === 'resumenEvolucion') ocultarTooltipExterno('resumenEvolucion');
    if (clave === 'analisis') ocultarTooltipExterno('analisis');
  }

  function opcionesTooltipBase(color) {
    return {
      backgroundColor: color.tooltipBg,
      titleColor: color.tooltipInk,
      bodyColor: color.tooltipInk,
      borderColor: color.grid,
      borderWidth: 1,
      padding: 9,
      cornerRadius: 7,
      titleFont: { size: 11, weight: '700' },
      bodyFont: { size: 11 }
    };
  }

  function crearNodoTooltipExterno(clave) {
    const id = 'serTooltipExterno_' + clave;
    let nodo = document.getElementById(id);
    if (!nodo) {
      nodo = document.createElement('div');
      nodo.id = id;
      nodo.className = 'ser-chart-tooltip';
      nodo.setAttribute('role', 'tooltip');
      nodo.hidden = true;
      document.body.appendChild(nodo);
    }
    return nodo;
  }

  function ocultarTooltipExterno(clave) {
    const nodo = document.getElementById('serTooltipExterno_' + clave);
    if (!nodo) return;
    nodo.hidden = true;
    nodo.innerHTML = '';
  }

  function ocultarTooltipsResumen() {
    ocultarTooltipExterno('resumenHist');
    ocultarTooltipExterno('resumenEvolucion');
    ocultarTooltipExterno('gruposTabla');
    ocultarTooltipExterno('analisis');
    ocultarTooltipExterno('xenf');
  }

  function programarOcultarTooltipsResumen() {
    if (frameOcultarTooltips) return;
    frameOcultarTooltips = window.requestAnimationFrame(function () {
      frameOcultarTooltips = 0;
      ocultarTooltipsResumen();
    });
  }

  function crearManejadorTooltipExterno(clave, construirHtml) {
    return function (contexto) {
      const chart = contexto && contexto.chart;
      const tooltip = contexto && contexto.tooltip;
      const nodo = crearNodoTooltipExterno(clave);
      const puntos = tooltip && Array.isArray(tooltip.dataPoints) ? tooltip.dataPoints : [];
      if (!chart || !tooltip || !(tooltip.opacity > 0) || !puntos.length) {
        nodo.hidden = true;
        nodo.innerHTML = '';
        return;
      }
      const html = construirHtml(puntos, chart, tooltip);
      if (!html) {
        nodo.hidden = true;
        nodo.innerHTML = '';
        return;
      }
      nodo.innerHTML = html;
      nodo.hidden = false;
      nodo.style.visibility = 'hidden';
      nodo.style.left = '0px';
      nodo.style.top = '0px';
      const caja = nodo.getBoundingClientRect();
      const areaCanvas = chart.canvas.getBoundingClientRect();
      const anclaX = areaCanvas.left + (Number(tooltip.caretX) || 0);
      const anclaY = areaCanvas.top + (Number(tooltip.caretY) || 0);
      const margen = 10;
      const separacion = 14;
      let left = anclaX + separacion;
      if (left + caja.width > window.innerWidth - margen) {
        left = anclaX - caja.width - separacion;
      }
      left = Math.max(margen, Math.min(left, window.innerWidth - caja.width - margen));
      let top = anclaY - (caja.height / 2);
      top = Math.max(margen, Math.min(top, window.innerHeight - caja.height - margen));
      nodo.style.left = Math.round(left) + 'px';
      nodo.style.top = Math.round(top) + 'px';
      nodo.style.visibility = 'visible';
    };
  }

  function promedio(lista) {
    if (!lista.length) return null;
    const suma = lista.reduce(function (a, b) { return a + b; }, 0);
    return suma / lista.length;
  }

  function calcularEvolucion(filas) {
    const mapa = new Map();
    filas.forEach(function (fila) {
      const semana = Number(fila.semana);
      if (!Number.isFinite(semana)) return;
      if (!mapa.has(semana)) {
        mapa.set(semana, {
          pg: [], min: [], max: [], cv: [], totalSueros: 0, mediciones: 0
        });
      }
      const acumulado = mapa.get(semana);
      acumulado.mediciones += 1;
      acumulado.totalSueros += Math.max(0, Number(fila.total_sueros) || 0);
      if (fila.media_g != null) acumulado.pg.push(Number(fila.media_g));
      if (fila.minimo != null) acumulado.min.push(Number(fila.minimo));
      if (fila.maximo != null) acumulado.max.push(Number(fila.maximo));
      if (fila.cv_pct != null) acumulado.cv.push(Number(fila.cv_pct));
    });
    const semanas = Array.from(mapa.keys()).sort(function (a, b) { return a - b; });
    return {
      labels: semanas.map(function (s) { return 'S' + s; }),
      semanas: semanas,
      n: semanas.map(function (s) { return mapa.get(s).pg.length; }),
      mediciones: semanas.map(function (s) { return mapa.get(s).mediciones; }),
      totalSueros: semanas.map(function (s) { return mapa.get(s).totalSueros; }),
      pg: semanas.map(function (s) { return promedio(mapa.get(s).pg); }),
      minimo: semanas.map(function (s) { return promedio(mapa.get(s).min); }),
      maximo: semanas.map(function (s) { return promedio(mapa.get(s).max); }),
      cv: semanas.map(function (s) { return promedio(mapa.get(s).cv); })
    };
  }

  // --------------------------------------------------------------------------
  // Gráficos de resumen sincronizados con los filtros activos
  // --------------------------------------------------------------------------
  function datosHistogramaConsolidado(filas, modo) {
    const semanas = Array.from(new Set(filas.map(function (f) { return Number(f.semana); })))
      .sort(function (a, b) { return a - b; });
    if (modo === 'semana') {
      const datasets = semanas.map(function (semana, indice) {
        const valores = Array(19).fill(0);
        filas.forEach(function (fila) {
          if (Number(fila.semana) !== semana) return;
          (fila.histograma || []).forEach(function (valor, i) {
            valores[i] += Number(valor) || 0;
          });
        });
        return {
          label: 'S' + semana,
          data: valores,
          backgroundColor: AZUL_BARRA,
          borderColor: AZUL_BARRA_BORDE,
          hoverBackgroundColor: AZUL_BARRA_HOVER,
          borderWidth: 1,
          borderRadius: 2,
          borderSkipped: false,
          stack: 'semanas'
        };
      });
      const total = datasets.reduce(function (suma, dataset) {
        return suma + (dataset.data || []).reduce(function (a, b) { return a + (Number(b) || 0); }, 0);
      }, 0);
      return {
        labels: LABELS_HIST,
        datasets: datasets,
        semanas: semanas,
        total: total
      };
    }

    const totales = Array(19).fill(0);
    filas.forEach(function (fila) {
      (fila.histograma || []).forEach(function (valor, i) {
        totales[i] += Number(valor) || 0;
      });
    });
    const total = totales.reduce(function (a, b) { return a + b; }, 0);
    return {
      labels: LABELS_HIST,
      datasets: [{
        label: 'Sueros (total filtrado)',
        data: totales,
        backgroundColor: AZUL_BARRA,
        borderColor: AZUL_BARRA_BORDE,
        hoverBackgroundColor: AZUL_BARRA_HOVER,
        borderWidth: 1,
        borderRadius: 3,
        maxBarThickness: 34
      }],
      totales: totales,
      semanas: semanas,
      total: total
    };
  }

  function construirHtmlTooltipHistograma(dataPoints, chart, datos, modo) {
    const idx = Number(dataPoints[0] && dataPoints[0].dataIndex);
    if (!Number.isFinite(idx)) return '';
    const label = chart.data.labels && chart.data.labels[idx] != null
      ? String(chart.data.labels[idx])
      : String(idx);
    let html = '<div class="ser-chart-tip-title">Grupo g' + escaparHtml(label) + '</div>';

    if (modo === 'semana') {
      const activos = [];
      (chart.data.datasets || []).forEach(function (dataset, datasetIndex) {
        const valor = Number(dataset && dataset.data ? dataset.data[idx] : 0) || 0;
        if (valor <= 0) return;
        activos.push({
          label: String(dataset.label || ('S' + datasetIndex)),
          valor: valor,
          color: dataset.backgroundColor || AZUL_BARRA,
          orden: datasetIndex
        });
      });
      const total = activos.reduce(function (suma, item) { return suma + item.valor; }, 0);
      html += '<div class="ser-chart-tip-total">Total del grupo: ' +
        formatMiles(total) + ' sueros</div>';
      if (!activos.length) {
        html += '<div class="ser-chart-tip-vacio">Sin sueros en este grupo para los filtros activos.</div>';
        return html;
      }
      let visibles = activos;
      if (activos.length > 10) {
        visibles = activos.slice().sort(function (a, b) {
          return (b.valor - a.valor) || (a.orden - b.orden);
        }).slice(0, 10);
      }
      html += '<div class="ser-chart-tip-list">' + visibles.map(function (item) {
        return '<div class="ser-chart-tip-week">' +
          '<i class="ser-chart-tip-swatch" style="background-color:' +
            escaparHtml(String(item.color)) + '"></i>' +
          '<span>' + escaparHtml(item.label) + ': ' + formatMiles(item.valor) + '</span>' +
        '</div>';
      }).join('') + '</div>';
      if (activos.length > visibles.length) {
        const restantes = activos.length - visibles.length;
        html += '<div class="ser-chart-tip-more">+ ' + formatMiles(restantes) +
          ' semana' + (restantes === 1 ? '' : 's') + ' más</div>';
      }
      return html;
    }

    const dataset = chart.data.datasets && chart.data.datasets[0];
    const total = Number(dataset && dataset.data ? dataset.data[idx] : 0) || 0;
    const totalFiltrado = Number(datos && datos.total) || 0;
    html += '<div class="ser-chart-tip-total">Total del grupo: ' +
      formatMiles(total) + ' sueros</div>';
    if (totalFiltrado > 0) {
      const porcentaje = (total / totalFiltrado) * 100;
      html += '<div class="ser-chart-tip-sub">' + formatMiles(porcentaje, 1) +
        ' % del total filtrado (' + formatMiles(totalFiltrado) + ' sueros)</div>';
    }
    return html;
  }

  function construirHtmlTooltipEvolucion(dataPoints, chart, evolucion) {
    const idx = Number(dataPoints[0] && dataPoints[0].dataIndex);
    if (!Number.isFinite(idx)) return '';
    const etiqueta = chart.data.labels && chart.data.labels[idx] != null
      ? String(chart.data.labels[idx])
      : (evolucion.labels && evolucion.labels[idx]) || '';
    const total = evolucion.totalSueros && evolucion.totalSueros[idx] != null
      ? evolucion.totalSueros[idx]
      : 0;
    const mediciones = Number(evolucion.mediciones && evolucion.mediciones[idx]) || 0;
    const cvTexto = evolucion.cv[idx] == null
      ? '—'
      : numeroODash(evolucion.cv[idx], 1) + ' %';
    let html = '<div class="ser-chart-tip-title">Semana / Edad: ' +
      escaparHtml(etiqueta) + '</div>';
    html += '<div class="ser-chart-tip-list">' +
      '<div class="ser-chart-tip-row"><span>PG (MediaG):</span><strong>' +
        numeroODash(evolucion.pg[idx]) + '</strong></div>' +
      '<div class="ser-chart-tip-row"><span>Total de sueros:</span><strong>' +
        formatMiles(total) + '</strong></div>' +
      '<div class="ser-chart-tip-row"><span>Mín:</span><strong>' +
        numeroODash(evolucion.minimo[idx]) + '</strong></div>' +
      '<div class="ser-chart-tip-row"><span>Máx:</span><strong>' +
        numeroODash(evolucion.maximo[idx]) + '</strong></div>' +
      '<div class="ser-chart-tip-row"><span>%CV:</span><strong>' +
        cvTexto + '</strong></div>' +
      '</div>';
    if (mediciones > 1) {
      html += '<div class="ser-chart-tip-more">' + formatMiles(mediciones) +
        ' mediciones agrupadas en esta semana</div>';
    }
    return html;
  }

  function renderizarHistogramaResumen(filas) {
    const canvas = document.getElementById('serGraficoHistConsolidado');
    if (!canvas) return;
    destruirGrafico('resumenHist');
    if (typeof Chart === 'undefined' || !filas.length) return;

    const selector = document.getElementById('serModoHistConsolidado');
    const modo = selector && selector.value === 'semana' ? 'semana' : 'total';
    const color = coloresTema();
    const datos = datosHistogramaConsolidado(filas, modo);
    const esSemana = modo === 'semana';

    const leyenda = document.getElementById('serHistLeyenda');
    if (leyenda) {
      const nSemanas = Array.isArray(datos.semanas) ? datos.semanas.length : 0;
      const total = Number(datos.total) || 0;
      const unidadSemana = nSemanas === 1 ? 'semana' : 'semanas';
      const cantidad = esSemana
        ? nSemanas + ' ' + unidadSemana + ' apilada' + (nSemanas === 1 ? '' : 's')
        : nSemanas + ' ' + unidadSemana + ' consolidada' + (nSemanas === 1 ? '' : 's');
      leyenda.textContent = cantidad;
    }

    graficos.resumenHist = new Chart(canvas, {
      type: 'bar',
      data: datos,
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            stacked: esSemana,
            grid: { display: false },
            ticks: { color: color.text, font: { size: 10 } },
            title: { display: true, text: 'Grupo de título (0–18)', color: color.text, font: { size: 10, weight: '600' } }
          },
          y: {
            stacked: esSemana,
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: { display: true, text: 'Sueros', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: {
            display: esSemana,
            position: 'bottom',
            labels: { color: color.text, boxWidth: 10, boxHeight: 10, font: { size: 10 } }
          },
          tooltip: {
            enabled: false,
            external: crearManejadorTooltipExterno('resumenHist', function (dataPoints, chart) {
              return construirHtmlTooltipHistograma(dataPoints, chart, datos, modo);
            })
          }
        }
      }
    });
  }

  function renderizarEvolucionResumen(filas) {
    const canvas = document.getElementById('serGraficoEvolucion');
    const aviso = document.getElementById('serAvisoEscalas');
    const wrap = document.getElementById('serEvolucionWrap');
    const vacia = document.getElementById('serEvolucionVacia');
    if (!canvas) return;
    destruirGrafico('resumenEvolucion');
    if (typeof Chart === 'undefined') return;

    const pares = new Set(filas.map(function (fila) {
      return String(fila.id_enfermedad) + '|' + String(fila.id_kit);
    }));
    if (pares.size > 1) {
      if (aviso) aviso.hidden = false;
      if (wrap) wrap.hidden = true;
      if (vacia) vacia.hidden = true;
      return;
    }
    if (aviso) aviso.hidden = true;
    if (!filas.length) {
      if (wrap) wrap.hidden = true;
      if (vacia) vacia.hidden = false;
      return;
    }

    const evolucion = calcularEvolucion(filas);
    if (!evolucion.labels.length) {
      if (wrap) wrap.hidden = true;
      if (vacia) vacia.hidden = false;
      return;
    }
    if (wrap) wrap.hidden = false;
    if (vacia) vacia.hidden = true;
    const color = coloresTema();
    graficos.resumenEvolucion = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: evolucion.labels,
        datasets: [{
          label: 'PG (MediaG)',
          data: evolucion.pg,
          backgroundColor: AZUL_BARRA,
          borderColor: AZUL_BARRA_BORDE,
          hoverBackgroundColor: AZUL_BARRA_HOVER,
          borderWidth: 1,
          borderRadius: 3,
          maxBarThickness: 34
        }]
      },
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: color.text, font: { size: 10 } },
            title: { display: true, text: 'Edad (semana)', color: color.text, font: { size: 10, weight: '600' } }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: { display: true, text: 'PG (MediaG)', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            enabled: false,
            external: crearManejadorTooltipExterno('resumenEvolucion', function (dataPoints, chart) {
              return construirHtmlTooltipEvolucion(dataPoints, chart, evolucion);
            })
          }
        }
      }
    });
  }

  function renderizarResumen() {
    const contenedor = document.getElementById('serResumenGraficos');
    if (!contenedor) return;
    const filas = datosVista.filas || [];
    if (!filas.length) return;
    renderizarHistogramaResumen(filas);
    renderizarEvolucionResumen(filas);
  }

  function destruirGraficosLaterales() {
    ocultarTooltipExterno('gruposTabla');
    if (observadorLateralGraficos) {
      try { observadorLateralGraficos.disconnect(); } catch (error) { /* sin observador */ }
      observadorLateralGraficos = null;
    }
    (graficos.laterales || []).forEach(function (chart) {
      neutralizarChartDestruido(chart);
    });
    graficos.laterales = [];
    document.querySelectorAll('.js-grafico-grupo').forEach(function (canvas) {
      delete canvas.dataset.graficoTrabajado;
    });
  }

  function esLayoutGraficaLateral() {
    if (typeof window.matchMedia === 'function') {
      return window.matchMedia('(min-width: ' + BREAKPOINT_LATERAL + 'px)').matches;
    }
    return window.innerWidth >= BREAKPOINT_LATERAL;
  }

  function ajustarAlturaGraficosLaterales() {
    document.querySelectorAll('.js-grafico-pg-bloque').forEach(function (canvas) {
      const bloque = canvas.closest ? canvas.closest('.ser-block') : null;
      const canvasWrap = canvas.parentElement;
      if (!bloque || !canvasWrap) return;
      if (!esLayoutGraficaLateral()) {
        canvasWrap.style.height = ALTURA_LATERAL_APILADA + 'px';
        return;
      }
      const tabla = bloque.querySelector('.ser-xls-table');
      const panel = canvas.closest('.ser-block-chart');
      if (!tabla || !panel) {
        canvasWrap.style.height = ALTURA_LATERAL_MIN + 'px';
        return;
      }
      const altoTabla = tabla.getBoundingClientRect().height;
      const estiloPanel = window.getComputedStyle(panel);
      const head = panel.querySelector('.ser-block-chart-head');
      const altoHead = head ? head.getBoundingClientRect().height : 0;
      const padArriba = parseFloat(estiloPanel.paddingTop) || 0;
      const padAbajo = parseFloat(estiloPanel.paddingBottom) || 0;
      const separacion = parseFloat(estiloPanel.rowGap || estiloPanel.gap) || 0;
      const overhead = altoHead + padArriba + padAbajo + separacion;
      const objetivo = Math.round(altoTabla - overhead);
      const altura = Math.max(ALTURA_LATERAL_MIN, Math.min(ALTURA_LATERAL_MAX, objetivo));
      canvasWrap.style.height = altura + 'px';
    });
    (graficos.laterales || []).forEach(function (chart) {
      const canvas = chart && chart.canvas;
      if (!canvas || !canvas.classList || !canvas.classList.contains('js-grafico-pg-bloque')) return;
      try { chart.resize(); } catch (error) { /* gráfico aún no montado */ }
    });
  }

  function programarAjusteLaterales() {
    if (temporizadorAjusteLaterales) window.clearTimeout(temporizadorAjusteLaterales);
    temporizadorAjusteLaterales = window.setTimeout(function () {
      temporizadorAjusteLaterales = null;
      ajustarAlturaGraficosLaterales();
    }, 80);
  }

  function iniciarResizeObserverLaterales() {
    if (observadorResizeBloques) {
      observadorResizeBloques.disconnect();
      observadorResizeBloques = null;
    }
    if (typeof ResizeObserver === 'undefined') return;
    const tablas = document.querySelectorAll('.ser-bloques .ser-xls-table');
    if (!tablas.length && !document.querySelector('.js-grafico-pg-bloque')) return;
    observadorResizeBloques = new ResizeObserver(function () {
      programarAjusteLaterales();
    });
    tablas.forEach(function (tabla) {
      observadorResizeBloques.observe(tabla);
    });
  }

  function construirHtmlTooltipGrupo(dataPoints, chart, info) {
    const idx = Number(dataPoints && dataPoints[0] && dataPoints[0].dataIndex);
    if (!Number.isFinite(idx)) return '';
    const semana = info.semanas[idx];
    const metaLote = info.metaLote || {};
    let html = '<div class="ser-chart-tip-title">Semana/Edad: S' +
      escaparHtml(String(semana)) + '</div>';
    if (metaLote.galpon) {
      html += '<div class="ser-chart-tip-meta">Galpón: ' + escaparHtml(metaLote.galpon) + '</div>';
    }
    if (metaLote.variedad) {
      html += '<div class="ser-chart-tip-meta">Variedad: ' + escaparHtml(metaLote.variedad) + '</div>';
    }
    const kitsActivos = [];
    (dataPoints || []).forEach(function (punto) {
      if (!punto || !punto.dataset) return;
      const valor = punto.parsed ? punto.parsed.y : null;
      if (valor == null) return;
      const kit = String(punto.dataset.label || '');
      if (kit && kitsActivos.indexOf(kit) === -1) kitsActivos.push(kit);
    });
    if (!kitsActivos.length) {
      html += '<div class="ser-chart-tip-vacio">Sin PG en esta semana.</div>';
      return html;
    }
    kitsActivos.forEach(function (kit) {
      const stats = info.stats.get(String(semana) + '|' + kit);
      if (!stats) return;
      const color = AZUL_BARRA;
      html += '<div class="ser-grupo-tip-kit">' +
        '<i class="ser-chart-tip-swatch" style="background-color:' +
          escaparHtml(color) + '"></i> Kit: ' + escaparHtml(kit) + '</div>' +
        '<div class="ser-chart-tip-list">' +
          '<div class="ser-chart-tip-row"><span>PG:</span><strong>' +
            numeroODash(promedio(stats.pg)) + '</strong></div>' +
          '<div class="ser-chart-tip-row"><span>Total sueros:</span><strong>' +
            formatMiles(stats.totalSueros) + '</strong></div>' +
          '<div class="ser-chart-tip-row"><span>Mín:</span><strong>' +
            numeroODash(promedio(stats.min)) + '</strong></div>' +
          '<div class="ser-chart-tip-row"><span>Máx:</span><strong>' +
            numeroODash(promedio(stats.max)) + '</strong></div>' +
          '<div class="ser-chart-tip-row"><span>%CV:</span><strong>' +
            (stats.cv.length ? numeroODash(promedio(stats.cv), 1) + ' %' : '—') +
          '</strong></div>' +
        '</div>';
    });
    return html;
  }

  function crearGraficoGrupo(canvas) {
    if (!canvas || typeof Chart === 'undefined') return;
    if (window.Chart && typeof Chart.getChart === 'function' && Chart.getChart(canvas)) return;
    if (canvas.dataset && canvas.dataset.graficoTrabajado === '1') return;
    const clave = canvas.dataset ? String(canvas.dataset.grupoClave || '') : '';
    const wrap = canvas.parentElement;
    const vacio = wrap ? wrap.querySelector('.ser-grupo-chart-vacio') : null;
    const filas = (filasPorGrupo.get(clave) || []).slice();
    filas.sort(function (a, b) {
      return Number(a.semana || 0) - Number(b.semana || 0) ||
        String(a.fecha_iso || '').localeCompare(String(b.fecha_iso || '')) ||
        Number(a.id || 0) - Number(b.id || 0);
    });
    if (canvas.dataset) canvas.dataset.graficoTrabajado = '1';
    const conPg = filas.some(function (f) { return f.media_g != null; });
    if (!filas.length || !conPg) {
      canvas.hidden = true;
      if (vacio) vacio.hidden = false;
      return;
    }
    canvas.hidden = false;
    if (vacio) vacio.hidden = true;

    const semanas = Array.from(new Set(filas.map(function (f) {
      return Number(f.semana || 0);
    }))).sort(function (a, b) { return a - b; });
    const kits = [];
    filas.forEach(function (fila) {
      const nombre = String(fila.kit_nombre || 'Sin especificar');
      if (!kits.some(function (k) { return k.nombre === nombre; })) {
        kits.push({ nombre: nombre, tono: Number(fila.kit_tono) || 0 });
      }
    });
    kits.sort(function (a, b) { return a.nombre.localeCompare(b.nombre); });
    const stats = new Map();
    filas.forEach(function (fila) {
      const semana = Number(fila.semana || 0);
      const kit = String(fila.kit_nombre || 'Sin especificar');
      const llave = semana + '|' + kit;
      if (!stats.has(llave)) {
        stats.set(llave, {
          pg: [], min: [], max: [], cv: [], totalSueros: 0, n: 0
        });
      }
      const s = stats.get(llave);
      s.n += 1;
      s.totalSueros += Math.max(0, Number(fila.total_sueros) || 0);
      if (fila.media_g != null) s.pg.push(Number(fila.media_g));
      if (fila.minimo != null) s.min.push(Number(fila.minimo));
      if (fila.maximo != null) s.max.push(Number(fila.maximo));
      if (fila.cv_pct != null) s.cv.push(Number(fila.cv_pct));
    });
    const datasets = kits.map(function (kit) {
      return {
        label: kit.nombre,
        data: semanas.map(function (semana) {
          const s = stats.get(semana + '|' + kit.nombre);
          return s && s.pg.length ? promedio(s.pg) : null;
        }),
        backgroundColor: AZUL_BARRA,
        borderColor: AZUL_BARRA_BORDE,
        hoverBackgroundColor: AZUL_BARRA_HOVER,
        borderWidth: 1,
        borderRadius: 2,
        maxBarThickness: filas.length <= 2 ? 18 : 28,
        categoryPercentage: 0.82,
        barPercentage: 0.82
      };
    });
    const metaLote = obtenerMetaLoteVista(
      filas.length ? filas[0].id_lote : null,
      filas.length ? filas[0].lote : ''
    );
    const metaLoteTexto = textoMetaCompacto(metaLote);
    if (metaLoteTexto) {
      const loteGrafico = filas.length ? filas[0].lote : '';
      canvas.title = 'Lote ' + loteGrafico + ' \u00b7 ' + metaLoteTexto;
      const ariaBase = canvas.getAttribute('aria-label') || 'Grafico PG por edad';
      canvas.setAttribute('aria-label', ariaBase + ' \u00b7 Lote ' + loteGrafico + ' \u00b7 ' + metaLoteTexto);
    }
    const info = { semanas: semanas, kits: kits, stats: stats, metaLote: metaLote };
    const color = coloresTema();
    const compacto = filas.length <= 2;
    const mostrarLeyenda = kits.length > 1 && !compacto;
    const rotarEtiquetas = semanas.length > 5;
    const config = {
      type: 'bar',
      data: {
        labels: semanas.map(function (s) { return 'S' + s; }),
        datasets: datasets
      },
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        layout: {
          padding: compacto
            ? { top: 2, right: 2, bottom: 0, left: 2 }
            : { top: 4, right: 4, bottom: 0, left: 2 }
        },
        scales: {
          x: {
            position: 'bottom',
            grid: { display: false },
            ticks: {
              color: color.text,
              font: { size: compacto ? 7 : 8 },
              autoSkip: false,
              maxTicksLimit: undefined,
              minRotation: rotarEtiquetas ? 90 : 0,
              maxRotation: rotarEtiquetas ? 90 : 0,
              padding: 2
            }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 7.5 },
              maxTicksLimit: compacto ? 3 : 4,
              callback: function (valor) { return formatoEjeCompacto(valor); }
            }
          }
        },
        plugins: {
          legend: {
            display: mostrarLeyenda,
            position: 'bottom',
            labels: {
              color: color.text,
              boxWidth: 8,
              boxHeight: 8,
              font: { size: 8 },
              padding: 4
            }
          },
          tooltip: {
            enabled: false,
            external: crearManejadorTooltipExterno('gruposTabla', function (dataPoints, chart) {
              return construirHtmlTooltipGrupo(dataPoints, chart, info);
            })
          }
        }
      }
    };
    try {
      const chart = new Chart(canvas, config);
      graficos.laterales.push(chart);
    } catch (error) {
      /* Un canvas oculto o sin dimensiones no debe romper el listado. */
    }
  }

  function crearGraficosGrupos() {
    const canvases = Array.from(document.querySelectorAll('.js-grafico-grupo'));
    if (!canvases.length) return;
    if (typeof IntersectionObserver === 'undefined') {
      canvases.forEach(function (canvas) { crearGraficoGrupo(canvas); });
      return;
    }
    observadorLateralGraficos = new IntersectionObserver(function (entries, observador) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        observador.unobserve(entry.target);
        crearGraficoGrupo(entry.target);
      });
    }, { root: null, rootMargin: '300px 0px', threshold: 0.01 });
    canvases.forEach(function (canvas) {
      observadorLateralGraficos.observe(canvas);
    });
  }

  function crearGraficosLaterales() {
    destruirGraficosLaterales();
    if (typeof Chart === 'undefined') return;
    crearGraficosGrupos();
    if (document.querySelector('.js-grafico-pg-bloque')) {
      ajustarAlturaGraficosLaterales();
      iniciarResizeObserverLaterales();
      window.requestAnimationFrame(programarAjusteLaterales);
    }
  }

  // --------------------------------------------------------------------------
  // Modal de detalle de una evaluación individual
  // --------------------------------------------------------------------------
  const modalMedicionEl = document.getElementById('serModalMedicion');
  const modalMedicionBody = document.getElementById('serModalMedicionBody');
  const modalMedicionTitulo = document.getElementById('serModalMedicionTitulo');
  const modalMedicionAcciones = document.getElementById('serModalMedicionAcciones');
  const modalBloqueEl = document.getElementById('serModalBloque');
  const modalBloqueBody = document.getElementById('serModalBloqueBody');
  const modalBloqueTitulo = document.getElementById('serModalBloqueTitulo');
  const modalHistogramaEl = document.getElementById('serModalHistograma');
  const modalHistogramaBody = document.getElementById('serModalHistogramaBody');
  const modalHistogramaTitulo = document.getElementById('serModalHistogramaTitulo');
  const modalMedicion = modalMedicionEl && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(modalMedicionEl) : null;
  const modalBloque = modalBloqueEl && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(modalBloqueEl) : null;
  const modalHistograma = modalHistogramaEl && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(modalHistogramaEl) : null;

  function itemDetalle(etiqueta, valor, anchoCompleto) {
    return '<div class="ser-detalle-item' + (anchoCompleto ? ' ser-detalle-item-wide' : '') + '">' +
      '<span>' + escaparHtml(etiqueta) + '</span>' +
      '<strong>' + escaparHtml(valor == null || valor === '' ? '—' : valor) + '</strong>' +
      '</div>';
  }

  function textoLectura(valor) {
    if (valor == null) return '—';
    const texto = String(valor).trim();
    if (!texto || texto === 'null' || texto === 'None' || texto === 'undefined') return '—';
    return texto;
  }

  function campoLectura(etiqueta, valor, claseExtra) {
    return '<div class="ser-lectura-campo' + (claseExtra ? ' ' + claseExtra : '') + '">' +
      '<span class="ser-lectura-label">' + escaparHtml(etiqueta) + '</span>' +
      '<div class="ser-lectura-valor">' + escaparHtml(textoLectura(valor)) + '</div>' +
    '</div>';
  }

  function campoLecturaHtml(etiqueta, html, claseExtra) {
    return '<div class="ser-lectura-campo' + (claseExtra ? ' ' + claseExtra : '') + '">' +
      '<span class="ser-lectura-label">' + escaparHtml(etiqueta) + '</span>' +
      '<div class="ser-lectura-valor-contenido">' + html + '</div>' +
    '</div>';
  }

  function bloquePdfDetalle(fila) {
    let contenido;
    if (!fila.id_adjunto) {
      contenido = '<div class="ser-lectura-pdf-vacio"><i class="bx bx-file" aria-hidden="true"></i>' +
        '<span>Sin archivo PDF adjunto</span></div>';
    } else {
      const url = urlAdjunto(fila.id_adjunto);
      const nombre = textoLectura(fila.adjunto_nombre || 'documento.pdf');
      contenido = '<div class="ser-lectura-pdf-archivo">' +
        '<div class="ser-lectura-pdf-meta">' +
          '<i class="bx bxs-file-pdf" aria-hidden="true"></i>' +
          '<div><span>Archivo adjunto</span><strong>' + escaparHtml(nombre) + '</strong></div>' +
        '</div>' +
        '<div class="ser-lectura-pdf-acciones">' +
          '<a class="ser-btn ser-btn-secondary ser-btn-sm" href="' + escaparHtml(url) +
            '" target="_blank" rel="noopener"><i class="bx bx-show"></i> Ver</a>' +
          '<a class="ser-btn ser-btn-ghost ser-btn-sm" href="' + escaparHtml(url) +
            '?descargar=1"><i class="bx bx-download"></i> Descargar</a>' +
          (puedeEliminar
            ? '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-sm js-eliminar-pdf-inline" data-id="' +
              escaparHtml(fila.id || '') + '" title="Eliminar PDF adjunto (solo Superadmin)">' +
              '<i class="bx bx-trash"></i> Eliminar PDF</button>'
            : '') +
        '</div>' +
      '</div>';
    }
    return campoLecturaHtml('PDF adjunto', contenido, 'ser-lectura-campo-pdf');
  }

  function bloqueObservacionesDetalle(fila) {
    const texto = textoLectura(fila.observaciones);
    return campoLecturaHtml(
      'Observaciones',
      '<div class="ser-lectura-obs">' + escaparHtml(texto) + '</div>',
      'ser-lectura-campo-obs'
    );
  }

  function bloqueHistogramaDetalle(fila) {
    const gs = Array.isArray(fila.g_valores)
      ? fila.g_valores
      : (Array.isArray(fila.histograma) ? fila.histograma : Array(19).fill(0));
    let html = '<div class="ser-lectura-hist-scroll"><div class="ser-lectura-hist-grid" role="group" aria-label="Distribución g0 a g18">';
    for (let i = 0; i < 19; i += 1) {
      const valor = Math.max(0, Math.trunc(Number(gs[i]) || 0));
      html += '<div class="ser-lectura-hist-cell' + (valor === 0 ? ' is-zero' : '') + '">' +
        '<span>g' + i + '</span><strong>' + escaparHtml(formatMiles(valor)) + '</strong></div>';
    }
    html += '</div></div>';
    return html;
  }

  function botonEditar(fila) {
    if (!fila || !fila.activa || !puedeEditar) return '';
    return '<button type="button" class="ser-btn ser-btn-ghost ser-btn-sm js-editar-inline"' +
      ' data-id="' + escaparHtml(fila.id) + '" title="Editar inline en este modal">' +
      '<i class="bx bx-pencil"></i> Editar</button>';
  }

  function botonEliminar(fila) {
    if (!fila || !fila.activa || !puedeEliminar) return '';
    return '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-sm js-anular js-borrar js-eliminar"' +
      ' data-id="' + escaparHtml(fila.id) + '"' +
      ' data-codigo="' + escaparHtml(fila.codigo_historia) + '"' +
      ' data-lote="' + escaparHtml(fila.lote) + '"' +
      ' data-semana="' + escaparHtml(fila.semana) + '"' +
      ' data-enfermedad="' + escaparHtml(fila.enfermedad_codigo) + '"' +
      ' data-kit="' + escaparHtml(fila.kit_nombre) + '"' +
      ' data-fecha="' + escaparHtml(fila.fecha_display) + '"' +
      ' title="Eliminar medición (solo Superadmin)">' +
      '<i class="bx bx-trash"></i> Eliminar</button>';
  }

  function renderizarAccionesDetalle(fila, editando) {
    if (!modalMedicionAcciones) return;
    const html = (!editando && fila)
      ? [botonEditar(fila), botonEliminar(fila)].filter(Boolean).join('')
      : '';
    modalMedicionAcciones.innerHTML = html;
    modalMedicionAcciones.hidden = !html;
  }

  function tablaGIndividual(fila) {
    const gs = Array.isArray(fila.g_valores)
      ? fila.g_valores
      : (Array.isArray(fila.histograma) ? fila.histograma : Array(19).fill(0));
    const grupo = gruposPorClave.get(String(fila.grupo_clave || ''));
    const refInicio = grupo && grupo.ref_inicio != null ? Number(grupo.ref_inicio) : null;
    const refFin = grupo && grupo.ref_fin != null ? Number(grupo.ref_fin) : null;
    const cols = '<colgroup><col class="ser-g-guia-col"><col>' +
      new Array(19).fill('<col>').join('') + '</colgroup>';
    let heads = '<th class="ser-g-guia ser-g-guia-grupo" scope="col">Grupo</th>';
    let cells = '<th class="ser-g-guia ser-g-guia-sueros" scope="row">Sueros</th>';
    for (let i = 0; i < 19; i += 1) {
      const valor = Math.max(0, Math.trunc(Number(gs[i]) || 0));
      const enRef = refInicio != null && refFin != null && i >= refInicio && i <= refFin;
      heads += '<th class="ser-xls-th ser-xls-ghead num' +
        (enRef ? ' ser-g-ref-hint' : '') +
        (i === 0 ? ' ser-col-gfirst' : '') + (i === 18 ? ' ser-col-glast' : '') +
        '" scope="col" title="Grupo de título ' + i + '">' + i + '</th>';
      cells += '<td class="ser-xls-td ser-xls-gcell num ' +
        (valor > 0 ? 'ser-g-valor' : 'ser-g-cero') +
        (i === 0 ? ' ser-col-gfirst' : '') + (i === 18 ? ' ser-col-glast' : '') +
        '" data-g="g' + i + '">' + (valor > 0 ? escaparHtml(String(valor)) : '') + '</td>';
    }
    return '<div class="ser-individual-g-wrap">' +
      '<table class="ser-table ser-xls-table ser-individual-g-table" aria-label="Grupo y sueros: valores g0 a g18 de la medición">' +
        cols +
        '<thead><tr>' + heads + '</tr></thead>' +
        '<tbody><tr>' + cells + '</tr></tbody>' +
      '</table>' +
    '</div>';
  }

  function crearConfigPGMediciones(filas, esLateral) {
    const color = coloresTema();
    const compacta = esLateral === true;
    const ordenadas = filas.slice().sort(function (a, b) {
      return Number(a.semana) - Number(b.semana) ||
        String(a.fecha_iso || '').localeCompare(String(b.fecha_iso || '')) ||
        Number(a.id) - Number(b.id);
    });
    const datasetPG = {
      label: 'PG (MediaG)',
      data: ordenadas.map(function (fila) {
        return fila.media_g == null ? null : Number(fila.media_g);
      }),
      backgroundColor: AZUL_BARRA,
      borderColor: AZUL_BARRA_BORDE,
      hoverBackgroundColor: AZUL_BARRA_HOVER,
      borderWidth: 1,
      borderRadius: compacta ? 2 : 3,
      maxBarThickness: compacta ? 24 : 32
    };
    if (compacta) {
      datasetPG.categoryPercentage = 0.7;
      datasetPG.barPercentage = 0.8;
    }
    const rotarEtiquetas = compacta
      ? ordenadas.length > 5
      : ordenadas.length > 20;
    return {
      filas: ordenadas,
      data: {
        labels: ordenadas.map(function (fila) { return 'S' + fila.semana; }),
        datasets: [datasetPG]
      },
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        layout: compacta
          ? { padding: { top: 4, right: 6, bottom: 2, left: 2 } }
          : { padding: 0 },
        scales: {
          x: {
            position: 'bottom',
            grid: { display: false },
            ticks: {
              color: color.text,
              font: { size: compacta ? 10 : 9 },
              autoSkip: false,
              maxTicksLimit: undefined,
              minRotation: rotarEtiquetas ? 90 : 0,
              maxRotation: rotarEtiquetas ? 90 : 0,
              padding: 2
            },
            title: compacta
              ? { display: false }
              : { display: true, text: 'Edad (semana)', color: color.text, font: { size: 10, weight: '600' } }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 10 },
              maxTicksLimit: compacta ? 4 : undefined,
              callback: function (valor) {
                return compacta ? formatoEjeCompacto(valor) : formatMiles(valor);
              }
            },
            title: compacta
              ? { display: false }
              : { display: true, text: 'PG (MediaG)', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            callbacks: {
              title: function (items) {
                if (!items.length) return '';
                const fila = ordenadas[items[0].dataIndex];
                const meta = obtenerMetaLoteVista(fila.id_lote, fila.lote);
                const partes = ['Edad S' + fila.semana, fila.fecha_display || '—'];
                if (meta.galpon) partes.push('Galpón ' + meta.galpon);
                if (meta.variedad) partes.push('Variedad ' + meta.variedad);
                return partes.join(' · ');
              },
              label: function (ctx) {
                const fila = ordenadas[ctx.dataIndex];
                const meta = obtenerMetaLoteVista(fila.id_lote, fila.lote);
                const lineas = [
                  'Lote: ' + (fila.lote || '—'),
                  'Código: ' + (fila.codigo_historia || '—'),
                  'Edad: ' + fila.semana + ' sem',
                  'PG: ' + numeroODash(fila.media_g),
                  'CV: ' + numeroODash(fila.cv_pct, 1) + '%'
                ];
                if (meta.galpon) lineas.splice(1, 0, 'Galpón: ' + meta.galpon);
                if (meta.variedad) lineas.splice(meta.galpon ? 2 : 1, 0, 'Variedad: ' + meta.variedad);
                return lineas;
              }
            }
          })
        }
      }
    };
  }

  function crearGraficoDetalle(fila) {
    destruirGrafico('detalle');
    const canvas = document.getElementById('serGraficoDetalleMedicion');
    if (!canvas || typeof Chart === 'undefined') return;
    const color = coloresTema();
    graficos.detalle = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: LABELS_HIST,
        datasets: [{
          label: 'Sueros',
          data: fila.histograma || fila.g_valores || [],
          backgroundColor: AZUL_BARRA,
          borderColor: AZUL_BARRA_BORDE,
          hoverBackgroundColor: AZUL_BARRA_HOVER,
          borderWidth: 1,
          borderRadius: 4,
          maxBarThickness: 40
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: color.text, font: { size: 10 } },
            title: { display: true, text: 'Grupo de título (0–18)', color: color.text, font: { size: 10, weight: '600' } }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 10 },
              stepSize: 1,
              precision: 0,
              callback: function (valor) { return formatMiles(valor); }
            },
            title: { display: true, text: 'Sueros', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            callbacks: {
              title: function (items) {
                return 'Grupo g' + (items[0] ? items[0].label : '');
              },
              label: function (ctx) {
                return formatMiles(ctx.parsed.y) + ' sueros';
              }
            }
          })
        }
      }
    });
  }

  function textoDetalle(valor) {
    return valor == null || valor === '' ? '—' : String(valor);
  }

  function enteroDetalle(valor) {
    if (valor == null || valor === '') return '—';
    return formatMiles(Number(valor));
  }

  function renderizarDetalleLectura(fila, mantenerModal) {
    estadoDetalle = fila;
    estadoDetalleEditando = false;
    datosEdicionDetalle = null;
    if (modalMedicionTitulo) {
      modalMedicionTitulo.textContent = 'Evaluación ' + textoLectura(fila.codigo_historia) +
        ' · Lote ' + textoLectura(fila.lote);
    }
    renderizarAccionesDetalle(fila, false);

    const enfermedad = [textoLectura(fila.enfermedad_codigo), textoLectura(fila.enfermedad_nombre)]
      .filter(function (parte) { return parte && parte !== '—'; })
      .join(' · ') || '—';
    const granjas = [fila.granja_prod, fila.granja_lev]
      .map(function (valor) { return String(valor || '').trim(); })
      .filter(Boolean)
      .filter(function (valor, indice, lista) { return lista.indexOf(valor) === indice; })
      .join(' / ');
    const granja = granjas || textoLectura(fila.granja_sede);
    const sede = textoLectura(fila.granja_sede || fila.granja_prod || fila.granja_lev);
    const galpon = [fila.galpon, fila.marca_galpon, fila.sububicacion_galpon]
      .map(function (valor) { return String(valor || '').trim(); })
      .filter(Boolean)
      .filter(function (valor, indice, lista) { return lista.indexOf(valor) === indice; })
      .join(' · ');
    const fechaBase = fila.fecha_base_display || fila.fecha_recepcion_display ||
      fila.fecha_encasetamiento_display || '—';
    const gs = Array.isArray(fila.g_valores)
      ? fila.g_valores
      : (Array.isArray(fila.histograma) ? fila.histograma : []);
    const totalSueros = fila.total_sueros != null
      ? Number(fila.total_sueros)
      : gs.reduce(function (acumulado, valor) {
        return acumulado + Math.max(0, Math.trunc(Number(valor) || 0));
      }, 0);
    const alertaPositivos = fila.alerta_positivos
      ? '<div class="ser-pos-alert-badge"><i class="bx bx-error-circle"></i> ' +
        'Alerta: hay muestras positivas en ' + escaparHtml(textoLectura(fila.enfermedad_codigo)) +
        ' (enfermedad de seguimiento especial).</div>'
      : '';
    const alertaAnulada = !fila.activa
      ? '<div class="ser-lectura-alerta-anulada"><i class="bx bx-block" aria-hidden="true"></i> ' +
        'Medición anulada' +
        (fila.anulado_en_display ? ' el ' + escaparHtml(fila.anulado_en_display) : '') +
        (fila.motivo_anulacion ? ': ' + escaparHtml(fila.motivo_anulacion) : '') +
        '</div>'
      : '';

    const bloqueLote = '<div class="ser-lote-info ser-lote-info-lectura">' +
      '<div><span>Lote</span><strong>' + escaparHtml(textoLectura(fila.lote)) + '</strong></div>' +
      '<div><span>Empresa</span><strong>' + escaparHtml(textoLectura(fila.empresa)) + '</strong></div>' +
      '<div><span>Variedad</span><strong>' + escaparHtml(textoLectura(fila.variedad)) + '</strong></div>' +
      '<div><span>Granja</span><strong>' + escaparHtml(granja) + '</strong></div>' +
      '<div><span>Galpón</span><strong>' + escaparHtml(galpon || '—') + '</strong></div>' +
      '<div><span>Fecha base</span><strong>' + escaparHtml(fechaBase) + '</strong></div>' +
    '</div>';

    const fechasHtml = '<div class="ser-fechas-grid ser-lectura-fechas" role="group" aria-label="Fechas de la medición">' +
      campoLectura('Fecha de toma de muestras', fila.fecha_display) +
      campoLectura('Fecha ingreso laboratorio', fila.fecha_ingreso_lab_display) +
      campoLectura('Fecha análisis laboratorio', fila.fecha_analisis_lab_display) +
      campoLectura('Fecha de emisión resultado laboratorio', fila.fecha_emision_lab_display) +
      campoLectura('Fecha de registro de datos', fila.creado_en_display) +
    '</div>';

    const datosHtml = '<div class="ser-lectura-grid ser-lectura-grid-principal">' +
      campoLectura('Código / Historia', fila.codigo_historia) +
      campoLectura('Sede', sede) +
      campoLectura('Lote', fila.lote) +
      campoLectura('Semana / Edad', fila.semana != null ? formatMiles(fila.semana) : '') +
      campoLectura('Enfermedad', enfermedad) +
      campoLectura('Laboratorio', fila.laboratorio_nombre || 'Sin especificar') +
      campoLectura('Kit ELISA', fila.kit_nombre || 'Sin especificar') +
      campoLectura('Quién diligencia', fila.quien_diligencia_nombre) +
      campoLectura('Técnico', fila.tecnico_nombre) +
      '<div class="ser-contexto-grid ser-lectura-contexto">' +
        bloqueObservacionesDetalle(fila) +
        bloquePdfDetalle(fila) +
      '</div>' +
    '</div>';

    const resultadosHtml = '<div class="ser-form-subhead ser-lectura-subhead"><div>' +
      '<h3>Resultados numéricos de serología</h3>' +
      '<p>Todos los campos son obligatorios y deben ser ≥ 0. Se valida que Mínimo ≤ MediaG ≤ Máximo.</p>' +
    '</div></div>' +
    '<div class="ser-lectura-grid ser-lectura-grid-4">' +
      campoLectura('MediaG / PG', fila.media_g_fmt) +
      campoLectura('% CV', fila.cv_pct_fmt) +
      campoLectura('Mínimo / Min', fila.minimo_fmt) +
      campoLectura('Máximo / Max', fila.maximo_fmt) +
    '</div>';

    const histogramaHtml = '<div class="ser-form-subhead ser-lectura-subhead"><div>' +
      '<h3>Histograma de títulos (g0–g18)</h3>' +
      '<p>Casillas enteras ≥ 0. Las casillas vacías equivalen a 0; el total de sueros se calcula automáticamente.</p>' +
    '</div></div>' +
    '<div class="ser-hist-toolbar ser-lectura-hist-toolbar">' +
      '<p class="ser-help">Distribución de sueros por título entre g0 y g18.</p>' +
      '<div class="ser-total"><span>Total sueros / muestras</span>' +
        '<output>' + escaparHtml(formatMiles(totalSueros)) + '</output></div>' +
    '</div>' +
    bloqueHistogramaDetalle(fila) +
    '<div class="ser-modal-subtitle ser-lectura-chart-title"><i class="bx bx-bar-chart-alt-2"></i> Histograma 0–18 de la medición</div>' +
    '<div class="ser-detalle-chart-wrap ser-lectura-chart-wrap">' +
      '<canvas id="serGraficoDetalleMedicion" role="img" aria-label="Histograma de grupos 0 a 18 de la medición"></canvas>' +
    '</div>';

    const positividadHtml = '<div class="ser-lectura-grid ser-lectura-grid-4">' +
      campoLectura('Muestras negativas', enteroDetalle(fila.muestras_negativas)) +
      campoLectura('Muestras positivas', enteroDetalle(fila.muestras_positivas)) +
      campoLectura('Media aritmética (opcional)', fila.media_aritmetica_fmt) +
      campoLectura('Desviación estándar / SD (opcional)', fila.desviacion_estandar_fmt) +
    '</div>' + alertaPositivos + alertaAnulada;

    modalMedicionBody.innerHTML =
      '<div class="ser-lectura-form">' +
        '<section class="ser-lectura-seccion" aria-labelledby="serDetalleTitulo1">' +
          '<div class="ser-card-head ser-lectura-head">' +
            '<span class="ser-step" aria-hidden="true">1</span>' +
            '<div>' +
              '<h2 id="serDetalleTitulo1">Datos principales y resultados</h2>' +
              '<p>Fechas de la medición, identificación, sede, lote, edad, enfermedad, laboratorio, kit, responsables, observaciones, PDF y resultados numéricos obligatorios.</p>' +
            '</div>' +
          '</div>' +
          fechasHtml +
          datosHtml +
          bloqueLote +
          resultadosHtml +
          histogramaHtml +
        '</section>' +
        '<section class="ser-lectura-seccion" aria-labelledby="serDetalleTitulo2">' +
          '<div class="ser-card-head ser-lectura-head">' +
            '<span class="ser-step" aria-hidden="true">2</span>' +
            '<div>' +
              '<h2 id="serDetalleTitulo2">Positividad y estadística complementaria</h2>' +
              '<p>Negativas + positivas debe coincidir con el total de sueros del histograma. La media aritmética y la desviación estándar son opcionales.</p>' +
            '</div>' +
          '</div>' +
          positividadHtml +
        '</section>' +
      '</div>';

    const modalYaAbierto = modalMedicionEl.classList.contains('show');
    if (!modalYaAbierto) {
      modalMedicion.show();
    } else if (estadoDetalle) {
      window.setTimeout(function () {
        crearGraficoDetalle(estadoDetalle);
        const cerrar = modalMedicionEl.querySelector('.btn-close');
        if (cerrar) {
          try { cerrar.focus({ preventScroll: true }); } catch (error) { cerrar.focus(); }
        }
      }, 40);
    }
  }

  async function cargarDetalleCompleto(id) {
    const idNum = Number(id);
    if (detallesPorId.has(idNum)) return detallesPorId.get(idNum);
    const respuesta = await fetch(urlDetalleMedicion(idNum), {
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      }
    });
    let data = {};
    try { data = await respuesta.json(); } catch (error) { data = {}; }
    if (!respuesta.ok || data.status !== 'ok' || !data.medicion) {
      throw new Error(data.msg || 'No se pudo cargar el detalle de la evaluación.');
    }
    detallesPorId.set(idNum, data.medicion);
    return data.medicion;
  }

  async function abrirDetalleMedicion(id, filaExterna) {
    if (filaExterna) {
      renderizarDetalleLectura(filaExterna, true);
      return;
    }
    if (!modalMedicionEl || !modalMedicionBody || !modalMedicion) return;
    const idNum = Number(id);
    if (!isFinite(idNum) || idNum <= 0) return;
    const filaBase = filasPorId.get(idNum) || { id: idNum };
    if (detallesPorId.has(idNum)) {
      ++tokenDetalle;
      renderizarDetalleLectura(detallesPorId.get(idNum), true);
      return;
    }
    // Si la fila ya trae la ficha completa (por ejemplo desde otro flujo),
    // se renderiza de inmediato sin viaje adicional al servidor.
    if (filaBase.muestras_negativas !== undefined &&
        filaBase.porcentaje_positivos_fmt !== undefined &&
        filaBase.quien_diligencia_nombre !== undefined) {
      renderizarDetalleLectura(filaBase, true);
      return;
    }
    const token = ++tokenDetalle;
    if (modalMedicionTitulo) {
      modalMedicionTitulo.textContent = 'Evaluación ' + (filaBase.codigo_historia || '');
    }
    renderizarAccionesDetalle(null, false);
    modalMedicionBody.innerHTML =
      '<div class="ser-inline-cargando"><span><span class="ser-spinner" aria-hidden="true"></span> ' +
      'Cargando detalle de la evaluación.</span></div>';
    if (!modalMedicionEl.classList.contains('show')) {
      modalMedicion.show();
    }
    try {
      const fila = await cargarDetalleCompleto(idNum);
      if (token !== tokenDetalle) return;
      renderizarDetalleLectura(fila, true);
    } catch (error) {
      if (token !== tokenDetalle) return;
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'No se pudo cargar el detalle',
          text: error && error.message ? error.message : 'Intenta de nuevo.',
          confirmButtonColor: '#8a5a00'
        });
      }
      if (modalMedicion) modalMedicion.hide();
    }
  }

  function etiquetaPersonaInline(item) {
    const nombre = String(item && item.nombre ? item.nombre : '');
    return nombre + (item && item.cargo ? ' · ' + item.cargo : '');
  }

  function inlineForm() {
    return modalMedicionBody ? modalMedicionBody.querySelector('#serInlineEditForm') : null;
  }

  function inlineCampo(form, nombre) {
    return form ? form.querySelector('[name="' + nombre + '"]') : null;
  }

  function inlinePorId(form, id) {
    return form ? form.querySelector('#' + id) : null;
  }

  function formatearFechaInline(iso) {
    if (!iso) return '—';
    const partes = String(iso).slice(0, 10).split('-');
    if (partes.length !== 3) return iso;
    return partes[2] + '/' + partes[1] + '/' + partes[0];
  }

  function limpiarInlinePeticiones() {
    if (inlineHistorico && inlineHistorico.abort) {
      try { inlineHistorico.abort.abort(); } catch (error) { /* sin petición previa */ }
    }
    if (inlineDuplicado && inlineDuplicado.abort) {
      try { inlineDuplicado.abort.abort(); } catch (error) { /* sin petición previa */ }
    }
    if (inlineDuplicado && inlineDuplicado.timer) {
      window.clearTimeout(inlineDuplicado.timer);
    }
    inlineExtraccionToken += 1;
    inlineHistorico = { token: 0, abort: null, idLote: '', datos: null, cargando: false, error: false };
    inlineDuplicado = {
      token: 0, abort: null, timer: 0,
      bloqueante: false, permitido: false, mensaje: '', existente: null
    };
    inlineGuardando = false;
    inlineSemanaAuto = true;
  }

  function opcionesSedeInline(items, actual) {
    const actualNorm = String(actual == null ? '' : actual).trim().toUpperCase();
    let html = '<option value="">-- Seleccione sede --</option>';
    (items || []).forEach(function (item) {
      const codigo = String(item && item.codigo != null ? item.codigo : '');
      if (!codigo) return;
      const activo = item.activo !== false;
      const texto = String(item.nombre || codigo) + (!activo ? ' (inactivo)' : '');
      const sel = actualNorm && codigo.toUpperCase() === actualNorm ? ' selected' : '';
      html += '<option value="' + escaparHtml(codigo) + '"' + sel + '>' + escaparHtml(texto) + '</option>';
    });
    return html;
  }

  function opcionesCatalogoInline(items, actual, etiquetaFn, placeholder, conCodigo) {
    const actualNorm = String(actual == null ? '' : actual);
    let html = '<option value="">' + escaparHtml(placeholder || '-- Seleccione --') + '</option>';
    (items || []).forEach(function (item) {
      const id = String(item && item.id != null ? item.id : '');
      if (!id) return;
      const activo = item.activo !== false;
      const texto = etiquetaFn(item) + (!activo ? ' (inactivo)' : '');
      const sel = id === actualNorm ? ' selected' : '';
      const extra = conCodigo
        ? ' data-codigo="' + escaparHtml(String(item.codigo || '')) + '"'
        : '';
      html += '<option value="' + escaparHtml(id) + '"' + extra + sel + '>' +
        escaparHtml(texto) + '</option>';
    });
    return html;
  }

  function opcionesLoteInline(lotes, actual) {
    const actualNorm = String(actual == null ? '' : actual);
    let html = '<option value="">-- Seleccione un lote --</option>';
    (lotes || []).forEach(function (lote) {
      const id = String(lote && lote.id != null ? lote.id : '');
      if (!id) return;
      const sel = id === actualNorm ? ' selected' : '';
      html += '<option value="' + escaparHtml(id) + '"' +
        ' data-etiqueta="' + escaparHtml(String(lote.lote || '')) + '"' +
        ' data-estado="' + escaparHtml(String(lote.estado || 'ACTIVO')) + '"' +
        ' data-prefijo="' + escaparHtml(String(lote.prefijo || 'Otros')) + '"' +
        ' data-fecha="' + escaparHtml(String(lote.fecha_base || '')) + '"' +
        ' data-variedad="' + escaparHtml(String(lote.variedad || '')) + '"' +
        ' data-empresa="' + escaparHtml(String(lote.empresa || '')) + '"' +
        ' data-granja="' + escaparHtml(String(lote.granja || '')) + '"' +
        ' data-galpon="' + escaparHtml(String(lote.galpon || '')) + '"' + sel + '>' +
        escaparHtml('LOTE ' + String(lote.lote || id)) + '</option>';
    });
    return html;
  }

  function opcionesPersonaInline(items, actual, conCargo) {
    const actualNorm = String(actual == null ? '' : actual);
    let html = '<option value="">Sin asignar</option>';
    (items || []).forEach(function (item) {
      const id = String(item && item.id != null ? item.id : '');
      if (!id) return;
      const nombre = String(item.nombre || '');
      const cargo = conCargo ? String(item.cargo || '') : '';
      const activo = item.activo !== false;
      const texto = nombre + (cargo ? ' · ' + cargo : '') + (!activo ? ' (inactivo)' : '');
      const sel = id === actualNorm ? ' selected' : '';
      html += '<option value="' + escaparHtml(id) + '"' +
        ' data-nombre="' + escaparHtml(nombre) + '"' +
        ' data-detalle="' + escaparHtml(cargo) + '"' + sel + '>' +
        escaparHtml(texto) + '</option>';
    });
    return html;
  }

  function construirFormularioInline(data) {
    const v = (data && data.valores) || {};
    const cat = (data && data.catalogos) || {};
    const med = (data && data.medicion) || {};
    const fechaMax = (data && data.fecha_max) || '';
    const fechaRegistro = med.creado_en_display || '—';
    const valor = function (clave) { return v[clave] == null ? '' : String(v[clave]); };
    const idLote = valor('id_lote');
    const idEnfermedad = valor('id_enfermedad');
    const idLaboratorio = valor('id_laboratorio');
    const idKit = valor('id_kit');
    const idQuien = valor('id_quien_diligencia');
    const idTecnico = valor('id_tecnico');
    const selLote = opcionesLoteInline(data && data.lotes, idLote);
    const selSede = opcionesSedeInline(cat.sede, valor('granja_sede'));
    const selEnfermedad = opcionesCatalogoInline(
      cat.enfermedad, idEnfermedad,
      function (e) { return (e.codigo || '') + ' · ' + (e.nombre || ''); },
      '-- Seleccione --', true
    );
    const selLaboratorio = opcionesCatalogoInline(
      cat.laboratorio, idLaboratorio,
      function (l) { return l.nombre || l.codigo || ''; },
      'Seleccionar...', false
    );
    const selKit = opcionesCatalogoInline(
      cat.kit, idKit,
      function (k) { return k.nombre || k.codigo || ''; },
      'Seleccionar...', false
    );
    const selQuien = opcionesPersonaInline(cat.quienes_diligencia, idQuien, false);
    const selTecnico = opcionesPersonaInline(cat.responsables, idTecnico, true);

    let gCamposHtml = '';
    let totalInicial = 0;
    for (let i = 0; i < 19; i += 1) {
      const gVal = valor('g' + i);
      const gNum = Math.max(0, Math.trunc(Number(gVal) || 0));
      totalInicial += gNum;
      gCamposHtml +=
        '<div class="ser-hist-cell">' +
          '<label for="serG' + i + '">g' + i + '</label>' +
          '<input type="number" class="ser-g-input" id="serG' + i + '" name="g' + i + '"' +
            ' value="' + escaparHtml(gVal === '' ? '0' : gVal) + '"' +
            ' min="0" max="32767" step="1" inputmode="numeric" autocomplete="off"' +
            ' aria-label="g' + i + '">' +
        '</div>';
    }

    const obsValor = valor('observaciones');
    const tienePdf = Boolean(med.id_adjunto);
    const nombrePdf = tienePdf ? (med.adjunto_nombre || 'documento.pdf') : '';
    const urlPdf = tienePdf ? urlAdjunto(med.id_adjunto) : '#';
    const urlPdfDescarga = tienePdf ? urlPdf + '?descargar=1' : '#';
    const botonEliminarPdf = (tienePdf && puedeEliminar)
      ? '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-sm js-eliminar-pdf-inline" id="serPdfEliminar"' +
          ' data-id="' + escaparHtml(String(med.id == null ? '' : med.id)) + '"' +
          ' data-url="' + escaparHtml(String(med.id == null ? '' : urlEliminarPdf(med.id))) + '">' +
          '<i class="bx bx-trash"></i> Eliminar PDF</button>'
      : '';
    const pdfActualHtml =
      '<div class="ser-pdf-actual" id="serPdfActual"' + (tienePdf ? '' : ' hidden') + '>' +
        '<i class="bx bxs-file-pdf" aria-hidden="true"></i>' +
        '<div class="ser-pdf-meta">' +
          '<span>Adjunto actual</span>' +
          '<strong id="serPdfNombre">' + escaparHtml(nombrePdf) + '</strong>' +
        '</div>' +
        '<a class="ser-btn ser-btn-ghost ser-btn-sm" id="serPdfVer" target="_blank" rel="noopener"' +
          ' href="' + escaparHtml(urlPdf) + '">' +
          '<i class="bx bx-show"></i> Ver</a>' +
        '<a class="ser-btn ser-btn-ghost ser-btn-sm" id="serPdfDescargar"' +
          ' href="' + escaparHtml(urlPdfDescarga) + '">' +
          '<i class="bx bx-download"></i> Descargar</a>' +
        botonEliminarPdf +
      '</div>';

    const personaBtnHtml =
      '<button type="button" class="ser-catalogo-btn js-ser-admin-personas" data-tipo="quien_diligencia"' +
      ' title="Administrar quién diligencia" aria-label="Administrar quién diligencia">' +
      '<i class="bx bx-cog"></i></button>';
    const personaBtnTecnicoHtml =
      '<button type="button" class="ser-catalogo-btn js-ser-admin-personas" data-tipo="responsable"' +
      ' title="Administrar técnicos" aria-label="Administrar técnicos">' +
      '<i class="bx bx-cog"></i></button>';

    return '<form id="serInlineEditForm" class="ser-form ser-inline-form" method="post" enctype="multipart/form-data"' +
      ' data-form-propio data-modo="editar" data-id-medicion="' +
        escaparHtml(String(med.id == null ? '' : med.id)) + '"' +
      ' data-fecha-max="' + escaparHtml(fechaMax) + '"' +
      ' data-granja-existente="' + (valor('granja_sede') ? '1' : '0') + '"' +
      ' data-pos-existente="' + ((valor('muestras_negativas') !== '' || valor('muestras_positivas') !== '') ? '1' : '0') + '"' +
      ' novalidate autocomplete="off">' +
      '<input type="hidden" name="id_medicion" id="serIdMedicion" value="' +
        escaparHtml(String(med.id == null ? '' : med.id)) + '">' +

      '<section class="ser-top-grid" aria-label="Lote, historial reciente y adjunto PDF">' +
        '<div class="ser-top-left">' +
          '<section class="ser-card ser-lote-card" aria-labelledby="serTituloLotePrincipal">' +
            '<div class="ser-card-head ser-lote-card-head">' +
              '<span class="ser-step" aria-hidden="true"><i class="bx bx-package"></i></span>' +
              '<div>' +
                '<h2 id="serTituloLotePrincipal">Lote</h2>' +
                '<p>Selecciona el lote de la medición. La semana se sugiere automáticamente con la fecha base del lote.</p>' +
              '</div>' +
            '</div>' +
            '<div class="ser-field">' +
              '<label class="ser-label" for="serLote">Lote <span class="ser-req" aria-hidden="true">*</span></label>' +
              '<div class="lote-picker">' +
                '<select id="serLote" name="id_lote" class="form-select ser-input" required>' + selLote + '</select>' +
              '</div>' +
              '<div class="ser-error" data-error-for="id_lote" aria-live="polite"></div>' +
            '</div>' +
          '</section>' +
          '<section class="ser-card ser-historico-card" id="serLoteHistorico" aria-labelledby="serTituloHistorico">' +
            '<div class="ser-card-head ser-historico-head">' +
              '<span class="ser-step" aria-hidden="true"><i class="bx bx-history"></i></span>' +
              '<div>' +
                '<h2 id="serTituloHistorico">Últimas mediciones del lote</h2>' +
                '<p id="serHistoricoSubtitulo">Selecciona un lote para ver sus últimas mediciones.</p>' +
              '</div>' +
            '</div>' +
            '<div class="ser-historico-body" id="serLoteHistoricoBody" aria-live="polite">' +
              '<div class="ser-historico-empty" id="serHistoricoVacio">Selecciona un lote para ver sus últimas mediciones</div>' +
            '</div>' +
          '</section>' +
        '</div>' +
        '<div class="ser-top-right">' +
          '<section class="ser-card ser-pdf-first" aria-labelledby="serTituloPdf">' +
            '<div class="ser-card-head ser-pdf-first-head">' +
              '<span class="ser-step" aria-hidden="true"><i class="bx bxs-file-pdf"></i></span>' +
              '<div>' +
                '<h2 id="serTituloPdf">Adjuntar PDF</h2>' +
                '<p>Opcional. Si el PDF contiene texto, se intentarán detectar automáticamente los campos con coincidencia clara; siempre puedes corregirlos antes de guardar.</p>' +
              '</div>' +
            '</div>' +
            '<div class="ser-pdf-first-grid">' +
              '<div class="ser-field ser-pdf-input-field">' +
                '<label class="ser-label" for="serPdf">Adjuntar PDF <span class="ser-opt">(opcional, máximo 10 MB)</span></label>' +
                '<input type="file" class="form-control ser-input" id="serPdf" name="pdf" accept=".pdf,application/pdf">' +
                '<div class="ser-help">Se valida extensión .pdf, MIME application/pdf y cabecera %PDF-. En edición, si seleccionas otro archivo reemplaza el actual.</div>' +
                '<div class="ser-error" data-error-for="pdf" aria-live="polite"></div>' +
                '<div class="ser-pdf-feedback" id="serPdfAutocompletado" role="status" aria-live="polite" hidden></div>' +
                '<div class="ser-dup-alert" id="serDuplicadoAviso" role="alert" hidden></div>' +
              '</div>' +
              '<div class="ser-field ser-contexto-pdf">' + pdfActualHtml + '</div>' +
            '</div>' +
          '</section>' +
        '</div>' +
      '</section>' +

      '<section class="ser-card" aria-labelledby="serTituloSeccion1">' +
        '<div class="ser-card-head">' +
          '<span class="ser-step" aria-hidden="true">1</span>' +
          '<div>' +
            '<h2 id="serTituloSeccion1">Datos principales y resultados</h2>' +
            '<p>Fechas de la medición, identificación, sede, lote, edad, enfermedad, laboratorio, kit, responsables, observaciones, PDF y resultados numéricos obligatorios.</p>' +
          '</div>' +
        '</div>' +
        '<div class="ser-fechas-grid" role="group" aria-label="Fechas de la medición">' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serFecha">Fecha de toma de muestras <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="date" class="form-control ser-input" id="serFecha" name="fecha" value="' +
              escaparHtml(valor('fecha')) + '" max="' + escaparHtml(fechaMax) + '" required>' +
            '<div class="ser-error" data-error-for="fecha" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serFechaIngresoLab">Fecha ingreso laboratorio</label>' +
            '<input type="date" class="form-control ser-input" id="serFechaIngresoLab" name="fecha_ingreso_lab" value="' +
              escaparHtml(valor('fecha_ingreso_lab')) + '" max="' + escaparHtml(fechaMax) + '">' +
            '<div class="ser-error" data-error-for="fecha_ingreso_lab" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serFechaAnalisisLab">Fecha análisis laboratorio</label>' +
            '<input type="date" class="form-control ser-input" id="serFechaAnalisisLab" name="fecha_analisis_lab" value="' +
              escaparHtml(valor('fecha_analisis_lab')) + '" max="' + escaparHtml(fechaMax) + '">' +
            '<div class="ser-error" data-error-for="fecha_analisis_lab" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serFechaEmisionLab">Fecha de emisión resultado laboratorio</label>' +
            '<input type="date" class="form-control ser-input" id="serFechaEmisionLab" name="fecha_emision_lab" value="' +
              escaparHtml(valor('fecha_emision_lab')) + '" max="' + escaparHtml(fechaMax) + '">' +
            '<div class="ser-error" data-error-for="fecha_emision_lab" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serFechaRegistro">Fecha de registro de datos</label>' +
            '<input type="text" class="form-control ser-input ser-input-readonly" id="serFechaRegistro" value="' +
              escaparHtml(fechaRegistro) + '" readonly aria-readonly="true" tabindex="-1">' +
          '</div>' +
        '</div>' +
        '<div class="ser-grid ser-grid-compact">' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serCodigo">Código / Historia <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="text" class="form-control ser-input" id="serCodigo" name="codigo_historia" value="' +
              escaparHtml(valor('codigo_historia')) + '" maxlength="80" required placeholder="Ej: 265959">' +
            '<div class="ser-error" data-error-for="codigo_historia" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serGranjaSede">Sede <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<select class="form-select ser-input" id="serGranjaSede" name="granja_sede"' +
              (valor('granja_sede') ? ' required' : '') + '>' + selSede + '</select>' +
            '<div class="ser-help">Sede donde se tomó la muestra (catálogo compartido Lourdes / Vargas).</div>' +
            '<div class="ser-error" data-error-for="granja_sede" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serSemana">Semana / Edad <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serSemana" name="semana" value="' +
              escaparHtml(valor('semana')) + '" min="1" max="120" step="1" inputmode="numeric" required placeholder="1–120">' +
            '<div class="ser-help" id="serSemanaAyuda">Se sugiere según la fecha base del lote; siempre es editable (1–120).</div>' +
            '<div class="ser-error" data-error-for="semana" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serEnfermedad">Enfermedad <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<div class="ser-select-acciones">' +
              '<select class="form-select ser-input" id="serEnfermedad" name="id_enfermedad" required>' + selEnfermedad + '</select>' +
            '</div>' +
            '<div class="ser-error" data-error-for="id_enfermedad" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serLaboratorio">Laboratorio <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<div class="ser-select-acciones">' +
              '<select class="form-select ser-input" id="serLaboratorio" name="id_laboratorio" data-valor-inicial="' +
                escaparHtml(idLaboratorio) + '" required>' + selLaboratorio + '</select>' +
            '</div>' +
            '<div class="ser-error" data-error-for="id_laboratorio" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serKit">Kit ELISA <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<div class="ser-select-acciones">' +
              '<select class="form-select ser-input" id="serKit" name="id_kit" data-valor-inicial="' +
                escaparHtml(idKit) + '" required>' + selKit + '</select>' +
            '</div>' +
            '<div class="ser-error" data-error-for="id_kit" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serQuienDiligencia">Quien diligencia</label>' +
            '<div class="nec-select-acciones ser-persona-select">' +
              '<select class="form-select ser-input" id="serQuienDiligencia" name="id_quien_diligencia" data-catalogo="quien_diligencia">' +
                selQuien + '</select>' + personaBtnHtml +
            '</div>' +
            '<div class="ser-error" data-error-for="id_quien_diligencia" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serTecnico">Tecnico</label>' +
            '<div class="nec-select-acciones ser-persona-select">' +
              '<select class="form-select ser-input" id="serTecnico" name="id_tecnico" data-catalogo="responsable">' +
                selTecnico + '</select>' + personaBtnTecnicoHtml +
            '</div>' +
            '<div class="ser-help">Responsable de la toma de muestras</div>' +
            '<div class="ser-error" data-error-for="id_tecnico" aria-live="polite"></div>' +
          '</div>' +
        '</div>' +
        '<div class="ser-form-subhead">' +
          '<div>' +
            '<h3>Resultados numéricos de serología</h3>' +
            '<p>Todos los campos son obligatorios y deben ser ≥ 0. Se valida que Mínimo ≤ MediaG ≤ Máximo.</p>' +
          '</div>' +
        '</div>' +
        '<div class="ser-grid ser-metricas-row" role="group" aria-label="Resultados numéricos y observaciones">' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMediaG">MediaG / PG <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMediaG" name="media_g" value="' +
              escaparHtml(valor('media_g')) + '" min="0" step="0.01" inputmode="decimal" required placeholder="0.00">' +
            '<div class="ser-error" data-error-for="media_g" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serCv">% CV <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serCv" name="cv_pct" value="' +
              escaparHtml(valor('cv_pct')) + '" min="0" step="0.01" inputmode="decimal" required placeholder="0.00">' +
            '<div class="ser-error" data-error-for="cv_pct" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMinimo">Mínimo / Min <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMinimo" name="minimo" value="' +
              escaparHtml(valor('minimo')) + '" min="0" step="0.01" inputmode="decimal" required placeholder="0.00">' +
            '<div class="ser-error" data-error-for="minimo" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMaximo">Máximo / Max <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMaximo" name="maximo" value="' +
              escaparHtml(valor('maximo')) + '" min="0" step="0.01" inputmode="decimal" required placeholder="0.00">' +
            '<div class="ser-error" data-error-for="maximo" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field ser-obs-compact">' +
            '<label class="ser-label" for="serObservaciones">Observaciones</label>' +
            '<textarea class="form-control ser-input ser-textarea" id="serObservaciones" name="observaciones" maxlength="500" rows="1" placeholder="Notas opcionales de la medición…">' +
              escaparHtml(obsValor) + '</textarea>' +
            '<div class="ser-counter"><span id="serObsContador">' + String(obsValor.length) + '</span>/500</div>' +
            '<div class="ser-error" data-error-for="observaciones" aria-live="polite"></div>' +
          '</div>' +
        '</div>' +
        '<div class="ser-form-subhead">' +
          '<div>' +
            '<h3>Histograma de títulos (g0–g18)</h3>' +
            '<p>Casillas enteras ≥ 0. Las casillas vacías equivalen a 0; el total de sueros se calcula automáticamente.</p>' +
          '</div>' +
        '</div>' +
        '<div class="ser-hist-toolbar">' +
          '<p class="ser-help">Escribe la cantidad de sueros por título. Puedes desplazarte con Tab entre las 19 casillas.</p>' +
          '<div class="ser-total" aria-live="polite">' +
            '<span>Total sueros / muestras</span>' +
            '<output id="serTotalSueros">' + String(totalInicial) + '</output>' +
          '</div>' +
        '</div>' +
        '<div class="ser-hist-scroll">' +
          '<div class="ser-hist-row" role="group" aria-label="Histograma g0 a g18">' + gCamposHtml + '</div>' +
        '</div>' +
        '<div class="ser-error" id="serHistError" data-error-for="histograma" aria-live="polite"></div>' +
      '</section>' +

      '<section class="ser-card" aria-labelledby="serTituloSeccion2">' +
        '<div class="ser-card-head">' +
          '<span class="ser-step" aria-hidden="true">2</span>' +
          '<div>' +
            '<h2 id="serTituloSeccion2">Positividad y estadística complementaria</h2>' +
            '<p>Negativas + positivas debe coincidir con el total de sueros del histograma. La media aritmética y la desviación estándar son opcionales.</p>' +
          '</div>' +
        '</div>' +
        '<div class="ser-grid ser-grid-compact">' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMuestrasDudosas">Muestras dudosas / DUD</label>' +
            '<input type="number" class="form-control ser-input" id="serMuestrasDudosas" name="muestras_dudosas" value="' +
              escaparHtml(valor('muestras_dudosas')) + '" min="0" step="1" inputmode="numeric" placeholder="0">' +
            '<div class="ser-error" data-error-for="muestras_dudosas" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMuestrasNegativas">Muestras negativas <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMuestrasNegativas" name="muestras_negativas" value="' +
              escaparHtml(valor('muestras_negativas')) + '" min="0" step="1" inputmode="numeric" placeholder="0">' +
            '<div class="ser-error" data-error-for="muestras_negativas" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMuestrasPositivas">Muestras positivas <span class="ser-req" aria-hidden="true">*</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMuestrasPositivas" name="muestras_positivas" value="' +
              escaparHtml(valor('muestras_positivas')) + '" min="0" step="1" inputmode="numeric" placeholder="0">' +
            '<div class="ser-error" data-error-for="muestras_positivas" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serMediaAritmetica">Media aritmética <span class="ser-opt">(opcional)</span></label>' +
            '<input type="number" class="form-control ser-input" id="serMediaAritmetica" name="media_aritmetica" value="' +
              escaparHtml(valor('media_aritmetica')) + '" min="0" step="0.01" inputmode="decimal" placeholder="Ej: 15230.50">' +
            '<div class="ser-error" data-error-for="media_aritmetica" aria-live="polite"></div>' +
          '</div>' +
          '<div class="ser-field">' +
            '<label class="ser-label" for="serDesviacion">Desviación estándar / SD <span class="ser-opt">(opcional)</span></label>' +
            '<input type="number" class="form-control ser-input" id="serDesviacion" name="desviacion_estandar" value="' +
              escaparHtml(valor('desviacion_estandar')) + '" min="0" step="0.01" inputmode="decimal" placeholder="Ej: 3200.00">' +
            '<div class="ser-error" data-error-for="desviacion_estandar" aria-live="polite"></div>' +
          '</div>' +
        '</div>' +
        '<div class="ser-error" data-error-for="positividad" aria-live="polite"></div>' +
      '</section>' +

      '<div class="ser-form-actions">' +
        '<button type="button" class="ser-btn ser-btn-ghost js-cancelar-edicion-inline">' +
          '<i class="bx bx-x"></i> Cancelar</button>' +
        '<div class="ser-form-actions-right">' +
          '<button type="submit" class="ser-btn ser-btn-primary" id="serInlineGuardar">' +
            '<i class="bx bx-save"></i> Guardar</button>' +
        '</div>' +
      '</div>' +
    '</form>';
  }

  function limpiarErrorInlineCampo(form, campo) {
    if (!form || !campo) return;
    const cont = form.querySelector('[data-error-for="' + campo + '"]');
    if (cont) cont.textContent = '';
    if (campo === 'rango') {
      ['media_g', 'minimo', 'maximo'].forEach(function (nombre) {
        const inp = inlineCampo(form, nombre);
        if (inp) inp.classList.remove('is-invalid');
      });
      const contMedia = form.querySelector('[data-error-for="media_g"]');
      if (contMedia) contMedia.textContent = '';
      return;
    }
    if (campo === 'positividad') {
      ['muestras_negativas', 'muestras_positivas', 'muestras_dudosas'].forEach(function (nombre) {
        const inp = inlineCampo(form, nombre);
        if (inp) inp.classList.remove('is-invalid');
      });
      return;
    }
    const input = inlineCampo(form, campo);
    if (input) input.classList.remove('is-invalid');
    if (campo === 'id_quien_diligencia' || campo === 'id_tecnico') {
      const trigger = input && input.closest('.nec-select-acciones')
        ? input.closest('.nec-select-acciones').querySelector('.cs-trigger') : null;
      if (trigger) trigger.classList.remove('is-invalid');
    }
    if (campo === 'id_lote') {
      const trigger = form.querySelector('.lote-picker .lp-trigger');
      if (trigger) trigger.classList.remove('is-invalid');
    }
    if (/^g\d+$/.test(campo)) {
      const gInput = inlinePorId(form, 'serG' + campo.slice(1));
      if (gInput) gInput.classList.remove('is-invalid');
    }
  }

  function limpiarErroresInline(form) {
    if (!form) return;
    form.querySelectorAll('.is-invalid').forEach(function (el) {
      el.classList.remove('is-invalid');
    });
    form.querySelectorAll('[data-error-for]').forEach(function (el) {
      el.textContent = '';
    });
  }

  function leerNumeroDecimalInline(valor) {
    const texto = String(valor == null ? '' : valor).trim().replace(',', '.');
    if (!/^\d+(?:\.\d+)?$/.test(texto)) return null;
    const numero = Number(texto);
    return Number.isFinite(numero) ? numero : null;
  }

  function leerEnteroNoNegativoInline(valor) {
    const texto = String(valor == null ? '' : valor).trim();
    if (!/^\d+$/.test(texto)) return null;
    const numero = Number(texto);
    return Number.isFinite(numero) ? numero : null;
  }

  function validarFormularioInline(form) {
    const errores = {};
    const fechaMax = form.dataset.fechaMax || '';
    const fechaInput = inlineCampo(form, 'fecha');
    const codigoInput = inlineCampo(form, 'codigo_historia');
    const granjaInput = inlineCampo(form, 'granja_sede');
    const loteSelect = inlineCampo(form, 'id_lote');
    const semanaInput = inlineCampo(form, 'semana');
    const enfermedadSelect = inlineCampo(form, 'id_enfermedad');
    const laboratorioSelect = inlineCampo(form, 'id_laboratorio');
    const kitSelect = inlineCampo(form, 'id_kit');
    const mediaInput = inlineCampo(form, 'media_g');
    const cvInput = inlineCampo(form, 'cv_pct');
    const minimoInput = inlineCampo(form, 'minimo');
    const maximoInput = inlineCampo(form, 'maximo');
    const obsInput = inlineCampo(form, 'observaciones');
    const negInput = inlineCampo(form, 'muestras_negativas');
    const posInput = inlineCampo(form, 'muestras_positivas');
    const dudInput = inlineCampo(form, 'muestras_dudosas');
    const mediaAritInput = inlineCampo(form, 'media_aritmetica');
    const desviacionInput = inlineCampo(form, 'desviacion_estandar');
    const fechaIngresoInput = inlineCampo(form, 'fecha_ingreso_lab');
    const fechaAnalisisInput = inlineCampo(form, 'fecha_analisis_lab');
    const fechaEmisionInput = inlineCampo(form, 'fecha_emision_lab');
    const pdfInput = inlineCampo(form, 'pdf');
    const NUMERO_MAX = 9999999999.99;
    const CV_MAX = 9999.99;
    const SMALLINT_MAX = 32767;
    const PDF_MAX_BYTES = 10 * 1024 * 1024;
    const GRANJA_MAX = 100;

    const fechaValor = (fechaInput && fechaInput.value || '').trim();
    if (!fechaValor) {
      errores.fecha = 'La fecha de toma de muestras es obligatoria.';
    } else if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaValor)) {
      errores.fecha = 'La fecha de toma de muestras debe tener el formato YYYY-MM-DD.';
    } else if (fechaValor > fechaMax) {
      errores.fecha = 'La fecha de toma de muestras no puede ser futura.';
    } else if (fechaValor < '2020-01-01') {
      errores.fecha = 'La fecha de toma de muestras no puede ser anterior al 01/01/2020.';
    }

    const codigoValor = (codigoInput && codigoInput.value || '').trim();
    if (!codigoValor) {
      errores.codigo_historia = 'El Código / Historia es obligatorio.';
    } else if (codigoValor.length > 80) {
      errores.codigo_historia = 'El Código / Historia no puede superar 80 caracteres.';
    }

    const granjaValor = (granjaInput && granjaInput.value || '').trim();
    const requiereGranja = form.dataset.granjaExistente === '1';
    if (!granjaValor && requiereGranja) {
      errores.granja_sede = 'La Sede es obligatoria.';
    } else if (granjaValor.length > GRANJA_MAX) {
      errores.granja_sede = 'La Sede no puede superar ' + GRANJA_MAX + ' caracteres.';
    }

    if (!loteSelect || !loteSelect.value) {
      errores.id_lote = 'Selecciona un lote.';
    }

    const semanaValor = (semanaInput && semanaInput.value || '').trim();
    if (!semanaValor) {
      errores.semana = 'La Semana / Edad es obligatoria.';
    } else if (!/^\d+$/.test(semanaValor)) {
      errores.semana = 'La Semana / Edad debe ser un número entero entre 1 y 120.';
    } else {
      const semanaNum = Number(semanaValor);
      if (semanaNum < 1 || semanaNum > 120) {
        errores.semana = 'La Semana / Edad debe estar entre 1 y 120.';
      }
    }

    if (!enfermedadSelect || !enfermedadSelect.value) {
      errores.id_enfermedad = 'Selecciona una enfermedad.';
    }
    const permiteLabVacio = laboratorioSelect &&
      String(laboratorioSelect.dataset.valorInicial || '').trim() === '';
    const permiteKitVacio = kitSelect &&
      String(kitSelect.dataset.valorInicial || '').trim() === '';
    if (laboratorioSelect && !laboratorioSelect.value && !permiteLabVacio) {
      errores.id_laboratorio = 'Selecciona un laboratorio.';
    }
    if (kitSelect && !kitSelect.value && !permiteKitVacio) {
      errores.id_kit = 'Selecciona un kit ELISA.';
    }

    const definiciones = [
      ['media_g', mediaInput, 'MediaG / PG', NUMERO_MAX],
      ['cv_pct', cvInput, '% CV', CV_MAX],
      ['minimo', minimoInput, 'Mínimo', NUMERO_MAX],
      ['maximo', maximoInput, 'Máximo', NUMERO_MAX]
    ];
    const numeros = {};
    definiciones.forEach(function (def) {
      const campo = def[0];
      const input = def[1];
      const etiqueta = def[2];
      const maximo = def[3];
      const valor = leerNumeroDecimalInline(input ? input.value : '');
      if (valor === null) {
        errores[campo] = etiqueta + ' es obligatorio y debe ser un número mayor o igual a 0.';
      } else if (valor > maximo) {
        errores[campo] = etiqueta + ' supera el valor máximo permitido.';
      } else {
        numeros[campo] = valor;
      }
    });
    if (numeros.media_g !== undefined && numeros.minimo !== undefined && numeros.maximo !== undefined) {
      if (!(numeros.minimo <= numeros.media_g && numeros.media_g <= numeros.maximo)) {
        errores.rango = 'Debe cumplirse Mínimo ≤ MediaG ≤ Máximo.';
      }
    }

    let totalSueros = 0;
    let gValido = true;
    form.querySelectorAll('.ser-g-input').forEach(function (input) {
      const nombre = input.name;
      if (input.validity && input.validity.badInput) {
        errores[nombre] = nombre + ': escribe un número entero ≥ 0.';
        gValido = false;
        return;
      }
      const valor = (input.value || '').trim();
      if (!valor) return;
      if (!/^\d+$/.test(valor)) {
        errores[nombre] = nombre + ': debe ser un número entero ≥ 0.';
        gValido = false;
      } else if (Number(valor) > SMALLINT_MAX) {
        errores[nombre] = nombre + ': el máximo permitido es ' + SMALLINT_MAX + '.';
        gValido = false;
      } else {
        totalSueros += Number(valor);
      }
    });

    const negRaw = (negInput && negInput.value || '').trim();
    const posRaw = (posInput && posInput.value || '').trim();
    const dudRaw = (dudInput && dudInput.value || '').trim();
    const posExistente = form.dataset.posExistente === '1';
    const requierePos = posExistente || negRaw !== '' || posRaw !== '' ||
      (dudRaw !== '' && dudRaw !== '0');
    if (requierePos) {
      let neg = null;
      let pos = null;
      let dud = 0;
      if (negRaw === '') {
        errores.muestras_negativas = 'Las muestras negativas son obligatorias.';
      } else {
        neg = leerEnteroNoNegativoInline(negRaw);
        if (neg === null) errores.muestras_negativas = 'Las muestras negativas deben ser un número entero ≥ 0.';
      }
      if (posRaw === '') {
        errores.muestras_positivas = 'Las muestras positivas son obligatorias.';
      } else {
        pos = leerEnteroNoNegativoInline(posRaw);
        if (pos === null) errores.muestras_positivas = 'Las muestras positivas deben ser un número entero ≥ 0.';
      }
      if (dudRaw !== '') {
        dud = leerEnteroNoNegativoInline(dudRaw);
        if (dud === null) {
          errores.muestras_dudosas = 'Las muestras dudosas deben ser un número entero ≥ 0.';
          dud = null;
        }
      }
      if (neg !== null && pos !== null && dud !== null && gValido) {
        const totalPositividad = neg + dud + pos;
        if (totalPositividad !== totalSueros) {
          const etiqueta = dud > 0
            ? 'Negativas + dudosas + positivas'
            : 'Negativas + positivas';
          errores.positividad = etiqueta + ' (' + totalPositividad +
            ') debe ser igual al total de sueros del histograma (' + totalSueros + ').';
        }
      }
    }

    const validarDecimalOpcional = function (input, campo, etiqueta, maximo) {
      const raw = (input && input.value || '').trim();
      if (!raw) return;
      const valor = leerNumeroDecimalInline(raw);
      if (valor === null) {
        errores[campo] = etiqueta + ' debe ser un número mayor o igual a 0.';
      } else if (valor > maximo) {
        errores[campo] = etiqueta + ' supera el valor máximo permitido.';
      }
    };
    validarDecimalOpcional(mediaAritInput, 'media_aritmetica', 'La media aritmética', NUMERO_MAX);
    validarDecimalOpcional(desviacionInput, 'desviacion_estandar', 'La desviación estándar', NUMERO_MAX);

    const validarFechaOpcional = function (input, campo, etiqueta) {
      const valor = (input && input.value || '').trim();
      if (!valor) return '';
      if (!/^\d{4}-\d{2}-\d{2}$/.test(valor)) {
        errores[campo] = etiqueta + ' debe tener el formato YYYY-MM-DD.';
        return '';
      }
      if (valor > fechaMax) {
        errores[campo] = etiqueta + ' no puede ser futura.';
        return '';
      }
      if (valor < '2020-01-01') {
        errores[campo] = etiqueta + ' no puede ser anterior al 01/01/2020.';
        return '';
      }
      return valor;
    };
    const ingresoLab = validarFechaOpcional(fechaIngresoInput, 'fecha_ingreso_lab', 'La fecha de ingreso al laboratorio');
    const analisisLab = validarFechaOpcional(fechaAnalisisInput, 'fecha_analisis_lab', 'La fecha de análisis del laboratorio');
    const emisionLab = validarFechaOpcional(fechaEmisionInput, 'fecha_emision_lab', 'La fecha de emisión resultado laboratorio');
    if (ingresoLab && analisisLab && analisisLab < ingresoLab) {
      errores.fecha_analisis_lab = 'La fecha de análisis no puede ser anterior a la fecha de ingreso.';
    }
    if (analisisLab && emisionLab && emisionLab < analisisLab) {
      errores.fecha_emision_lab = 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de análisis.';
    } else if (ingresoLab && emisionLab && emisionLab < ingresoLab && !errores.fecha_emision_lab) {
      errores.fecha_emision_lab = 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de ingreso.';
    }

    if ((obsInput && obsInput.value || '').length > 500) {
      errores.observaciones = 'Las observaciones no pueden superar 500 caracteres.';
    }

    const archivo = pdfInput && pdfInput.files && pdfInput.files[0];
    if (archivo) {
      if (!/\.pdf$/i.test(archivo.name || '')) {
        errores.pdf = 'El adjunto debe tener extensión .pdf.';
      } else if (archivo.type && archivo.type.toLowerCase() !== 'application/pdf') {
        errores.pdf = 'El adjunto debe tener MIME application/pdf.';
      } else if (archivo.size <= 0) {
        errores.pdf = 'El archivo está vacío.';
      } else if (archivo.size > PDF_MAX_BYTES) {
        errores.pdf = 'El PDF supera el límite de 10 MB.';
      }
    }
    return errores;
  }

  function mostrarErroresInline(form, errores, mensajeGeneral) {
    if (!form) return;
    limpiarErroresInline(form);
    const mapa = errores && typeof errores === 'object' ? errores : {};
    const histError = inlinePorId(form, 'serHistError');
    let primero = null;
    let histMensaje = '';
    let mostrados = 0;

    Object.keys(mapa).forEach(function (campo) {
      const mensaje = String(mapa[campo] == null ? '' : mapa[campo]);
      if (!mensaje) return;
      if (campo === 'rango') {
        const cont = form.querySelector('[data-error-for="media_g"]');
        if (cont) cont.textContent = mensaje;
        ['media_g', 'minimo', 'maximo'].forEach(function (nombre) {
          const inp = inlineCampo(form, nombre);
          if (inp) inp.classList.add('is-invalid');
          if (!primero && nombre === 'media_g') primero = inp;
        });
        mostrados += 1;
        return;
      }
      if (/^g\d+$/.test(campo)) {
        const gInput = inlinePorId(form, 'serG' + campo.slice(1));
        if (gInput) {
          gInput.classList.add('is-invalid');
          mostrados += 1;
          if (!primero) primero = gInput;
        }
        if (!histMensaje) histMensaje = mensaje;
        return;
      }
      if (campo === 'positividad') {
        const cont = form.querySelector('[data-error-for="positividad"]');
        if (cont) cont.textContent = mensaje;
        ['muestras_negativas', 'muestras_positivas', 'muestras_dudosas'].forEach(function (nombre) {
          const inp = inlineCampo(form, nombre);
          if (inp) inp.classList.add('is-invalid');
          if (!primero && nombre === 'muestras_negativas') primero = inp;
        });
        mostrados += 1;
        return;
      }
      const cont = form.querySelector('[data-error-for="' + campo + '"]');
      if (cont) {
        cont.textContent = mensaje;
        mostrados += 1;
      }
      const input = inlineCampo(form, campo);
      if (input) {
        input.classList.add('is-invalid');
        if (campo === 'id_quien_diligencia' || campo === 'id_tecnico') {
          const trigger = input.closest('.nec-select-acciones')
            ? input.closest('.nec-select-acciones').querySelector('.cs-trigger') : null;
          if (trigger) trigger.classList.add('is-invalid');
        }
        mostrados += 1;
        if (!primero) {
          if (campo === 'id_lote') {
            const trigger = form.querySelector('.lote-picker .lp-trigger');
            primero = trigger || input;
            if (trigger) trigger.classList.add('is-invalid');
          } else {
            primero = input;
          }
        }
      }
    });
    if (histMensaje && histError) histError.textContent = histMensaje;
    if (primero) {
      try {
        primero.scrollIntoView({ behavior: 'smooth', block: 'center' });
        primero.focus({ preventScroll: true });
      } catch (error) {
        try { primero.focus(); } catch (errorFoco) { /* sin foco */ }
      }
    }
    if ((mensajeGeneral && Object.keys(mapa).length === 0) ||
        (Object.keys(mapa).length > 0 && mostrados === 0)) {
      const texto = mensajeGeneral || String(mapa[Object.keys(mapa)[0]] || 'Ocurrió un error.');
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'No se pudo guardar',
          text: texto,
          confirmButtonColor: '#8a5a00'
        });
      }
    }
  }

  function actualizarTotalInline(form) {
    if (!form) return;
    let total = 0;
    form.querySelectorAll('.ser-g-input').forEach(function (input) {
      if (input.validity && input.validity.badInput) return;
      const valor = (input.value || '').trim();
      if (/^\d+$/.test(valor)) total += Number(valor);
    });
    const output = inlinePorId(form, 'serTotalSueros');
    if (output) output.textContent = String(total);
  }

  function actualizarContadorObsInline(form) {
    if (!form) return;
    const obs = inlineCampo(form, 'observaciones');
    const contador = inlinePorId(form, 'serObsContador');
    if (obs && contador) contador.textContent = String((obs.value || '').length);
  }

  function opcionLoteInline(form) {
    const select = inlineCampo(form, 'id_lote');
    if (!select || !select.value) return null;
    return Array.from(select.options).find(function (opt) {
      return opt.value === select.value;
    }) || null;
  }

  function calcularSugerenciaSemanaInline(form) {
    const opt = opcionLoteInline(form);
    const baseIso = opt && opt.dataset.fecha ? String(opt.dataset.fecha).slice(0, 10) : '';
    const fechaInput = inlineCampo(form, 'fecha');
    const fechaIso = fechaInput && fechaInput.value ? String(fechaInput.value).slice(0, 10) : '';
    if (!baseIso || !fechaIso) return null;
    const base = new Date(baseIso + 'T00:00:00');
    const fecha = new Date(fechaIso + 'T00:00:00');
    if (isNaN(base.getTime()) || isNaN(fecha.getTime())) return null;
    const dias = Math.round((fecha.getTime() - base.getTime()) / 86400000);
    if (dias < 0) {
      return {
        valor: null,
        texto: 'La fecha es anterior a la fecha base del lote (' + formatearFechaInline(baseIso) +
          '); verifica la semana manualmente.'
      };
    }
    let semana = Math.floor(dias / 7);
    if (semana < 1) semana = 1;
    if (semana > 120) semana = 120;
    return {
      valor: semana,
      texto: 'Sugerencia según fecha base del lote (' + formatearFechaInline(baseIso) +
        '): semana ' + semana + '. Editable (1–120).'
    };
  }

  function actualizarSugerenciaSemanaInline(form, permitirAutoRelleno) {
    if (!form) return;
    const ayuda = inlinePorId(form, 'serSemanaAyuda');
    const semanaInput = inlineCampo(form, 'semana');
    if (!ayuda) return;
    const sugerencia = calcularSugerenciaSemanaInline(form);
    if (!sugerencia) {
      ayuda.textContent = 'Se sugiere según la fecha base del lote; siempre es editable (1-120).';
      return;
    }
    ayuda.textContent = sugerencia.texto;
    if (permitirAutoRelleno && sugerencia.valor != null && semanaInput &&
        (inlineSemanaAuto || !(semanaInput.value || '').trim())) {
      semanaInput.value = String(sugerencia.valor);
      inlineSemanaAuto = true;
      limpiarErrorInlineCampo(form, 'semana');
      programarVerificacionDuplicadoInline(form);
      actualizarCoincidenciasInline(form);
    }
  }

  function mostrarFeedbackPdfInline(form, texto, tipo, advertencias) {
    const feedback = inlinePorId(form, 'serPdfAutocompletado');
    if (!feedback) return;
    feedback.hidden = false;
    feedback.className = 'ser-pdf-feedback' + (tipo ? ' is-' + tipo : '');
    const avisos = (Array.isArray(advertencias) ? advertencias : [])
      .map(function (a) { return String(a == null ? '' : a).trim(); })
      .filter(Boolean);
    let html = '<span>' + escaparHtml(texto) + '</span>';
    if (avisos.length) {
      html += '<ul class="ser-pdf-warnings">' +
        avisos.map(function (a) { return '<li>' + escaparHtml(a) + '</li>'; }).join('') +
        '</ul>';
    }
    feedback.innerHTML = html;
  }

  function ocultarFeedbackPdfInline(form) {
    const feedback = inlinePorId(form, 'serPdfAutocompletado');
    if (!feedback) return;
    feedback.hidden = true;
    feedback.className = 'ser-pdf-feedback';
    feedback.innerHTML = '';
  }

  function asignarValorAutomaticoInline(form, campo, valor) {
    const texto = valor == null ? '' : String(valor).trim();
    if (!texto) return false;
    const control = inlineCampo(form, campo);
    if (!control) return false;
    if (control.tagName === 'SELECT') {
      const existe = Array.from(control.options).some(function (opt) {
        return String(opt.value) === texto;
      });
      if (!existe) return false;
      control.value = texto;
    } else {
      control.value = texto;
    }
    limpiarErrorInlineCampo(form, campo);
    return true;
  }

  function aplicarCamposPdfInline(form, data) {
    if (!form) return;
    const campos = (data && data.campos) || {};
    const detectados = (data && Array.isArray(data.detectados)) ? data.detectados : [];
    const advertencias = (data && Array.isArray(data.advertencias)) ? data.advertencias : [];
    if (!detectados.length) {
      mostrarFeedbackPdfInline(form, 'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente',
        'empty', advertencias);
      return;
    }
    const applied = [];
    let cambioLote = false;
    let cambioSemana = false;
    const histogramaCampos = {};
    for (let i = 0; i < 19; i += 1) {
      if (campos['g' + i] != null) histogramaCampos['g' + i] = campos['g' + i];
    }
    detectados.forEach(function (item) {
      const campo = String(item && item.campo ? item.campo : '');
      const etiqueta = String(item && item.etiqueta ? item.etiqueta : campo);
      if (!campo) return;
      let ok = false;
      if (campo === 'histograma') {
        let aplicado = false;
        for (let i = 0; i < 19; i += 1) {
          const clave = 'g' + i;
          if (histogramaCampos[clave] != null && histogramaCampos[clave] !== '') {
            const input = inlinePorId(form, 'serG' + i);
            if (input) {
              input.value = String(histogramaCampos[clave]);
              limpiarErrorInlineCampo(form, clave);
              aplicado = true;
            }
          }
        }
        ok = aplicado;
      } else if (campos[campo] != null) {
        ok = asignarValorAutomaticoInline(form, campo, campos[campo]);
        if (ok && campo === 'id_lote') cambioLote = true;
        if (ok && campo === 'semana') {
          cambioSemana = true;
          inlineSemanaAuto = false;
        }
      }
      if (ok) applied.push(etiqueta);
    });
    if (cambioLote) {
      const loteSelect = inlineCampo(form, 'id_lote');
      if (loteSelect) loteSelect.dispatchEvent(new Event('change', { bubbles: true }));
    }
    if (cambioSemana) inlineSemanaAuto = false;
    actualizarTotalInline(form);
    actualizarContadorObsInline(form);
    actualizarSugerenciaSemanaInline(form, !cambioSemana);
    if (!applied.length) {
      mostrarFeedbackPdfInline(form, 'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente',
        'empty', advertencias);
      return;
    }
    const feedback = inlinePorId(form, 'serPdfAutocompletado');
    mostrarFeedbackPdfInline(
      form,
      'Se autocompletaron ' + applied.length + ' campo' +
        (applied.length === 1 ? '' : 's') + ': ' + applied.join(', ') + '.',
      'ok',
      advertencias
    );
    if (feedback) feedback.title = applied.join(', ');
    if (!cambioLote) cargarHistoricoInline(form);
    programarVerificacionDuplicadoInline(form);
    actualizarCoincidenciasInline(form);
  }

  async function extraerPdfInline(form) {
    if (!form) return;
    const pdfInput = inlineCampo(form, 'pdf');
    const archivo = pdfInput && pdfInput.files && pdfInput.files[0];
    if (!archivo) {
      ocultarFeedbackPdfInline(form);
      return;
    }
    const PDF_MAX_BYTES = 10 * 1024 * 1024;
    if (!/\.pdf$/i.test(archivo.name || '') || archivo.size <= 0 || archivo.size > PDF_MAX_BYTES) {
      return;
    }
    const token = ++inlineExtraccionToken;
    mostrarFeedbackPdfInline(form, 'Analizando PDF para detectar campos…', 'loading');
    try {
      const datos = new FormData();
      datos.append('pdf', archivo);
      const respuesta = await fetch(urlExtraerPdf, {
        method: 'POST',
        body: datos,
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (token !== inlineExtraccionToken) return;
      if (!respuesta.ok || data.status !== 'ok') {
        mostrarFeedbackPdfInline(form, 'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente', 'empty');
        return;
      }
      aplicarCamposPdfInline(form, data);
    } catch (error) {
      if (token === inlineExtraccionToken) {
        mostrarFeedbackPdfInline(form, 'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente', 'empty');
      }
    }
  }

  function urlHistoricoInline(idLote) {
    const base = String(urlLoteHistorico || '/api/serologias/lotes/0/historico-reciente');
    return base.replace(/\/0\/historico-reciente(\?.*)?$/,
      '/' + encodeURIComponent(String(idLote)) + '/historico-reciente');
  }

  function nombreLoteInline(form) {
    const opt = opcionLoteInline(form);
    if (!opt) return '';
    return String(opt.dataset.etiqueta || opt.textContent || '').replace(/^LOTE\s+/i, '').trim();
  }

  function actualizarCoincidenciasInline(form) {
    if (!form) return;
    const body = inlinePorId(form, 'serLoteHistoricoBody');
    if (!body) return;
    const loteSelect = inlineCampo(form, 'id_lote');
    const semanaInput = inlineCampo(form, 'semana');
    const enfermedadSelect = inlineCampo(form, 'id_enfermedad');
    const codigoInput = inlineCampo(form, 'codigo_historia');
    const loteId = loteSelect ? String(loteSelect.value || '').trim() : '';
    const semana = semanaInput ? String(semanaInput.value || '').trim() : '';
    const enfId = enfermedadSelect ? String(enfermedadSelect.value || '').trim() : '';
    const historia = codigoInput ? String(codigoInput.value || '').trim().toUpperCase() : '';
    const idActualTxt = estadoDetalle && estadoDetalle.id != null ? String(estadoDetalle.id) : '';
    body.querySelectorAll('[data-id-medicion]').forEach(function (el) {
      const coincide = Boolean(
        loteId && semana && enfId &&
        String(el.dataset.semana || '') === semana &&
        String(el.dataset.idEnfermedad || '') === enfId &&
        String(el.dataset.historia || '').trim().toUpperCase() === historia
      );
      const esActual = Boolean(idActualTxt && String(el.dataset.idMedicion || '') === idActualTxt);
      el.classList.toggle('is-coincide', coincide);
      el.classList.toggle('is-permitido', coincide && Boolean(inlineDuplicado.permitido));
      el.classList.toggle('is-actual', esActual);
    });
  }

  function renderizarHistoricoInline(form) {
    if (!form) return;
    const body = inlinePorId(form, 'serLoteHistoricoBody');
    const subtitulo = inlinePorId(form, 'serHistoricoSubtitulo');
    if (!body) return;
    const loteSelect = inlineCampo(form, 'id_lote');
    const idLote = loteSelect ? String(loteSelect.value || '').trim() : '';
    if (!idLote) {
      if (subtitulo) subtitulo.textContent = 'Selecciona un lote para ver sus últimas mediciones.';
      body.innerHTML = '<div class="ser-historico-empty">Selecciona un lote para ver sus últimas mediciones</div>';
      return;
    }
    if (inlineHistorico.cargando && String(inlineHistorico.idLote) === idLote) {
      if (subtitulo) subtitulo.textContent = 'Cargando mediciones del lote...';
      body.innerHTML = '<div class="ser-historico-empty">Cargando historial del lote...</div>';
      return;
    }
    const datos = inlineHistorico.datos;
    if (!datos || String(datos.id_lote) !== idLote) {
      if (inlineHistorico.error && String(inlineHistorico.idLote) === idLote) {
        if (subtitulo) subtitulo.textContent = 'No se pudo cargar el historial del lote.';
        body.innerHTML = '<div class="ser-historico-empty">No se pudo cargar el historial del lote.</div>';
      } else {
        if (subtitulo) subtitulo.textContent = 'Selecciona un lote para ver sus últimas mediciones.';
        body.innerHTML = '<div class="ser-historico-empty">Selecciona un lote para ver sus últimas mediciones</div>';
      }
      return;
    }
    const mediciones = Array.isArray(datos.mediciones) ? datos.mediciones : [];
    const total = Number(datos.total || mediciones.length || 0);
    const nombreLote = nombreLoteInline(form) || (mediciones[0] && mediciones[0].lote_codigo) || '';
    if (!mediciones.length) {
      if (subtitulo) subtitulo.textContent = 'Este lote aún no tiene mediciones registradas.';
      body.innerHTML = '<div class="ser-historico-empty">Este lote aún no tiene mediciones registradas</div>';
      return;
    }
    if (subtitulo) {
      subtitulo.textContent = 'Lote ' + nombreLote + ' · ' + total +
        (total === 1 ? ' medición activa' : ' mediciones activas') +
        ' · últimas ' + mediciones.length;
    }
    const filasHtml = mediciones.map(function (m) {
      const historia = String(m.codigo_historia || '').trim();
      const enfCodigo = String(m.enfermedad_codigo || '').trim();
      const enfNombre = String(m.enfermedad_nombre || '').trim();
      const enfTexto = enfCodigo || enfNombre || '—';
      const enfTitle = [enfCodigo, enfNombre].filter(Boolean).join(' · ') || '—';
      const idMed = String(m.id_medicion || m.id || '');
      return '<tr data-id-medicion="' + escaparHtml(idMed) +
        '" data-semana="' + escaparHtml(String(m.semana == null ? '' : m.semana)) +
        '" data-id-enfermedad="' + escaparHtml(String(m.id_enfermedad == null ? '' : m.id_enfermedad)) +
        '" data-historia="' + escaparHtml(historia) + '">' +
        '<td>' + escaparHtml(m.fecha_display || m.fecha || '—') + '</td>' +
        '<td>' + escaparHtml(m.semana == null ? '—' : String(m.semana)) + '</td>' +
        '<td>' + escaparHtml(m.lote_codigo || nombreLote || '—') + '</td>' +
        '<td title="' + escaparHtml(enfTitle) + '">' + escaparHtml(enfTexto) + '</td>' +
        '<td class="ser-hist-col-historia" title="' + escaparHtml(historia || '(sin historia)') + '">' +
        escaparHtml(historia || '—') + '</td></tr>';
    }).join('');
    body.innerHTML =
      '<div class="ser-historico-tabla-wrap">' +
      '<table class="ser-historico-table" aria-label="Últimas mediciones del lote">' +
      '<thead><tr><th>Fecha</th><th>Semana</th><th>Lote</th><th>Enfermedad</th><th>Historia</th></tr></thead>' +
      '<tbody>' + filasHtml + '</tbody></table></div>';
    actualizarCoincidenciasInline(form);
  }

  function cargarHistoricoInline(form) {
    if (!form) return;
    const loteSelect = inlineCampo(form, 'id_lote');
    const idLote = loteSelect ? String(loteSelect.value || '').trim() : '';
    if (inlineHistorico.abort) {
      try { inlineHistorico.abort.abort(); } catch (error) { /* sin petición previa */ }
    }
    inlineHistorico.abort = null;
    const token = ++inlineHistorico.token;
    if (!idLote) {
      inlineHistorico = {
        token: token, abort: null, idLote: '', datos: null, cargando: false, error: false
      };
      renderizarHistoricoInline(form);
      return;
    }
    const datosPrevios = (inlineHistorico && String(inlineHistorico.idLote) === idLote)
      ? inlineHistorico.datos : null;
    inlineHistorico = {
      token: token, abort: null, idLote: idLote, datos: datosPrevios, cargando: true, error: false
    };
    renderizarHistoricoInline(form);
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    inlineHistorico.abort = controlador;
    fetch(urlHistoricoInline(idLote), {
      method: 'GET',
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
      signal: controlador ? controlador.signal : undefined
    })
      .then(async function (respuesta) {
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo cargar el historial del lote.');
        }
        return data;
      })
      .then(function (data) {
        if (token !== inlineHistorico.token) return;
        inlineHistorico = {
          token: token, abort: null, idLote: idLote, datos: data, cargando: false, error: false
        };
        const actual = inlineForm();
        if (actual) renderizarHistoricoInline(actual);
      })
      .catch(function (error) {
        if (error && error.name === 'AbortError') return;
        if (token !== inlineHistorico.token) return;
        inlineHistorico = {
          token: token, abort: null, idLote: idLote, datos: null, cargando: false, error: true
        };
        const actual = inlineForm();
        if (actual) renderizarHistoricoInline(actual);
      });
  }

  function parametrosDuplicadoInline(form) {
    const loteSelect = inlineCampo(form, 'id_lote');
    const semanaInput = inlineCampo(form, 'semana');
    const enfermedadSelect = inlineCampo(form, 'id_enfermedad');
    const codigoInput = inlineCampo(form, 'codigo_historia');
    const excluir = estadoDetalle && estadoDetalle.id != null ? String(estadoDetalle.id) : '';
    return {
      idLote: loteSelect ? String(loteSelect.value || '').trim() : '',
      semana: semanaInput ? String(semanaInput.value || '').trim() : '',
      idEnfermedad: enfermedadSelect ? String(enfermedadSelect.value || '').trim() : '',
      codigo: codigoInput ? String(codigoInput.value || '').trim() : '',
      excluir: excluir
    };
  }

  function aplicarBloqueoBotonInline(form) {
    const boton = inlinePorId(form, 'serInlineGuardar');
    if (!boton) return;
    boton.disabled = Boolean(inlineDuplicado.bloqueante) || inlineGuardando;
  }

  function renderizarAvisoDuplicadoInline(form) {
    const aviso = inlinePorId(form, 'serDuplicadoAviso');
    if (!aviso) return;
    const activo = inlineDuplicado.bloqueante || inlineDuplicado.permitido;
    if (!activo || !inlineDuplicado.mensaje) {
      aviso.hidden = true;
      aviso.innerHTML = '';
      aviso.className = 'ser-dup-alert';
      return;
    }
    const icono = inlineDuplicado.bloqueante ? 'bx-error-circle' : 'bx-info-circle';
    const titulo = inlineDuplicado.bloqueante
      ? 'Medición duplicada'
      : 'Duplicado histórico permitido';
    aviso.innerHTML = '<i class="bx ' + icono + '" aria-hidden="true"></i>' +
      '<div class="ser-dup-alert-body"><strong>' + escaparHtml(titulo) + '</strong>' +
      '<p>' + escaparHtml(inlineDuplicado.mensaje) + '</p></div>';
    aviso.className = 'ser-dup-alert ' + (inlineDuplicado.bloqueante ? 'is-block' : 'is-info');
    aviso.hidden = false;
  }

  function establecerEstadoDuplicadoInline(form, data) {
    const activo = Boolean(data && data.duplicado);
    inlineDuplicado = Object.assign({}, inlineDuplicado, {
      bloqueante: Boolean(activo && !data.permitido_por_historico),
      permitido: Boolean(activo && data.permitido_por_historico),
      mensaje: activo && data.mensaje ? String(data.mensaje) : '',
      existente: activo && data.existente ? data.existente : null
    });
    if (inlineDuplicado.abort) {
      try { inlineDuplicado.abort.abort(); } catch (error) { /* sin petición previa */ }
      inlineDuplicado.abort = null;
    }
    renderizarAvisoDuplicadoInline(form);
    aplicarBloqueoBotonInline(form);
    actualizarCoincidenciasInline(form);
  }

  async function consultarDuplicadoInline(form) {
    if (!form) return null;
    if (inlineDuplicado.timer) {
      window.clearTimeout(inlineDuplicado.timer);
      inlineDuplicado.timer = 0;
    }
    const token = ++inlineDuplicado.token;
    if (inlineDuplicado.abort) {
      try { inlineDuplicado.abort.abort(); } catch (error) { /* sin petición previa */ }
    }
    inlineDuplicado.abort = null;
    const datos = parametrosDuplicadoInline(form);
    if (!datos.idLote || !datos.semana || !datos.idEnfermedad) {
      if (token === inlineDuplicado.token) establecerEstadoDuplicadoInline(form, null);
      return null;
    }
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    inlineDuplicado.abort = controlador;
    const params = new URLSearchParams();
    params.set('id_lote', datos.idLote);
    params.set('semana', datos.semana);
    params.set('id_enfermedad', datos.idEnfermedad);
    params.set('codigo_historia', datos.codigo);
    if (datos.excluir) params.set('excluir_id', datos.excluir);
    try {
      const respuesta = await fetch(urlVerificarDuplicado + '?' + params.toString(), {
        method: 'GET',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
        signal: controlador ? controlador.signal : undefined
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (token !== inlineDuplicado.token) return null;
      if (!respuesta.ok || data.status !== 'ok') return null;
      const actual = inlineForm() || form;
      establecerEstadoDuplicadoInline(actual, data);
      return inlineDuplicado;
    } catch (error) {
      if (error && error.name === 'AbortError') return null;
      return null;
    }
  }

  function programarVerificacionDuplicadoInline(form) {
    if (!form) return;
    if (inlineDuplicado.timer) window.clearTimeout(inlineDuplicado.timer);
    inlineDuplicado.timer = window.setTimeout(function () {
      inlineDuplicado.timer = 0;
      const actual = inlineForm();
      if (actual) consultarDuplicadoInline(actual);
    }, 250);
  }

  function mostrarDuplicadoInline(mensaje, existente) {
    if (typeof Swal === 'undefined') return;
    const resumen = existente && existente.resumen ? String(existente.resumen) : '';
    let html = '<div style="text-align:left;font-size:.88rem;line-height:1.45">' + escaparHtml(mensaje) + '</div>';
    if (resumen) {
      html += '<div style="margin-top:9px;font-size:.79rem;color:#6b7480;line-height:1.4">' + escaparHtml(resumen) + '</div>';
    }
    Swal.fire({
      icon: 'warning',
      title: 'Medición duplicada',
      html: html,
      confirmButtonText: 'Entendido',
      confirmButtonColor: '#8a5a00'
    });
  }

  function inicializarFormularioInline() {
    const form = inlineForm();
    if (!form) return;
    inlineSemanaAuto = true;
    form.querySelectorAll('input[type="date"][max]').forEach(function (input) {
      if (!input.getAttribute('max')) input.setAttribute('max', form.dataset.fechaMax || '');
    });
    form.addEventListener('submit', function (evento) {
      evento.preventDefault();
      evento.stopPropagation();
      guardarEdicionInline(form);
    });
    form.addEventListener('input', function (evento) {
      const target = evento.target;
      if (!target || !target.name) return;
      const nombre = target.name;
      if (target.classList.contains('ser-g-input')) {
        target.classList.remove('is-invalid');
        const histError = inlinePorId(form, 'serHistError');
        if (histError) histError.textContent = '';
        limpiarErrorInlineCampo(form, 'positividad');
        actualizarTotalInline(form);
        return;
      }
      if (nombre === 'muestras_negativas' || nombre === 'muestras_positivas' || nombre === 'muestras_dudosas') {
        limpiarErrorInlineCampo(form, nombre);
        limpiarErrorInlineCampo(form, 'positividad');
        return;
      }
      if (nombre === 'media_g' || nombre === 'cv_pct' || nombre === 'minimo' || nombre === 'maximo') {
        limpiarErrorInlineCampo(form, 'rango');
        limpiarErrorInlineCampo(form, nombre);
        return;
      }
      if (nombre === 'semana') {
        inlineSemanaAuto = false;
        limpiarErrorInlineCampo(form, 'semana');
        programarVerificacionDuplicadoInline(form);
        actualizarCoincidenciasInline(form);
        return;
      }
      if (nombre === 'codigo_historia') {
        limpiarErrorInlineCampo(form, 'codigo_historia');
        programarVerificacionDuplicadoInline(form);
        actualizarCoincidenciasInline(form);
        return;
      }
      if (nombre === 'observaciones') {
        actualizarContadorObsInline(form);
        limpiarErrorInlineCampo(form, 'observaciones');
        return;
      }
      limpiarErrorInlineCampo(form, nombre);
    });
    form.addEventListener('change', function (evento) {
      const target = evento.target;
      if (!target || !target.name) return;
      const nombre = target.name;
      if (target.id === 'serPdf' || nombre === 'pdf') {
        limpiarErrorInlineCampo(form, 'pdf');
        extraerPdfInline(form);
        return;
      }
      if (nombre === 'fecha') {
        limpiarErrorInlineCampo(form, 'fecha');
        actualizarSugerenciaSemanaInline(form, true);
        return;
      }
      if (nombre === 'id_lote') {
        limpiarErrorInlineCampo(form, 'id_lote');
        actualizarSugerenciaSemanaInline(form, true);
        cargarHistoricoInline(form);
        programarVerificacionDuplicadoInline(form);
        actualizarCoincidenciasInline(form);
        return;
      }
      if (nombre === 'id_enfermedad') {
        limpiarErrorInlineCampo(form, 'id_enfermedad');
        programarVerificacionDuplicadoInline(form);
        actualizarCoincidenciasInline(form);
        return;
      }
      if (nombre === 'id_quien_diligencia' || nombre === 'id_tecnico') {
        limpiarErrorInlineCampo(form, nombre);
        return;
      }
      limpiarErrorInlineCampo(form, nombre);
    });
    actualizarTotalInline(form);
    actualizarContadorObsInline(form);
    actualizarSugerenciaSemanaInline(form, false);
    cargarHistoricoInline(form);
    programarVerificacionDuplicadoInline(form);
  }

  async function iniciarEdicionInlineDetalle(id) {
    if (!puedeEditar || !modalMedicionBody || !modalMedicionEl) return;
    const filaBase = filasPorId.get(Number(id));
    if (!filaBase || !filaBase.activa) return;
    const token = ++tokenEdicionDetalle;
    limpiarInlinePeticiones();
    estadoDetalleEditando = true;
    datosEdicionDetalle = null;
    renderizarAccionesDetalle(null, true);
    if (modalMedicionTitulo) {
      modalMedicionTitulo.textContent = 'Editar evaluación ' + (filaBase.codigo_historia || '') +
        ' · Lote ' + (filaBase.lote || '');
    }
    modalMedicionBody.innerHTML =
      '<div class="ser-inline-cargando"><span><span class="ser-spinner" aria-hidden="true"></span> ' +
      'Cargando datos de la evaluación…</span></div>';
    try {
      const respuesta = await fetch(urlEdicionMedicion(id), {
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        throw new Error(data.msg || 'No se pudo cargar la evaluación para editar.');
      }
      if (token !== tokenEdicionDetalle) return;
      datosEdicionDetalle = data;
      estadoDetalle = data.medicion || filaBase;
      if (estadoDetalle && estadoDetalle.id) {
        detallesPorId.set(Number(estadoDetalle.id), estadoDetalle);
      }
      modalMedicionBody.innerHTML = construirFormularioInline(data);
      inicializarFormularioInline();
      const form = inlineForm();
      if (form) {
        const primerCampo = form.querySelector('input:not([type="hidden"]):not([type="file"]),select,textarea');
        if (primerCampo) {
          try { primerCampo.focus({ preventScroll: true }); } catch (error) { primerCampo.focus(); }
        }
      }
    } catch (error) {
      if (token !== tokenEdicionDetalle) return;
      estadoDetalleEditando = false;
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'No se pudo abrir la edición',
          text: error.message || 'Intenta de nuevo.',
          confirmButtonColor: '#8a5a00'
        });
      }
      let filaFallback = detallesPorId.get(Number(id)) || null;
      if (!filaFallback) {
        try { filaFallback = await cargarDetalleCompleto(id); } catch (e) { filaFallback = filaBase; }
      }
      renderizarDetalleLectura(filaFallback, true);
    }
  }

  async function cancelarEdicionInline() {
    if (!estadoDetalle) return;
    const id = Number(estadoDetalle.id);
    limpiarInlinePeticiones();
    estadoDetalleEditando = false;
    datosEdicionDetalle = null;
    let fila = detallesPorId.get(id) || null;
    if (!fila) {
      try { fila = await cargarDetalleCompleto(id); } catch (error) {
        fila = filasPorId.get(id) || estadoDetalle;
      }
    }
    if (fila) renderizarDetalleLectura(fila, true);
  }

  async function actualizarVistaDesdeServidor() {
    try {
      const respuesta = await fetch(urlVistaGeneral + window.location.search, {
        credentials: 'same-origin',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
          'Accept': 'application/json'
        }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') return false;

      const parsed = data.datos_vista && typeof data.datos_vista === 'object'
        ? data.datos_vista : {};
      datosVista = parsed;
      datosVista.filas = Array.isArray(datosVista.filas) ? datosVista.filas : [];
      datosVista.bloques = Array.isArray(datosVista.bloques) ? datosVista.bloques : [];
      datosVista.grupos = Array.isArray(datosVista.grupos) ? datosVista.grupos : [];
      sincronizarMapasDatosVista();
      if (datosEl) datosEl.textContent = JSON.stringify(datosVista);

      const doc = new DOMParser().parseFromString(String(data.tabla_html || ''), 'text/html');
      const tablaActual = document.getElementById('serTablaUnificada');
      const tablaNueva = doc.getElementById('serTablaUnificada');
      if (tablaActual && tablaNueva) {
        const theadActual = tablaActual.querySelector('thead');
        const theadNueva = tablaNueva.querySelector('thead');
        const tbodyActual = tablaActual.querySelector('tbody');
        const tbodyNueva = tablaNueva.querySelector('tbody');
        if (theadActual && theadNueva) theadActual.innerHTML = theadNueva.innerHTML;
        if (tbodyActual && tbodyNueva) tbodyActual.innerHTML = tbodyNueva.innerHTML;
      }

      const contadorActual = document.getElementById('serTablaContador');
      if (contadorActual && data.contador != null) contadorActual.textContent = String(data.contador);
      const pillActual = document.querySelector('.ser-count-pill');
      if (pillActual && data.count_pill != null) pillActual.textContent = String(data.count_pill);

      const cardActual = document.querySelector('.ser-tabla-card');
      if (cardActual) {
        const extrasDoc = new DOMParser().parseFromString(
          '<div id="serExtrasTmp">' + String(data.extras_html || '') + '</div>', 'text/html'
        );
        const extrasRoot = extrasDoc.getElementById('serExtrasTmp');
        const pagNueva = extrasRoot ? extrasRoot.querySelector('.ser-pagination-bar') : null;
        const notaNueva = extrasRoot ? extrasRoot.querySelector('.ser-tabla-nota') : null;
        const pagActual = cardActual.querySelector('.ser-pagination-bar');
        const notaActual = cardActual.querySelector('.ser-tabla-nota');
        if (pagNueva && pagActual) pagActual.outerHTML = pagNueva.outerHTML;
        else if (pagNueva && !pagActual) {
          const wrapActual = cardActual.querySelector('.ser-unified-wrap');
          if (wrapActual) wrapActual.insertAdjacentHTML('afterend', pagNueva.outerHTML);
        } else if (!pagNueva && pagActual) {
          pagActual.remove();
        }
        if (notaNueva && notaActual) notaActual.outerHTML = notaNueva.outerHTML;
        else if (notaNueva && !notaActual) cardActual.insertAdjacentHTML('beforeend', notaNueva.outerHTML);
        else if (!notaNueva && notaActual) notaActual.remove();
      }

      const toggleKit = document.getElementById('serToggleKit');
      if (toggleKit) {
        const alerta = toggleKit.querySelector('.ser-col-alerta');
        if (data.hay_kits_mezclados_lote) {
          toggleKit.classList.add('tiene-alerta');
          if (!alerta) {
            const span = document.createElement('span');
            span.className = 'ser-col-alerta';
            span.setAttribute('aria-label', 'Kits mezclados en un mismo lote');
            toggleKit.appendChild(span);
          }
        } else {
          toggleKit.classList.remove('tiene-alerta');
          if (alerta) alerta.remove();
        }
      }

      estadoAnalisis.datos = null;
      detallesPorId = new Map();
      resumenListadoListo = true;
      renderizarResumen();
      crearGraficosLaterales();
      window.dispatchEvent(new Event('resize'));
      if (estadoAnalisis.vistaActual === 'analisis' && !estadoAnalisis.cargando) {
        cargarAnalisis();
      }
      return true;
    } catch (error) {
      return false;
    }
  }

  async function guardarEdicionInline(form) {
    if (!form || !estadoDetalle || !estadoDetalle.id || inlineGuardando) return;
    const id = Number(estadoDetalle.id);
    const boton = inlinePorId(form, 'serInlineGuardar');
    if (boton && boton.disabled) return;

    const estadoDup = await consultarDuplicadoInline(form);
    if (estadoDup && estadoDup.bloqueante) {
      renderizarAvisoDuplicadoInline(inlineForm() || form);
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          toast: true,
          position: 'top-end',
          icon: 'warning',
          title: 'Corrige el duplicado antes de guardar.',
          showConfirmButton: false,
          timer: 2600,
          timerProgressBar: true
        });
      }
      return;
    }

    const errores = validarFormularioInline(form);
    if (Object.keys(errores).length > 0) {
      mostrarErroresInline(form, errores);
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          toast: true,
          position: 'top-end',
          icon: 'warning',
          title: 'Revisa los campos marcados.',
          showConfirmButton: false,
          timer: 2600,
          timerProgressBar: true
        });
      }
      return;
    }
    limpiarErroresInline(form);

    inlineGuardando = true;
    const contenidoOriginal = boton ? boton.innerHTML : '';
    if (boton) {
      boton.disabled = true;
      boton.innerHTML = '<span class="ser-spinner" aria-hidden="true"></span> Guardando…';
    }
    try {
      const datos = new FormData(form);
      const respuesta = await fetch(apiBase + '/' + encodeURIComponent(String(id)), {
        method: 'POST',
        body: datos,
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        if (respuesta.status === 409) {
          const existente = data.existente || null;
          const mensaje = data.msg || 'Ya existe una medición activa con esos datos.';
          establecerEstadoDuplicadoInline(inlineForm() || form, {
            duplicado: true,
            permitido_por_historico: false,
            mensaje: mensaje,
            existente: existente
          });
          mostrarDuplicadoInline(mensaje, existente || {});
        } else if (data && data.errores && Object.keys(data.errores).length > 0) {
          mostrarErroresInline(inlineForm() || form, data.errores, data.msg || 'Revisa los campos marcados.');
          if (typeof Swal !== 'undefined') {
            Swal.fire({
              toast: true,
              position: 'top-end',
              icon: 'warning',
              title: data.msg || 'Revisa los campos marcados.',
              showConfirmButton: false,
              timer: 2600,
              timerProgressBar: true
            });
          }
        } else if (typeof Swal !== 'undefined') {
          Swal.fire({
            icon: 'error',
            title: 'No se pudo guardar',
            text: data.msg || 'Ocurrió un error al guardar la medición.',
            confirmButtonColor: '#8a5a00'
          });
        }
        return;
      }

      try { await actualizarVistaDesdeServidor(); } catch (errorVista) { /* refresco no bloqueante */ }
      limpiarInlinePeticiones();
      estadoDetalleEditando = false;
      datosEdicionDetalle = null;
      if (modalMedicion) {
        modalMedicion.hide();
      } else if (modalMedicionEl && modalMedicionEl.classList.contains('show')) {
        modalMedicionEl.classList.remove('show');
      }
      mostrarToastGuardado();
    } catch (error) {
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'Sin conexión con el servidor',
          text: 'No se pudo guardar la medición. Verifica la conexión e intenta de nuevo.',
          confirmButtonColor: '#8a5a00'
        });
      }
    } finally {
      inlineGuardando = false;
      if (boton && document.body.contains(boton)) {
        boton.innerHTML = contenidoOriginal || '<i class="bx bx-save"></i> Guardar';
        aplicarBloqueoBotonInline(inlineForm() || form);
      }
    }
  }

  // --------------------------------------------------------------------------
  // Modal ampliado de un bloque de lote
  // --------------------------------------------------------------------------
  function filasDelBloque(clave) {
    const filas = (filasPorBloque.get(String(clave)) || []).slice();
    filas.sort(function (a, b) {
      return Number(a.semana) - Number(b.semana) ||
        String(a.fecha_iso).localeCompare(String(b.fecha_iso)) ||
        Number(a.id) - Number(b.id);
    });
    return filas;
  }

  function crearGraficosBloque(estado) {
    destruirGrafico('bloqueHist');
    destruirGrafico('bloqueEvolucion');
    if (!estado || typeof Chart === 'undefined') return;
    const color = coloresExcel();
    const bloque = estado.bloque;
    const filas = estado.filas;

    const canvasHist = document.getElementById('serGraficoBloqueHist');
    if (canvasHist) {
      graficos.bloqueHist = new Chart(canvasHist, {
        type: 'bar',
        data: {
          labels: LABELS_HIST,
          datasets: [{
            label: 'Sueros acumulados',
            data: bloque.sumas_g || Array(19).fill(0),
            backgroundColor: AZUL_BARRA,
            borderColor: AZUL_BARRA_BORDE,
            hoverBackgroundColor: AZUL_BARRA_HOVER,
            borderWidth: 1,
            borderRadius: 3,
            maxBarThickness: 34
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: color.text, font: { size: 10 } },
              title: { display: true, text: 'Grupo de título (0–18)', color: color.text, font: { size: 10, weight: '600' } }
            },
            y: {
              beginAtZero: true,
              grid: { color: color.grid },
              ticks: {
                color: color.text,
                font: { size: 10 },
                callback: function (valor) { return formatMiles(valor); }
              },
              title: { display: true, text: 'Sueros', color: color.text, font: { size: 10, weight: '600' } }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: Object.assign(opcionesTooltipBase(color), {
              callbacks: {
                title: function (items) { return 'Grupo g' + (items[0] ? items[0].label : ''); },
                label: function (ctx) { return 'Total: ' + formatMiles(ctx.parsed.y) + ' sueros'; }
              }
            })
          }
        }
      });
    }

    const canvasEvolucion = document.getElementById('serGraficoBloqueEvolucion');
    if (canvasEvolucion) {
      const configPG = crearConfigPGMediciones(filas);
      if (!configPG.filas.length) {
        canvasEvolucion.parentElement.innerHTML =
          '<div class="ser-chart-no-data">Sin datos suficientes para la gráfica de PG.</div>';
      } else {
        graficos.bloqueEvolucion = new Chart(canvasEvolucion, {
          type: 'bar',
          data: configPG.data,
          options: configPG.options
        });
      }
    }
  }

  function abrirBloque(clave, datosResumen) {
    const bloque = datosResumen && datosResumen.bloque
      ? datosResumen.bloque
      : bloquesPorClave.get(String(clave));
    if (!bloque || !modalBloqueEl || !modalBloqueBody || !modalBloque) return;
    const filas = datosResumen && datosResumen.filas
      ? datosResumen.filas
      : filasDelBloque(clave);
    estadoBloque = { bloque: bloque, filas: filas };

    if (modalBloqueTitulo) {
      modalBloqueTitulo.textContent = bloque.es_resumen_lote
        ? 'LOTE ' + bloque.lote + ' · Resumen del lote'
        : 'LOTE ' + bloque.lote + ' · ' +
          bloque.enfermedad_codigo + ' · Kit ' + bloque.kit_nombre;
    }

    const laboratorios = (bloque.laboratorios || []).join(', ');
    const metaBloque = obtenerMetaLoteVista(bloque.id_lote, bloque.lote);
    const enfermedadCabecera = [bloque.enfermedad_codigo, bloque.enfermedad_nombre]
      .filter(Boolean).join(' · ');
    const cabecera = [
      '<span class="ser-block-lote"><i class="bx bx-package"></i> LOTE ' + escaparHtml(bloque.lote) + '</span>',
      metaBloque.galpon
        ? '<span class="ser-block-chip"><i class="bx bx-home-alt"></i> Galpón ' + escaparHtml(metaBloque.galpon) + '</span>'
        : '',
      metaBloque.variedad
        ? '<span class="ser-block-chip"><i class="bx bx-purchase-tag-alt"></i> ' + escaparHtml(metaBloque.variedad) + '</span>'
        : '',
      '<span class="ser-block-chip ser-block-chip-enf"><i class="bx bx-test-tube"></i> ' +
        escaparHtml(enfermedadCabecera) + '</span>',
      '<span class="ser-block-chip ser-block-chip-kit"><i class="bx bx-purchase-tag"></i> Kit ' +
        escaparHtml(bloque.kit_nombre) + '</span>',
      '<span class="ser-block-chip ser-block-chip-lab"><i class="bx bx-building-house"></i> ' +
        escaparHtml(laboratorios) + '</span>',
      '<span class="ser-block-chip">' + escaparHtml(String(bloque.n_mediciones)) + ' mediciones</span>',
      '<span class="ser-block-chip">' + escaparHtml(formatMiles(bloque.total_sueros)) + ' sueros</span>',
      '<span class="ser-block-chip">Semanas ' + escaparHtml(String(bloque.semana_min)) + '–' +
        escaparHtml(String(bloque.semana_max)) + '</span>'
    ].filter(Boolean).join('');

    const sumasBloque = Array.isArray(bloque.sumas_g) ? bloque.sumas_g : Array(19).fill(0);
    const sumasFmt = Array.isArray(bloque.sumas_g_fmt) ? bloque.sumas_g_fmt : [];
    const refClass = claseSombraBloque(bloque);

    const gHeads = LABELS_HIST.map(function (label, indice) {
      const clases = ['ser-xls-th', 'ser-xls-ghead', 'num'];
      if (enRangoSombra(bloque, indice)) clases.push('ser-xls-ref-head');
      if (indice === 0) clases.push('ser-col-gfirst', 'ser-bloque-inicio-titulos');
      if (indice === 18) clases.push('ser-col-glast');
      return '<th class="' + clases.join(' ') + '" title="Grupo de título ' + indice + '">' + indice + '</th>';
    }).join('');

    const gSumasHtml = LABELS_HIST.map(function (label, indice) {
      const texto = sumasFmt[indice] != null && sumasFmt[indice] !== ''
        ? sumasFmt[indice]
        : (Number(sumasBloque[indice]) > 0 ? formatMiles(sumasBloque[indice]) : '');
      return '<td class="ser-xls-td ser-xls-totals-g num' +
        (indice === 0 ? ' ser-col-gfirst ser-bloque-inicio-titulos' : '') +
        (indice === 18 ? ' ser-col-glast' : '') +
        '">' + escaparHtml(texto) + '</td>';
    }).join('');

    const filasHtml = filas.map(function (fila) {
      const histograma = Array.isArray(fila.histograma) && fila.histograma.length
        ? fila.histograma
        : Array(19).fill(0);
      const celdasG = LABELS_HIST.map(function (label, indice) {
        const valorG = Number(histograma[indice]) || 0;
        const clases = ['ser-xls-td', 'ser-xls-gcell', 'num'];
        if (enRangoSombra(bloque, indice)) clases.push('ser-xls-ref-cell');
        if (indice === 0) clases.push('ser-col-gfirst', 'ser-bloque-inicio-titulos');
        if (indice === 18) clases.push('ser-col-glast');
        return '<td class="' + clases.join(' ') + '" data-g="g' + indice + '">' +
          (valorG > 0 ? escaparHtml(valorG) : '') + '</td>';
      }).join('');

      const loteVisible = String(fila.lote || '');
      const loteTitle = 'Lote ' + loteVisible;

      const pdf = fila.id_adjunto
        ? '<a class="ser-pdf-badge js-pdf-adjunto" title="Ver PDF" aria-label="Ver PDF de ' + escaparHtml(fila.codigo_historia) +
          '" href="' + escaparHtml(urlAdjunto(fila.id_adjunto)) + '" target="_blank" rel="noopener">' +
          '<i class="bx bxs-file-pdf"></i><span>PDF</span></a>' +
          '<a class="ser-xls-action-btn js-pdf-adjunto" title="Descargar PDF" aria-label="Descargar PDF de ' + escaparHtml(fila.codigo_historia) +
          '" href="' + escaparHtml(urlAdjunto(fila.id_adjunto)) + '?descargar=1">' +
          '<i class="bx bx-download"></i></a>'
        : '<span class="ser-pdf-empty" title="Sin PDF adjunto">—</span>';

      return '<tr class="ser-xls-row js-fila-bloque' + (fila.activa ? '' : ' ser-row-anulada') + '"' +
        ' data-id="' + escaparHtml(fila.id) + '" tabindex="0" title="Clic para ver la evaluación completa de ' + escaparHtml(fila.codigo_historia) + '">' +
        '<td class="ser-xls-td ser-col-fecha"><span class="ser-xls-date">' + escaparHtml(fila.fecha_display) + '</span></td>' +
        '<td class="ser-xls-td ser-col-lote" title="' + escaparHtml(loteTitle) + '"><span class="ser-xls-lote">' +
          escaparHtml(loteVisible) + '</span></td>' +
        '<td class="ser-xls-td ser-col-codigo" title="' + escaparHtml(fila.codigo_historia) + '"><span class="ser-xls-code">' +
          escaparHtml(fila.codigo_historia) + '</span></td>' +
        '<td class="ser-xls-td ser-col-edad num"><span class="ser-xls-edad">' +
          escaparHtml(String(fila.semana)) + '</span></td>' +
        celdasG +
        '<td class="ser-xls-td ser-col-hist ser-xls-histcell">' + miniHistograma(histograma, 'g') + '</td>' +
        '<td class="ser-xls-td ser-col-metric-first num ser-xls-metric ser-xls-pg js-resaltado-cell js-pg-cell ser-bloque-inicio-lab' +
          (fila.pg_resaltado === 'verde' ? ' ser-celda-verde' : (fila.pg_resaltado === 'rojo' ? ' ser-celda-rojo' : '')) +
          '" data-id="' + escaparHtml(fila.id) + '" data-campo="pg" data-resaltado="' + escaparHtml(fila.pg_resaltado || '') + '">' +
          escaparHtml(fila.media_g_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric">' + escaparHtml(fila.cv_pct_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric js-resaltado-cell' +
          (fila.min_resaltado === 'verde' ? ' ser-celda-verde' : (fila.min_resaltado === 'rojo' ? ' ser-celda-rojo' : '')) +
          '" data-id="' + escaparHtml(fila.id) + '" data-campo="min" data-resaltado="' + escaparHtml(fila.min_resaltado || '') + '">' +
          escaparHtml(fila.minimo_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric js-resaltado-cell' +
          (fila.max_resaltado === 'verde' ? ' ser-celda-verde' : (fila.max_resaltado === 'rojo' ? ' ser-celda-rojo' : '')) +
          '" data-id="' + escaparHtml(fila.id) + '" data-campo="max" data-resaltado="' + escaparHtml(fila.max_resaltado || '') + '">' +
          escaparHtml(fila.maximo_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-left ser-col-lab" title="' +
          escaparHtml(fila.laboratorio_nombre || 'Sin especificar') + '">' + escaparHtml(fila.laboratorio_nombre || 'Sin especificar') + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-left ser-col-kit ser-kit-cell ser-kit-tone-' +
          escaparHtml(String(fila.kit_tono || 0)) + '" title="' +
          escaparHtml(fila.kit_nombre || 'Sin especificar') + '">' + escaparHtml(fila.kit_nombre || 'Sin especificar') + '</td>' +
        '<td class="ser-xls-td ser-xls-totals-total num ser-col-total">' +
          escaparHtml(formatMiles(fila.total_sueros)) + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-obs ser-col-obs" title="' +
          escaparHtml(fila.observaciones || 'Sin observaciones') + '">' +
          escaparHtml(fila.observaciones || '—') + '</td>' +
        '<td class="ser-xls-td ser-col-pdf"><div class="ser-pdf-actions">' + pdf + '</div></td>' +
        '</tr>';
    }).join('');

    const bloqueHeader =
      '<thead>' +
        '<tr class="ser-bloque-fila-grupos">' +
          '<th class="ser-xls-th ser-col-fecha" rowspan="2" title="Fecha de toma de muestra">FECHA</th>' +
          '<th class="ser-xls-th ser-col-lote" rowspan="2" title="Lote">LOTE</th>' +
          '<th class="ser-xls-th ser-col-codigo" rowspan="2" title="Código / Historia">CÓDIGO</th>' +
          '<th class="ser-xls-th ser-col-edad num" rowspan="2" title="Edad / Semana">EDAD</th>' +
          '<th class="ser-bloque-grupo-titulos" colspan="20" scope="colgroup">DISTRIBUCIÓN DE TÍTULOS (0–18)</th>' +
          '<th class="ser-bloque-grupo-lab" colspan="9" scope="colgroup">RESULTADOS DE LABORATORIO</th>' +
        '</tr>' +
        '<tr class="ser-bloque-fila-columnas">' +
          gHeads +
          '<th class="ser-xls-th ser-col-hist" title="Histograma de distribución 0–18">HISTOGRAMAS</th>' +
          '<th class="ser-xls-th ser-col-metric-first num ser-bloque-inicio-lab" title="MediaG / PG">PG</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="% CV">CV</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="Mínimo">MIN</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="Máximo">MAX</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-lab" title="Laboratorio">LABORATORIO</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-kit" title="Kit ELISA">KIT ELISA</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-total num" title="Total de sueros">TOTAL SUEROS</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-obs" title="Observaciones">OBSERVACIONES</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-pdf" title="PDF adjunto">PDF</th>' +
        '</tr>' +
      '</thead>';

    const tablaExcelBloque =
      '<table class="ser-table ser-xls-table ser-xls-modal-table' + refClass + '">' +
        bloqueHeader +
        '<tbody>' + filasHtml + '</tbody>' +
        '<tfoot><tr class="ser-xls-totals">' +
          '<td class="ser-xls-td ser-xls-totals-blank ser-bloque-inicio-titulos" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank ser-col-edad" aria-hidden="true"></td>' +
          gSumasHtml +
          '<td class="ser-xls-td ser-col-hist ser-xls-totals-hist">' +
            miniHistograma(sumasBloque, 'Total g', 72, 24) + '</td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank ser-bloque-inicio-lab" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-lab ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-kit ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-total ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-obs ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-pdf ser-xls-totals-blank" aria-hidden="true"></td>' +
        '</tr></tfoot>' +
      '</table>';

    modalBloqueBody.innerHTML =
      '<div class="ser-modal-bloque-meta">' + cabecera + '</div>' +
      '<div class="ser-modal-charts-grid">' +
        '<div class="ser-modal-chart-card">' +
          '<h4>Histograma acumulado (0-18) en barras azules</h4>' +
          '<div class="ser-modal-chart-wrap"><canvas id="serGraficoBloqueHist" role="img" aria-label="Histograma acumulado del bloque en barras azules"></canvas></div>' +
        '</div>' +
        '<div class="ser-modal-chart-card">' +
          '<h4>Evolución PG por edad en barras azules</h4>' +
          '<div class="ser-modal-chart-wrap"><canvas id="serGraficoBloqueEvolucion" role="img" aria-label="Evolución de PG del bloque por edad en barras azules"></canvas></div>' +
        '</div>' +
      '</div>' +
      '<div class="ser-modal-subtitle"><i class="bx bx-table"></i> Mediciones del bloque (' +
        escaparHtml(String(filas.length)) + ')</div>' +
      '<div class="ser-modal-xls-wrap">' + tablaExcelBloque + '</div>';

    if (!modalBloqueEl.classList.contains('show')) {
      modalBloque.show();
    } else if (estadoBloque) {
      window.setTimeout(function () { crearGraficosBloque(estadoBloque); }, 40);
    }
  }

  function abrirResumenLote(idLote) {
    const id = Number(idLote);
    if (!id) return;
    let filas = (filasPorLote.get(id) || []).slice();
    if (!filas.length) {
      const metaLote = (datosVista.lotes || []).find(function (l) {
        return Number(l.id_lote) === id;
      });
      if (metaLote && Array.isArray(metaLote.filas)) filas = metaLote.filas.slice();
    }
    if (!filas.length) return;
    filas.sort(function (a, b) {
      const enfA = Number(a.enfermedad_orden || 9999);
      const enfB = Number(b.enfermedad_orden || 9999);
      return enfA - enfB ||
        String(a.enfermedad_codigo || '').localeCompare(String(b.enfermedad_codigo || '')) ||
        Number(a.semana || 0) - Number(b.semana || 0) ||
        String(a.fecha_iso || '').localeCompare(String(b.fecha_iso || '')) ||
        Number(a.id || 0) - Number(b.id || 0);
    });
    const sumas = Array(19).fill(0);
    filas.forEach(function (fila) {
      (fila.histograma || []).forEach(function (valor, indice) {
        if (indice < 19) sumas[indice] += Number(valor) || 0;
      });
    });
    const enfermedades = [];
    const kits = [];
    const labs = [];
    filas.forEach(function (fila) {
      const enf = String(fila.enfermedad_codigo || '').trim();
      if (enf && enfermedades.indexOf(enf) === -1) enfermedades.push(enf);
      const kit = String(fila.kit_nombre || 'Sin especificar').trim() || 'Sin especificar';
      if (kit && kits.indexOf(kit) === -1) kits.push(kit);
      const lab = String(fila.laboratorio_nombre || 'Sin especificar').trim() || 'Sin especificar';
      if (lab && labs.indexOf(lab) === -1) labs.push(lab);
    });
    const semanas = filas.map(function (f) { return Number(f.semana) || 0; });
    const meta = (datosVista.lotes || []).find(function (l) {
      return Number(l.id_lote) === id;
    }) || {};
    const bloque = {
      es_resumen_lote: true,
      clave: 'resumen-lote-' + id,
      id_lote: id,
      lote: String(filas[0].lote || meta.lote || ''),
      enfermedad_codigo: enfermedades.join(' / '),
      enfermedad_nombre: '',
      kit_nombre: kits.join(' / '),
      laboratorios: labs,
      n_mediciones: filas.length,
      total_sueros: sumas.reduce(function (a, b) { return a + b; }, 0),
      semana_min: semanas.length ? Math.min.apply(null, semanas) : 0,
      semana_max: semanas.length ? Math.max.apply(null, semanas) : 0,
      sumas_g: sumas,
      sumas_g_fmt: sumas.map(function (valor) { return valor ? formatMiles(valor) : ''; }),
      ref_inicio: null,
      ref_fin: null,
      ref_tono: ''
    };
    abrirBloque('', { bloque: bloque, filas: filas });
  }

  function cerrarBloqueYVerDetalle(id) {
    if (!modalBloqueEl || !modalBloque) {
      abrirDetalleMedicion(id);
      return;
    }
    modalBloqueEl.addEventListener('hidden.bs.modal', function manejar() {
      modalBloqueEl.removeEventListener('hidden.bs.modal', manejar);
      abrirDetalleMedicion(id);
    });
    modalBloque.hide();
  }

  function alternarMetricasBloque(boton) {
    if (!boton) return;
    const bloque = boton.closest ? boton.closest('.ser-block') : null;
    const tabla = bloque ? bloque.querySelector('.ser-xls-table') : null;
    if (!tabla) return;
    const ocultas = tabla.classList.toggle('ser-metricas-ocultas');
    boton.setAttribute('aria-expanded', ocultas ? 'false' : 'true');
    boton.textContent = ocultas ? 'PG / CV / MIN / MAX / PDF ▸' : '◂ Ocultar métricas / PDF';
    if (ocultas) cerrarPopoverPg();
    window.requestAnimationFrame(function () {
      ajustarAlturaGraficosLaterales();
    });
  }

  function abrirHistogramaMedicion(id) {
    const fila = filasPorId.get(Number(id));
    if (!fila || !modalHistogramaEl || !modalHistogramaBody || !modalHistograma) return;
    estadoHistograma = fila;
    if (modalHistogramaTitulo) {
      modalHistogramaTitulo.textContent = 'Histograma · ' + (fila.codigo_historia || 'Evaluación');
    }
    const histograma = (Array.isArray(fila.histograma) ? fila.histograma : [])
      .map(function (valor) { return Math.max(0, Math.trunc(Number(valor) || 0)); });
    while (histograma.length < 19) histograma.push(0);
    const enfermedad = [fila.enfermedad_codigo, fila.enfermedad_nombre].filter(Boolean).join(' · ');
    const filaG = Object.assign({}, fila, { g_valores: histograma.slice(0, 19) });
    modalHistogramaBody.innerHTML =
      '<div class="ser-detalle-grid ser-hist-modal-meta">' +
        itemDetalle('Lote', textoDetalle(fila.lote)) +
        itemDetalle('Código / Historia', textoDetalle(fila.codigo_historia)) +
        itemDetalle('Enfermedad', textoDetalle(enfermedad), true) +
        itemDetalle('Edad / Semana', textoDetalle(fila.semana)) +
        itemDetalle('Fecha', textoDetalle(fila.fecha_display)) +
        itemDetalle('Total de sueros', formatMiles(Number(fila.total_sueros) || 0)) +
      '</div>' +
      '<div class="ser-hist-modal-chart-wrap">' +
        '<canvas id="serGraficoHistogramaIndividual" role="img" aria-label="Histograma de grupos 0 a 18 de la evaluación"></canvas>' +
      '</div>' +
      '<div class="ser-modal-subtitle"><i class="bx bx-table"></i> Valores exactos por grupo (0–18)</div>' +
      tablaGIndividual(filaG);
    if (!modalHistogramaEl.classList.contains('show')) {
      modalHistograma.show();
    } else {
      window.setTimeout(function () { crearGraficoHistogramaIndividual(estadoHistograma); }, 40);
    }
  }

  function abrirHistogramaGrupo(clave) {
    const grupo = gruposPorClave.get(String(clave));
    if (!grupo || !modalHistogramaEl || !modalHistogramaBody || !modalHistograma) return;
    const sumas = (Array.isArray(grupo.sumas_g) ? grupo.sumas_g : [])
      .map(function (valor) { return Math.max(0, Math.trunc(Number(valor) || 0)); });
    while (sumas.length < 19) sumas.push(0);
    const sufijoEnf = grupo.enfermedad_codigo ? ' · ' + grupo.enfermedad_codigo : '';
    const etiqueta = 'Total ' + (grupo.lote || '') + sufijoEnf;
    estadoHistograma = {
      esGrupo: true,
      grupo: grupo,
      histograma: sumas.slice(0, 19),
      g_valores: sumas.slice(0, 19),
      lote: grupo.lote || '',
      enfermedad_codigo: grupo.enfermedad_codigo || '',
      enfermedad_nombre: grupo.enfermedad_nombre || '',
      total_sueros: Number(grupo.total_sueros) || 0,
      codigo_historia: etiqueta
    };
    if (modalHistogramaTitulo) {
      modalHistogramaTitulo.textContent = 'Histograma acumulado · ' + etiqueta;
    }
    const semanasTexto = Number(grupo.semana_min) === Number(grupo.semana_max)
      ? 'S' + String(grupo.semana_min || '')
      : 'S' + String(grupo.semana_min || '') + '–S' + String(grupo.semana_max || '');
    modalHistogramaBody.innerHTML =
      '<div class="ser-detalle-grid ser-hist-modal-meta">' +
        itemDetalle('Lote', textoDetalle(grupo.lote)) +
        itemDetalle('Enfermedad', textoDetalle([grupo.enfermedad_codigo, grupo.enfermedad_nombre].filter(Boolean).join(' · ')), true) +
        itemDetalle('Mediciones', textoDetalle(String(grupo.n_mediciones || 0))) +
        itemDetalle('Semanas / edad', textoDetalle(semanasTexto)) +
        itemDetalle('Total de sueros', formatMiles(Number(grupo.total_sueros) || 0)) +
      '</div>' +
      '<div class="ser-hist-modal-chart-wrap">' +
        '<canvas id="serGraficoHistogramaIndividual" role="img" aria-label="Histograma acumulado de ' +
          escaparHtml(etiqueta) + '"></canvas>' +
      '</div>' +
      '<div class="ser-modal-subtitle"><i class="bx bx-table"></i> Valores acumulados por grupo (0–18)</div>' +
      tablaGIndividual({ g_valores: sumas.slice(0, 19), histograma: sumas.slice(0, 19) });
    if (!modalHistogramaEl.classList.contains('show')) {
      modalHistograma.show();
    } else {
      window.setTimeout(function () { crearGraficoHistogramaIndividual(estadoHistograma); }, 40);
    }
  }

  function crearGraficoHistogramaIndividual(fila) {
    destruirGrafico('histogramaIndividual');
    if (!fila || typeof Chart === 'undefined') return;
    const canvas = document.getElementById('serGraficoHistogramaIndividual');
    if (!canvas) return;
    const color = coloresTema();
    const fuente = Array.isArray(fila.histograma)
      ? fila.histograma
      : (Array.isArray(fila.g_valores) ? fila.g_valores : []);
    const histograma = fuente
      .map(function (valor) { return Math.max(0, Number(valor) || 0); });
    while (histograma.length < 19) histograma.push(0);
    graficos.histogramaIndividual = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: LABELS_HIST,
        datasets: [{
          label: 'Sueros',
          data: histograma.slice(0, 19),
          backgroundColor: AZUL_BARRA,
          borderColor: AZUL_BARRA_BORDE,
          hoverBackgroundColor: AZUL_BARRA_HOVER,
          borderWidth: 1,
          borderRadius: 3,
          maxBarThickness: 34
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: color.text, font: { size: 10 } },
            title: { display: true, text: 'Grupo de título (0–18)', color: color.text, font: { size: 10, weight: '600' } }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid },
            ticks: {
              color: color.text,
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: { display: true, text: 'Sueros', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            callbacks: {
              title: function (items) {
                return 'Grupo g' + (items[0] ? items[0].label : '');
              },
              label: function (ctx) {
                return formatMiles(ctx.parsed.y) + ' sueros';
              }
            }
          })
        }
      }
    });
  }

  function urlResaltado(id) {
    const plantilla = resaltadoTpl ||
      '/proceso-seguimiento-lotes/serologias/api/mediciones/0/resaltado';
    const sufijo = '/0/resaltado';
    if (plantilla.indexOf(sufijo) !== -1) {
      return plantilla.replace(sufijo, '/' + encodeURIComponent(String(id)) + '/resaltado');
    }
    return '/proceso-seguimiento-lotes/serologias/api/mediciones/' +
      encodeURIComponent(String(id)) + '/resaltado';
  }

  function cerrarPopoverPg() {
    if (popoverPg && popoverPg.parentNode) {
      popoverPg.parentNode.removeChild(popoverPg);
    }
    popoverPg = null;
    if (celdaPgActiva) {
      celdaPgActiva.classList.remove('ser-pg-cell-abierta');
      celdaPgActiva.setAttribute('aria-expanded', 'false');
    }
    celdaPgActiva = null;
  }

  function abrirPopoverResaltado(celda) {
    if (!celda) return;
    if (celdaPgActiva === celda && popoverPg) {
      cerrarPopoverPg();
      return;
    }
    cerrarPopoverPg();
    const campo = String(celda.dataset.campo || 'pg').trim().toLowerCase();
    const etiqueta = campo.toUpperCase();
    const actual = String(celda.dataset.resaltado || celda.dataset.pgResaltado || '').trim().toLowerCase();
    celdaPgActiva = celda;
    celda.classList.add('ser-pg-cell-abierta');
    celda.setAttribute('aria-expanded', 'true');
    const pop = document.createElement('div');
    pop.className = 'ser-pg-popover ser-resaltado-popover';
    pop.setAttribute('role', 'menu');
    pop.setAttribute('aria-label', 'Resaltar columna ' + etiqueta);
    pop.innerHTML =
      '<div class="ser-pg-popover-title">Resaltar ' + escaparHtml(etiqueta) + '</div>' +
      '<button type="button" class="ser-pg-opcion ser-pg-opcion-verde' +
        (actual === 'verde' ? ' is-actual' : '') +
        '" role="menuitemradio" aria-checked="' + (actual === 'verde' ? 'true' : 'false') +
        '" data-resaltado-valor="verde">' +
        '<span class="ser-pg-muestra"></span>Verde</button>' +
      '<button type="button" class="ser-pg-opcion ser-pg-opcion-rojo' +
        (actual === 'rojo' ? ' is-actual' : '') +
        '" role="menuitemradio" aria-checked="' + (actual === 'rojo' ? 'true' : 'false') +
        '" data-resaltado-valor="rojo">' +
        '<span class="ser-pg-muestra"></span>Rojo</button>' +
      '<button type="button" class="ser-pg-opcion ser-pg-opcion-sin' +
        (!actual ? ' is-actual' : '') +
        '" role="menuitemradio" aria-checked="' + (!actual ? 'true' : 'false') +
        '" data-resaltado-valor="">' +
        '<span class="ser-pg-muestra"></span>Sin resaltar</button>';
    document.body.appendChild(pop);
    const rect = celda.getBoundingClientRect();
    const ancho = pop.offsetWidth || 148;
    const alto = pop.offsetHeight || 120;
    const left = Math.min(window.innerWidth - ancho - 8, Math.max(8, rect.left));
    const top = (rect.bottom + 4 + alto > window.innerHeight)
      ? Math.max(8, rect.top - alto - 4)
      : rect.bottom + 4;
    pop.style.left = left + 'px';
    pop.style.top = top + 'px';
    pop.addEventListener('click', function (evento) {
      evento.stopPropagation();
      const opcion = evento.target.closest('.ser-pg-opcion');
      if (!opcion || opcion.disabled) return;
      guardarResaltado(celda, opcion.dataset.resaltadoValor || '', opcion);
    });
    pop.addEventListener('keydown', function (evento) {
      if (evento.key === 'Escape') {
        evento.stopPropagation();
        cerrarPopoverPg();
      }
    });
    popoverPg = pop;
    const primero = pop.querySelector('.ser-pg-opcion');
    if (primero) {
      try { primero.focus(); } catch (error) { /* sin foco */ }
    }
  }

  async function guardarResaltado(celda, valor, boton) {
    if (!celda || !puedeEditar) return;
    const id = celda.dataset.id;
    if (!id) return;
    const campo = String(celda.dataset.campo || 'pg').trim().toLowerCase();
    const etiqueta = campo.toUpperCase();
    const botones = popoverPg ? Array.from(popoverPg.querySelectorAll('.ser-pg-opcion')) : [];
    botones.forEach(function (b) { b.disabled = true; });
    try {
      const respuesta = await fetch(urlResaltado(id), {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest'
        },
        body: JSON.stringify({ campo: campo, color: valor || null })
      });
      let data = {};
      try { data = await respuesta.json(); } catch (e) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        throw new Error(data.msg || 'No se pudo guardar el resaltado de ' + etiqueta + '.');
      }
      const nuevo = String(data.color != null ? data.color : (data.resaltado || '')).trim().toLowerCase();
      celda.classList.remove('ser-celda-verde', 'ser-celda-rojo', 'ser-pg-verde', 'ser-pg-rojo');
      if (nuevo === 'verde') celda.classList.add('ser-celda-verde');
      else if (nuevo === 'rojo') celda.classList.add('ser-celda-rojo');
      celda.dataset.resaltado = nuevo;
      if (campo === 'pg') celda.dataset.pgResaltado = nuevo;
      const fila = filasPorId.get(Number(id));
      if (fila) fila[campo + '_resaltado'] = nuevo;
      cerrarPopoverPg();
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          toast: true,
          position: 'top-end',
          icon: 'success',
          title: nuevo
            ? etiqueta + ' resaltado en ' + nuevo
            : 'Resaltado de ' + etiqueta + ' eliminado',
          showConfirmButton: false,
          timer: 1500
        });
      }
    } catch (error) {
      botones.forEach(function (b) { b.disabled = false; });
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'No se pudo guardar',
          text: error.message || 'Intenta de nuevo.',
          confirmButtonColor: '#8a5a00'
        });
      }
    }
  }

  // --------------------------------------------------------------------------
  // Anulación lógica (delegada para filas estáticas y modales)
  // --------------------------------------------------------------------------
  function ejecutarAnulacion(boton) {
    if (!puedeEliminar) return;
    const id = boton.dataset.id;
    const resumen = [
      'Código: ' + (boton.dataset.codigo || '—'),
      'Lote: ' + (boton.dataset.lote || '—'),
      'Semana: ' + (boton.dataset.semana || '—'),
      'Enfermedad: ' + (boton.dataset.enfermedad || '—'),
      'Kit: ' + (boton.dataset.kit || '—'),
      'Fecha: ' + (boton.dataset.fecha || '—')
    ].join(' · ');

    // Confirmación inline dentro del mismo modal (sin SweetAlert ni focus trap externo).
    document.querySelectorAll('.ser-anular-inline').forEach(function (el) { el.remove(); });
    const modalOrigen = boton.closest ? boton.closest('.modal') : null;
    const contenedor = (modalOrigen && modalOrigen.querySelector('.modal-body')) ||
      boton.closest('.modal-body') || boton.closest('.ser-page') || document.body;
    const panel = document.createElement('div');
    panel.className = 'ser-anular-inline';
    panel.setAttribute('role', 'group');
    panel.setAttribute('aria-label', 'Confirmar eliminación de medición');
    panel.innerHTML =
      '<div class="ser-anular-inline-title"><i class="bx bx-trash"></i> Eliminar medición</div>' +
      '<p class="ser-anular-inline-resumen">' + escaparHtml(resumen) + '</p>' +
      '<label class="ser-label" for="serMotivoAnulacionInline">Motivo de eliminación / anulación <span class="ser-opt">(opcional)</span></label>' +
      '<textarea id="serMotivoAnulacionInline" class="form-control ser-input" maxlength="300" rows="2" ' +
        'placeholder="Puedes dejarlo vacío…"></textarea>' +
      '<div class="ser-anular-inline-msg" aria-live="polite"></div>' +
      '<div class="ser-anular-inline-actions">' +
        '<button type="button" class="ser-btn ser-btn-ghost ser-btn-sm js-cancelar-anulacion">' +
          '<i class="bx bx-x"></i> Cancelar</button>' +
        '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-sm js-confirmar-anulacion">' +
          '<i class="bx bx-trash"></i> Confirmar eliminación</button>' +
      '</div>';
    contenedor.appendChild(panel);

    const area = panel.querySelector('#serMotivoAnulacionInline');
    const msg = panel.querySelector('.ser-anular-inline-msg');
    const btnConfirmar = panel.querySelector('.js-confirmar-anulacion');
    const btnCancelar = panel.querySelector('.js-cancelar-anulacion');
    if (panel.scrollIntoView) {
      panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    window.setTimeout(function () {
      if (area) area.focus();
    }, 50);

    btnCancelar.addEventListener('click', function () {
      panel.remove();
    });

    btnConfirmar.addEventListener('click', function () {
      const motivo = area ? area.value.trim() : '';
      if (motivo.length > 300) {
        if (msg) msg.textContent = 'El motivo no puede superar 300 caracteres.';
        return;
      }
      btnConfirmar.disabled = true;
      btnCancelar.disabled = true;
      if (area) area.disabled = true;
      if (msg) msg.textContent = 'Eliminando medición…';

      fetch(apiBase + '/' + encodeURIComponent(id) + '/anular', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest'
        },
        body: JSON.stringify({ motivo: motivo })
      })
        .then(async function (respuesta) {
          let data = {};
          try { data = await respuesta.json(); } catch (e) { data = {}; }
          if (!respuesta.ok || data.status !== 'ok') {
            throw new Error(data.msg || 'No se pudo eliminar la medición.');
          }
          return data;
        })
        .then(function () {
          window.location.reload();
        })
        .catch(function (error) {
          btnConfirmar.disabled = false;
          btnCancelar.disabled = false;
          if (area) area.disabled = false;
          if (msg) msg.textContent = error && error.message ? error.message : 'Error de conexión con el servidor.';
        });
    });
  }

  function eliminarPdfInline(id) {
    if (!puedeEliminar || !id) return;
    const ejecutar = async function () {
      try {
        const respuesta = await fetch(urlEliminarPdf(id), {
          method: 'DELETE',
          credentials: 'same-origin',
          headers: {
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': 'application/json'
          }
        });
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo eliminar el PDF adjunto.');
        }
        detallesPorId.delete(Number(id));
        if (estadoDetalle && Number(estadoDetalle.id) === Number(id)) {
          estadoDetalle.id_adjunto = null;
          estadoDetalle.adjunto_nombre = '';
        }
        if (datosEdicionDetalle && datosEdicionDetalle.medicion) datosEdicionDetalle.medicion.id_adjunto = null;
        const filaMap = filasPorId.get(Number(id));
        if (filaMap) filaMap.id_adjunto = null;
        const pdfActual = modalMedicionBody ? modalMedicionBody.querySelector('#serPdfActual') : null;
        if (pdfActual) {
          pdfActual.hidden = true;
          const nombrePdf = modalMedicionBody.querySelector('#serPdfNombre');
          if (nombrePdf) nombrePdf.textContent = '';
          const verPdf = modalMedicionBody.querySelector('#serPdfVer');
          if (verPdf) verPdf.setAttribute('href', '#');
          const descargarPdf = modalMedicionBody.querySelector('#serPdfDescargar');
          if (descargarPdf) descargarPdf.setAttribute('href', '#');
          const eliminarPdf = modalMedicionBody.querySelector('#serPdfEliminar');
          if (eliminarPdf) eliminarPdf.remove();
        }
        if (estadoDetalle && Number(estadoDetalle.id) === Number(id) &&
            !estadoDetalleEditando && modalMedicionEl && modalMedicionEl.classList.contains('show')) {
          renderizarDetalleLectura(estadoDetalle, true);
        }
        if (typeof Swal !== 'undefined') {
          Swal.fire({
            toast: true,
            position: 'top-end',
            icon: 'success',
            title: data.msg || 'PDF adjunto eliminado correctamente.',
            showConfirmButton: false,
            timer: 2200
          });
        }
      } catch (error) {
        if (typeof Swal !== 'undefined') {
          Swal.fire({
            icon: 'error',
            title: 'No se pudo eliminar el PDF',
            text: error && error.message ? error.message : 'Intenta de nuevo.',
            confirmButtonColor: '#8a5a00'
          });
        }
      }
    };
    if (typeof Swal !== 'undefined') {
      Swal.fire({
        icon: 'warning',
        title: 'Eliminar PDF adjunto',
        text: '¿Eliminar el PDF adjunto de esta medición? Esta acción no se puede deshacer.',
        showCancelButton: true,
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: '#b02a37'
      }).then(function (resultado) {
        if (resultado && resultado.isConfirmed) ejecutar();
      });
    } else if (window.confirm('¿Eliminar el PDF adjunto de esta medición?')) {
      ejecutar();
    }
  }

  function iniciarAccionesPagina() {
    pagina.addEventListener('click', function (evento) {
      if (popoverPg && evento.target.closest &&
          !evento.target.closest('.ser-pg-popover') &&
          !evento.target.closest('.js-resaltado-cell')) {
        cerrarPopoverPg();
      }

      const btnEditarInline = evento.target.closest ? evento.target.closest('.js-editar-inline') : null;
      if (btnEditarInline) {
        evento.preventDefault();
        evento.stopPropagation();
        iniciarEdicionInlineDetalle(btnEditarInline.dataset.id);
        return;
      }

      const btnEliminarPdfInline = evento.target.closest ? evento.target.closest('.js-eliminar-pdf-inline') : null;
      if (btnEliminarPdfInline) {
        evento.preventDefault();
        evento.stopPropagation();
        eliminarPdfInline(btnEliminarPdfInline.dataset.id);
        return;
      }

      const btnCancelarEdicionInline = evento.target.closest ? evento.target.closest('.js-cancelar-edicion-inline') : null;
      if (btnCancelarEdicionInline) {
        evento.preventDefault();
        evento.stopPropagation();
        cancelarEdicionInline();
        return;
      }

      const btnPdf = evento.target.closest ? evento.target.closest('.js-pdf-adjunto') : null;
      if (btnPdf) {
        evento.stopPropagation();
        return;
      }

      const btnHistograma = evento.target.closest ? evento.target.closest('.js-ampliar-histograma') : null;
      if (btnHistograma) {
        evento.stopPropagation();
        abrirHistogramaMedicion(btnHistograma.dataset.id);
        return;
      }
      const btnHistogramaGrupo = evento.target.closest ? evento.target.closest('.js-ampliar-histograma-grupo') : null;
      if (btnHistogramaGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        ocultarTooltipExterno('gruposTabla');
        abrirHistogramaGrupo(btnHistogramaGrupo.dataset.grupoClave);
        return;
      }
      const btnGraficoGrupo = evento.target.closest ? evento.target.closest('.js-grafico-grupo, .js-grafico-celda') : null;
      if (btnGraficoGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        ocultarTooltipExterno('gruposTabla');
        const celdaGrafico = btnGraficoGrupo.closest ? btnGraficoGrupo.closest('.js-grafico-celda') : null;
        abrirResumenLote(btnGraficoGrupo.dataset.loteId || (celdaGrafico && celdaGrafico.dataset.loteId));
        return;
      }

      const celdaResaltado = evento.target.closest ? evento.target.closest('.js-resaltado-cell') : null;
      if (celdaResaltado) {
        evento.stopPropagation();
        if (!puedeEditar) {
          if (typeof Swal !== 'undefined') {
            Swal.fire({
              toast: true,
              position: 'top-end',
              icon: 'info',
              title: 'Solo lectura: no puedes modificar los resaltados.',
              showConfirmButton: false,
              timer: 1800
            });
          }
          return;
        }
        abrirPopoverResaltado(celdaResaltado);
        return;
      }

      const btnMetricas = evento.target.closest ? evento.target.closest('.js-toggle-metricas') : null;
      if (btnMetricas) {
        evento.preventDefault();
        alternarMetricasBloque(btnMetricas);
        return;
      }

      const btnBloque = evento.target.closest ? evento.target.closest('.js-ampliar-bloque') : null;
      if (btnBloque) {
        abrirBloque(btnBloque.dataset.bloqueId);
        return;
      }
      const btnAnular = evento.target.closest ? evento.target.closest('.js-anular') : null;
      if (btnAnular) {
        evento.preventDefault();
        ejecutarAnulacion(btnAnular);
        return;
      }
      const btnDetalleBloque = evento.target.closest ? evento.target.closest('.js-detalle-desde-bloque') : null;
      if (btnDetalleBloque) {
        cerrarBloqueYVerDetalle(btnDetalleBloque.dataset.id);
        return;
      }

      const filaBloque = evento.target.closest ? evento.target.closest('tr.js-fila-bloque') : null;
      if (filaBloque) {
        if (evento.target.closest('a,button,input,select,textarea,label')) return;
        evento.preventDefault();
        cerrarBloqueYVerDetalle(filaBloque.dataset.id);
        return;
      }

      const fila = evento.target.closest ? evento.target.closest('tr.js-fila-evaluacion') : null;
      if (fila) {
        if (evento.target.closest('a,button,input,select,textarea,label')) return;
        evento.preventDefault();
        abrirDetalleMedicion(fila.dataset.id);
      }
    });

    pagina.addEventListener('keydown', function (evento) {
      if (evento.key !== 'Enter' && evento.key !== ' ') return;
      const btnHistograma = evento.target.closest ? evento.target.closest('.js-ampliar-histograma') : null;
      if (btnHistograma) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirHistogramaMedicion(btnHistograma.dataset.id);
        return;
      }
      const btnHistogramaGrupo = evento.target.closest ? evento.target.closest('.js-ampliar-histograma-grupo') : null;
      if (btnHistogramaGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        ocultarTooltipExterno('gruposTabla');
        abrirHistogramaGrupo(btnHistogramaGrupo.dataset.grupoClave);
        return;
      }
      const btnGraficoGrupo = evento.target.closest ? evento.target.closest('.js-grafico-grupo, .js-grafico-celda') : null;
      if (btnGraficoGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        const celdaGrafico = btnGraficoGrupo.closest ? btnGraficoGrupo.closest('.js-grafico-celda') : null;
        abrirResumenLote(btnGraficoGrupo.dataset.loteId || (celdaGrafico && celdaGrafico.dataset.loteId));
        return;
      }
      const celdaResaltado = evento.target.closest ? evento.target.closest('.js-resaltado-cell') : null;
      if (celdaResaltado) {
        evento.preventDefault();
        evento.stopPropagation();
        if (puedeEditar) abrirPopoverResaltado(celdaResaltado);
        return;
      }
      const fila = evento.target.closest ? evento.target.closest('tr.js-fila-evaluacion') : null;
      if (fila && evento.target === fila) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirDetalleMedicion(fila.dataset.id);
      }
    });

    document.addEventListener('click', function (evento) {
      if (!popoverPg) return;
      if (evento.target.closest &&
          (evento.target.closest('.ser-pg-popover') || evento.target.closest('.js-resaltado-cell'))) {
        return;
      }
      cerrarPopoverPg();
    });

    const selectorModo = document.getElementById('serModoHistConsolidado');
    if (selectorModo) {
      selectorModo.addEventListener('change', function () {
        renderizarHistogramaResumen(datosVista.filas || []);
      });
    }
  }

  // --------------------------------------------------------------------------
  // Filtros en cascada (semanas disponibles)
  // --------------------------------------------------------------------------
  function iniciarFiltros() {
    const form = document.getElementById('serFormFiltros');
    if (!form) return;

    const loteSelect = document.getElementById('serFiltroLotes');
    const enfermedadInput = document.getElementById('serFiltroEnfermedad');
    const enfermedadBotones = document.getElementById('serEnfermedadBotones');
    const fechaSelect = document.getElementById('serFiltroFecha');
    const semanaSelect = document.getElementById('serFiltroSemana');
    const laboratorioSelect = document.getElementById('serFiltroLaboratorio');
    const kitSelect = document.getElementById('serFiltroKit');
    const codigoInput = document.getElementById('serFiltroCodigo');
    const codigosList = document.getElementById('serFiltroCodigos');
    const ordenSelect = document.getElementById('serFiltroOrden');
    if (!loteSelect || !semanaSelect) return;

    const lotePicker = loteSelect.closest ? loteSelect.closest('.lote-picker') : null;
    const lotePopover = lotePicker ? lotePicker.querySelector('.lp-popover') : null;

    let token = 0;
    let abortOpciones = null;
    let recargando = false;
    let resetPendienteLote = false;
    let codigoTimer = null;

    function paramsDesdeSeleccion() {
      const params = new URLSearchParams();
      Array.from(loteSelect.options || []).forEach(function (opt) {
        if (opt.selected && opt.value) params.append('lote', opt.value);
      });
      if (enfermedadInput && enfermedadInput.value) {
        params.append('id_enfermedad', enfermedadInput.value);
      }
      if (fechaSelect && fechaSelect.value) params.append('fecha', fechaSelect.value);
      if (semanaSelect && semanaSelect.value) params.append('semana', semanaSelect.value);
      if (laboratorioSelect && laboratorioSelect.value) {
        params.append('id_laboratorio', laboratorioSelect.value);
      }
      if (kitSelect && kitSelect.value && enfermedadInput && enfermedadInput.value &&
          !kitSelect.disabled) {
        params.append('id_kit', kitSelect.value);
      }
      if (codigoInput && codigoInput.value.trim()) {
        params.append('codigo', codigoInput.value.trim());
      }
      return params;
    }

    function enviarFiltros() {
      if (recargando) return;
      recargando = true;
      if (typeof form.requestSubmit === 'function') form.requestSubmit();
      else form.submit();
    }

    function limpiarNodo(nodo) {
      while (nodo && nodo.firstChild) nodo.removeChild(nodo.firstChild);
    }

    function opcionSimple(value, label, selected, disabled) {
      const opt = document.createElement('option');
      opt.value = String(value == null ? '' : value);
      opt.textContent = String(label == null ? '' : label);
      if (selected) opt.selected = true;
      if (disabled) opt.disabled = true;
      return opt;
    }

    function pintarEnfermedadBotones(enfermedades, seleccionado) {
      if (!enfermedadBotones) return;
      const actual = String(seleccionado || '');
      const botones = [
        '<button type="button" class="ser-enf-btn' + (!actual ? ' is-active' : '') +
        '" data-id-enfermedad="" aria-pressed="' + (!actual ? 'true' : 'false') +
        '" title="Todas las enfermedades">Todas</button>'
      ];
      (enfermedades || []).slice().sort(compararEnfermedadesFiltro).forEach(function (e) {
        const id = String(e.id || '');
        const titulo = String(e.codigo || '') + ' · ' + String(e.nombre || '') +
          (e.activo === false ? ' (inactivo)' : '');
        botones.push(
          '<button type="button" class="ser-enf-btn' + (actual === id ? ' is-active' : '') +
          '" data-id-enfermedad="' + escaparHtml(id) + '" aria-pressed="' +
          (actual === id ? 'true' : 'false') + '" title="' + escaparHtml(titulo) + '">' +
          '<span class="ser-enf-codigo">' + escaparHtml(String(e.codigo || '')) + '</span>' +
          '<span class="ser-enf-nombre">' + escaparHtml(String(e.nombre || '')) + '</span>' +
          '</button>'
        );
      });
      enfermedadBotones.innerHTML = botones.join('');
    }

    function pintarLotes(lotes, seleccionadosPrevios) {
      const previos = new Set((seleccionadosPrevios || []).map(String));
      limpiarNodo(loteSelect);
      const fragmento = document.createDocumentFragment();
      (lotes || []).forEach(function (l) {
        const id = String(l.id == null ? '' : l.id);
        if (!id) return;
        const opt = document.createElement('option');
        opt.value = id;
        opt.textContent = 'LOTE ' + String(l.lote || '');
        opt.dataset.etiqueta = String(l.lote || '');
        opt.dataset.estado = String(l.estado || 'ACTIVO');
        opt.dataset.prefijo = String(l.prefijo || 'Otros');
        opt.dataset.fecha = String(l.fecha_base || '');
        opt.dataset.variedad = String(l.variedad || '');
        if (previos.has(id)) opt.selected = true;
        fragmento.appendChild(opt);
      });
      loteSelect.appendChild(fragmento);
      if (typeof loteSelect.lpRefrescar === 'function') {
        try { loteSelect.lpRefrescar(); } catch (error) { /* picker aún no listo */ }
      }
      const disponibles = new Set(Array.from(loteSelect.options).map(function (o) { return o.value; }));
      const conservados = (seleccionadosPrevios || []).map(String).filter(function (v) {
        return disponibles.has(v);
      });
      return {
        conservados: conservados,
        huboReset: conservados.length !== (seleccionadosPrevios || []).length
      };
    }

    function pintarSelect(select, placeholder, items, valueKey, labelFn, seleccionPrevia) {
      if (!select) return '';
      limpiarNodo(select);
      const previo = String(seleccionPrevia == null ? '' : seleccionPrevia);
      const fragmento = document.createDocumentFragment();
      fragmento.appendChild(opcionSimple('', placeholder, !previo));
      (items || []).forEach(function (item) {
        const valor = valueKey == null
          ? String(item == null ? '' : item)
          : String(item[valueKey] == null ? '' : item[valueKey]);
        if (!valor) return;
        fragmento.appendChild(opcionSimple(valor, labelFn(item), valor === previo));
      });
      select.appendChild(fragmento);
      const disponible = Array.from(select.options).some(function (o) { return o.value === previo; });
      select.value = previo && disponible ? previo : '';
      return select.value;
    }

    function actualizarEstadoKit(habilitado) {
      if (!kitSelect) return;
      kitSelect.disabled = !habilitado;
      kitSelect.setAttribute('aria-disabled', habilitado ? 'false' : 'true');
      kitSelect.title = habilitado
        ? 'Kits disponibles para la enfermedad seleccionada'
        : 'Selecciona primero una enfermedad';
    }

    function pintarKits(kits, seleccionPrevia) {
      if (!kitSelect) return '';
      const enfermedad = enfermedadInput ? String(enfermedadInput.value || '') : '';
      const previo = String(seleccionPrevia == null ? '' : seleccionPrevia);
      limpiarNodo(kitSelect);
      if (!enfermedad) {
        actualizarEstadoKit(false);
        kitSelect.appendChild(opcionSimple('', 'Selecciona primero una enfermedad', true));
        kitSelect.value = '';
        return '';
      }
      actualizarEstadoKit(true);
      const fragmento = document.createDocumentFragment();
      fragmento.appendChild(opcionSimple('', 'Todos', !previo));
      fragmento.appendChild(opcionSimple('sin_especificar', 'Sin especificar', previo === 'sin_especificar'));
      (kits || []).forEach(function (kit) {
        const valor = String(kit.id == null ? '' : kit.id);
        if (!valor) return;
        const etiqueta = String(kit.nombre || '') + (kit.activo === false ? ' (inactivo)' : '');
        fragmento.appendChild(opcionSimple(valor, etiqueta, valor === previo));
      });
      kitSelect.appendChild(fragmento);
      const disponible = Array.from(kitSelect.options).some(function (o) { return o.value === previo; });
      kitSelect.value = previo && disponible ? previo : '';
      return kitSelect.value;
    }

    function pintarFechas(fechas, seleccionPrevia) {
      if (!fechaSelect) return '';
      const previo = String(seleccionPrevia == null ? '' : seleccionPrevia);
      limpiarNodo(fechaSelect);
      const fragmento = document.createDocumentFragment();
      fragmento.appendChild(opcionSimple('', 'Todas', !previo));
      (fechas || []).forEach(function (f) {
        const iso = String(f && f.fecha || '').slice(0, 10);
        if (!iso) return;
        fragmento.appendChild(opcionSimple(iso, f.fecha_display || iso, iso === previo));
      });
      fechaSelect.appendChild(fragmento);
      const disponible = Array.from(fechaSelect.options).some(function (o) { return o.value === previo; });
      fechaSelect.value = previo && disponible ? previo : '';
      return fechaSelect.value;
    }

    function pintarCodigos(codigos) {
      if (!codigosList) return;
      const fragmento = document.createDocumentFragment();
      (codigos || []).forEach(function (codigo) {
        const texto = String(codigo || '').trim();
        if (!texto) return;
        const opcion = document.createElement('option');
        opcion.value = texto;
        fragmento.appendChild(opcion);
      });
      limpiarNodo(codigosList);
      codigosList.appendChild(fragmento);
    }

    function aplicarOpciones(data, origen) {
      let huboReset = false;

      // Enfermedad
      const enfActualPrevio = enfermedadInput ? String(enfermedadInput.value || '') : '';
      const enfItems = Array.isArray(data.enfermedades) ? data.enfermedades : [];
      const enfIds = new Set(enfItems.map(function (e) { return String(e.id); }));
      let enfActual = enfActualPrevio;
      if (enfActual && !enfIds.has(enfActual)) {
        enfActual = '';
        if (enfermedadInput) enfermedadInput.value = '';
        huboReset = true;
      }
      pintarEnfermedadBotones(enfItems, enfActual);

      // Kit: depende obligatoriamente de Enfermedad.
      const kitPrevio = kitSelect ? String(kitSelect.value || '') : '';
      if (!enfActual && kitPrevio) huboReset = true;
      const kitFinal = pintarKits(data.kits, enfActual ? kitPrevio : '');
      if (enfActual && kitPrevio && !kitFinal) huboReset = true;

      // Fecha
      const fechaPrevia = fechaSelect ? String(fechaSelect.value || '') : '';
      const fechaFinal = pintarFechas(data.fechas, fechaPrevia);
      if (fechaPrevia && !fechaFinal) huboReset = true;

      // Semana
      const semanaPrevia = String(semanaSelect.value || '');
      const semanaFinal = pintarSelect(
        semanaSelect, 'Todas', data.semanas || [], null,
        function (n) { return String(n); }, semanaPrevia
      );
      if (semanaPrevia && !semanaFinal) huboReset = true;

      // Laboratorio
      if (laboratorioSelect) {
        const labPrevio = String(laboratorioSelect.value || '');
        pintarSelect(
          laboratorioSelect, 'Todos', data.laboratorios || [], 'id',
          function (lab) {
            return String(lab.nombre || '') + (lab.activo === false ? ' (inactivo)' : '');
          },
          labPrevio
        );
        laboratorioSelect.appendChild(opcionSimple(
          'sin_especificar', 'Sin especificar', labPrevio === 'sin_especificar'
        ));
        if (labPrevio === 'sin_especificar') laboratorioSelect.value = 'sin_especificar';
        const labFinal = String(laboratorioSelect.value || '');
        if (labPrevio && !labFinal) huboReset = true;
      }

      // Lotes (selección múltiple)
      const lotesPrevios = Array.from(loteSelect.selectedOptions || [])
        .map(function (o) { return o.value; })
        .filter(Boolean);
      const estadoLotes = pintarLotes(data.lotes || [], lotesPrevios);
      if (estadoLotes.huboReset) huboReset = true;

      // Código / Historia (sugerencias)
      pintarCodigos(data.codigos || []);

      if (huboReset) {
        if (origen === 'lote' && lotePopover && !lotePopover.hidden) {
          resetPendienteLote = true;
        } else {
          enviarFiltros();
        }
      }
    }

    function cargarOpciones(origen) {
      const solicitud = ++token;
      if (abortOpciones) {
        try { abortOpciones.abort(); } catch (error) { /* sin petición previa */ }
      }
      const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
      abortOpciones = controlador;
      const params = paramsDesdeSeleccion();
      const consulta = params.toString();
      const url = urlFiltrosDisponibles + (consulta ? '?' + consulta : '');
      fetch(url, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin',
        signal: controlador ? controlador.signal : undefined
      })
        .then(async function (respuesta) {
          let data = {};
          try { data = await respuesta.json(); } catch (e) { data = {}; }
          if (!respuesta.ok || data.status !== 'ok') {
            throw new Error(data.msg || 'No se pudieron cargar las opciones de los filtros.');
          }
          return data;
        })
        .then(function (data) {
          if (solicitud !== token) return;
          aplicarOpciones(data, origen);
        })
        .catch(function (error) {
          if (error && error.name === 'AbortError') return;
          /* Si falla la cascada se conservan las opciones vigentes. */
        });
    }

    if (enfermedadBotones && enfermedadInput) {
      enfermedadBotones.addEventListener('click', function (evento) {
        const boton = evento.target.closest ? evento.target.closest('[data-id-enfermedad]') : null;
        if (!boton || !enfermedadBotones.contains(boton)) return;
        evento.preventDefault();
        enfermedadInput.value = boton.dataset.idEnfermedad || '';
        enfermedadBotones.querySelectorAll('[data-id-enfermedad]').forEach(function (opcion) {
          const activo = opcion === boton;
          opcion.classList.toggle('is-active', activo);
          opcion.setAttribute('aria-pressed', activo ? 'true' : 'false');
        });
        cargarOpciones('enfermedad');
      });
    }

    loteSelect.addEventListener('change', function () { cargarOpciones('lote'); });
    if (fechaSelect) fechaSelect.addEventListener('change', function () { cargarOpciones('fecha'); });
    if (semanaSelect) semanaSelect.addEventListener('change', enviarFiltros);
    if (laboratorioSelect) {
      laboratorioSelect.addEventListener('change', function () { cargarOpciones('laboratorio'); });
    }
    if (kitSelect) kitSelect.addEventListener('change', function () { cargarOpciones('kit'); });
    if (codigoInput) {
      codigoInput.addEventListener('input', function () {
        if (codigoTimer) window.clearTimeout(codigoTimer);
        codigoTimer = window.setTimeout(function () {
          codigoTimer = null;
          cargarOpciones('codigo');
        }, 350);
      });
      codigoInput.addEventListener('change', function () {
        if (codigoTimer) { window.clearTimeout(codigoTimer); codigoTimer = null; }
        cargarOpciones('codigo');
      });
    }
    if (ordenSelect) ordenSelect.addEventListener('change', enviarFiltros);

    if (lotePopover) {
      const observador = new MutationObserver(function () {
        if (lotePopover.hidden && resetPendienteLote) {
          resetPendienteLote = false;
          enviarFiltros();
        }
      });
      observador.observe(lotePopover, { attributes: true, attributeFilter: ['hidden'] });
    }

    window.addEventListener('pageshow', function (evento) {
      if (evento.persisted) cargarOpciones('inicio');
    });

    // Las opciones iniciales ya vienen renderizadas por el servidor (SSR)
    // cuando la vista inicial es Listado General. Si se abrió directamente
    // otra pestaña, se solicitan una sola vez al cambiar a Listado General.
    if (pagina.dataset.listadoDiferido === '1') {
      inicializarOpcionesDiferidas = function () {
        if (pagina.dataset.listadoDiferido !== '1') return;
        pagina.dataset.listadoDiferido = '0';
        cargarOpciones('inicio');
      };
    }
  }

  // --------------------------------------------------------------------------
  // Pestaña SEROLOGIAS-PRODUCCION (hoja SEROLOGIAS-PRODUCCION)
  // --------------------------------------------------------------------------
  function estiloSerieAnalisis(indice, total, loteId) {
    const i = Number.isFinite(Number(indice)) ? Math.max(0, Math.trunc(Number(indice))) : 0;
    const hue = (12 + i * 137.508) % 360;
    const luz = 46 + (i % 2) * 7;
    return {
      fondo: 'hsl(' + hue.toFixed(1) + ', 68%, ' + luz + '%)',
      borde: 'hsl(' + hue.toFixed(1) + ', 68%, ' + Math.max(25, luz - 11) + '%)',
      hover: 'hsl(' + hue.toFixed(1) + ', 72%, ' + Math.min(74, luz + 9) + '%)'
    };
  }

  function estanTodosLosLotesSeleccionadosAnalisis(data) {
    const lotes = (data && data.lotes) || [];
    const disponibles = lotes.map(function (lote) { return Number(lote.id); })
      .filter(function (id) { return isFinite(id) && id > 0; });
    if (!disponibles.length) return false;
    const seleccion = (data && data.seleccion_actual) || {};
    let ids = Array.isArray(seleccion.lote_ids) ? seleccion.lote_ids.map(Number) : [];
    if (!ids.length && seleccion.lote_id != null) ids = [Number(seleccion.lote_id)];
    if (ids.length !== disponibles.length) return false;
    const mapa = new Set(ids.map(String));
    return disponibles.every(function (id) { return mapa.has(String(id)); });
  }

  function idsLotesSeleccionadosAnalisis() {
    if (!Array.isArray(estadoAnalisis.loteIds)) return [];
    const salida = [];
    estadoAnalisis.loteIds.forEach(function (id) {
      const numero = Number(id);
      if (isFinite(numero) && numero > 0 && salida.indexOf(numero) === -1) {
        salida.push(numero);
      }
    });
    return salida;
  }

  function obtenerSeriesAnalisis(data) {
    if (!data) return [];
    if (Array.isArray(data.series_lotes) && data.series_lotes.length) {
      return data.series_lotes;
    }
    const seleccion = data.seleccion_actual || {};
    if (Array.isArray(data.puntos_lote) && data.puntos_lote.length) {
      return [{
        lote_id: seleccion.lote_id,
        lote_nombre: seleccion.lote_nombre || '',
        conteo_mediciones: 0,
        puntos: data.puntos_lote
      }];
    }
    return [];
  }

  function leerLotesSeleccionadosSelect() {
    const select = document.getElementById('serAnalisisLotes');
    if (!select) return [];
    const salida = [];
    Array.from(select.options).forEach(function (opt) {
      if (!opt.selected || !opt.value) return;
      const numero = Number(opt.value);
      if (isFinite(numero) && numero > 0 && salida.indexOf(numero) === -1) {
        salida.push(numero);
      }
    });
    return salida;
  }

  function aplicarSeleccionLotesAnalisis(ids) {
    const limpios = [];
    (ids || []).forEach(function (id) {
      const numero = Number(id);
      if (isFinite(numero) && numero > 0 && limpios.indexOf(numero) === -1) {
        limpios.push(numero);
      }
    });
    estadoAnalisis.loteIds = limpios;
    const select = document.getElementById('serAnalisisLotes');
    if (!select) return;
    const mapa = new Set(limpios.map(String));
    Array.from(select.options).forEach(function (opt) {
      opt.selected = mapa.has(String(opt.value));
    });
    if (typeof select.lpRefrescar === 'function') {
      try { select.lpRefrescar(); } catch (error) { /* picker aun no listo */ }
    } else if (typeof window.refrescarLotePicker === 'function') {
      try { window.refrescarLotePicker(select); } catch (error) { /* picker aun no listo */ }
    }
  }

  function construirUrlAnalisis() {
    const params = new URLSearchParams();
    if (estadoAnalisis.enfermedadId != null) {
      params.set('enfermedad_id', String(estadoAnalisis.enfermedadId));
    }
    const idsLotes = idsLotesSeleccionadosAnalisis();
    if (estadoAnalisis.lotesExplicitos && !idsLotes.length) {
      params.append('lote_ids', '');
    } else {
      idsLotes.forEach(function (id) {
        params.append('lote_ids', String(id));
      });
    }
    if (estadoAnalisis.kitId != null) {
      params.set('kit_id', String(estadoAnalisis.kitId));
    }
    if (estadoAnalisis.semanaDesde != null && estadoAnalisis.semanaDesde !== '') {
      params.set('semana_desde', String(estadoAnalisis.semanaDesde));
    }
    if (estadoAnalisis.semanaHasta != null && estadoAnalisis.semanaHasta !== '') {
      params.set('semana_hasta', String(estadoAnalisis.semanaHasta));
    }
    const consulta = params.toString();
    return urlAnalisis + (consulta ? '?' + consulta : '');
  }

  function actualizarInputsSemanaAnalisis(desde, hasta) {
    const inputDesde = document.getElementById('serAnalisisSemanaDesde');
    const inputHasta = document.getElementById('serAnalisisSemanaHasta');
    if (inputDesde) inputDesde.value = desde != null && desde !== '' ? String(desde) : '';
    if (inputHasta) inputHasta.value = hasta != null && hasta !== '' ? String(hasta) : '';
  }

  function normalizarSemanaAnalisis() {
    const inputDesde = document.getElementById('serAnalisisSemanaDesde');
    const inputHasta = document.getElementById('serAnalisisSemanaHasta');
    const leer = function (input) {
      if (!input) return null;
      const texto = String(input.value || '').trim();
      if (!/^\d+$/.test(texto)) return null;
      const numero = Number(texto);
      if (!isFinite(numero) || numero < 1 || numero > 120) return null;
      return Math.trunc(numero);
    };
    let desde = leer(inputDesde);
    let hasta = leer(inputHasta);
    if (desde != null && hasta != null && desde > hasta) {
      const temporal = desde;
      desde = hasta;
      hasta = temporal;
    }
    estadoAnalisis.semanaDesde = desde;
    estadoAnalisis.semanaHasta = hasta;
    actualizarInputsSemanaAnalisis(desde, hasta);
  }

  function cargarAnalisis() {
    const token = ++estadoAnalisis.token;
    if (estadoAnalisis.abort) {
      try { estadoAnalisis.abort.abort(); } catch (error) { /* sin peticion previa */ }
    }
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    estadoAnalisis.abort = controlador;
    estadoAnalisis.cargando = true;
    const vacio = document.getElementById('serAnalisisVacio');
    if (vacio) {
      vacio.hidden = false;
      vacio.textContent = 'Cargando analisis...';
    }
    fetch(construirUrlAnalisis(), {
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      credentials: 'same-origin',
      signal: controlador ? controlador.signal : undefined
    })
      .then(async function (respuesta) {
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo cargar el analisis.');
        }
        return data;
      })
      .then(function (data) {
        if (token !== estadoAnalisis.token) return;
        estadoAnalisis.cargando = false;
        estadoAnalisis.datos = data;
        const seleccion = data.seleccion_actual || {};
        estadoAnalisis.enfermedadId = seleccion.enfermedad_id != null
          ? Number(seleccion.enfermedad_id) : null;
        let ids = seleccion.lote_ids;
        if (!Array.isArray(ids)) {
          ids = seleccion.lote_id != null ? [seleccion.lote_id] : [];
        }
        estadoAnalisis.loteIds = ids
          .map(Number)
          .filter(function (id) { return isFinite(id) && id > 0; });
        if (seleccion.kit_id === 'sin_especificar') {
          estadoAnalisis.kitId = 'sin_especificar';
        } else {
          estadoAnalisis.kitId = seleccion.kit_id != null
            ? Number(seleccion.kit_id) : null;
        }
        estadoAnalisis.semanaDesde = seleccion.semana_desde != null
          ? Number(seleccion.semana_desde) : null;
        estadoAnalisis.semanaHasta = seleccion.semana_hasta != null
          ? Number(seleccion.semana_hasta) : null;
        const inputDesdeActivo = document.getElementById('serAnalisisSemanaDesde');
        const inputHastaActivo = document.getElementById('serAnalisisSemanaHasta');
        if (document.activeElement !== inputDesdeActivo &&
            document.activeElement !== inputHastaActivo) {
          actualizarInputsSemanaAnalisis(
            estadoAnalisis.semanaDesde, estadoAnalisis.semanaHasta
          );
        }
        if (estadoAnalisis.reseleccionarTodos) {
          estadoAnalisis.reseleccionarTodos = false;
          const disponibles = (data.lotes || []).map(function (lote) {
            return Number(lote.id);
          }).filter(function (id) { return isFinite(id) && id > 0; });
          if (disponibles.length) {
            estadoAnalisis.loteIds = disponibles;
            estadoAnalisis.lotesExplicitos = true;
            aplicarSeleccionLotesAnalisis(disponibles);
            cargarAnalisis();
            return;
          }
        }
        renderizarAnalisis();
      })
      .catch(function (error) {
        if (error && error.name === 'AbortError') return;
        if (token !== estadoAnalisis.token) return;
        estadoAnalisis.cargando = false;
        destruirGrafico('analisis');
        if (vacio) {
          vacio.hidden = false;
          vacio.textContent = error && error.message
            ? error.message : 'No se pudo cargar el analisis.';
        }
      });
  }

  function renderizarSelectorLotesAnalisis(data) {
    const select = document.getElementById('serAnalisisLotes');
    const lotes = (data && data.lotes) || [];
    const seleccion = (data && data.seleccion_actual) || {};
    let idsSeleccionados = Array.isArray(seleccion.lote_ids)
      ? seleccion.lote_ids.slice() : [];
    if (!idsSeleccionados.length && seleccion.lote_id != null) {
      idsSeleccionados = [seleccion.lote_id];
    }
    const seleccionadosSet = new Set(idsSeleccionados.map(String));
    if (select) {
      const fragmento = document.createDocumentFragment();
      lotes.forEach(function (lote) {
        const opt = document.createElement('option');
        opt.value = String(lote.id);
        opt.textContent = 'LOTE ' + String(lote.nombre || '');
        opt.dataset.etiqueta = String(lote.nombre || '');
        opt.dataset.estado = String(lote.estado || 'ACTIVO');
        opt.dataset.prefijo = String(lote.prefijo || 'Otros');
        opt.dataset.fecha = String(lote.fecha_base || '');
        opt.dataset.variedad = String(lote.variedad || '');
        opt.dataset.marcaGalpon = String(lote.marca_galpon || '');
        opt.dataset.fechaEncasetamiento = String(lote.fecha_encasetamiento || '');
        opt.dataset.fechaRecepcion = String(lote.fecha_recepcion || '');
        if (seleccionadosSet.has(String(lote.id))) opt.selected = true;
        fragmento.appendChild(opt);
      });
      select.innerHTML = '';
      select.appendChild(fragmento);
      if (typeof select.lpRefrescar === 'function') {
        try { select.lpRefrescar(); } catch (error) { /* picker aun no listo */ }
      } else if (typeof window.refrescarLotePicker === 'function') {
        try { window.refrescarLotePicker(select); } catch (error) { /* picker aun no listo */ }
      }
    }
    renderizarChipsLotesAnalisis(data);
  }

  function renderizarChipsLotesAnalisis(data) {
    const contenedor = document.getElementById('serAnalisisLotesChips');
    const contador = document.getElementById('serAnalisisLotesCount');
    const lotes = (data && data.lotes) || [];
    const series = obtenerSeriesAnalisis(data);
    const seleccion = (data && data.seleccion_actual) || {};
    let ids = Array.isArray(seleccion.lote_ids)
      ? seleccion.lote_ids.map(Number) : [];
    if (!ids.length && seleccion.lote_id != null) {
      ids = [Number(seleccion.lote_id)];
    }
    const nombresPorId = new Map();
    const infoLotes = new Map();
    lotes.forEach(function (lote) {
      const id = Number(lote.id);
      nombresPorId.set(id, String(lote.nombre || ''));
      infoLotes.set(id, Object.assign({}, lote, { nombre: String(lote.nombre || '') }));
    });
    series.forEach(function (serie) {
      const id = Number(serie.lote_id);
      if (!nombresPorId.has(id) && serie.lote_nombre) {
        nombresPorId.set(id, String(serie.lote_nombre));
      }
      infoLotes.set(id, Object.assign({}, infoLotes.get(id) || {}, serie, {
        nombre: String(serie.lote_nombre || nombresPorId.get(id) || '')
      }));
    });
    const idsSeries = series.map(function (serie) { return Number(serie.lote_id); })
      .filter(function (id) { return isFinite(id) && id > 0; });
    const orden = idsSeries.length ? idsSeries : ids;
    const seleccionados = [];
    ordenarIdsLotesCronologico(orden, infoLotes).forEach(function (id) {
      if (isFinite(id) && id > 0 && seleccionados.indexOf(id) === -1) {
        seleccionados.push(id);
      }
    });
    const disponibles = lotes.map(function (lote) { return Number(lote.id); })
      .filter(function (id) { return isFinite(id) && id > 0; });
    const todosSeleccionados = disponibles.length > 1 &&
      seleccionados.length === disponibles.length &&
      disponibles.every(function (id) { return seleccionados.indexOf(id) !== -1; });
    if (contador) {
      contador.textContent = todosSeleccionados
        ? 'Todos los lotes (' + seleccionados.length + ')'
        : (seleccionados.length === 1
          ? '1 lote'
          : seleccionados.length + ' lotes');
      contador.title = seleccionados.length
        ? seleccionados.map(function (id) {
          return 'LOTE ' + (nombresPorId.get(id) || id);
        }).join(', ')
        : '';
    }
    if (contenedor) {
      contenedor.innerHTML = seleccionados.map(function (id, indice) {
        const nombre = nombresPorId.get(id) || String(id);
        const estilo = estiloSerieAnalisis(indice, seleccionados.length);
        return '<span class="ser-analisis-chip" data-lote-id="' + escaparHtml(id) + '">' +
          '<span class="ser-analisis-chip-dot" style="background:' +
          escaparHtml(estilo.fondo) + '" aria-hidden="true"></span>' +
          '<span class="ser-analisis-chip-texto">LOTE ' + escaparHtml(nombre) + '</span>' +
          '<button type="button" class="ser-analisis-chip-quitar" data-quitar-lote="' +
          escaparHtml(id) + '" aria-label="Quitar LOTE ' + escaparHtml(nombre) +
          '" title="Quitar lote"><i class="bx bx-x" aria-hidden="true"></i></button>' +
          '</span>';
      }).join('');
    }
  }

  function renderizarAnalisis() {
    const data = estadoAnalisis.datos;
    if (!data) return;
    const seleccion = data.seleccion_actual || {};

    const subtitulo = document.getElementById('serAnalisisSubtitulo');
    if (subtitulo) {
      const partes = [];
      const seleccionados = Array.isArray(seleccion.lotes_seleccionados)
        ? seleccion.lotes_seleccionados : [];
      const nombres = seleccionados.map(function (lote) {
        return String(lote.nombre || '');
      }).filter(Boolean);
      if (nombres.length === 1) {
        partes.push('Lote ' + nombres[0]);
      } else if (nombres.length > 1) {
        const visibles = nombres.slice(0, 3).map(function (nombre) {
          return 'LOTE ' + nombre;
        }).join(', ');
        partes.push(nombres.length + ' lotes: ' + visibles +
          (nombres.length > 3 ? '...' : ''));
      } else if (seleccion.lote_nombre) {
        partes.push('Lote ' + seleccion.lote_nombre);
      }
      const enfermedad = [seleccion.enfermedad_codigo, seleccion.enfermedad_nombre]
        .filter(Boolean).join(' · ');
      if (enfermedad) partes.push(enfermedad);
      if (seleccion.kit_nombre) partes.push('Kit ' + seleccion.kit_nombre);
      subtitulo.textContent = partes.length
        ? partes.join(' · ')
        : 'Selecciona enfermedad, kit y lote para visualizar la evolucion.';
    }

    const contenedorEnf = document.getElementById('serAnalisisEnfermedades');
    if (contenedorEnf) {
      const enfermedadesOrdenadas = (data.enfermedades || []).slice().sort(compararEnfermedadesFiltro);
      const enfermedadActiva = seleccion.enfermedad_id != null
        ? String(seleccion.enfermedad_id) : '';
      const botones = [];
      enfermedadesOrdenadas.forEach(function (enf) {
        const id = String(enf.id == null ? '' : enf.id);
        const activa = id === enfermedadActiva;
        const titulo = String(enf.codigo || '') + ' · ' +
          String(enf.nombre || '') + ' · ' +
          String(enf.conteo_mediciones || 0) + ' mediciones';
        botones.push(
          '<button type="button" class="ser-enf-btn' +
          (activa ? ' is-active' : '') +
          '" data-id-enfermedad="' + escaparHtml(id) +
          '" aria-pressed="' + (activa ? 'true' : 'false') +
          '" title="' + escaparHtml(titulo) + '">' +
          '<span class="ser-enf-codigo">' + escaparHtml(enf.codigo) + '</span>' +
          '<span class="ser-enf-nombre">' + escaparHtml(enf.nombre) + '</span>' +
          '</button>'
        );
      });
      contenedorEnf.innerHTML = botones.join('');
    }

    const kitSelect = document.getElementById('serAnalisisKit');
    if (kitSelect) {
      const kits = data.kits || [];
      let html = '';
      if (kits.length > 1) {
        html += '<option value="">Todos los kits</option>';
      }
      kits.forEach(function (kit) {
        html += '<option value="' + escaparHtml(kit.id) + '">' +
          escaparHtml(kit.nombre) + ' (' + escaparHtml(String(kit.conteo_mediciones)) +
          ')</option>';
      });
      if (!kits.length) {
        html = '<option value="">Sin kits</option>';
      }
      kitSelect.innerHTML = html;
      kitSelect.disabled = kits.length === 0;
      kitSelect.value = seleccion.kit_id != null ? String(seleccion.kit_id) : '';
      if (kitSelect.value === '' && kits.length === 1) {
        kitSelect.value = String(kits[0].id);
      }
    }

    renderizarSelectorLotesAnalisis(data);

    const refs = data.referencias_historicas || {};
    const refPromedio = referenciaPromedioAnalisis(refs);
    const refsEl = document.getElementById('serAnalisisReferencias');
    if (refsEl) {
      const atipicos = Math.max(0, Number(refs.atipicos_excluidos || 0));
      const avisoAtipicos = atipicos > 0
        ? '<span class="ser-analisis-atipicos" title="Valores irreales excluidos solo del calculo de Min, Max y Promedio MediaG; las barras y el detalle conservan todos los registros">' +
            escaparHtml(String(atipicos)) + ' atipico' + (atipicos === 1 ? '' : 's') +
            ' excl.</span>'
        : '';
      refsEl.innerHTML =
        '<span><b>Min:</b> <strong>' + escaparHtml(numeroODash(refs.ref_min, 1)) + '</strong></span>' +
        '<span><b>Promedio MediaG:</b> <strong>' + escaparHtml(numeroODash(refPromedio, 1)) + '</strong></span>' +
        '<span><b>Max:</b> <strong>' + escaparHtml(numeroODash(refs.ref_max, 1)) + '</strong></span>' +
        '<span class="ser-analisis-base">Base: ' +
        escaparHtml(String(refs.total_mediciones_ref || 0)) + ' mediciones / ' +
        escaparHtml(String(refs.total_lotes_ref || 0)) + ' lotes</span>' +
        avisoAtipicos;
    }

    const aviso = document.getElementById('serAnalisisAvisoEscalas');
    if (aviso) aviso.hidden = !seleccion.escalas_mezcladas;

    renderizarGraficoAnalisis();
  }

  function abrirDetalleAnalisis(punto) {
    if (!punto) return;
    const id = Number(punto.medicion_id || 0);
    if (!isFinite(id) || id <= 0) return;
    if (!filasPorId.has(id)) {
      filasPorId.set(id, { id: id, codigo_historia: punto.codigo_historia || '' });
    }
    abrirDetalleMedicion(id);
  }

  function restablecerAnchoGraficoAnalisis() {
    const scroll = document.getElementById('serAnalisisChartScroll');
    const inner = document.getElementById('serAnalisisChartInner');
    if (inner) {
      inner.style.width = '100%';
      inner.style.minWidth = '100%';
    }
    if (scroll) scroll.scrollLeft = 0;
    const yFijo = document.getElementById('serAnalisisYFijo');
    if (yFijo) {
      yFijo.hidden = true;
      yFijo.innerHTML = '';
    }
    const refFijas = document.getElementById('serAnalisisRefFijas');
    if (refFijas) {
      refFijas.hidden = true;
      refFijas.innerHTML = '';
    }
  }

  function indicesDatasetLogicoAnalisis(chart, indiceLogico) {
    const salida = [];
    if (!chart || !chart.data || !Array.isArray(chart.data.datasets)) return salida;
    chart.data.datasets.forEach(function (dataset, indice) {
      if (Number(dataset._serDatasetLogico) === Number(indiceLogico)) {
        salida.push(indice);
      }
    });
    return salida;
  }

  function actualizarLeyendaHtmlAnalisis(chart) {
    const contenedor = document.getElementById('serAnalisisLeyenda');
    if (!contenedor) return;
    contenedor.querySelectorAll('[data-dataset-index]').forEach(function (boton) {
      const logico = Number(boton.dataset.datasetIndex);
      const indices = chart ? indicesDatasetLogicoAnalisis(chart, logico) : [];
      const visible = chart && indices.length
        ? indices.some(function (indice) { return chart.isDatasetVisible(indice); })
        : true;
      boton.classList.toggle('is-off', !visible);
      boton.setAttribute('aria-pressed', visible ? 'true' : 'false');
    });
  }

  function itemsReferenciaAnalisis(chart, metaGrafico) {
    const area = chart.chartArea;
    const y = chart.scales && chart.scales.y;
    const resultado = [];
    if (!area || !y) return resultado;
    (metaGrafico.lineasReferencia || []).forEach(function (linea) {
      const valor = Number(linea.valor);
      if (linea.valor == null || !isFinite(valor)) return;
      if (!chart.isDatasetVisible(linea.datasetIndex)) return;
      const py = y.getPixelForValue(valor);
      if (!isFinite(py)) return;
      resultado.push({
        datasetIndex: linea.datasetIndex,
        etiqueta: linea.etiqueta,
        color: linea.color,
        valor: valor,
        texto: linea.etiqueta + ': ' + numeroODash(valor, 1),
        y: py,
        textoColor: colorTextoContraste(linea.color)
      });
    });
    // Las etiquetas derechas se dibujan exactamente a la altura Y de su línea.
    return resultado;
  }

  function dibujarPildoraReferencia(ctx, x, y, item, esMovil, esExportacion) {
    const fuente = esExportacion ? 11.5 : (esMovil ? 8 : 9.5);
    const alto = esExportacion ? 19 : (esMovil ? 13 : 16);
    ctx.save();
    ctx.font = '800 ' + fuente + 'px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
    const anchoTexto = ctx.measureText(item.texto).width;
    const ancho = esExportacion
      ? Math.max(30, anchoTexto + 12)
      : Math.min(110, Math.max(24, anchoTexto + 8));
    const top = y - alto / 2;
    const padTexto = esExportacion ? 6 : 4;
    ctx.fillStyle = item.color;
    ctx.beginPath();
    if (typeof ctx.roundRect === 'function') {
      ctx.roundRect(x, top, ancho, alto, esExportacion ? 5 : 4);
    } else {
      ctx.rect(x, top, ancho, alto);
    }
    ctx.fill();
    ctx.fillStyle = item.textoColor;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(item.texto, x + padTexto, y + 0.5, ancho - padTexto * 2);
    ctx.restore();
  }

  function actualizarOverlaysAnalisis(chart, metaGrafico) {
    if (metaGrafico && metaGrafico.exportacion) return;
    const yFijo = document.getElementById('serAnalisisYFijo');
    if (yFijo) {
      if (!metaGrafico.scrollActivo) {
        yFijo.hidden = true;
        yFijo.innerHTML = '';
      } else {
        const y = chart.scales && chart.scales.y;
        const ticks = y && Array.isArray(y.ticks) ? y.ticks : [];
        let html = '<span class="ser-analisis-y-titulo">MediaG (PG)</span>';
        ticks.forEach(function (tick) {
          const valor = Number(tick.value);
          if (!isFinite(valor)) return;
          const py = y.getPixelForValue(valor);
          if (!isFinite(py) || py < y.top - 1 || py > y.bottom + 1) return;
          html += '<span class="ser-analisis-y-tick" style="top:' + py.toFixed(1) + 'px">' +
            escaparHtml(formatMiles(valor)) + '</span>';
        });
        yFijo.innerHTML = html;
        yFijo.hidden = false;
      }
    }
    const refFijas = document.getElementById('serAnalisisRefFijas');
    if (refFijas) {
      if (!metaGrafico.scrollActivo) {
        refFijas.hidden = true;
        refFijas.innerHTML = '';
      } else {
        const items = itemsReferenciaAnalisis(chart, metaGrafico);
        refFijas.innerHTML = items.map(function (item) {
          return '<span class="ser-analisis-ref-fija" style="top:' + item.y.toFixed(1) +
            'px;background:' + escaparHtml(item.color) + ';color:' + escaparHtml(item.textoColor) +
            '">' + escaparHtml(item.texto) + '</span>';
        }).join('');
        refFijas.hidden = !items.length;
      }
    }
  }

  function crearPluginAnalisis(metaGrafico) {
    return {
      id: 'serAnalisisProduccion',
      beforeDatasetsDraw: function (chart) {
        const area = chart.chartArea;
        const x = chart.scales && chart.scales.x;
        if (!area || !x || !metaGrafico.segmentos || metaGrafico.segmentos.length < 2) return;
        const ctx = chart.ctx;
        ctx.save();
        metaGrafico.segmentos.forEach(function (segmento, indice) {
          if (indice % 2 !== 1) return;
          const izquierda = x.getPixelForValue(segmento.inicioIdx);
          const derecha = x.getPixelForValue(segmento.finIdx);
          if (!isFinite(izquierda) || !isFinite(derecha)) return;
          const extra = Math.max(2, (derecha - izquierda) * 0.02);
          ctx.fillStyle = metaGrafico.oscuro
            ? 'rgba(147, 197, 253, 0.032)'
            : 'rgba(37, 99, 235, 0.022)';
          ctx.fillRect(izquierda - extra, area.top, derecha - izquierda + extra * 2, area.height);
        });
        ctx.restore();
      },
      afterDatasetsDraw: function (chart) {
        const area = chart.chartArea;
        const y = chart.scales && chart.scales.y;
        if (!area || !y) return;
        const ctx = chart.ctx;
        ctx.save();
        (metaGrafico.lineasReferencia || []).forEach(function (linea) {
          const valor = Number(linea.valor);
          if (linea.valor == null || !isFinite(valor)) return;
          if (!chart.isDatasetVisible(linea.datasetIndex)) return;
          const py = y.getPixelForValue(valor);
          if (!isFinite(py)) return;
          const pyLinea = Math.min(Math.max(py, area.top + 0.5), area.bottom - 0.5);
          ctx.beginPath();
          ctx.strokeStyle = linea.color;
          ctx.lineWidth = metaGrafico.esMovil ? 1.5 : 2;
          ctx.setLineDash([]);
          ctx.moveTo(area.left, pyLinea);
          ctx.lineTo(area.right, pyLinea);
          ctx.stroke();
        });
        if (!metaGrafico.scrollActivo) {
          const items = itemsReferenciaAnalisis(chart, metaGrafico);
          const margenDerecho = 3;
          const xPill = area.right + margenDerecho;
          items.forEach(function (item) {
            dibujarPildoraReferencia(
              ctx, xPill, item.y,
              item,
              metaGrafico.esMovil,
              Boolean(metaGrafico.exportacion)
            );
          });
        }
        actualizarOverlaysAnalisis(chart, metaGrafico);
        ctx.restore();
      },
      afterDraw: function (chart) {
        const area = chart.chartArea;
        const x = chart.scales && chart.scales.x;
        if (!area || !x || !metaGrafico.segmentos || !metaGrafico.segmentos.length) return;
        const ctx = chart.ctx;
        const altoCanvas = (Number.isFinite(chart.height) && chart.height > 0)
          ? chart.height
          : ((chart.canvas && chart.canvas.clientHeight) || area.bottom);
        const fondoEje = (Number.isFinite(x.bottom) && x.bottom > area.bottom)
          ? x.bottom
          : area.bottom;
        ctx.save();
        if (metaGrafico.segmentos.length > 1) {
          ctx.strokeStyle = metaGrafico.oscuro
            ? 'rgba(184, 195, 207, 0.62)'
            : 'rgba(70, 80, 90, 0.58)';
          ctx.lineWidth = 1.2;
          ctx.setLineDash([3, 3]);
          for (let i = 1; i < metaGrafico.segmentos.length; i += 1) {
            const anterior = metaGrafico.segmentos[i - 1];
            const actual = metaGrafico.segmentos[i];
            const borde = (x.getPixelForValue(anterior.finIdx) +
              x.getPixelForValue(actual.inicioIdx)) / 2;
            if (!isFinite(borde)) continue;
            ctx.beginPath();
            ctx.moveTo(borde, area.top);
            ctx.lineTo(borde, altoCanvas - 1);
            ctx.stroke();
          }
          ctx.setLineDash([]);
        }
        const yCentro = fondoEje + (altoCanvas - fondoEje) / 2 + 1;
        const fuente1 = metaGrafico.exportacion
          ? (metaGrafico.fuenteLotes || fuenteEncabezadoExport((metaGrafico.categorias || []).length))
          : (metaGrafico.esMovil ? 8.5 : 10);
        const anchoCategoria = area.width / Math.max(1, (metaGrafico.categorias || []).length);
        metaGrafico.segmentos.forEach(function (segmento) {
          const pxInicio = x.getPixelForValue(segmento.inicioIdx);
          const pxFin = x.getPixelForValue(segmento.finIdx);
          if (!isFinite(pxInicio) || !isFinite(pxFin)) return;
          const ancho = Math.max(anchoCategoria, pxFin - pxInicio + anchoCategoria);
          if (ancho < 16) return;
          const centro = (pxInicio + pxFin) / 2;
          const maxAncho = Math.max(18, ancho - 5);
          const etiquetaEje = textoEtiquetaEjeAnalisis(segmento);
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillStyle = metaGrafico.colorTexto;
          ctx.font = '800 ' + fuente1 + 'px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
          ctx.fillText(etiquetaEje, centro, yCentro, maxAncho);
        });
        ctx.restore();
      }
    };
  }

  function renderizarGraficoAnalisis() {
    destruirGrafico('analisis');
    const data = estadoAnalisis.datos;
    const canvas = document.getElementById('serGraficoAnalisisEnfermedadLote');
    const vacio = document.getElementById('serAnalisisVacio');
    if (!data || !canvas || typeof Chart === 'undefined') return;
    const metaLotes = crearMapaMetaLotes(data);
    const seriesRaw = obtenerSeriesAnalisis(data);
    const nombresLotes = new Map();
    ((data && data.lotes) || []).forEach(function (lote) {
      nombresLotes.set(Number(lote.id), String(lote.nombre || ''));
    });
    const infoPorLote = new Map();
    ((data && data.lotes) || []).forEach(function (lote) {
      infoPorLote.set(Number(lote.id), lote);
    });
    seriesRaw.forEach(function (serie) {
      const id = Number(serie.lote_id);
      infoPorLote.set(id, Object.assign(
        {}, infoPorLote.get(id) || {}, serie,
        { nombre: String(serie.lote_nombre || (infoPorLote.get(id) || {}).nombre || '') }
      ));
    });
    const seriesOrdenadas = seriesRaw.slice().sort(function (a, b) {
      const idA = Number(a.lote_id);
      const idB = Number(b.lote_id);
      return compararInfoLotesCronologico(
        Object.assign({ id: idA }, infoPorLote.get(idA) || {}),
        Object.assign({ id: idB }, infoPorLote.get(idB) || {})
      );
    });
    const seriesInfo = seriesOrdenadas.map(function (serie, indice) {
      const loteId = Number(serie.lote_id);
      const nombre = String(serie.lote_nombre || nombresLotes.get(loteId) || loteId || '');
      const metaLote = Object.assign({}, metaLotes[String(loteId)] || {});
      if (!metaLote.variedad && serie.variedad) metaLote.variedad = String(serie.variedad);
      if (!metaLote.galpon && (serie.galpon || serie.sububicacion_galpon)) {
        metaLote.galpon = String(serie.galpon || serie.sububicacion_galpon);
      }
      if (!metaLote.marca_galpon && serie.marca_galpon) {
        metaLote.marca_galpon = String(serie.marca_galpon);
      }
      const puntos = (Array.isArray(serie.puntos) ? serie.puntos : [])
        .map(function (punto) {
          return Object.assign({}, punto, { semana: Number(punto.semana) });
        })
        .filter(function (punto) { return isFinite(punto.semana); })
        .sort(function (a, b) { return a.semana - b.semana; });
      const mapa = new Map();
      puntos.forEach(function (punto) {
        if (!mapa.has(punto.semana)) mapa.set(punto.semana, punto);
      });
      return {
        lote_id: loteId,
        lote_nombre: nombre,
        indice: indice,
        meta: metaLote,
        puntos: puntos,
        mapa: mapa
      };
    });
    const totalPuntos = seriesInfo.reduce(function (acumulado, serie) {
      return acumulado + serie.puntos.length;
    }, 0);
    const leyendaHtml = document.getElementById('serAnalisisLeyenda');
    const seleccionActual = data.seleccion_actual || {};
    const sinLotesSeleccionados = Array.isArray(seleccionActual.lote_ids) &&
      seleccionActual.lote_ids.length === 0;
    function mostrarVacioAnalisis(mensaje) {
      restablecerAnchoGraficoAnalisis();
      if (leyendaHtml) {
        leyendaHtml.hidden = false;
        actualizarLeyendaHtmlAnalisis(null);
      }
      if (vacio) {
        vacio.hidden = false;
        vacio.textContent = mensaje || (sinLotesSeleccionados
          ? 'Selecciona uno o varios lotes para visualizar la comparativa.'
          : 'No hay mediciones activas para la seleccion actual.');
      }
    }
    if (!seriesInfo.length || !totalPuntos) {
      mostrarVacioAnalisis();
      return;
    }
    if (leyendaHtml) leyendaHtml.hidden = false;

    const categorias = [];
    const segmentos = [];
    seriesInfo.forEach(function (serie, indiceLote) {
      const semanasLote = Array.from(serie.mapa.keys()).sort(function (a, b) { return a - b; });
      if (!semanasLote.length) return;
      const inicioIdx = categorias.length;
      semanasLote.forEach(function (semana) {
        const punto = serie.mapa.get(semana) || null;
        categorias.push({
          semana: semana,
          loteId: serie.lote_id,
          loteIdx: indiceLote,
          loteNombre: serie.lote_nombre,
          meta: serie.meta,
          punto: punto
        });
      });
      const finIdx = categorias.length - 1;
      segmentos.push({
        loteId: serie.lote_id,
        loteNombre: serie.lote_nombre,
        meta: serie.meta,
        indiceLote: indiceLote,
        inicioIdx: inicioIdx,
        finIdx: finIdx
      });
    });
    if (!categorias.length) {
      mostrarVacioAnalisis();
      return;
    }
    const scroll = document.getElementById('serAnalisisChartScroll');
    const inner = document.getElementById('serAnalisisChartInner');
    const wrap = document.getElementById('serAnalisisChartWrap');
    const disponible = (scroll && scroll.clientWidth) || (wrap && wrap.clientWidth) || 1000;
    const anchoMinSlot = 6;
    const anchoMinSegmento = 38;
    const anchoCategorias = categorias.length * anchoMinSlot;
    const anchoSegmentos = segmentos.length * anchoMinSegmento;
    const anchoNecesario = Math.max(anchoCategorias, anchoSegmentos);
    const scrollActivo = anchoNecesario > disponible + 1;
    const esMovil = window.innerWidth <= 680;
    estadoAnalisis.esMovil = esMovil;
    const yFijoEl = document.getElementById('serAnalisisYFijo');
    const refFijasEl = document.getElementById('serAnalisisRefFijas');
    if (yFijoEl) yFijoEl.hidden = !scrollActivo;
    if (refFijasEl) refFijasEl.hidden = !scrollActivo;
    if (scroll) scroll.scrollLeft = 0;
    if (inner) {
      if (scrollActivo) {
        inner.style.width = Math.round(Math.max(disponible, anchoNecesario)) + 'px';
        inner.style.minWidth = inner.style.width;
      } else {
        inner.style.width = '100%';
        inner.style.minWidth = '100%';
      }
    }
    if (vacio) vacio.hidden = true;
    const labels = categorias.map(function (cat) { return String(cat.semana); });
    const refs = data.referencias_historicas || {};
    const color = coloresTema();
    const oscuro = temaOscuro();
    const colorMax = '#DC2626';
    const colorProm = '#16A34A';
    const colorMin = '#D97706';
    const coloresFondo = [];
    const coloresBorde = [];
    const coloresHover = [];
    const metaBarra = [];
    categorias.forEach(function (cat) {
      const estilo = estiloSerieAnalisis(cat.loteIdx, seriesInfo.length, cat.loteId);
      coloresFondo.push(estilo.fondo);
      coloresBorde.push(estilo.borde);
      coloresHover.push(estilo.hover);
      metaBarra.push({
        loteId: cat.loteId,
        loteIndex: cat.loteIdx,
        loteNombre: cat.loteNombre,
        meta: cat.meta || {},
        galpon: cat.meta && cat.meta.galpon ? cat.meta.galpon : '',
        variedad: cat.meta && cat.meta.variedad ? cat.meta.variedad : '',
        marcaGalpon: cat.meta && cat.meta.marca_galpon ? cat.meta.marca_galpon : '',
        semana: cat.semana,
        punto: cat.punto
      });
    });
    const valores = categorias.map(function (cat) {
      return cat.punto && cat.punto.media_g != null ? Number(cat.punto.media_g) : null;
    });
    const metaPorDataset = [];
    metaPorDataset[0] = metaBarra;
    const datasets = [{
      type: 'bar',
      label: 'MediaG (PG)',
      data: valores,
      backgroundColor: coloresFondo,
      borderColor: coloresBorde,
      hoverBackgroundColor: coloresHover,
      borderWidth: 1,
      borderRadius: 2,
      maxBarThickness: 6,
      categoryPercentage: 0.9,
      barPercentage: 0.78,
      minBarLength: 2,
      order: 1,
      _serDatasetLogico: 0
    }];
    const datosMax = labels.map(function () {
      return refs.ref_max != null ? Number(refs.ref_max) : null;
    });
    const refPromedio = referenciaPromedioAnalisis(refs);
    const datosProm = labels.map(function () {
      return refPromedio != null ? Number(refPromedio) : null;
    });
    const datosMin = labels.map(function () {
      return refs.ref_min != null ? Number(refs.ref_min) : null;
    });
    const idxMax = datasets.length;
    datasets.push({
      type: 'line', label: 'Max', data: datosMax,
      borderColor: colorMax, backgroundColor: colorMax, borderWidth: 2,
      pointRadius: 0, pointHoverRadius: 0, pointHitRadius: 0,
      fill: false, tension: 0, spanGaps: true, order: 2, _serDatasetLogico: 1
    });
    const idxProm = datasets.length;
    datasets.push({
      type: 'line', label: 'Promedio MediaG', data: datosProm,
      borderColor: colorProm, backgroundColor: colorProm, borderWidth: 2,
      pointRadius: 0, pointHoverRadius: 0, pointHitRadius: 0,
      fill: false, tension: 0, spanGaps: true, order: 3, _serDatasetLogico: 2
    });
    const idxMin = datasets.length;
    datasets.push({
      type: 'line', label: 'Min', data: datosMin,
      borderColor: colorMin, backgroundColor: colorMin, borderWidth: 2,
      pointRadius: 0, pointHoverRadius: 0, pointHitRadius: 0,
      fill: false, tension: 0, spanGaps: true, order: 4, _serDatasetLogico: 3
    });
    const lineasReferencia = [
      { datasetIndex: idxMax, etiqueta: 'Max', valor: refs.ref_max, color: colorMax },
      { datasetIndex: idxProm, etiqueta: 'Prom', valor: refPromedio, color: colorProm },
      { datasetIndex: idxMin, etiqueta: 'Min', valor: refs.ref_min, color: colorMin }
    ];
    const seleccion = data.seleccion_actual || {};
    const enfermedadTexto = [seleccion.enfermedad_codigo, seleccion.enfermedad_nombre]
      .filter(Boolean).join(' \u00b7 ');
    const paddingBottom = esMovil ? 22 : 24;
    let maxAnchoEtiquetaReferencia = 0;
    try {
      const medidor = document.createElement('canvas').getContext('2d');
      if (medidor) {
        medidor.font = '800 ' + (esMovil ? 8 : 9.5) +
          'px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
        lineasReferencia.forEach(function (linea) {
          if (linea.valor == null || !isFinite(Number(linea.valor))) return;
          const texto = linea.etiqueta + ': ' + numeroODash(linea.valor, 1);
          maxAnchoEtiquetaReferencia = Math.max(
            maxAnchoEtiquetaReferencia,
            medidor.measureText(texto).width
          );
        });
      }
    } catch (error) { /* medicion no disponible */ }
    const paddingRight = scrollActivo
      ? 12
      : Math.max(
        esMovil ? 78 : 96,
        Math.ceil(maxAnchoEtiquetaReferencia) + (esMovil ? 18 : 20)
      );
    const metaGrafico = {
      scrollActivo: scrollActivo,
      esMovil: esMovil,
      categorias: categorias,
      segmentos: segmentos,
      lineasReferencia: lineasReferencia,
      colorTexto: color.text,
      colorSecundario: color.muted,
      oscuro: oscuro,
      anchoCategoria: scrollActivo ? anchoMinSlot : 0
    };
    estadoAnalisis.metaGrafico = metaGrafico;
    const valoresEscalaY = [];
    valores.forEach(function (valor) {
      if (valor != null && isFinite(Number(valor))) valoresEscalaY.push(Number(valor));
    });
    [refs.ref_max, refPromedio, refs.ref_min].forEach(function (valor) {
      if (valor != null && isFinite(Number(valor))) valoresEscalaY.push(Number(valor));
    });
    const maxInicialEscalaY = valoresEscalaY.reduce(function (mayor, valor) {
      return valor > mayor ? valor : mayor;
    }, 0);
    const techoInicialY = maxInicialEscalaY > 0 ? maxInicialEscalaY * 1.03 : 1;

    graficos.analisis = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: datasets
      },
      plugins: [crearPluginAnalisis(metaGrafico)],
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'nearest', intersect: true },
        layout: { padding: { top: 4, right: scrollActivo ? 8 : paddingRight, bottom: paddingBottom, left: 2 } },
        scales: {
          x: {
            position: 'bottom',
            offset: true,
            grid: { display: false, drawBorder: false },
            border: { display: true, color: color.grid },
            ticks: {
              display: true,
              color: color.text,
              font: { size: esMovil ? 8 : 9 },
              minRotation: 90,
              maxRotation: 90,
              padding: 2,
              autoSkip: false,
              maxTicksLimit: undefined,
              callback: function (valor, indice) {
                if (indice != null && indice >= 0 && indice < labels.length) {
                  return String(labels[indice]);
                }
                if (this && typeof this.getLabelForValue === 'function') {
                  return String(this.getLabelForValue(valor));
                }
                return String(valor);
              }
            },
            title: {
              display: true,
              text: 'Semana / edad',
              color: color.text,
              font: { size: 10, weight: '600' }
            }
          },
          y: {
            beginAtZero: true,
            max: techoInicialY,
            grid: { color: color.grid, drawBorder: false },
            ticks: {
              display: !scrollActivo,
              color: color.text,
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: {
              display: !scrollActivo,
              text: 'MediaG (PG)',
              color: color.text,
              font: { size: 10, weight: '600' }
            }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            enabled: false,
            filter: function (item) {
              const meta = metaPorDataset[item.datasetIndex];
              const info = meta ? meta[item.dataIndex] : null;
              return Boolean(info && info.punto && info.punto.media_g != null);
            },
            external: crearManejadorTooltipExterno('analisis', function (dataPoints) {
              const item = dataPoints && dataPoints.length ? dataPoints[0] : null;
              const meta = item ? metaPorDataset[item.datasetIndex] : null;
              const info = meta ? meta[item.dataIndex] : null;
              if (!info || !info.punto) return '';
              return construirHtmlTooltipMedicion(info.punto, info);
            })
          })
        },
        onClick: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          if (!activos || !activos.length) return;
          const activo = activos[0];
          const meta = metaPorDataset[activo.datasetIndex];
          const info = meta ? meta[activo.index] : null;
          if (info && info.punto) abrirDetalleAnalisis(info.punto);
        },
        onHover: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          const activo = activos.length ? activos[0] : null;
          const meta = activo ? metaPorDataset[activo.datasetIndex] : null;
          const info = meta ? meta[activo.index] : null;
          chart.canvas.style.cursor = info && info.punto ? 'pointer' : 'default';
        }
      }
    });
    canvas.setAttribute(
      'aria-label',
      'Grafico de MediaG por semana o edad con ' + seriesInfo.length +
      ' lote(s) y referencias historicas Min, Promedio MediaG y Max'
    );
    actualizarLeyendaHtmlAnalisis(graficos.analisis);
  }

  // --------------------------------------------------------------------------
  // Pestaña Serologías x Enfermedad (puntos conectados estilo Excel oscuro)
  // --------------------------------------------------------------------------
  const PALETA_XENF = {
    IBV: { linea: '#3B82F6', punto: '#2563EB', borde: '#60A5FA' },
    ILT: { linea: '#FFFFFF', punto: '#FFFFFF', borde: '#FFFFFF' },
    MG: { linea: '#FACC15', punto: '#FFFF00', borde: '#FACC15' },
    MS: { linea: '#22C55E', punto: '#00FFFF', borde: '#00B0F0' },
    NDV: { linea: '#FF2E2E', punto: '#FF0000', borde: '#FF2E2E' },
    AMPV: { linea: '#F472B6', punto: '#FF00FF', borde: '#F472B6' },
    IBD: { linea: '#FB923C', punto: '#F97316', borde: '#FB923C' }
  };
  const PALETA_XENF_EXTRA = [
    { linea: '#FB923C', punto: '#F97316', borde: '#FDBA74' },
    { linea: '#2DD4BF', punto: '#14B8A6', borde: '#5EEAD4' },
    { linea: '#A78BFA', punto: '#8B5CF6', borde: '#C4B5FD' },
    { linea: '#60A5FA', punto: '#3B82F6', borde: '#93C5FD' }
  ];

  function normalizarVistaSerologias(vista) {
    const valor = String(vista || '').trim().toLowerCase();
    if (valor === 'analisis') return 'analisis';
    if (valor === 'serologias-x-enfermedad' ||
        valor === 'serologias_x_enfermedad' ||
        valor === 'x-enfermedad') {
      return 'serologias-x-enfermedad';
    }
    return 'listado';
  }

  function paletaXEnfermedad(codigo, indice) {
    const clave = String(codigo || '').trim().toUpperCase();
    if (PALETA_XENF[clave]) return PALETA_XENF[clave];
    const pos = Number.isFinite(Number(indice)) ? Math.abs(Number(indice)) : 0;
    return PALETA_XENF_EXTRA[pos % PALETA_XENF_EXTRA.length];
  }

  const estadosXEnfermedad = [];
  const MAX_PANELES_XENFERMEDAD = 4;
  const LETRAS_PANEL_XENFERMEDAD = ['A', 'B', 'C', 'D'];
  const COLORES_PANEL_XENFERMEDAD = ['#97271C', '#1f4e79', '#2f6f4f', '#8a5a00'];
  let estadoXEnfermedadActivo = null;

  function panelRolXEnfermedad(estado, rol) {
    if (!estado || !estado.panelEl) return null;
    return estado.panelEl.querySelector('[data-role="' + rol + '"]');
  }

  function crearEstadoPanelXEnfermedad(panelEl, indice) {
    return {
      indice: indice,
      panelEl: panelEl,
      datos: null,
      cargando: false,
      token: 0,
      abort: null,
      enfermedadIds: [],
      loteIds: null,
      kitId: null,
      conectar: true,
      modoEnlace: 'lote',
      ocultas: new Set(),
      timerLotes: 0,
      chart: null
    };
  }

  function claveNaturalLote(texto) {
    return String(texto || '').trim().toUpperCase()
      .split(/(\d+)/)
      .filter(function (parte) { return parte !== ''; })
      .map(function (parte) {
        return /^\d+$/.test(parte)
          ? { tipo: 0, valor: parseInt(parte, 10) }
          : { tipo: 1, valor: parte };
      });
  }

  function compararLotesNatural(a, b) {
    const pa = claveNaturalLote(a);
    const pb = claveNaturalLote(b);
    const largo = Math.max(pa.length, pb.length);
    for (let i = 0; i < largo; i += 1) {
      if (!pa[i]) return -1;
      if (!pb[i]) return 1;
      if (pa[i].tipo !== pb[i].tipo) return pa[i].tipo - pb[i].tipo;
      if (pa[i].valor < pb[i].valor) return -1;
      if (pa[i].valor > pb[i].valor) return 1;
    }
    return String(a || '').localeCompare(String(b || ''), 'es', {
      numeric: true,
      sensitivity: 'base'
    });
  }

  function actualizarMetaTarjetaXEnfermedad(estado) {
    if (!estado || !estado.panelEl) return;
    const metaEl = panelRolXEnfermedad(estado, 'panel-meta');
    if (!metaEl) return;
    if (!estado.datos) {
      metaEl.textContent = estado.cargando ? ' · Cargando...' : '';
      return;
    }
    const seleccion = estado.datos.seleccion_actual || {};
    const mapaEnf = new Map();
    (estado.datos.enfermedades || []).forEach(function (enf) {
      mapaEnf.set(String(enf.id), String(enf.codigo || ''));
    });
    const codigos = (Array.isArray(estado.enfermedadIds) ? estado.enfermedadIds : [])
      .map(function (id) { return mapaEnf.get(String(id)); })
      .filter(Boolean);
    const enfTexto = codigos.length ? codigos.join('/') : 'Sin enfermedad';
    const nombresLotes = new Map((estado.datos.lotes || []).map(function (lote) {
      return [Number(lote.id), String(lote.nombre || '')];
    }));
    const infoLotes = new Map((estado.datos.lotes || []).map(function (lote) {
      return [Number(lote.id), lote];
    }));
    (estado.datos.seleccion_actual && Array.isArray(estado.datos.seleccion_actual.lotes_ordenados)
      ? estado.datos.seleccion_actual.lotes_ordenados : []
    ).forEach(function (lote) {
      infoLotes.set(Number(lote.id), Object.assign({}, infoLotes.get(Number(lote.id)) || {}, lote));
    });
    const idsLotes = ordenarIdsLotesCronologico(estado.loteIds, infoLotes);
    const nLotes = idsLotes.length;
    const lotesTexto = nLotes
      ? nLotes + ' lote' + (nLotes === 1 ? '' : 's') + ' (' +
        idsLotes.map(function (id) {
          return 'LOTE ' + (nombresLotes.get(Number(id)) || id);
        }).join(', ') + ')'
      : '0 lotes';
    const kitTexto = String(seleccion.kit_nombre || 'Todos los kits');
    metaEl.textContent = ' \u00b7 ' + enfTexto + ' \u00b7 ' + lotesTexto + ' \u00b7 ' + kitTexto;
    metaEl.title = metaEl.textContent;
  }

  function actualizarSelectorGraficosXEnfermedad(total) {
    const selector = document.getElementById('serXEnfGraficosSelector');
    const tabs = document.getElementById('serXEnfGraficoTabs');
    if (selector) selector.hidden = total < 2;
    if (!tabs) return;
    if (total < 2) {
      tabs.innerHTML = '';
      return;
    }
    tabs.innerHTML = estadosXEnfermedad.map(function (estado, indice) {
      const letra = LETRAS_PANEL_XENFERMEDAD[indice] || String(indice + 1);
      const activo = estado === estadoXEnfermedadActivo;
      return '<button type="button" class="ser-xenf-grafico-tab' +
        (activo ? ' is-active' : '') +
        '" data-grafico-index="' + escaparHtml(String(indice)) +
        '" aria-pressed="' + (activo ? 'true' : 'false') +
        '" aria-label="Gráfico ' + escaparHtml(letra) +
        '" title="Editar filtros de Gráfico ' + escaparHtml(letra) + '">' +
        escaparHtml(letra) + '</button>';
    }).join('');
  }

  function actualizarEncabezadosPanelesXEnfermedad() {
    const contenedor = document.getElementById('serXEnfPaneles');
    if (!contenedor) return;
    const total = estadosXEnfermedad.length;
    contenedor.classList.remove(
      'ser-xenf-paneles-1', 'ser-xenf-paneles-2', 'ser-xenf-paneles-3', 'ser-xenf-paneles-4'
    );
    contenedor.classList.add('ser-xenf-paneles-' + Math.max(1, Math.min(4, total)));
    contenedor.dataset.paneles = String(total);
    contenedor.dataset.graficos = String(total);
    const contador = document.getElementById('serXEnfPanelesCount');
    if (contador) contador.textContent = total === 1 ? '1 gráfico' : total + ' gráficos';
    const botonAgregar = document.getElementById('serXEnfAgregarPanel');
    if (botonAgregar) {
      botonAgregar.disabled = total >= MAX_PANELES_XENFERMEDAD;
      botonAgregar.textContent = total >= MAX_PANELES_XENFERMEDAD
        ? 'Dividir gráfico 4/4'
        : 'Dividir gráfico';
      botonAgregar.title = total >= MAX_PANELES_XENFERMEDAD
        ? 'Máximo 4 gráficos simultáneos'
        : 'Dividir gráfico';
    }
    estadosXEnfermedad.forEach(function (estado, indice) {
      estado.indice = indice;
      estado.panelEl.dataset.panel = String(indice);
      estado.panelEl.dataset.grafico = String(indice);
      estado.panelEl.style.setProperty(
        '--panel-color', COLORES_PANEL_XENFERMEDAD[indice] || '#97271C'
      );
      const letra = panelRolXEnfermedad(estado, 'panel-letra');
      const nombre = panelRolXEnfermedad(estado, 'panel-nombre');
      const letraPanel = LETRAS_PANEL_XENFERMEDAD[indice] || String(indice + 1);
      if (letra) letra.textContent = letraPanel;
      if (nombre) nombre.textContent = 'Gráfico ' + letraPanel;
      const cerrar = panelRolXEnfermedad(estado, 'cerrar-panel');
      if (cerrar) {
        cerrar.hidden = total <= 1;
        cerrar.textContent = '\u00d7';
        cerrar.title = 'Cerrar gráfico ' + letraPanel;
        cerrar.setAttribute('aria-label', 'Cerrar gráfico ' + letraPanel);
      }
      const activo = estado === estadoXEnfermedadActivo;
      estado.panelEl.classList.toggle('is-activo', activo);
      const editando = panelRolXEnfermedad(estado, 'panel-editando');
      if (editando) {
        editando.hidden = !activo;
        editando.textContent = activo ? letraPanel + ' \u00b7 Editando' : '';
      }
      actualizarMetaTarjetaXEnfermedad(estado);
    });
    actualizarSelectorGraficosXEnfermedad(total);
  }

  function construirUrlXEnfermedad(estado) {
    const params = new URLSearchParams();
    if (Array.isArray(estado.enfermedadIds)) {
      if (!estado.enfermedadIds.length) {
        params.append('enfermedad_ids', '');
      } else {
        estado.enfermedadIds.forEach(function (id) {
          params.append('enfermedad_ids', String(id));
        });
      }
    }
    if (Array.isArray(estado.loteIds)) {
      if (!estado.loteIds.length) {
        params.append('lote_ids', '');
      } else {
        estado.loteIds.forEach(function (id) {
          params.append('lote_ids', String(id));
        });
      }
    }
    if (estado.kitId != null) {
      params.set('kit_id', String(estado.kitId));
    }
    const consulta = params.toString();
    return urlXEnfermedad + (consulta ? '?' + consulta : '');
  }

  function destruirGraficoXEnfermedad(estado) {
    ocultarTooltipExterno('xenf');
    if (estado && estado.chart) {
      const chart = estado.chart;
      neutralizarChartDestruido(chart);
      if (graficos.xEnfermedad === chart) graficos.xEnfermedad = null;
      estado.chart = null;
    }
  }

  function cargarSerologiasXEnfermedad(estado) {
    if (!estado || !estado.panelEl) return;
    const token = ++estado.token;
    if (estado.abort) {
      try { estado.abort.abort(); } catch (error) { /* sin peticion previa */ }
    }
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    estado.abort = controlador;
    estado.cargando = true;
    actualizarMetaTarjetaXEnfermedad(estado);
    const vacio = panelRolXEnfermedad(estado, 'vacio');
    if (vacio && !estado.datos) {
      vacio.hidden = false;
      vacio.textContent = 'Cargando analisis...';
    }
    fetch(construirUrlXEnfermedad(estado), {
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      },
      credentials: 'same-origin',
      signal: controlador ? controlador.signal : undefined
    })
      .then(async function (respuesta) {
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo cargar el analisis.');
        }
        return data;
      })
      .then(function (data) {
        if (token !== estado.token) return;
        estado.cargando = false;
        estado.datos = data;
        const seleccion = data.seleccion_actual || {};
        estado.enfermedadIds = Array.isArray(seleccion.enfermedad_ids)
          ? seleccion.enfermedad_ids.map(Number).filter(function (id) { return isFinite(id) && id > 0; })
          : [];
        estado.loteIds = Array.isArray(seleccion.lote_ids)
          ? seleccion.lote_ids.map(Number).filter(function (id) { return isFinite(id) && id > 0; })
          : [];
        estado.kitId = seleccion.kit_id === 'sin_especificar'
          ? 'sin_especificar'
          : (seleccion.kit_id != null ? Number(seleccion.kit_id) : null);
        const vigentes = new Set(estado.enfermedadIds.map(String));
        estado.ocultas = new Set(
          Array.from(estado.ocultas).map(String).filter(function (id) {
            return vigentes.has(id);
          })
        );
        if (estado === estadoXEnfermedadActivo) {
          renderizarControlesXEnfermedad(estado);
        } else {
          actualizarMetaTarjetaXEnfermedad(estado);
        }
        renderizarGraficoXEnfermedad(estado);
        actualizarMetaTarjetaXEnfermedad(estado);
      })
      .catch(function (error) {
        if (error && error.name === 'AbortError') return;
        if (token !== estado.token) return;
        estado.cargando = false;
        destruirGraficoXEnfermedad(estado);
        if (vacio) {
          vacio.hidden = false;
          vacio.textContent = error && error.message
            ? error.message : 'No se pudo cargar el analisis.';
        }
        if (estado === estadoXEnfermedadActivo) {
          renderizarControlesCargandoXEnfermedad();
        }
      });
  }

  function programarCargaXEnfermedad(estado) {
    if (estado.timerLotes) window.clearTimeout(estado.timerLotes);
    estado.timerLotes = window.setTimeout(function () {
      estado.timerLotes = 0;
      cargarSerologiasXEnfermedad(estado);
    }, 140);
  }

  function leerLotesSeleccionadosXEnfermedad(estado) {
    const select = document.getElementById('serXEnfLotes');
    if (!select) return [];
    const salida = [];
    Array.from(select.options).forEach(function (opt) {
      if (!opt.selected || !opt.value) return;
      const id = Number(opt.value);
      if (isFinite(id) && id > 0 && salida.indexOf(id) === -1) salida.push(id);
    });
    return salida;
  }

  function sincronizarSelectLotesXEnfermedad(estado, ids) {
    const select = document.getElementById('serXEnfLotes');
    if (!select) return;
    const mapa = new Set((ids || []).map(String));
    Array.from(select.options).forEach(function (opt) {
      opt.selected = mapa.has(String(opt.value));
    });
    if (typeof select.lpRefrescar === 'function') {
      try { select.lpRefrescar(); } catch (error) { /* picker aun no listo */ }
    } else if (typeof window.refrescarLotePicker === 'function') {
      try { window.refrescarLotePicker(select); } catch (error) { /* picker aun no listo */ }
    }
  }

  function renderizarChipsLotesXEnfermedad(estado, data) {
    const info = data || estado.datos || {};
    const contenedor = document.getElementById('serXEnfLotesChips');
    const contador = document.getElementById('serXEnfLotesCount');
    const lotes = info.lotes || [];
    const nombres = new Map();
    const infoLotes = new Map();
    lotes.forEach(function (lote) {
      nombres.set(Number(lote.id), String(lote.nombre || ''));
      infoLotes.set(Number(lote.id), lote);
    });
    const disponibles = lotes.map(function (lote) { return Number(lote.id); })
      .filter(function (id) { return isFinite(id) && id > 0; });
    const ids = ordenarIdsLotesCronologico(estado.loteIds, infoLotes);
    const todosSeleccionados = disponibles.length > 1 &&
      ids.length === disponibles.length &&
      disponibles.every(function (id) { return ids.indexOf(id) !== -1; });
    if (contador) {
      contador.textContent = todosSeleccionados
        ? 'Todos los lotes (' + ids.length + ')'
        : (ids.length === 1 ? '1 lote' : ids.length + ' lotes');
      contador.title = ids.length
        ? ids.map(function (id) { return 'LOTE ' + (nombres.get(Number(id)) || id); }).join(', ')
        : '';
    }
    if (contenedor) {
      contenedor.innerHTML = ids.map(function (id) {
        const numero = Number(id);
        const nombre = nombres.get(numero) || String(numero);
        return '<span class="ser-xenf-chip" data-lote-id="' + escaparHtml(numero) + '">' +
          '<span class="ser-xenf-chip-texto">LOTE ' + escaparHtml(nombre) + '</span>' +
          '<button type="button" class="ser-xenf-chip-quitar" data-quitar-lote="' +
          escaparHtml(numero) + '" aria-label="Quitar LOTE ' + escaparHtml(nombre) +
          '" title="Quitar lote"><i class="bx bx-x" aria-hidden="true"></i></button>' +
          '</span>';
      }).join('');
    }
  }

  function renderizarBotonesXEnfermedad(estado, data) {
    const contenedor = document.getElementById('serXEnfEnfermedades');
    if (!contenedor) return;
    const enfermedades = ((data && data.enfermedades) || [])
      .slice().sort(compararEnfermedadesFiltro);
    const seleccion = new Set(
      (Array.isArray(estado.enfermedadIds)
        ? estado.enfermedadIds
        : ((data && data.seleccion_actual && data.seleccion_actual.enfermedad_ids) || [])
      ).map(String)
    );
    const todasActivas = enfermedades.length > 0 && enfermedades.every(function (enf) {
      return seleccion.has(String(enf.id));
    });
    const botones = [];
    botones.push(
      '<button type="button" class="ser-enf-btn' + (todasActivas ? ' is-active' : '') +
      '" data-enfermedad-id="" aria-pressed="' + (todasActivas ? 'true' : 'false') +
      '" title="Todas las enfermedades">Todas</button>'
    );
    enfermedades.forEach(function (enf) {
      const id = String(enf.id == null ? '' : enf.id);
      const activa = seleccion.has(id);
      const titulo = String(enf.codigo || '') + ' - ' + String(enf.nombre || '') +
        ' - ' + String(enf.conteo_mediciones || 0) + ' mediciones';
      botones.push(
        '<button type="button" class="ser-enf-btn' + (activa ? ' is-active' : '') +
        '" data-enfermedad-id="' + escaparHtml(id) + '" aria-pressed="' +
        (activa ? 'true' : 'false') + '" title="' + escaparHtml(titulo) + '">' +
        '<span class="ser-enf-codigo">' + escaparHtml(String(enf.codigo || '')) + '</span>' +
        '<span class="ser-enf-nombre">' + escaparHtml(String(enf.nombre || '')) + '</span>' +
        '</button>'
      );
    });
    contenedor.innerHTML = botones.join('');
  }

  function renderizarLeyendaXEnfermedad(estado, data) {
    const contenedor = panelRolXEnfermedad(estado, 'leyenda');
    if (!contenedor) return;
    const series = (data && data.series_enfermedades) || [];
    if (!series.length) {
      contenedor.innerHTML = '<span class="ser-xenf-leyenda-vacia">Sin enfermedades seleccionadas.</span>';
      return;
    }
    contenedor.innerHTML = series.map(function (serie, indice) {
      const id = Number(serie.enfermedad_id);
      const oculta = estado.ocultas.has(String(id));
      const estilo = paletaXEnfermedad(serie.codigo, indice);
      const etiqueta = String(serie.codigo || '') + ' - ' + String(serie.nombre || '');
      return '<button type="button" class="ser-xenf-leyenda-item' +
        (oculta ? ' is-off' : '') +
        '" data-enfermedad-id="' + escaparHtml(id) +
        '" data-codigo="' + escaparHtml(String(serie.codigo || '')) +
        '" aria-pressed="' + (oculta ? 'false' : 'true') +
        '" title="' + escaparHtml(etiqueta) + '">' +
        '<span class="ser-xenf-leyenda-linea" style="border-top-color:' +
          escaparHtml(estilo.linea) + '"></span>' +
        '<span class="ser-xenf-leyenda-dot" style="background-color:' +
          escaparHtml(estilo.punto) + ';border-color:' + escaparHtml(estilo.borde) +
        '"></span>' +
        '<span>' + escaparHtml(etiqueta) + '</span>' +
        '</button>';
    }).join('');
  }

  function actualizarControlesEnlaceXEnfermedad(estado) {
    if (!estado) return;
    const vista = document.getElementById('serVistaXEnfermedad');
    if (!vista) return;
    vista.querySelectorAll('.ser-xenf-modo [data-modo]').forEach(function (boton) {
      const activo = String(boton.dataset.modo || '') === estado.modoEnlace;
      boton.classList.toggle('is-active', activo);
      boton.setAttribute('aria-pressed', activo ? 'true' : 'false');
    });
    const conectar = document.getElementById('serXEnfConectar');
    if (conectar) conectar.checked = Boolean(estado.conectar);
  }

  function renderizarControlesCargandoXEnfermedad() {
    const contEnf = document.getElementById('serXEnfEnfermedades');
    if (contEnf) contEnf.innerHTML = '';
    const selectLotes = document.getElementById('serXEnfLotes');
    if (selectLotes) {
      while (selectLotes.firstChild) selectLotes.removeChild(selectLotes.firstChild);
      if (typeof selectLotes.lpRefrescar === 'function') {
        try { selectLotes.lpRefrescar(); } catch (error) { /* picker aun no listo */ }
      } else if (typeof window.refrescarLotePicker === 'function') {
        try { window.refrescarLotePicker(selectLotes); } catch (error) { /* picker aun no listo */ }
      }
    }
    const kitSelect = document.getElementById('serXEnfKit');
    if (kitSelect) {
      kitSelect.innerHTML = '<option value="">Cargando...</option>';
      kitSelect.disabled = true;
    }
    const contador = document.getElementById('serXEnfLotesCount');
    if (contador) {
      contador.textContent = '0 lotes';
      contador.title = '';
    }
    const chips = document.getElementById('serXEnfLotesChips');
    if (chips) chips.innerHTML = '';
    if (estadoXEnfermedadActivo) {
      actualizarControlesEnlaceXEnfermedad(estadoXEnfermedadActivo);
    }
  }

  function renderizarControlesXEnfermedad(estado) {
    const data = estado.datos;
    if (!data) {
      renderizarControlesCargandoXEnfermedad();
      return;
    }
    const seleccion = data.seleccion_actual || {};
    renderizarBotonesXEnfermedad(estado, data);
    const kitSelect = document.getElementById('serXEnfKit');
    if (kitSelect) {
      const kits = data.kits || [];
      let html = '<option value="">Todos los kits</option>';
      kits.forEach(function (kit) {
        html += '<option value="' + escaparHtml(kit.id) + '">' +
          escaparHtml(kit.nombre) + ' (' + escaparHtml(String(kit.conteo_mediciones)) + ')</option>';
      });
      kitSelect.innerHTML = html;
      kitSelect.disabled = kits.length === 0;
      kitSelect.value = estado.kitId != null ? String(estado.kitId) : '';
    }
    const selectLotes = document.getElementById('serXEnfLotes');
    if (selectLotes) {
      const lotes = data.lotes || [];
      const seleccionados = new Set((Array.isArray(estado.loteIds)
        ? estado.loteIds : (seleccion.lote_ids || [])).map(String));
      const fragmento = document.createDocumentFragment();
      lotes.forEach(function (lote) {
        const opt = document.createElement('option');
        opt.value = String(lote.id);
        opt.textContent = 'LOTE ' + String(lote.nombre || '');
        opt.dataset.etiqueta = String(lote.nombre || '');
        opt.dataset.estado = String(lote.estado || 'ACTIVO');
        opt.dataset.prefijo = String(lote.prefijo || 'Otros');
        opt.dataset.fecha = String(lote.fecha_base || '');
        opt.dataset.variedad = String(lote.variedad || '');
        if (seleccionados.has(String(lote.id))) opt.selected = true;
        fragmento.appendChild(opt);
      });
      selectLotes.innerHTML = '';
      selectLotes.appendChild(fragmento);
      if (typeof selectLotes.lpRefrescar === 'function') {
        try { selectLotes.lpRefrescar(); } catch (error) { /* picker aun no listo */ }
      } else if (typeof window.refrescarLotePicker === 'function') {
        try { window.refrescarLotePicker(selectLotes); } catch (error) { /* picker aun no listo */ }
      }
    }
    renderizarChipsLotesXEnfermedad(estado, data);
    renderizarLeyendaXEnfermedad(estado, data);
    actualizarControlesEnlaceXEnfermedad(estado);
    actualizarMetaTarjetaXEnfermedad(estado);
  }

  function redimensionarGraficosXEnfermedad() {
    window.requestAnimationFrame(function () {
      estadosXEnfermedad.forEach(function (estado) {
        if (!estado.chart || !estado.chart.canvas || !estado.chart.ctx) return;
        try {
          ajustarAnchoGraficoXEnfermedad(estado);
          estado.chart.resize();
        } catch (error) { /* grafico no montado */ }
      });
    });
  }

  function seleccionarGraficoXEnfermedad(estado) {
    if (!estado || estadosXEnfermedad.indexOf(estado) === -1) return;
    estadoXEnfermedadActivo = estado;
    actualizarEncabezadosPanelesXEnfermedad();
    if (estado.datos) {
      renderizarControlesXEnfermedad(estado);
    } else {
      renderizarControlesCargandoXEnfermedad();
      if (!estado.cargando) cargarSerologiasXEnfermedad(estado);
    }
  }

  function ajustarAnchoGraficoXEnfermedad(estado) {
    const scroll = panelRolXEnfermedad(estado, 'chart-scroll');
    const inner = panelRolXEnfermedad(estado, 'chart-inner');
    if (inner) {
      inner.style.width = '100%';
      inner.style.minWidth = '100%';
    }
    if (scroll) scroll.scrollLeft = 0;
  }

  function abrirDetallePuntoXEnfermedad(punto) {
    if (!punto) return;
    const id = Number(punto.medicion_id || 0);
    if (!isFinite(id) || id <= 0) return;
    if (!filasPorId.has(id)) {
      filasPorId.set(id, { id: id, codigo_historia: punto.codigo_historia || '' });
    }
    abrirDetalleMedicion(id);
  }

  function crearPluginXEnfermedad(metaGrafico) {
    return {
      id: 'serXEnfermedadLotes',
      beforeDatasetsDraw: function (chart) {
        const area = chart.chartArea;
        const x = chart.scales && chart.scales.x;
        if (!area || !x || metaGrafico.segmentos.length < 2) return;
        const ctx = chart.ctx;
        ctx.save();
        const esExportacion = Boolean(metaGrafico.exportLight);
        metaGrafico.segmentos.forEach(function (segmento, indice) {
          if (indice % 2 !== 1) return;
          const izquierda = x.getPixelForValue(segmento.inicioIdx);
          const derecha = x.getPixelForValue(segmento.finIdx);
          if (!isFinite(izquierda) || !isFinite(derecha)) return;
          ctx.fillStyle = esExportacion
            ? 'rgba(15,23,42,0.035)'
            : 'rgba(255,255,255,0.035)';
          ctx.fillRect(izquierda - 4, area.top, derecha - izquierda + 8, area.height);
        });
        ctx.restore();
      },
      afterDraw: function (chart) {
        const area = chart.chartArea;
        const x = chart.scales && chart.scales.x;
        if (!area || !x || !metaGrafico.segmentos.length) return;
        const ctx = chart.ctx;
        const altoCanvas = (Number.isFinite(chart.height) && chart.height > 0)
          ? chart.height
          : ((chart.canvas && chart.canvas.clientHeight) || area.bottom);
        const fondoEje = (Number.isFinite(x.bottom) && x.bottom > area.bottom)
          ? x.bottom : area.bottom;
        ctx.save();
        const esExportacion = Boolean(metaGrafico.exportLight);
        if (metaGrafico.segmentos.length > 1) {
          ctx.strokeStyle = esExportacion
            ? 'rgba(55,65,81,0.28)'
            : 'rgba(255,255,255,0.28)';
          ctx.lineWidth = 1;
          ctx.setLineDash([3, 3]);
          for (let i = 1; i < metaGrafico.segmentos.length; i += 1) {
            const anterior = metaGrafico.segmentos[i - 1];
            const actual = metaGrafico.segmentos[i];
            const borde = (x.getPixelForValue(anterior.finIdx) +
              x.getPixelForValue(actual.inicioIdx)) / 2;
            if (!isFinite(borde)) continue;
            ctx.beginPath();
            ctx.moveTo(borde, area.top);
            ctx.lineTo(borde, altoCanvas - 1);
            ctx.stroke();
          }
          ctx.setLineDash([]);
        }
        const yCentro = fondoEje + (altoCanvas - fondoEje) / 2 + 1;
        const anchoCategoria = area.width / Math.max(1, metaGrafico.totalCategorias || 1);
        metaGrafico.segmentos.forEach(function (segmento) {
          const pxInicio = x.getPixelForValue(segmento.inicioIdx);
          const pxFin = x.getPixelForValue(segmento.finIdx);
          if (!isFinite(pxInicio) || !isFinite(pxFin)) return;
          const ancho = Math.max(anchoCategoria, pxFin - pxInicio + anchoCategoria);
          if (ancho < 16) return;
          const centro = (pxInicio + pxFin) / 2;
          const maxAncho = Math.max(18, ancho - 5);
          const metaTexto = textoMetaCompacto(segmento.meta);
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillStyle = esExportacion ? '#1f2937' : '#F3F4F6';
          ctx.font = '800 ' + (esExportacion
            ? (metaGrafico.fuenteLotes || fuenteEncabezadoExport(metaGrafico.totalCategorias || 0))
            : (metaGrafico.esMovil ? 8.5 : 10)) +
            'px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
          ctx.fillText(
            String(segmento.loteNombre || ''),
            centro,
            metaTexto ? (yCentro - 5) : yCentro,
            maxAncho
          );
          if (metaTexto) {
            ctx.font = '600 ' + (esExportacion
              ? (metaGrafico.fuenteMeta || 10.5)
              : (metaGrafico.esMovil ? 7.5 : 9)) +
              'px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
            ctx.fillStyle = esExportacion ? '#4b5563' : '#CBD5E1';
            ctx.fillText(metaTexto, centro, yCentro + 6, maxAncho);
          }
        });
        ctx.restore();
      }
    };
  }

  function renderizarGraficoXEnfermedad(estado) {
    destruirGraficoXEnfermedad(estado);
    const data = estado.datos;
    const canvas = panelRolXEnfermedad(estado, 'canvas');
    const vacio = panelRolXEnfermedad(estado, 'vacio');
    if (!data || !canvas || typeof Chart === 'undefined') return;
    renderizarLeyendaXEnfermedad(estado, data);
    actualizarMetaTarjetaXEnfermedad(estado);
    const seleccion = data.seleccion_actual || {};
    const lotesOrdenados = (Array.isArray(seleccion.lotes_ordenados)
      ? seleccion.lotes_ordenados : []).slice().sort(function (a, b) {
      return compararInfoLotesCronologico(a, b);
    });
    const series = Array.isArray(data.series_enfermedades)
      ? data.series_enfermedades : [];
    const metaLotes = crearMapaMetaLotes(data);
    const mapasSeries = series.map(function (serie) {
      const mapa = new Map();
      (serie.por_lote || []).forEach(function (punto) {
        const loteId = Number(punto.lote_id);
        const semana = Number(punto.semana);
        if (!isFinite(loteId) || !isFinite(semana)) return;
        mapa.set(loteId + '|' + semana, punto);
      });
      return mapa;
    });
    const categorias = [];
    const segmentos = [];
    lotesOrdenados.forEach(function (lote, loteIdx) {
      const loteId = Number(lote.id);
      const meta = Object.assign({}, metaLotes[String(loteId)] || {});
      if (!meta.variedad && lote.variedad) meta.variedad = lote.variedad;
      if (!meta.marca_galpon && lote.marca_galpon) meta.marca_galpon = lote.marca_galpon;
      if (!meta.galpon && (lote.galpon || lote.sububicacion_galpon)) {
        meta.galpon = lote.galpon || lote.sububicacion_galpon;
      }
      const semanasSet = new Set();
      series.forEach(function (serie) {
        (serie.por_lote || []).forEach(function (punto) {
          if (Number(punto.lote_id) !== loteId) return;
          const semana = Number(punto.semana);
          if (isFinite(semana)) semanasSet.add(semana);
        });
      });
      const semanas = Array.from(semanasSet).sort(function (a, b) { return a - b; });
      if (!semanas.length) return;
      const inicioIdx = categorias.length;
      semanas.forEach(function (semana) {
        categorias.push({
          semana: semana,
          loteId: loteId,
          loteIdx: loteIdx,
          loteNombre: String(lote.nombre || ''),
          meta: meta
        });
      });
      segmentos.push({
        loteId: loteId,
        loteNombre: String(lote.nombre || ''),
        meta: meta,
        loteIdx: loteIdx,
        inicioIdx: inicioIdx,
        finIdx: categorias.length - 1
      });
    });
    const totalPuntos = series.reduce(function (acumulado, serie) {
      return acumulado + (serie.por_lote || []).filter(function (p) {
        return p.media_g != null;
      }).length;
    }, 0);
    if (!lotesOrdenados.length || !series.length || !categorias.length || !totalPuntos) {
      ajustarAnchoGraficoXEnfermedad(estado);
      if (vacio) {
        vacio.hidden = false;
        vacio.textContent = !series.length
          ? 'Selecciona una o más enfermedades para visualizar la comparativa'
          : (!lotesOrdenados.length
            ? 'Selecciona uno o varios lotes para visualizar la comparativa.'
            : 'No hay mediciones activas para la selección actual.');
      }
      return;
    }
    if (vacio) vacio.hidden = true;
    ajustarAnchoGraficoXEnfermedad(estado);
    const etiquetas = categorias.map(function (cat) { return String(cat.semana); });
    const metaPuntos = [];
    const datasets = [];
    const agruparPorLote = estado.conectar && estado.modoEnlace !== 'continuo';

    function agregarDataset(serie, indiceEnf, loteFiltro) {
      const estilo = paletaXEnfermedad(serie.codigo, indiceEnf);
      const loteIdFiltro = loteFiltro ? Number(loteFiltro.id) : null;
      const meta = categorias.map(function (cat) {
        const pertenece = !loteFiltro || Number(cat.loteId) === loteIdFiltro;
        const punto = pertenece
          ? (mapasSeries[indiceEnf].get(cat.loteId + '|' + cat.semana) || null)
          : null;
        return {
          loteIdx: cat.loteIdx,
          loteId: cat.loteId,
          loteNombre: cat.loteNombre,
          meta: cat.meta,
          semana: cat.semana,
          punto: punto,
          enfermedad: serie
        };
      });
      const valores = meta.map(function (item) {
        return item.punto && item.punto.media_g != null
          ? Number(item.punto.media_g) : null;
      });
      if (!valores.some(function (valor) { return valor != null; })) return;
      const datasetIndex = datasets.length;
      metaPuntos[datasetIndex] = meta;
      const dataset = {
        label: String(serie.codigo || '') + ' - ' + String(serie.nombre || '') +
          (loteFiltro ? ' \u00b7 LOTE ' + String(loteFiltro.nombre || '') : ''),
        enfermedadId: Number(serie.enfermedad_id),
        codigo: String(serie.codigo || ''),
        loteId: loteFiltro ? loteIdFiltro : null,
        loteNombre: loteFiltro ? String(loteFiltro.nombre || '') : '',
        data: valores,
        borderColor: estilo.linea,
        backgroundColor: estilo.punto,
        pointBackgroundColor: estilo.punto,
        pointBorderColor: estilo.borde,
        pointBorderWidth: 1.5,
        pointHoverBorderWidth: 2,
        pointRadius: 4.5,
        pointHoverRadius: 6.5,
        pointHitRadius: 12,
        pointStyle: 'circle',
        borderWidth: 2,
        tension: 0,
        spanGaps: Boolean(estado.conectar),
        showLine: Boolean(estado.conectar),
        fill: false,
        hidden: estado.ocultas.has(String(serie.enfermedad_id))
      };
      if (estado.conectar) {
        dataset.segment = {
          borderColor: function () { return estilo.linea; }
        };
      }
      datasets.push(dataset);
    }

    series.forEach(function (serie, indiceEnf) {
      if (agruparPorLote) {
        segmentos.forEach(function (segmento) {
          const lote = lotesOrdenados.find(function (l) {
            return Number(l.id) === Number(segmento.loteId);
          });
          agregarDataset(serie, indiceEnf, lote || { id: segmento.loteId, nombre: segmento.loteNombre });
        });
      } else {
        agregarDataset(serie, indiceEnf, null);
      }
    });

    const esMovil = window.innerWidth <= 680;
    const hayMetaLinea = segmentos.some(function (s) { return textoMetaCompacto(s.meta); });
    const metaGrafico = {
      segmentos: segmentos,
      categorias: categorias,
      esMovil: esMovil,
      exportLight: false,
      anchoCategoria: 12,
      totalCategorias: categorias.length
    };
    estado.metaGrafico = metaGrafico;

    estado.chart = new Chart(canvas, {
      type: 'line',
      data: {
        labels: etiquetas,
        datasets: datasets
      },
      plugins: [crearPluginXEnfermedad(metaGrafico)],
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        resizeDelay: 120,
        interaction: { mode: 'nearest', intersect: true },
        layout: {
          padding: {
            top: 14,
            right: 12,
            bottom: hayMetaLinea ? (esMovil ? 58 : 62) : (esMovil ? 46 : 50),
            left: 6
          }
        },
        scales: {
          x: {
            position: 'bottom',
            offset: true,
            grid: { display: false, drawBorder: false },
            border: { display: true, color: 'rgba(255,255,255,0.22)' },
            ticks: {
              display: true,
              color: '#E5E7EB',
              font: { size: esMovil ? 8 : 9 },
              minRotation: 90,
              maxRotation: 90,
              padding: 2,
              autoSkip: false,
              maxTicksLimit: undefined,
              callback: function (valor, indice) {
                if (indice != null && indice >= 0 && indice < etiquetas.length) {
                  return String(etiquetas[indice]);
                }
                if (this && typeof this.getLabelForValue === 'function') {
                  return String(this.getLabelForValue(valor));
                }
                return String(valor);
              }
            },
            title: {
              display: true,
              text: 'Semana / edad',
              color: '#E5E7EB',
              font: { size: 10, weight: '600' }
            }
          },
          y: {
            type: 'linear',
            beginAtZero: true,
            grid: { color: 'rgba(255,255,255,0.14)', drawBorder: false },
            border: { display: false },
            ticks: {
              color: '#E5E7EB',
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: {
              display: true,
              text: 'MediaG (PG)',
              color: '#E5E7EB',
              font: { size: 10, weight: '600' }
            }
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            enabled: false,
            backgroundColor: '#111827',
            titleColor: '#FFFFFF',
            bodyColor: '#E5E7EB',
            borderColor: 'rgba(255,255,255,0.18)',
            borderWidth: 1,
            padding: 10,
            cornerRadius: 6,
            displayColors: true,
            filter: function (item) {
              const meta = metaPuntos[item.datasetIndex] &&
                metaPuntos[item.datasetIndex][item.dataIndex];
              return Boolean(meta && meta.punto);
            },
            external: crearManejadorTooltipExterno('xenf', function (dataPoints) {
              const item = dataPoints && dataPoints.length ? dataPoints[0] : null;
              const meta = item && metaPuntos[item.datasetIndex]
                ? metaPuntos[item.datasetIndex][item.dataIndex] : null;
              if (!meta || !meta.punto) return '';
              return construirHtmlTooltipMedicion(meta.punto, meta);
            })
          }
        },
        onClick: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          if (!activos || !activos.length) return;
          const activo = activos[0];
          const meta = metaPuntos[activo.datasetIndex] &&
            metaPuntos[activo.datasetIndex][activo.index];
          if (meta && meta.punto) abrirDetallePuntoXEnfermedad(meta.punto);
        },
        onHover: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          const sobre = activos.length > 0 &&
            Boolean(metaPuntos[activos[0].datasetIndex] &&
              metaPuntos[activos[0].datasetIndex][activos[0].index] &&
              metaPuntos[activos[0].datasetIndex][activos[0].index].punto);
          chart.canvas.style.cursor = sobre ? 'pointer' : 'default';
        }
      }
    });
    graficos.xEnfermedad = estadoXEnfermedadActivo && estadoXEnfermedadActivo.chart
      ? estadoXEnfermedadActivo.chart : estado.chart;
    canvas.setAttribute(
      'aria-label',
      'Grafico de puntos conectados de serologias por enfermedad y lote; eje X solo con semanas o edades con mediciones reales'
    );
  }

  function sincronizarVisibilidadXEnfermedad(estado) {
    if (!estado || !estado.chart) return;
    estado.chart.data.datasets.forEach(function (dataset, indice) {
      const oculta = estado.ocultas.has(String(dataset.enfermedadId));
      try { estado.chart.setDatasetVisibility(indice, !oculta); } catch (error) { /* dataset */ }
    });
    try { estado.chart.update('none'); } catch (error) { /* chart */ }
    renderizarLeyendaXEnfermedad(estado, estado.datos);
  }

  function enlazarEventosPanelXEnfermedad(estado) {
    const panel = estado.panelEl;
    if (!panel) return;
    const cerrar = panelRolXEnfermedad(estado, 'cerrar-panel');
    if (cerrar) {
      cerrar.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        cerrarPanelXEnfermedad(estado);
      });
    }
    const leyenda = panelRolXEnfermedad(estado, 'leyenda');
    if (leyenda) {
      leyenda.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-enfermedad-id]');
        if (!boton) return;
        const id = String(boton.dataset.enfermedadId || '');
        if (!id) return;
        if (estado.ocultas.has(id)) estado.ocultas.delete(id);
        else estado.ocultas.add(id);
        sincronizarVisibilidadXEnfermedad(estado);
      });
    }
    panel.addEventListener('click', function (evento) {
      if (evento.target.closest && evento.target.closest('[data-role="cerrar-panel"]')) return;
      if (estadoXEnfermedadActivo !== estado) seleccionarGraficoXEnfermedad(estado);
    });
  }

  function iniciarControlesXEnfermedad() {
    const tabs = document.getElementById('serXEnfGraficoTabs');
    if (tabs) {
      tabs.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-grafico-index]');
        if (!boton) return;
        evento.preventDefault();
        const indice = Number(boton.dataset.graficoIndex);
        if (!isFinite(indice)) return;
        const estado = estadosXEnfermedad[indice];
        if (estado) seleccionarGraficoXEnfermedad(estado);
      });
    }
    const contEnfermedades = document.getElementById('serXEnfEnfermedades');
    if (contEnfermedades) {
      contEnfermedades.addEventListener('click', function (evento) {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        const boton = evento.target.closest('[data-enfermedad-id]');
        if (!boton) return;
        evento.preventDefault();
        const textoId = boton.dataset.enfermedadId;
        const enfermedades = (estado.datos && estado.datos.enfermedades) || [];
        if (textoId === '') {
          estado.enfermedadIds = enfermedades.map(function (enf) { return Number(enf.id); })
            .filter(function (id) { return isFinite(id) && id > 0; });
        } else {
          const id = Number(textoId);
          if (!id) return;
          const actuales = new Set((estado.enfermedadIds || []).map(String));
          if (actuales.has(String(id))) actuales.delete(String(id));
          else actuales.add(String(id));
          estado.enfermedadIds = Array.from(actuales).map(Number)
            .filter(function (n) { return isFinite(n) && n > 0; });
        }
        renderizarBotonesXEnfermedad(estado, estado.datos || {});
        actualizarMetaTarjetaXEnfermedad(estado);
        cargarSerologiasXEnfermedad(estado);
      });
    }
    const selectLotes = document.getElementById('serXEnfLotes');
    if (selectLotes) {
      selectLotes.addEventListener('change', function () {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        estado.loteIds = leerLotesSeleccionadosXEnfermedad(estado);
        renderizarChipsLotesXEnfermedad(estado, estado.datos || {});
        actualizarMetaTarjetaXEnfermedad(estado);
        programarCargaXEnfermedad(estado);
      });
    }
    const chips = document.getElementById('serXEnfLotesChips');
    if (chips) {
      chips.addEventListener('click', function (evento) {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        const boton = evento.target.closest('[data-quitar-lote]');
        if (!boton) return;
        const id = Number(boton.dataset.quitarLote);
        if (!id) return;
        estado.loteIds = (estado.loteIds || []).filter(function (actual) {
          return Number(actual) !== id;
        });
        sincronizarSelectLotesXEnfermedad(estado, estado.loteIds);
        renderizarChipsLotesXEnfermedad(estado, estado.datos || {});
        actualizarMetaTarjetaXEnfermedad(estado);
        cargarSerologiasXEnfermedad(estado);
      });
    }
    const kitSelect = document.getElementById('serXEnfKit');
    if (kitSelect) {
      kitSelect.addEventListener('change', function () {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        const valor = kitSelect.value;
        estado.kitId = valor === 'sin_especificar'
          ? 'sin_especificar' : (valor ? Number(valor) : null);
        cargarSerologiasXEnfermedad(estado);
      });
    }
    const conectar = document.getElementById('serXEnfConectar');
    if (conectar) {
      conectar.addEventListener('change', function () {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        estado.conectar = Boolean(conectar.checked);
        renderizarGraficoXEnfermedad(estado);
      });
    }
    document.querySelectorAll('#serVistaXEnfermedad .ser-xenf-modo [data-modo]').forEach(function (boton) {
      boton.addEventListener('click', function () {
        const estado = estadoXEnfermedadActivo;
        if (!estado) return;
        estado.modoEnlace = boton.dataset.modo === 'continuo' ? 'continuo' : 'lote';
        actualizarControlesEnlaceXEnfermedad(estado);
        renderizarGraficoXEnfermedad(estado);
      });
    });
  }

  function cerrarPanelXEnfermedad(estado) {
    if (!estado || estadosXEnfermedad.length <= 1) return;
    const eraActivo = estadoXEnfermedadActivo === estado;
    estado.token += 1;
    if (estado.timerLotes) {
      window.clearTimeout(estado.timerLotes);
      estado.timerLotes = 0;
    }
    if (estado.abort) {
      try { estado.abort.abort(); } catch (error) { /* sin peticion */ }
      estado.abort = null;
    }
    destruirGraficoXEnfermedad(estado);
    const indice = estadosXEnfermedad.indexOf(estado);
    if (indice >= 0) estadosXEnfermedad.splice(indice, 1);
    if (estado.panelEl && estado.panelEl.parentNode) {
      estado.panelEl.parentNode.removeChild(estado.panelEl);
    }
    if (eraActivo) {
      const siguienteIndice = Math.min(indice, estadosXEnfermedad.length - 1);
      estadoXEnfermedadActivo = estadosXEnfermedad[Math.max(0, siguienteIndice)] || null;
    }
    if (!estadoXEnfermedadActivo && estadosXEnfermedad.length) {
      estadoXEnfermedadActivo = estadosXEnfermedad[0];
    }
    actualizarEncabezadosPanelesXEnfermedad();
    if (estadoXEnfermedadActivo) {
      if (estadoXEnfermedadActivo.datos) {
        renderizarControlesXEnfermedad(estadoXEnfermedadActivo);
      } else {
        renderizarControlesCargandoXEnfermedad();
        if (!estadoXEnfermedadActivo.cargando) cargarSerologiasXEnfermedad(estadoXEnfermedadActivo);
      }
    }
    redimensionarGraficosXEnfermedad();
  }

  function agregarPanelXEnfermedad() {
    if (estadosXEnfermedad.length >= MAX_PANELES_XENFERMEDAD) return;
    const contenedor = document.getElementById('serXEnfPaneles');
    const base = contenedor ? contenedor.querySelector('.ser-xenf-panel') : null;
    if (!contenedor || !base) return;
    const clon = base.cloneNode(true);
    clon.classList.remove('is-activo');
    clon.removeAttribute('id');
    clon.querySelectorAll('[id]').forEach(function (el) { el.removeAttribute('id'); });
    clon.querySelectorAll('[for]').forEach(function (el) { el.removeAttribute('for'); });
    clon.querySelectorAll('[aria-labelledby]').forEach(function (el) {
      el.removeAttribute('aria-labelledby');
    });
    const canvasViejo = clon.querySelector('[data-role="canvas"]');
    if (canvasViejo) {
      const canvasNuevo = document.createElement('canvas');
      canvasNuevo.setAttribute('data-role', 'canvas');
      canvasNuevo.setAttribute('role', 'img');
      canvasNuevo.setAttribute(
        'aria-label',
        canvasViejo.getAttribute('aria-label') || 'Grafico de puntos conectados de serologias'
      );
      canvasViejo.parentNode.replaceChild(canvasNuevo, canvasViejo);
    }
    ['leyenda', 'panel-meta', 'panel-editando'].forEach(function (rol) {
      const el = clon.querySelector('[data-role="' + rol + '"]');
      if (!el) return;
      el.innerHTML = '';
      if (rol === 'panel-meta' || rol === 'panel-editando') el.textContent = '';
    });
    const vacio = clon.querySelector('[data-role="vacio"]');
    if (vacio) {
      vacio.hidden = true;
      vacio.textContent = 'No hay mediciones activas para la seleccion actual.';
    }
    const cerrar = clon.querySelector('[data-role="cerrar-panel"]');
    if (cerrar) {
      cerrar.hidden = true;
      cerrar.textContent = '\u00d7';
    }
    contenedor.appendChild(clon);
    const estado = crearEstadoPanelXEnfermedad(clon, estadosXEnfermedad.length);
    estadosXEnfermedad.push(estado);
    enlazarEventosPanelXEnfermedad(estado);
    seleccionarGraficoXEnfermedad(estado);
    redimensionarGraficosXEnfermedad();
  }

  function iniciarSerologiasXEnfermedad() {
    const contenedor = document.getElementById('serXEnfPaneles');
    if (!contenedor) return;
    const panelInicial = contenedor.querySelector('.ser-xenf-panel');
    if (!panelInicial) return;
    estadosXEnfermedad.length = 0;
    estadoXEnfermedadActivo = null;
    const estadoInicial = crearEstadoPanelXEnfermedad(panelInicial, 0);
    estadosXEnfermedad.push(estadoInicial);
    estadoXEnfermedadActivo = estadoInicial;
    enlazarEventosPanelXEnfermedad(estadoInicial);
    actualizarEncabezadosPanelesXEnfermedad();
    iniciarControlesXEnfermedad();
    const btnAgregar = document.getElementById('serXEnfAgregarPanel');
    if (btnAgregar) {
      btnAgregar.addEventListener('click', agregarPanelXEnfermedad);
    }
    let timerResizeX = 0;
    window.addEventListener('resize', function () {
      if (estadoAnalisis.vistaActual !== 'serologias-x-enfermedad') return;
      if (timerResizeX) window.clearTimeout(timerResizeX);
      timerResizeX = window.setTimeout(function () {
        timerResizeX = 0;
        estadosXEnfermedad.forEach(function (estado) {
          if (!estado.datos) return;
          if (!estado.chart || !estado.chart.canvas || !estado.chart.ctx) {
            renderizarGraficoXEnfermedad(estado);
            return;
          }
          try {
            ajustarAnchoGraficoXEnfermedad(estado);
            estado.chart.resize();
          } catch (error) {
            renderizarGraficoXEnfermedad(estado);
          }
        });
      }, 120);
    });
  }

  function asegurarResumenListado() {
    if (resumenListadoListo) return;
    resumenListadoListo = true;
    renderizarResumen();
    crearGraficosLaterales();
  }

  function actualizarControlesVista() {
    const esListado = estadoAnalisis.vistaActual === 'listado';
    const dropdown = document.getElementById('serExportarDropdown');
    const btnPdfVista = document.getElementById('serBtnExportarPdfVista');
    const btnNueva = document.getElementById('serBtnNuevaMedicion');
    if (dropdown) dropdown.hidden = !esListado;
    if (btnPdfVista) btnPdfVista.hidden = esListado;
    if (btnNueva) btnNueva.hidden = !esListado;
  }

  function actualizarUrlVista(vista) {
    try {
      const url = new URL(window.location.href);
      if (vista === 'analisis' || vista === 'serologias-x-enfermedad') {
        url.searchParams.set('vista', vista);
      } else {
        url.searchParams.delete('vista');
      }
      if (url.href !== window.location.href) {
        window.history.pushState({ vista: vista }, '', url.href);
      }
    } catch (error) {
      /* Sin History API: la vista sigue funcionando en memoria. */
    }
  }

  function mostrarVistaSerologias(vista, actualizarUrl) {
    const vistaNormalizada = normalizarVistaSerologias(vista);
    const esAnalisis = vistaNormalizada === 'analisis';
    const esXEnfermedad = vistaNormalizada === 'serologias-x-enfermedad';
    estadoAnalisis.vistaActual = vistaNormalizada;
    actualizarControlesVista();
    if (vistaNormalizada === 'listado') {
      if (pagina.dataset.listadoDiferido === '1' &&
          typeof inicializarOpcionesDiferidas === 'function') {
        inicializarOpcionesDiferidas();
      }
      asegurarResumenListado();
    }
    const panelListado = document.getElementById('serVistaListado');
    const panelAnalisis = document.getElementById('serVistaAnalisis');
    const panelXEnfermedad = document.getElementById('serVistaXEnfermedad');
    if (panelListado) panelListado.hidden = vistaNormalizada !== 'listado';
    if (panelAnalisis) panelAnalisis.hidden = !esAnalisis;
    if (panelXEnfermedad) panelXEnfermedad.hidden = !esXEnfermedad;
    document.querySelectorAll('.ser-tab-vista').forEach(function (boton) {
      const activo = boton.dataset.vista === estadoAnalisis.vistaActual;
      boton.classList.toggle('is-active', activo);
      boton.setAttribute('aria-selected', activo ? 'true' : 'false');
    });
    if (actualizarUrl) actualizarUrlVista(estadoAnalisis.vistaActual);
    if (esAnalisis) {
      if (!estadoAnalisis.datos && !estadoAnalisis.cargando) cargarAnalisis();
      else if (estadoAnalisis.datos) window.setTimeout(renderizarGraficoAnalisis, 30);
    } else if (esXEnfermedad) {
      estadosXEnfermedad.forEach(function (estado) {
        if (!estado.datos && !estado.cargando) {
          cargarSerologiasXEnfermedad(estado);
        } else if (estado.datos) {
          window.setTimeout(function () {
            if (!estado.chart) {
              renderizarGraficoXEnfermedad(estado);
              return;
            }
            try {
              ajustarAnchoGraficoXEnfermedad(estado);
              estado.chart.resize();
            } catch (error) {
              renderizarGraficoXEnfermedad(estado);
            }
          }, 30);
        }
      });
    } else {
      window.requestAnimationFrame(function () {
        window.dispatchEvent(new Event('resize'));
        document.querySelectorAll('#serVistaListado canvas').forEach(function (canvas) {
          const chart = window.Chart && Chart.getChart(canvas);
          if (chart) {
            try { chart.resize(); } catch (error) { /* canvas oculto */ }
          }
        });
      });
    }
  }

  function iniciarAnalisis() {
    const panelAnalisis = document.getElementById('serVistaAnalisis');
    if (!panelAnalisis) return;
    document.querySelectorAll('.ser-tab-vista').forEach(function (boton) {
      boton.addEventListener('click', function () {
        mostrarVistaSerologias(boton.dataset.vista || 'listado', true);
      });
    });
    const contenedorEnf = document.getElementById('serAnalisisEnfermedades');
    if (contenedorEnf) {
      contenedorEnf.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-id-enfermedad]');
        if (!boton) return;
        const idTexto = boton.dataset.idEnfermedad;
        const id = idTexto ? Number(idTexto) : null;
        if (!idTexto || !id) return;
        if (id === estadoAnalisis.enfermedadId) return;
        const mantenerTodos = estanTodosLosLotesSeleccionadosAnalisis(estadoAnalisis.datos);
        estadoAnalisis.enfermedadId = id;
        estadoAnalisis.loteIds = [];
        estadoAnalisis.lotesExplicitos = false;
        estadoAnalisis.kitId = null;
        estadoAnalisis.reseleccionarTodos = mantenerTodos;
        cargarAnalisis();
      });
    }
    const kitSelect = document.getElementById('serAnalisisKit');
    if (kitSelect) {
      kitSelect.addEventListener('change', function () {
        const valor = kitSelect.value;
        const mantenerTodos = estanTodosLosLotesSeleccionadosAnalisis(estadoAnalisis.datos);
        estadoAnalisis.kitId = valor === 'sin_especificar'
          ? 'sin_especificar' : (valor ? Number(valor) : null);
        estadoAnalisis.loteIds = [];
        estadoAnalisis.lotesExplicitos = false;
        estadoAnalisis.reseleccionarTodos = mantenerTodos;
        cargarAnalisis();
      });
    }
    const loteSelect = document.getElementById('serAnalisisLotes');
    if (loteSelect) {
      loteSelect.addEventListener('change', function () {
        const anteriores = idsLotesSeleccionadosAnalisis();
        const ids = leerLotesSeleccionadosSelect();
        const igual = ids.length === anteriores.length &&
          ids.every(function (id, indice) { return id === anteriores[indice]; });
        if (igual) return;
        estadoAnalisis.loteIds = ids;
        estadoAnalisis.lotesExplicitos = true;
        estadoAnalisis.reseleccionarTodos = false;
        cargarAnalisis();
      });
    }
    const programarCargaSemanaAnalisis = function () {
      if (timerSemanaAnalisis) window.clearTimeout(timerSemanaAnalisis);
      timerSemanaAnalisis = window.setTimeout(function () {
        timerSemanaAnalisis = 0;
        normalizarSemanaAnalisis();
        cargarAnalisis();
      }, 160);
    };
    ['serAnalisisSemanaDesde', 'serAnalisisSemanaHasta'].forEach(function (id) {
      const input = document.getElementById(id);
      if (!input) return;
      input.addEventListener('change', programarCargaSemanaAnalisis);
      input.addEventListener('keydown', function (evento) {
        if (evento.key !== 'Enter') return;
        evento.preventDefault();
        if (timerSemanaAnalisis) window.clearTimeout(timerSemanaAnalisis);
        normalizarSemanaAnalisis();
        cargarAnalisis();
      });
    });
    const chipsLotes = document.getElementById('serAnalisisLotesChips');
    if (chipsLotes) {
      chipsLotes.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-quitar-lote]');
        if (!boton) return;
        const id = Number(boton.dataset.quitarLote);
        if (!id) return;
        const ids = idsLotesSeleccionadosAnalisis().filter(function (actual) {
          return actual !== id;
        });
        estadoAnalisis.reseleccionarTodos = false;
        estadoAnalisis.lotesExplicitos = true;
        aplicarSeleccionLotesAnalisis(ids);
        cargarAnalisis();
      });
    }
    const leyendaHtml = document.getElementById('serAnalisisLeyenda');
    if (leyendaHtml) {
      leyendaHtml.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-dataset-index]');
        if (!boton || !graficos.analisis) return;
        const indice = Number(boton.dataset.datasetIndex);
        if (!isFinite(indice)) return;
        const indices = indicesDatasetLogicoAnalisis(graficos.analisis, indice);
        if (!indices.length) return;
        const visible = indices.some(function (idx) {
          return graficos.analisis.isDatasetVisible(idx);
        });
        indices.forEach(function (idx) {
          graficos.analisis.setDatasetVisibility(idx, !visible);
        });
        if (graficos.analisis.options && graficos.analisis.options.scales &&
            graficos.analisis.options.scales.y) {
          graficos.analisis.options.scales.y.max = techoEscalaAnalisis(graficos.analisis);
        }
        graficos.analisis.update('none');
        actualizarLeyendaHtmlAnalisis(graficos.analisis);
      });
    }
    window.addEventListener('popstate', function () {
      const vista = normalizarVistaSerologias(
        new URLSearchParams(window.location.search).get('vista')
      );
      mostrarVistaSerologias(vista, false);
    });
    window.addEventListener('resize', function () {
      if (!graficos.analisis) return;
      if (estadoAnalisis.vistaActual !== 'analisis') return;
      window.clearTimeout(temporizadorResizeAnalisis);
      temporizadorResizeAnalisis = window.setTimeout(function () {
        const chart = graficos.analisis;
        if (!chart) return;
        const modoMovil = window.innerWidth <= 680;
        if (estadoAnalisis.esMovil !== modoMovil || !chart.canvas || !chart.ctx ||
            chart.canvas.getClientRects().length === 0) {
          renderizarGraficoAnalisis();
          return;
        }
        try { chart.resize(); } catch (error) { renderizarGraficoAnalisis(); }
      }, 100);
    });
    const vistaParametro = new URLSearchParams(window.location.search).get('vista');
    const vistaInicial = normalizarVistaSerologias(
      vistaParametro || pagina.dataset.vistaInicial || 'listado'
    );
    mostrarVistaSerologias(vistaInicial, false);
  }

  function iniciarTema() {
    if (typeof MutationObserver === 'undefined') return;
    const observador = new MutationObserver(function () {
      renderizarResumen();
      crearGraficosLaterales();
      if (estadoAnalisis.datos) renderizarGraficoAnalisis();
      if (estadoAnalisis.vistaActual === 'serologias-x-enfermedad') {
        estadosXEnfermedad.forEach(function (estado) {
          if (estado.datos) renderizarGraficoXEnfermedad(estado);
        });
      }
      if (estadoDetalle && modalMedicionEl && modalMedicionEl.classList.contains('show')) {
        crearGraficoDetalle(estadoDetalle);
      }
      if (estadoBloque && modalBloqueEl && modalBloqueEl.classList.contains('show')) {
        crearGraficosBloque(estadoBloque);
      }
    });
    observador.observe(document.documentElement, { attributes: true, attributeFilter: ['data-bs-theme'] });
  }

  function columnasVisiblesExportacion() {
    const tabla = document.getElementById('serTablaUnificada');
    if (!tabla) return [];
    return Array.from(tabla.querySelectorAll('thead tr:first-child th[data-col]'))
      .filter(function (th) { return window.getComputedStyle(th).display !== 'none'; })
      .map(function (th) { return th.dataset.col; });
  }

  function construirUrlExportacion(enlace) {
    const base = (enlace.getAttribute('href') || '').split('?')[0];
    const params = new URLSearchParams();
    const form = document.getElementById('serFormFiltros');
    if (form) {
      const datos = new FormData(form);
      datos.forEach(function (valor, clave) {
        if (clave === 'modo') return;
        const texto = String(valor == null ? '' : valor).trim();
        if (texto !== '') params.append(clave, texto);
      });
    } else {
      new URLSearchParams(window.location.search).forEach(function (valor, clave) {
        if (clave === 'vista' || clave === 'modo') return;
        const texto = String(valor == null ? '' : valor).trim();
        if (texto !== '') params.append(clave, texto);
      });
    }
    if (!params.has('orden')) params.set('orden', 'desc');
    const actuales = new URLSearchParams(window.location.search);
    if (actuales.get('incluir_anuladas') && !params.has('incluir_anuladas')) {
      params.set('incluir_anuladas', actuales.get('incluir_anuladas'));
    }
    const columnas = columnasVisiblesExportacion();
    if (columnas.length) params.set('columnas', columnas.join(','));
    return base + '?' + params.toString();
  }

  const COLORES_IMPRESION_GRAFICO = {
    text: '#374151',
    muted: '#6b7280',
    grid: 'rgba(70, 80, 90, 0.16)',
    border: 'rgba(70, 80, 90, 0.28)'
  };

  function colorImpresionXEnfermedad(valor) {
    const texto = String(valor || '').trim();
    const clave = texto.toUpperCase();
    const mapa = {
      '#FFFFFF': '#97271C',
      '#FFF': '#97271C',
      'WHITE': '#97271C',
      '#FACC15': '#A16207',
      '#FFFF00': '#EAB308',
      '#00FFFF': '#0E7490',
      '#00B0F0': '#0369A1'
    };
    return mapa[clave] || texto;
  }

  function pluginFondoImpresion() {
    return {
      id: 'serFondoImpresion',
      beforeDraw: function (chart) {
        const ctx = chart && chart.ctx;
        if (!ctx) return;
        ctx.save();
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height);
        ctx.restore();
      }
    };
  }

  function crearCanvasImpresion(ancho, alto) {
    const contenedor = document.createElement('div');
    contenedor.style.cssText =
      'position:fixed;left:-100000px;top:0;width:' + ancho + 'px;height:' + alto +
      'px;overflow:hidden;background:#ffffff;pointer-events:none;z-index:-1;';
    const canvas = document.createElement('canvas');
    canvas.width = ancho;
    canvas.height = alto;
    canvas.style.width = ancho + 'px';
    canvas.style.height = alto + 'px';
    canvas.style.background = '#ffffff';
    contenedor.appendChild(canvas);
    document.body.appendChild(contenedor);
    return { contenedor: contenedor, canvas: canvas };
  }

  const EXPORT_ANCHO_LOGICO = 1680;
  const EXPORT_ALTO_LOGICO = 660;
  const EXPORT_DPR = 2;
  const EXPORT_JPEG_CALIDAD = 0.91;
  const EXPORT_MAX_CATEGORIAS = 68;
  const EXPORT_MAX_LOTES_ANALISIS = 15;
  const EXPORT_MAX_CATEGORIAS_XENF = 62;
  const EXPORT_MAX_LOTES_XENF = 12;
  const EXPORT_MAX_CATEGORIAS_CONTINUO = 78;

  function fuenteEncabezadoExport(cantidadCategorias) {
    const n = Number(cantidadCategorias) || 0;
    if (n > 52) return 10.5;
    if (n > 36) return 11.5;
    return 12;
  }

  function fuenteTicksExport(cantidadCategorias) {
    const n = Number(cantidadCategorias) || 0;
    if (n > 55) return 10.5;
    if (n > 38) return 11;
    return 12;
  }

  function recortarDatasetsImpresion(original, desde, hasta, totalOriginal) {
    return (original.data.datasets || []).map(function (dataset, indice) {
      let visible = true;
      try { visible = original.isDatasetVisible(indice); } catch (error) { visible = true; }
      const copia = Object.assign({}, dataset, {
        data: Array.isArray(dataset.data) ? dataset.data.slice(desde, hasta + 1) : [],
        hidden: !visible
      });
      ['backgroundColor', 'borderColor', 'hoverBackgroundColor', 'hoverBorderColor',
       'pointBackgroundColor', 'pointBorderColor'].forEach(function (campo) {
        if (Array.isArray(dataset[campo]) && dataset[campo].length === totalOriginal) {
          copia[campo] = dataset[campo].slice(desde, hasta + 1);
        }
      });
      return copia;
    });
  }

  function dividirRangoSecuencial(totalCats, maxCats) {
    const bloques = [];
    if (!totalCats) return bloques;
    const cantidad = Math.max(1, Math.ceil(totalCats / Math.max(1, maxCats)));
    const base = Math.floor(totalCats / cantidad);
    const resto = totalCats % cantidad;
    let desde = 0;
    for (let indice = 0; indice < cantidad; indice += 1) {
      const ancho = base + (indice < resto ? 1 : 0);
      bloques.push({
        desde: desde,
        hasta: desde + ancho - 1,
        lotes: [],
        parcial: true
      });
      desde += ancho;
    }
    return bloques;
  }

  function construirBloquesPorLotes(totalCats, segmentos, maxCats, maxLotes) {
    if (!totalCats) return [];
    const listaRaw = (segmentos || []).map(function (seg) {
      if (!seg || !isFinite(Number(seg.inicioIdx)) || !isFinite(Number(seg.finIdx))) return null;
      const inicio = Math.max(0, Math.min(totalCats - 1, Number(seg.inicioIdx)));
      const fin = Math.max(0, Math.min(totalCats - 1, Number(seg.finIdx)));
      if (fin < inicio) return null;
      return Object.assign({}, seg, { inicioIdx: inicio, finIdx: fin });
    }).filter(Boolean);
    if (!listaRaw.length) return dividirRangoSecuencial(totalCats, maxCats);

    // Los lotes se mantienen completos salvo que un solo lote exceda el tope.
    const listaSegs = [];
    listaRaw.forEach(function (seg) {
      const cats = seg.finIdx - seg.inicioIdx + 1;
      if (cats <= maxCats) {
        listaSegs.push(Object.assign({}, seg, { parcial: false }));
        return;
      }
      const partes = Math.ceil(cats / maxCats);
      const tamBase = Math.floor(cats / partes);
      const resto = cats % partes;
      let cursor = seg.inicioIdx;
      for (let p = 0; p < partes; p += 1) {
        const tam = tamBase + (p < resto ? 1 : 0);
        listaSegs.push(Object.assign({}, seg, {
          inicioIdx: cursor,
          finIdx: cursor + tam - 1,
          parcial: true
        }));
        cursor += tam;
      }
    });

    const n = listaSegs.length;
    const pref = [0];
    listaSegs.forEach(function (seg) {
      pref.push(pref[pref.length - 1] + (seg.finIdx - seg.inicioIdx + 1));
    });
    const totalSegCats = pref[n];
    const totalReal = Math.max(totalCats, totalSegCats);
    const cantidadBloques = Math.max(
      1,
      Math.ceil(totalReal / maxCats),
      Math.ceil(n / maxLotes)
    );
    if (cantidadBloques === 1) {
      return [{
        desde: 0,
        hasta: Math.min(totalCats - 1, totalSegCats - 1),
        lotes: listaSegs.map(function (seg) { return Object.assign({}, seg); }),
        parcial: listaSegs.some(function (seg) { return Boolean(seg.parcial); })
      }];
    }

    const objetivoCats = totalReal / cantidadBloques;
    const objetivoLotes = n / cantidadBloques;
    const bloques = [];
    let idx = 0;
    for (let b = 0; b < cantidadBloques && idx < n; b += 1) {
      const bloquesRestantes = cantidadBloques - b - 1;
      let mejorFin = null;
      let mejorPuntaje = Infinity;
      const maxFin = Math.min(n, idx + maxLotes);
      for (let fin = idx + 1; fin <= maxFin; fin += 1) {
        const cats = pref[fin] - pref[idx];
        if (cats > maxCats) break;
        const lotesTomados = fin - idx;
        const restLotes = n - fin;
        const restCats = totalSegCats - pref[fin];
        if (bloquesRestantes > 0) {
          if (restLotes < bloquesRestantes) break;
          if (restLotes > bloquesRestantes * maxLotes) continue;
          if (restCats > bloquesRestantes * maxCats) continue;
        } else if (fin !== n) {
          continue;
        }
        const puntaje = Math.abs(cats - objetivoCats) +
          Math.abs(lotesTomados - objetivoLotes) * 2;
        if (puntaje < mejorPuntaje) {
          mejorPuntaje = puntaje;
          mejorFin = fin;
        }
      }
      if (mejorFin === null) mejorFin = Math.min(n, idx + 1);
      const lotes = listaSegs.slice(idx, mejorFin).map(function (seg) {
        return Object.assign({}, seg);
      });
      const desde = lotes[0].inicioIdx;
      const hasta = lotes[lotes.length - 1].finIdx;
      bloques.push({
        desde: Math.max(0, Math.min(totalCats - 1, desde)),
        hasta: Math.max(0, Math.min(totalCats - 1, hasta)),
        lotes: lotes,
        parcial: lotes.some(function (seg) { return Boolean(seg.parcial); })
      });
      idx = mejorFin;
    }
    return bloques;
  }

  function construirBloquesContinuos(totalCats, segmentos, maxCats) {
    if (!totalCats) return [];
    return dividirRangoSecuencial(totalCats, maxCats).map(function (rango) {
      const lotes = [];
      (segmentos || []).forEach(function (seg) {
        if (!seg || !isFinite(Number(seg.inicioIdx)) || !isFinite(Number(seg.finIdx))) return;
        const inicio = Math.max(Number(seg.inicioIdx), rango.desde);
        const fin = Math.min(Number(seg.finIdx), rango.hasta);
        if (fin >= inicio) {
          lotes.push(Object.assign({}, seg, { inicioIdx: inicio, finIdx: fin }));
        }
      });
      return {
        desde: rango.desde,
        hasta: rango.hasta,
        lotes: lotes,
        parcial: true
      };
    });
  }

  function categoriasBaseExportacion(metaOriginal, labels) {
    if (metaOriginal && Array.isArray(metaOriginal.categorias)) return metaOriginal.categorias;
    const salida = [];
    const segs = (metaOriginal && metaOriginal.segmentos) || [];
    (labels || []).forEach(function (label, indice) {
      const seg = segs.find(function (s) {
        return Number(s.inicioIdx) <= indice && indice <= Number(s.finIdx);
      }) || null;
      salida.push({
        semana: Number(label),
        loteId: seg ? seg.loteId : null,
        loteNombre: seg ? (seg.loteNombre || seg.nombre || '') : '',
        meta: seg ? (seg.meta || {}) : {}
      });
    });
    return salida;
  }

  function semanasBloque(bloque, categorias, labels) {
    let minimo = null;
    let maximo = null;
    for (let indice = bloque.desde; indice <= bloque.hasta; indice += 1) {
      let semana = NaN;
      if (categorias && categorias[indice] && categorias[indice].semana != null) {
        semana = Number(categorias[indice].semana);
      }
      if (!isFinite(semana) && labels && labels[indice] != null) {
        semana = Number(labels[indice]);
      }
      if (!isFinite(semana)) continue;
      if (minimo == null || semana < minimo) minimo = semana;
      if (maximo == null || semana > maximo) maximo = semana;
    }
    return { min: minimo, max: maximo };
  }

  function lotesBloque(bloque, categorias) {
    const nombres = [];
    function agregar(nombre) {
      const texto = String(nombre || '').trim();
      if (texto && nombres.indexOf(texto) < 0) nombres.push(texto);
    }
    (bloque.lotes || []).forEach(function (seg) {
      agregar(seg.loteNombre || seg.nombre);
    });
    if (!nombres.length && Array.isArray(categorias)) {
      for (let indice = bloque.desde; indice <= bloque.hasta; indice += 1) {
        const cat = categorias[indice];
        if (cat) agregar(cat.loteNombre);
      }
    }
    return nombres;
  }

  function construirSubtituloBloque(bloque, indice, total, categorias, labels, prefijoPanel, incluirSemanasMulti) {
    const partes = [];
    if (prefijoPanel) partes.push(prefijoPanel);
    partes.push('Parte ' + (indice + 1) + '/' + total);
    const nombres = lotesBloque(bloque, categorias);
    const semanas = semanasBloque(bloque, categorias, labels);
    if (nombres.length === 1) {
      partes.push('Lote ' + nombres[0]);
      if (semanas.min != null && semanas.max != null) {
        partes.push(semanas.min === semanas.max
          ? 'Semana ' + semanas.min
          : 'Semanas ' + semanas.min + ' a ' + semanas.max);
      }
    } else if (nombres.length > 1) {
      partes.push('Lotes ' + nombres[0] + ' a ' + nombres[nombres.length - 1]);
      if (incluirSemanasMulti && semanas.min != null && semanas.max != null) {
        partes.push(semanas.min === semanas.max
          ? 'Semana ' + semanas.min
          : 'Semanas ' + semanas.min + ' a ' + semanas.max);
      }
    } else if (semanas.min != null && semanas.max != null) {
      partes.push(semanas.min === semanas.max
        ? 'Semana ' + semanas.min
        : 'Semanas ' + semanas.min + ' a ' + semanas.max);
    }
    return partes.join(' \u00b7 ');
  }

  function anchoMaxPildorasReferencia(metaOriginal) {
    const medidor = document.createElement('canvas').getContext('2d');
    if (!medidor) return 180;
    medidor.font = '800 11.5px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
    let maximo = 0;
    ((metaOriginal && metaOriginal.lineasReferencia) || []).forEach(function (linea) {
      if (linea.valor == null) return;
      const texto = linea.etiqueta + ': ' + numeroODash(linea.valor, 1);
      maximo = Math.max(maximo, medidor.measureText(texto).width);
    });
    return Math.max(130, Math.ceil(maximo + 32));
  }

  function crearMetaExportacionAnalisis(metaOriginal, bloque) {
    const categorias = Array.isArray(metaOriginal.categorias)
      ? metaOriginal.categorias.slice(bloque.desde, bloque.hasta + 1)
      : [];
    const segmentos = (bloque.lotes || []).map(function (seg) {
      return Object.assign({}, seg, {
        inicioIdx: Math.max(0, Math.min(categorias.length - 1, Number(seg.inicioIdx) - bloque.desde)),
        finIdx: Math.max(0, Math.min(categorias.length - 1, Number(seg.finIdx) - bloque.desde))
      });
    }).filter(function (seg) { return seg.finIdx >= seg.inicioIdx; });
    return Object.assign({}, metaOriginal, {
      oscuro: false,
      colorTexto: COLORES_IMPRESION_GRAFICO.text,
      colorSecundario: COLORES_IMPRESION_GRAFICO.muted,
      scrollActivo: false,
      esMovil: false,
      exportacion: true,
      categorias: categorias,
      segmentos: segmentos,
      fuenteLotes: fuenteEncabezadoExport(categorias.length),
      lineasReferencia: (metaOriginal.lineasReferencia || []).slice()
    });
  }

  function crearImagenAnalisisBloque(original, metaExport, bloque, maxEscalaY, rightPadding) {
    const totalOriginal = Array.isArray(original.data.labels) ? original.data.labels.length : 0;
    const labels = Array.isArray(original.data.labels)
      ? original.data.labels.slice(bloque.desde, bloque.hasta + 1)
      : [];
    const totalCatsBloque = Math.max(1, labels.length);
    const rotarX = totalCatsBloque > 30;
    const tickFuente = fuenteTicksExport(totalCatsBloque);
    const datasets = recortarDatasetsImpresion(original, bloque.desde, bloque.hasta, totalOriginal);
    if (datasets[0]) {
      datasets[0].maxBarThickness = Math.max(7, Math.min(30, Math.round(1480 / totalCatsBloque * 0.56)));
      datasets[0].barPercentage = 0.82;
      datasets[0].categoryPercentage = 0.88;
    }
    const lienzo = crearCanvasImpresion(EXPORT_ANCHO_LOGICO, EXPORT_ALTO_LOGICO);
    let chart = null;
    try {
      const escalaX = original.options && original.options.scales && original.options.scales.x
        ? original.options.scales.x : {};
      const escalaY = original.options && original.options.scales && original.options.scales.y
        ? original.options.scales.y : {};
      const options = {
        animation: false,
        responsive: false,
        maintainAspectRatio: false,
        devicePixelRatio: EXPORT_DPR,
        interaction: original.options ? original.options.interaction : undefined,
        layout: { padding: { top: 8, right: rightPadding, bottom: rotarX ? 56 : 36, left: 8 } },
        scales: {
          x: {
            position: 'bottom',
            offset: true,
            grid: { display: false, drawBorder: false },
            border: { display: true, color: COLORES_IMPRESION_GRAFICO.border },
            ticks: Object.assign({}, escalaX.ticks || {}, {
              display: true,
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: tickFuente },
              autoSkip: false,
              padding: 2,
              minRotation: rotarX ? 90 : 0,
              maxRotation: rotarX ? 90 : 0,
              callback: function (valor, indice) {
                if (indice != null && indice >= 0 && indice < labels.length) {
                  return String(labels[indice]);
                }
                if (this && typeof this.getLabelForValue === 'function') {
                  return String(this.getLabelForValue(valor));
                }
                return String(valor);
              }
            }),
            title: Object.assign({}, escalaX.title || {}, {
              display: true,
              text: (escalaX.title && escalaX.title.text) || 'Semana / edad',
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5, weight: '600' }
            })
          },
          y: {
            beginAtZero: true,
            min: 0,
            max: maxEscalaY,
            grid: { color: COLORES_IMPRESION_GRAFICO.grid, drawBorder: false },
            border: { display: false },
            ticks: Object.assign({}, escalaY.ticks || {}, {
              display: true,
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5 },
              callback: function (valor) { return formatMiles(valor); }
            }),
            title: Object.assign({}, escalaY.title || {}, {
              display: true,
              text: (escalaY.title && escalaY.title.text) || 'MediaG (PG)',
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5, weight: '600' }
            })
          }
        },
        plugins: { legend: { display: false }, tooltip: { enabled: false } }
      };
      chart = new Chart(lienzo.canvas, {
        type: 'bar',
        data: { labels: labels, datasets: datasets },
        plugins: [pluginFondoImpresion(), crearPluginAnalisis(metaExport)],
        options: options
      });
      chart.update('none');
      return {
        imagen: lienzo.canvas.toDataURL('image/jpeg', EXPORT_JPEG_CALIDAD),
        ancho: lienzo.canvas.width,
        alto: lienzo.canvas.height
      };
    } catch (error) {
      return null;
    } finally {
      if (chart) {
        try { chart.destroy(); } catch (error) { /* temporal */ }
      }
      if (lienzo.contenedor && lienzo.contenedor.parentNode) {
        lienzo.contenedor.parentNode.removeChild(lienzo.contenedor);
      }
    }
  }

  function crearImagenesGraficoAnalisis() {
    const original = graficos.analisis;
    const metaOriginal = estadoAnalisis.metaGrafico;
    if (!original || !metaOriginal || typeof Chart === 'undefined') return [];
    const labels = Array.isArray(original.data.labels) ? original.data.labels.slice() : [];
    const totalCats = labels.length;
    if (!totalCats) return [];
    const segmentos = Array.isArray(metaOriginal.segmentos) ? metaOriginal.segmentos : [];
    // Un panel de 8 a 10 lotes se mantiene en una sola página aunque tenga
    // algunas categorías más, siempre que la densidad siga siendo legible.
    const maxCatsAnalisis = (segmentos.length <= 10 && totalCats <= 88)
      ? 88 : EXPORT_MAX_CATEGORIAS;
    const bloques = construirBloquesPorLotes(
      totalCats, segmentos, maxCatsAnalisis, EXPORT_MAX_LOTES_ANALISIS
    );
    if (!bloques.length) return [];
    const totalBloques = bloques.length;
    const maxEscalaY = techoEscalaAnalisis(original);
    const rightPadding = Math.min(320, anchoMaxPildorasReferencia(metaOriginal));
    const categoriasBase = categoriasBaseExportacion(metaOriginal, labels);
    const salida = [];
    bloques.forEach(function (bloque, indice) {
      const metaExport = crearMetaExportacionAnalisis(metaOriginal, bloque);
      const imagen = crearImagenAnalisisBloque(
        original, metaExport, bloque, maxEscalaY, rightPadding
      );
      if (!imagen) return;
      const subtitulo = totalBloques > 1
        ? construirSubtituloBloque(bloque, indice, totalBloques, categoriasBase, labels, '', false)
        : '';
      salida.push({
        imagen: imagen.imagen,
        ancho: imagen.ancho,
        alto: imagen.alto,
        subtitulo: subtitulo
      });
    });
    return salida;
  }

  function maximoEscalaXEnfermedad(original) {
    if (original && original.scales && original.scales.y) {
      const maxActual = Number(original.scales.y.max);
      if (isFinite(maxActual) && maxActual > 0) return maxActual;
    }
    let maximo = 0;
    let hayVisible = false;
    ((original && original.data && original.data.datasets) || []).forEach(function (dataset, indice) {
      let visible = true;
      try { visible = original.isDatasetVisible(indice); } catch (error) { visible = true; }
      if (!visible) return;
      (dataset.data || []).forEach(function (valor) {
        if (valor == null || valor === '') return;
        const numero = Number(valor);
        if (!isFinite(numero)) return;
        hayVisible = true;
        if (numero > maximo) maximo = numero;
      });
    });
    if (!hayVisible || maximo <= 0) return 1;
    return maximo * 1.08;
  }

  function crearLeyendaImpresionXEnfermedad(estado) {
    const datos = (estado && estado.datos) || {};
    const series = Array.isArray(datos.series_enfermedades) ? datos.series_enfermedades : [];
    const ocultas = (estado && estado.ocultas && typeof estado.ocultas.has === 'function')
      ? estado.ocultas : new Set();
    const items = series.map(function (serie, indice) {
      const id = Number(serie.enfermedad_id);
      const estilo = paletaXEnfermedad(serie.codigo, indice);
      return {
        etiqueta: String(serie.codigo || '') + ' - ' + String(serie.nombre || ''),
        linea: colorImpresionXEnfermedad(estilo.linea),
        punto: colorImpresionXEnfermedad(estilo.punto),
        borde: colorImpresionXEnfermedad(estilo.borde),
        oculta: ocultas.has(String(id))
      };
    });
    if (!items.length) return { rows: [], height: 0 };
    const medidor = document.createElement('canvas').getContext('2d');
    const anchoDisponible = EXPORT_ANCHO_LOGICO - 32;
    if (medidor) {
      medidor.font = '700 12px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
    }
    const rows = [];
    let fila = [];
    let anchoFila = 0;
    items.forEach(function (item) {
      const anchoTexto = medidor
        ? medidor.measureText(item.etiqueta).width
        : item.etiqueta.length * 7.2;
      const textWidth = Math.min(anchoTexto, anchoDisponible - 34);
      const anchoItem = 30 + textWidth + 22;
      if (fila.length && anchoFila + anchoItem > anchoDisponible) {
        rows.push(fila);
        fila = [];
        anchoFila = 0;
      }
      fila.push({ item: item, w: anchoItem, textWidth: textWidth });
      anchoFila += anchoItem;
    });
    if (fila.length) rows.push(fila);
    return { rows: rows, height: rows.length * 20 + 6 };
  }

  function crearPluginLeyendaImpresionXEnfermedad(leyenda) {
    return {
      id: 'serLeyendaImpresionXEnfermedad',
      afterDraw: function (chart) {
        if (!leyenda || !leyenda.rows || !leyenda.rows.length) return;
        const ctx = chart && chart.ctx;
        if (!ctx) return;
        ctx.save();
        ctx.font = '700 12px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        leyenda.rows.forEach(function (fila, indiceFila) {
          const y = 16 + indiceFila * 20;
          let x = 16;
          fila.forEach(function (entrada) {
            const item = entrada.item;
            ctx.globalAlpha = item.oculta ? 0.38 : 1;
            ctx.strokeStyle = item.linea;
            ctx.lineWidth = 2.5;
            ctx.beginPath();
            ctx.moveTo(x, y);
            ctx.lineTo(x + 18, y);
            ctx.stroke();
            ctx.beginPath();
            ctx.arc(x + 9, y, 4, 0, Math.PI * 2);
            ctx.fillStyle = item.punto;
            ctx.fill();
            ctx.strokeStyle = item.borde;
            ctx.lineWidth = 1.4;
            ctx.stroke();
            ctx.fillStyle = '#1f2937';
            ctx.fillText(item.etiqueta, x + 25, y + 0.5, entrada.textWidth);
            x += entrada.w;
          });
        });
        ctx.restore();
      }
    };
  }

  function crearMetaExportacionXEnfermedad(estado, bloque) {
    const metaOriginal = estado.metaGrafico || {};
    const categorias = Array.isArray(metaOriginal.categorias)
      ? metaOriginal.categorias.slice(bloque.desde, bloque.hasta + 1)
      : [];
    const segmentos = (bloque.lotes || []).map(function (seg) {
      return Object.assign({}, seg, {
        inicioIdx: Math.max(0, Math.min(categorias.length - 1, Number(seg.inicioIdx) - bloque.desde)),
        finIdx: Math.max(0, Math.min(categorias.length - 1, Number(seg.finIdx) - bloque.desde))
      });
    }).filter(function (seg) { return seg.finIdx >= seg.inicioIdx; });
    return Object.assign({}, metaOriginal, {
      exportLight: true,
      esMovil: false,
      exportacion: true,
      segmentos: segmentos,
      categorias: categorias,
      totalCategorias: Math.max(1, bloque.hasta - bloque.desde + 1),
      fuenteLotes: fuenteEncabezadoExport(categorias.length),
      fuenteMeta: categorias.length > 45 ? 9.5 : 10.5,
      anchoCategoria: 12
    });
  }

  function crearImagenXEnfermedadBloque(estado, bloque, metaExport, maxEscalaY, leyenda) {
    const original = estado.chart;
    const totalOriginal = Array.isArray(original.data.labels) ? original.data.labels.length : 0;
    const labels = Array.isArray(original.data.labels)
      ? original.data.labels.slice(bloque.desde, bloque.hasta + 1)
      : [];
    const datasets = (original.data.datasets || []).map(function (dataset, indice) {
      let visible = true;
      try { visible = original.isDatasetVisible(indice); } catch (error) { visible = true; }
      const linea = colorImpresionXEnfermedad(dataset.borderColor);
      const punto = colorImpresionXEnfermedad(dataset.backgroundColor);
      const borde = colorImpresionXEnfermedad(dataset.pointBorderColor);
      const n = Math.max(1, labels.length);
      const copia = Object.assign({}, dataset, {
        data: Array.isArray(dataset.data) ? dataset.data.slice(bloque.desde, bloque.hasta + 1) : [],
        borderColor: linea,
        backgroundColor: punto,
        pointBackgroundColor: punto,
        pointBorderColor: borde,
        pointRadius: n <= 10 ? 4.5 : (n <= 24 ? 3.8 : (n <= 40 ? 3.0 : 2.4)),
        pointHoverRadius: n <= 10 ? 6.5 : (n <= 24 ? 5.5 : (n <= 40 ? 4.5 : 3.8)),
        borderWidth: n <= 20 ? 2.2 : (n <= 40 ? 1.8 : 1.6),
        hidden: !visible
      });
      if (estado.conectar) {
        copia.segment = { borderColor: function () { return linea; } };
      }
      return copia;
    });
    const totalCatsBloque = Math.max(1, labels.length);
    const rotarX = totalCatsBloque > 30;
    const tickFuente = fuenteTicksExport(totalCatsBloque);
    const lienzo = crearCanvasImpresion(EXPORT_ANCHO_LOGICO, EXPORT_ALTO_LOGICO);
    let chart = null;
    try {
      const escalaX = original.options && original.options.scales && original.options.scales.x
        ? original.options.scales.x : {};
      const escalaY = original.options && original.options.scales && original.options.scales.y
        ? original.options.scales.y : {};
      const topPadding = (leyenda && leyenda.height ? leyenda.height + 10 : 10);
      const options = {
        animation: false,
        responsive: false,
        maintainAspectRatio: false,
        devicePixelRatio: EXPORT_DPR,
        interaction: original.options ? original.options.interaction : undefined,
        layout: { padding: { top: topPadding, right: 16, bottom: rotarX ? 68 : 44, left: 8 } },
        scales: {
          x: {
            position: 'bottom',
            offset: true,
            grid: { display: false, drawBorder: false },
            border: { display: true, color: COLORES_IMPRESION_GRAFICO.border },
            ticks: Object.assign({}, escalaX.ticks || {}, {
              display: true,
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: tickFuente },
              autoSkip: false,
              padding: 2,
              minRotation: rotarX ? 90 : 0,
              maxRotation: rotarX ? 90 : 0,
              callback: function (valor, indice) {
                if (indice != null && indice >= 0 && indice < labels.length) {
                  return String(labels[indice]);
                }
                if (this && typeof this.getLabelForValue === 'function') {
                  return String(this.getLabelForValue(valor));
                }
                return String(valor);
              }
            }),
            title: Object.assign({}, escalaX.title || {}, {
              display: true,
              text: (escalaX.title && escalaX.title.text) || 'Semana / edad',
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5, weight: '600' }
            })
          },
          y: {
            type: 'linear',
            beginAtZero: true,
            min: 0,
            max: maxEscalaY,
            grid: { color: COLORES_IMPRESION_GRAFICO.grid, drawBorder: false },
            border: { display: false },
            ticks: Object.assign({}, escalaY.ticks || {}, {
              display: true,
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5 },
              callback: function (valor) { return formatMiles(valor); }
            }),
            title: Object.assign({}, escalaY.title || {}, {
              display: true,
              text: (escalaY.title && escalaY.title.text) || 'MediaG (PG)',
              color: COLORES_IMPRESION_GRAFICO.text,
              font: { size: 11.5, weight: '600' }
            })
          }
        },
        plugins: { legend: { display: false }, tooltip: { enabled: false } }
      };
      const plugins = [pluginFondoImpresion(), crearPluginXEnfermedad(metaExport)];
      if (leyenda && leyenda.rows && leyenda.rows.length) {
        plugins.push(crearPluginLeyendaImpresionXEnfermedad(leyenda));
      }
      chart = new Chart(lienzo.canvas, {
        type: 'line',
        data: { labels: labels, datasets: datasets },
        plugins: plugins,
        options: options
      });
      chart.update('none');
      return {
        imagen: lienzo.canvas.toDataURL('image/jpeg', EXPORT_JPEG_CALIDAD),
        ancho: lienzo.canvas.width,
        alto: lienzo.canvas.height
      };
    } catch (error) {
      return null;
    } finally {
      if (chart) {
        try { chart.destroy(); } catch (error) { /* temporal */ }
      }
      if (lienzo.contenedor && lienzo.contenedor.parentNode) {
        lienzo.contenedor.parentNode.removeChild(lienzo.contenedor);
      }
    }
  }

  function crearImagenesGraficoXEnfermedad(estado) {
    if (!estado || !estado.chart || !estado.metaGrafico || typeof Chart === 'undefined') return [];
    const original = estado.chart;
    const labels = Array.isArray(original.data.labels) ? original.data.labels.slice() : [];
    const totalCats = labels.length;
    if (!totalCats) return [];
    const segmentos = Array.isArray(estado.metaGrafico.segmentos)
      ? estado.metaGrafico.segmentos : [];
    const modoContinuo = String(estado.modoEnlace || 'lote') === 'continuo';
    let bloques;
    if (modoContinuo) {
      if (totalCats <= EXPORT_MAX_CATEGORIAS_CONTINUO) {
        bloques = [{
          desde: 0,
          hasta: totalCats - 1,
          lotes: segmentos.map(function (seg) { return Object.assign({}, seg); }),
          parcial: false
        }];
      } else {
        bloques = construirBloquesContinuos(
          totalCats, segmentos, EXPORT_MAX_CATEGORIAS_CONTINUO
        );
      }
    } else {
      // Hasta 10 lotes por panel caben en una sola página si la densidad es
      // razonable; si supera ese umbral se reparte de forma balanceada.
      const maxCatsXEnf = (segmentos.length <= 10 && totalCats <= 88)
        ? 88 : EXPORT_MAX_CATEGORIAS_XENF;
      bloques = construirBloquesPorLotes(
        totalCats, segmentos, maxCatsXEnf, EXPORT_MAX_LOTES_XENF
      );
    }
    if (!bloques.length) return [];
    const totalBloques = bloques.length;
    const maxEscalaY = maximoEscalaXEnfermedad(original);
    const categoriasBase = categoriasBaseExportacion(estado.metaGrafico, labels);
    const leyenda = crearLeyendaImpresionXEnfermedad(estado);
    const letra = LETRAS_PANEL_XENFERMEDAD[estado.indice] || String((estado.indice || 0) + 1);
    const salida = [];
    bloques.forEach(function (bloque, indice) {
      const metaExport = crearMetaExportacionXEnfermedad(estado, bloque);
      const imagen = crearImagenXEnfermedadBloque(
        estado, bloque, metaExport, maxEscalaY, leyenda
      );
      if (!imagen) return;
      const subtitulo = totalBloques > 1
        ? construirSubtituloBloque(
          bloque, indice, totalBloques, categoriasBase, labels,
          'Panel ' + letra, modoContinuo
        )
        : '';
      salida.push({
        imagen: imagen.imagen,
        ancho: imagen.ancho,
        alto: imagen.alto,
        subtitulo: subtitulo
      });
    });
    return salida;
  }

  function filtrosReporteAnalisis() {
    const datos = estadoAnalisis.datos || {};
    const seleccion = datos.seleccion_actual || {};
    const filtros = [];
    const enfermedad = [seleccion.enfermedad_codigo, seleccion.enfermedad_nombre]
      .filter(Boolean).join(' · ') || 'Sin enfermedad';
    filtros.push('Enfermedad: ' + enfermedad);
    const lotes = Array.isArray(seleccion.lotes_seleccionados)
      ? seleccion.lotes_seleccionados.map(function (l) { return 'LOTE ' + (l.nombre || ''); })
      : [];
    filtros.push('Lotes: ' + (lotes.length ? lotes.join(', ') : 'Sin lotes'));
    filtros.push('Kit ELISA: ' + (seleccion.kit_nombre || 'Todos los kits'));
    const desde = estadoAnalisis.semanaDesde;
    const hasta = estadoAnalisis.semanaHasta;
    if (desde != null && hasta != null) {
      filtros.push(desde === hasta ? 'Semana: ' + desde : 'Semana: ' + desde + ' a ' + hasta);
    } else if (desde != null) {
      filtros.push('Semana: desde ' + desde);
    } else if (hasta != null) {
      filtros.push('Semana: hasta ' + hasta);
    } else {
      filtros.push('Semana: todas');
    }
    return filtros;
  }

  function metricasReporteAnalisis() {
    const refs = (estadoAnalisis.datos && estadoAnalisis.datos.referencias_historicas) || {};
    const prom = referenciaPromedioAnalisis(refs);
    const metricas = [
      { etiqueta: 'Min', valor: numeroODash(refs.ref_min, 1) },
      { etiqueta: 'Promedio MediaG', valor: numeroODash(prom, 1) },
      { etiqueta: 'Max', valor: numeroODash(refs.ref_max, 1) },
      {
        etiqueta: 'Base',
        valor: String(refs.total_mediciones_ref || 0) + ' mediciones / ' +
          String(refs.total_lotes_ref || 0) + ' lotes'
      }
    ];
    const atipicos = Number(refs.atipicos_excluidos || 0);
    if (atipicos > 0) {
      metricas.push({
        etiqueta: 'Atípicos excluidos',
        valor: String(atipicos)
      });
    }
    return metricas;
  }

  function filtrosReportePanelXEnfermedad(estado) {
    const datos = (estado && estado.datos) || {};
    const seleccion = datos.seleccion_actual || {};
    const mapaEnf = new Map();
    (datos.enfermedades || []).forEach(function (enf) {
      mapaEnf.set(String(enf.id), String(enf.codigo || enf.nombre || ''));
    });
    const codigos = (estado.enfermedadIds || [])
      .map(function (id) { return mapaEnf.get(String(id)); })
      .filter(Boolean);
    const filtros = [];
    filtros.push('Enfermedad: ' + (codigos.length ? codigos.join(', ') : 'Sin enfermedad'));
    const nombresLotes = new Map((datos.lotes || []).map(function (l) {
      return [Number(l.id), String(l.nombre || '')];
    }));
    const ids = ordenarIdsLotesCronologico(estado.loteIds || [], new Map(
      (datos.lotes || []).map(function (l) { return [Number(l.id), l]; })
    ));
    filtros.push('Lotes: ' + (ids.length
      ? ids.map(function (id) { return 'LOTE ' + (nombresLotes.get(Number(id)) || id); }).join(', ')
      : 'Sin lotes'));
    const kits = datos.kits || [];
    const kitSel = kits.find(function (k) {
      return String(k.id) === String(estado.kitId);
    });
    filtros.push('Kit ELISA: ' + (kitSel ? kitSel.nombre : (estado.kitId ? String(estado.kitId) : 'Todos los kits')));
    filtros.push('Enlace: ' + (estado.conectar ? (estado.modoEnlace === 'continuo' ? 'Continuo' : 'Por lote') : 'Puntos sin conectar'));
    return filtros;
  }

  async function exportarVistaPdf() {
    if (exportandoPdfVista) return;
    const vista = estadoAnalisis.vistaActual;
    if (vista !== 'analisis' && vista !== 'serologias-x-enfermedad') return;
    const boton = document.getElementById('serBtnExportarPdfVista');
    const contenidoOriginal = boton ? boton.innerHTML : '';
    exportandoPdfVista = true;
    if (boton) {
      boton.disabled = true;
      boton.innerHTML = '<span class="ser-spinner" aria-hidden="true"></span> Generando PDF…';
    }
    try {
      let payload = {};
      if (vista === 'analisis') {
        const imagenes = crearImagenesGraficoAnalisis();
        payload = {
          vista: 'analisis',
          titulo: 'SEROLOGIAS-PRODUCCION',
          filtros: filtrosReporteAnalisis(),
          metricas: metricasReporteAnalisis(),
          graficos: imagenes.map(function (item) {
            return {
              titulo: 'MediaG (PG) por semana / edad',
              subtitulo: item.subtitulo || '',
              filtros: [],
              imagen: item.imagen,
              ancho: item.ancho,
              alto: item.alto
            };
          })
        };
      } else {
        const graficos = [];
        let panelesConImagen = 0;
        const paneles = estadosXEnfermedad.slice().sort(function (a, b) {
          return (Number(a.indice) || 0) - (Number(b.indice) || 0);
        });
        paneles.forEach(function (estado) {
          if (!estado || !estado.datos) return;
          const imagenes = crearImagenesGraficoXEnfermedad(estado);
          if (!imagenes.length) return;
          panelesConImagen += 1;
          const letra = LETRAS_PANEL_XENFERMEDAD[estado.indice] || String((estado.indice || 0) + 1);
          const filtrosPanel = filtrosReportePanelXEnfermedad(estado);
          imagenes.forEach(function (item) {
            graficos.push({
              titulo: 'Gráfico ' + letra,
              subtitulo: item.subtitulo || '',
              filtros: filtrosPanel,
              imagen: item.imagen,
              ancho: item.ancho,
              alto: item.alto
            });
          });
        });
        payload = {
          vista: 'serologias-x-enfermedad',
          titulo: 'SEROLOGIAS X ENFERMEDAD',
          filtros: ['Vista: Serologías x Enfermedad', 'Gráficos activos: ' + panelesConImagen],
          metricas: [],
          graficos: graficos
        };
      }
      const url = pagina.dataset.urlExportarVista || '/api/serologias/exportar-vista-pdf';
      const respuesta = await fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest'
        },
        body: JSON.stringify(payload)
      });
      if (!respuesta.ok) {
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        throw new Error(data.msg || 'No se pudo generar el PDF de la vista.');
      }
      const blob = await respuesta.blob();
      const urlObjeto = URL.createObjectURL(blob);
      const enlace = document.createElement('a');
      enlace.href = urlObjeto;
      enlace.download = 'Serologias_' +
        (vista === 'analisis' ? 'PRODUCCION' : 'X_ENFERMEDAD') +
        '_' + new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '') + '.pdf';
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      window.setTimeout(function () { URL.revokeObjectURL(urlObjeto); }, 1500);
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          toast: true,
          position: 'top-end',
          icon: 'success',
          title: 'PDF generado correctamente.',
          showConfirmButton: false,
          timer: 1800
        });
      }
    } catch (error) {
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'error',
          title: 'No se pudo exportar el PDF',
          text: error && error.message ? error.message : 'Intenta de nuevo.',
          confirmButtonColor: '#8a5a00'
        });
      }
    } finally {
      exportandoPdfVista = false;
      if (boton) {
        boton.disabled = false;
        boton.innerHTML = contenidoOriginal;
      }
    }
  }

  function iniciarExportacion() {
    ['serExportarExcel', 'serExportarPdf'].forEach(function (id) {
      const enlace = document.getElementById(id);
      if (!enlace) return;
      enlace.addEventListener('click', function (evento) {
        evento.preventDefault();
        const url = construirUrlExportacion(enlace);
        enlace.setAttribute('href', url);
        window.location.href = url;
      });
    });
    const botonVista = document.getElementById('serBtnExportarPdfVista');
    if (botonVista) {
      botonVista.addEventListener('click', function (evento) {
        evento.preventDefault();
        exportarVistaPdf();
      });
    }
  }

  function iniciarControlesTabla() {
    const tabla = document.getElementById('serTablaUnificada');
    const toolbar = document.getElementById('serTablaToolbar');
    if (!tabla || !toolbar) return;
    const claveStorage = 'asm-serologias-columnas-v1';
    const grupos = [
      { grupo: 'metricas', clase: 'mostrar-metricas', boton: document.getElementById('serToggleMetricas') },
      { grupo: 'pdf', clase: 'mostrar-pdf', boton: document.getElementById('serTogglePdf') },
      { grupo: 'kit', clase: 'mostrar-kit', boton: document.getElementById('serToggleKit') },
      { grupo: 'lab', clase: 'mostrar-lab', boton: document.getElementById('serToggleLaboratorio') }
    ];
    const estado = { metricas: false, pdf: false, kit: false, lab: false };
    try {
      const guardado = JSON.parse(window.localStorage.getItem(claveStorage) || 'null');
      if (guardado && typeof guardado === 'object') {
        grupos.forEach(function (item) {
          if (typeof guardado[item.grupo] === 'boolean') estado[item.grupo] = guardado[item.grupo];
        });
      }
    } catch (error) { /* storage no disponible */ }

    const wrapTabla = tabla.closest ? tabla.closest('.ser-unified-wrap') : null;

    function actualizarOffsetSticky() {
      const alto = Math.ceil(toolbar.getBoundingClientRect().height || 34);
      document.documentElement.style.setProperty('--ser-toolbar-h', alto + 'px');
    }

    function actualizarScrollTabla() {
      if (!wrapTabla) return;
      const necesita = tabla.scrollWidth > wrapTabla.clientWidth + 1;
      wrapTabla.classList.toggle('ser-wrap-scroll', necesita);
    }

    let frameTabla = 0;
    function programarAjusteTabla() {
      if (frameTabla) return;
      frameTabla = window.requestAnimationFrame(function () {
        frameTabla = 0;
        actualizarOffsetSticky();
        actualizarScrollTabla();
      });
    }

    function aplicarEstado() {
      // Solo alterna clases CSS en la tabla: no recorre td/th ni recalcula
      // estilos por celda. Las lecturas de layout se agrupan en un rAF.
      grupos.forEach(function (item) {
        const activo = !!estado[item.grupo];
        tabla.classList.toggle(item.clase, activo);
        if (item.boton) {
          item.boton.classList.toggle('is-active', activo);
          item.boton.setAttribute('aria-pressed', activo ? 'true' : 'false');
        }
      });
      programarAjusteTabla();
      programarAjusteLaterales();
    }

    function guardarEstado() {
      try {
        window.localStorage.setItem(claveStorage, JSON.stringify(estado));
      } catch (error) { /* storage no disponible */ }
    }

    grupos.forEach(function (item) {
      if (!item.boton) return;
      item.boton.addEventListener('click', function () {
        estado[item.grupo] = !estado[item.grupo];
        aplicarEstado();
        guardarEstado();
      });
    });
    window.addEventListener('resize', programarAjusteTabla);
    if (typeof ResizeObserver !== 'undefined') {
      const observadorToolbar = new ResizeObserver(function () {
        programarAjusteTabla();
      });
      observadorToolbar.observe(toolbar);
    }
    if (document.fonts && document.fonts.ready && typeof document.fonts.ready.then === 'function') {
      document.fonts.ready.then(programarAjusteTabla).catch(function () {});
    }
    aplicarEstado();
  }

  let pantallaCompletaActiva = false;
  let deseaPantallaCompleta = false;
  let scrollPrevioPantallaCompleta = 0;

  function redimensionarGraficosPantallaCompleta() {
    if (typeof Chart === 'undefined') return;
    document.querySelectorAll('canvas').forEach(function (canvas) {
      if (canvas.getClientRects().length === 0) return;
      const chart = typeof Chart.getChart === 'function' ? Chart.getChart(canvas) : null;
      if (!chart || chart.canvas !== canvas || !chart.ctx) return;
      try { chart.resize(); } catch (error) { /* canvas oculto o ya destruido */ }
    });
  }

  function recalcularLayoutPantallaCompleta() {
    window.dispatchEvent(new Event('resize'));
    redimensionarGraficosPantallaCompleta();
  }

  function actualizarBotonPantallaCompleta() {
    const boton = document.getElementById('serBtnPantallaCompleta');
    if (!boton) return;
    boton.setAttribute('aria-pressed', pantallaCompletaActiva ? 'true' : 'false');
    boton.title = pantallaCompletaActiva ? 'Salir de pantalla completa' : 'Ver en pantalla completa';
    const span = boton.querySelector('span');
    if (span) {
      span.textContent = pantallaCompletaActiva
        ? 'Salir de pantalla completa'
        : 'Pantalla completa';
    }
    const botonSalir = document.getElementById('serBtnSalirPantallaCompleta');
    if (botonSalir) botonSalir.hidden = !pantallaCompletaActiva;
  }

  function elementoFullscreenNativo() {
    return document.fullscreenElement || document.webkitFullscreenElement || null;
  }

  function esDocumentoFullscreenNativo() {
    return elementoFullscreenNativo() === document.documentElement;
  }

  function solicitarFullscreenNativo() {
    const raiz = document.documentElement;
    const solicitar = raiz.requestFullscreen || raiz.webkitRequestFullscreen;
    if (typeof solicitar !== 'function') return;
    try {
      const resultado = solicitar.call(raiz);
      if (resultado && typeof resultado.catch === 'function') {
        resultado.catch(function () { /* Se mantiene el overlay CSS como respaldo */ });
      }
    } catch (error) { /* Se mantiene el overlay CSS como respaldo */ }
  }

  function salirFullscreenNativo() {
    const salir = document.exitFullscreen || document.webkitExitFullscreen;
    if (typeof salir !== 'function' || !elementoFullscreenNativo()) return;
    try {
      const resultado = salir.call(document);
      if (resultado && typeof resultado.catch === 'function') {
        resultado.catch(function () { /* sin fullscreen nativo activo */ });
      }
    } catch (error) { /* sin fullscreen nativo activo */ }
  }

  function aplicarEstadoPantallaCompleta(activar) {
    const contenedor = document.getElementById('serFsContenido');
    if (!contenedor) return;
    if (activar === pantallaCompletaActiva) {
      actualizarBotonPantallaCompleta();
      return;
    }
    if (activar) {
      scrollPrevioPantallaCompleta = window.scrollY || window.pageYOffset || 0;
    }
    pantallaCompletaActiva = activar;
    contenedor.classList.toggle('ser-pantalla-completa', activar);
    document.body.classList.toggle('ser-pantalla-completa-abierta', activar);
    actualizarBotonPantallaCompleta();
    if (activar) contenedor.scrollTop = 0;
    window.requestAnimationFrame(recalcularLayoutPantallaCompleta);
    window.setTimeout(recalcularLayoutPantallaCompleta, 120);
    window.setTimeout(function () {
      recalcularLayoutPantallaCompleta();
      if (!activar) {
        window.scrollTo(0, scrollPrevioPantallaCompleta);
      }
    }, 260);
  }

  function alternarPantallaCompleta(forzar) {
    const contenedor = document.getElementById('serFsContenido');
    if (!contenedor) return;
    const activar = typeof forzar === 'boolean' ? forzar : !pantallaCompletaActiva;
    if (activar === pantallaCompletaActiva) {
      if (activar && !esDocumentoFullscreenNativo()) solicitarFullscreenNativo();
      return;
    }
    deseaPantallaCompleta = activar;
    if (activar) {
      aplicarEstadoPantallaCompleta(true);
      solicitarFullscreenNativo();
    } else {
      aplicarEstadoPantallaCompleta(false);
      salirFullscreenNativo();
    }
  }

  function sincronizarEstadoFullscreenNativo() {
    const activoNativo = esDocumentoFullscreenNativo();
    if (activoNativo) {
      if (deseaPantallaCompleta) {
        if (!pantallaCompletaActiva) aplicarEstadoPantallaCompleta(true);
        window.requestAnimationFrame(recalcularLayoutPantallaCompleta);
      } else {
        salirFullscreenNativo();
      }
      return;
    }
    if (pantallaCompletaActiva) {
      aplicarEstadoPantallaCompleta(false);
    }
  }

  function iniciarPantallaCompleta() {
    const boton = document.getElementById('serBtnPantallaCompleta');
    const botonSalir = document.getElementById('serBtnSalirPantallaCompleta');
    if (!boton) return;
    actualizarBotonPantallaCompleta();
    boton.addEventListener('click', function () { alternarPantallaCompleta(); });
    if (botonSalir) {
      botonSalir.addEventListener('click', function () { alternarPantallaCompleta(false); });
    }
    document.addEventListener('fullscreenchange', sincronizarEstadoFullscreenNativo);
    document.addEventListener('webkitfullscreenchange', sincronizarEstadoFullscreenNativo);
    document.addEventListener('fullscreenerror', function () {
      if (pantallaCompletaActiva) actualizarBotonPantallaCompleta();
    });
    document.addEventListener('webkitfullscreenerror', function () {
      if (pantallaCompletaActiva) actualizarBotonPantallaCompleta();
    });
    window.addEventListener('keydown', function (evento) {
      if (!pantallaCompletaActiva || evento.key !== 'Escape') return;
      if (document.querySelector('.modal.show')) return;
      if (document.querySelector('#serModalPersonas:not([hidden]), #serModalCatalogos:not([hidden])')) return;
      if (document.querySelector('.swal2-container')) return;
      if (document.querySelector('.lp-popover:not([hidden]), .ser-pg-popover, .dropdown-menu.show')) return;
      evento.preventDefault();
      evento.stopPropagation();
      alternarPantallaCompleta(false);
    }, true);
  }

  function iniciarToastGuardado() {
    const region = document.getElementById('serToastRegion');
    if (!region) return;
    let debeMostrar = false;
    const clave = 'asm-serologias-toast-guardado';
    try {
      if (window.sessionStorage.getItem(clave) === '1') debeMostrar = true;
      window.sessionStorage.removeItem(clave);
    } catch (error) { /* storage no disponible */ }
    try {
      const url = new URL(window.location.href);
      if (url.searchParams.get('guardado') === '1') {
        debeMostrar = true;
        url.searchParams.delete('guardado');
        const limpia = url.pathname + (url.search || '') + (url.hash || '');
        if (window.history && typeof window.history.replaceState === 'function') {
          window.history.replaceState({}, document.title, limpia);
        }
      }
    } catch (error) { /* URL no disponible */ }
    if (!debeMostrar) return;
    mostrarToastGuardado();
  }

  function mostrarToastGuardado() {
    const region = document.getElementById('serToastRegion');
    if (!region) return;
    const aviso = document.createElement('div');
    aviso.className = 'ser-toast ser-toast-success';
    aviso.id = 'serToastGuardado';
    aviso.setAttribute('role', 'status');
    aviso.setAttribute('aria-live', 'polite');
    aviso.innerHTML =
      '<i class="bx bx-check-circle" aria-hidden="true"></i>' +
      '<span>Serología guardada de forma exitosa</span>' +
      '<button type="button" class="ser-toast-cerrar" aria-label="Cerrar aviso">×</button>';
    region.innerHTML = '';
    region.appendChild(aviso);
    let cerrado = false;
    const cerrar = function () {
      if (cerrado || !aviso.isConnected) return;
      cerrado = true;
      aviso.classList.remove('is-visible');
      window.setTimeout(function () {
        if (aviso.parentNode) aviso.parentNode.removeChild(aviso);
      }, 280);
    };
    const botonCerrar = aviso.querySelector('.ser-toast-cerrar');
    if (botonCerrar) botonCerrar.addEventListener('click', cerrar);
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () { aviso.classList.add('is-visible'); });
    });
    window.setTimeout(cerrar, 4000);
  }

  function iniciar() {
    iniciarToastGuardado();
    if (window.Chart) {
      try {
        window.Chart.defaults.animation = false;
        window.Chart.defaults.responsiveAnimationDuration = 0;
        window.Chart.defaults.resizeDelay = 200;
      } catch (error) { /* sin Chart */ }
    }
    const tabAnalisis = document.querySelector('#serTabVistaAnalisis span');
    if (tabAnalisis) tabAnalisis.textContent = 'SEROLOGIAS-PRODUCCION';
    const tituloXEnfermedad = document.querySelector('#serVistaXEnfermedad .ser-xenf-titulo h2');
    if (tituloXEnfermedad) {
      tituloXEnfermedad.textContent = 'Analisis Serologias varias enfermedades entre lotes.';
    }
    iniciarAccionesPagina();
    iniciarFiltros();
    iniciarControlesTabla();
    iniciarExportacion();
    iniciarPantallaCompleta();
    iniciarTema();
    iniciarSerologiasXEnfermedad();
    iniciarAnalisis();
    window.addEventListener('resize', programarAjusteLaterales);
    window.addEventListener('resize', programarOcultarTooltipsResumen);
    window.addEventListener('scroll', programarOcultarTooltipsResumen, {
      capture: true,
      passive: true
    });
    if (document.fonts && document.fonts.ready && typeof document.fonts.ready.then === 'function') {
      document.fonts.ready.then(programarAjusteLaterales).catch(function () {});
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
