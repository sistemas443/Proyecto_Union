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
  const urlVistaGeneral = pagina.dataset.urlVistaGeneral ||
    '/proceso-seguimiento-lotes/serologias/api/vista-general';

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
  let bloquesPorClave = new Map();
  let gruposPorClave = new Map();
  function sincronizarMapasDatosVista() {
    filasPorId = new Map();
    (datosVista.filas || []).forEach(function (fila) {
      filasPorId.set(Number(fila.id), fila);
    });
    bloquesPorClave = new Map();
    (datosVista.bloques || []).forEach(function (bloque) {
      bloquesPorClave.set(String(bloque.clave), bloque);
    });
    gruposPorClave = new Map();
    (datosVista.grupos || []).forEach(function (grupo) {
      gruposPorClave.set(String(grupo.clave), grupo);
    });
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
    laterales: []
  };
  let estadoDetalle = null;
  let estadoBloque = null;
  let estadoHistograma = null;
  let estadoDetalleEditando = false;
  let datosEdicionDetalle = null;
  let detalleFilaExterna = null;
  let tokenEdicionDetalle = 0;
  let observadorResizeBloques = null;
  let temporizadorAjusteLaterales = null;
  let temporizadorResizeAnalisis = null;
  let popoverPg = null;
  let celdaPgActiva = null;
  const estadoAnalisis = {
    datos: null,
    cargando: false,
    token: 0,
    enfermedadId: null,
    loteIds: [],
    kitId: null,
    escala: '1-100',
    vistaActual: 'listado'
  };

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

  function urlEditar(id) {
    const tpl = pagina.dataset.urlEditarTpl || '';
    return tpl.replace(/0\/editar$/, encodeURIComponent(String(id)) + '/editar');
  }

  function urlEdicionMedicion(id) {
    const tpl = urlEdicionTpl || '/api/serologias/mediciones/0/edicion';
    return tpl.replace(/\/0\/edicion$/, '/' + encodeURIComponent(String(id)) + '/edicion');
  }

  function urlAdjunto(idAdjunto) {
    const tpl = pagina.dataset.urlAdjuntoTpl || '';
    return tpl.replace(/\/0$/, '/' + encodeURIComponent(String(idAdjunto)));
  }

  function temaOscuro() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark';
  }

  function colorSemana(indice, total) {
    return AZUL_BARRA;
  }

  function destruirGrafico(clave) {
    if (graficos[clave]) {
      graficos[clave].destroy();
      graficos[clave] = null;
    }
    if (clave === 'resumenHist') ocultarTooltipExterno('resumenHist');
    if (clave === 'resumenEvolucion') ocultarTooltipExterno('resumenEvolucion');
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
      leyenda.textContent = cantidad + ' · ' + formatMiles(total) + ' sueros totales';
    }

    graficos.resumenHist = new Chart(canvas, {
      type: 'bar',
      data: datos,
      options: {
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

  function datasetsEvolucion(evolucion, color) {
    return [
      {
        label: 'PG (MediaG)',
        data: evolucion.pg,
        borderColor: color.primary,
        backgroundColor: color.primary,
        borderWidth: 2.4,
        pointRadius: 2.5,
        pointHoverRadius: 4,
        pointBackgroundColor: color.primary,
        tension: 0.25,
        spanGaps: true,
        yAxisID: 'y'
      },
      {
        label: 'Máximo',
        data: evolucion.maximo,
        borderColor: color.max,
        backgroundColor: color.max,
        borderWidth: 1.4,
        borderDash: [5, 3],
        pointRadius: 2,
        pointHoverRadius: 4,
        pointBackgroundColor: color.max,
        tension: 0.2,
        spanGaps: true,
        fill: false,
        yAxisID: 'y'
      },
      {
        label: 'Mínimo',
        data: evolucion.minimo,
        borderColor: color.min,
        backgroundColor: color.rangeFill,
        borderWidth: 1.4,
        borderDash: [5, 3],
        pointRadius: 2,
        pointHoverRadius: 4,
        pointBackgroundColor: color.min,
        tension: 0.2,
        spanGaps: true,
        fill: '-1',
        yAxisID: 'y'
      },
      {
        label: '% CV',
        data: evolucion.cv,
        borderColor: color.cv,
        backgroundColor: color.cv,
        borderWidth: 1.8,
        pointRadius: 2,
        pointHoverRadius: 4,
        pointBackgroundColor: color.cv,
        tension: 0.25,
        spanGaps: true,
        yAxisID: 'y1'
      }
    ];
  }

  function opcionesEvolucion(color, evolucion) {
    return {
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
          position: 'left',
          grid: { color: color.grid },
          ticks: {
            color: color.text,
            font: { size: 10 },
            callback: function (valor) { return formatMiles(valor); }
          },
          title: { display: true, text: 'Títulos (PG / Mín / Máx)', color: color.text, font: { size: 10, weight: '600' } }
        },
        y1: {
          beginAtZero: true,
          position: 'right',
          grid: { drawOnChartArea: false },
          ticks: {
            color: color.text,
            font: { size: 10 },
            callback: function (valor) { return formatMiles(valor, 1) + '%'; }
          },
          title: { display: true, text: '% CV', color: color.text, font: { size: 10, weight: '600' } }
        }
      },
      plugins: {
        legend: {
          position: 'bottom',
          labels: { color: color.text, boxWidth: 12, boxHeight: 8, font: { size: 10 } }
        },
        tooltip: Object.assign(opcionesTooltipBase(color), {
          callbacks: {
            title: function (items) {
              if (!items.length) return '';
              const idx = items[0].dataIndex;
              const n = evolucion.n && evolucion.n[idx] ? evolucion.n[idx] : 0;
              return 'Edad ' + evolucion.labels[idx] + (n ? ' (n=' + n + ')' : '');
            },
            label: function (ctx) {
              const esCv = ctx.dataset.yAxisID === 'y1';
              const valor = ctx.parsed.y;
              if (valor == null) return ctx.dataset.label + ': —';
              return ctx.dataset.label + ': ' +
                (esCv ? formatMiles(valor, 1) + '%' : formatMiles(valor));
            }
          }
        })
      }
    };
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
    (graficos.laterales || []).forEach(function (chart) {
      try { chart.destroy(); } catch (error) { /* gráfico ya destruido */ }
    });
    graficos.laterales = [];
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
    observadorResizeBloques = new ResizeObserver(function () {
      programarAjusteLaterales();
    });
    document.querySelectorAll('.ser-bloques .ser-xls-table, #serTablaUnificada').forEach(function (tabla) {
      observadorResizeBloques.observe(tabla);
    });
  }

  function construirHtmlTooltipGrupo(dataPoints, chart, info) {
    const idx = Number(dataPoints && dataPoints[0] && dataPoints[0].dataIndex);
    if (!Number.isFinite(idx)) return '';
    const semana = info.semanas[idx];
    let html = '<div class="ser-chart-tip-title">Semana/Edad: S' +
      escaparHtml(String(semana)) + '</div>';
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
    const clave = canvas.dataset ? String(canvas.dataset.grupoClave || '') : '';
    const wrap = canvas.parentElement;
    const vacio = wrap ? wrap.querySelector('.ser-grupo-chart-vacio') : null;
    let filas = (datosVista.filas || []).filter(function (fila) {
      return String(fila.grupo_clave || '') === clave;
    });
    filas.sort(function (a, b) {
      return Number(a.semana || 0) - Number(b.semana || 0) ||
        String(a.fecha_iso || '').localeCompare(String(b.fecha_iso || '')) ||
        Number(a.id || 0) - Number(b.id || 0);
    });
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
      const nombre = String(fila.kit_nombre || '—');
      if (!kits.some(function (k) { return k.nombre === nombre; })) {
        kits.push({ nombre: nombre, tono: Number(fila.kit_tono) || 0 });
      }
    });
    kits.sort(function (a, b) { return a.nombre.localeCompare(b.nombre); });
    const stats = new Map();
    filas.forEach(function (fila) {
      const semana = Number(fila.semana || 0);
      const kit = String(fila.kit_nombre || '—');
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
    const info = { semanas: semanas, kits: kits, stats: stats };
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
    document.querySelectorAll('.js-grafico-grupo').forEach(function (canvas) {
      crearGraficoGrupo(canvas);
    });
  }

  function crearGraficosLaterales() {
    destruirGraficosLaterales();
    if (typeof Chart === 'undefined') return;
    crearGraficosGrupos();
    ajustarAlturaGraficosLaterales();
    iniciarResizeObserverLaterales();
    window.requestAnimationFrame(programarAjusteLaterales);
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

  function granjaVariedad(fila) {
    const granjas = [fila.granja_prod, fila.granja_lev].filter(Boolean).join(' / ');
    return [granjas, fila.variedad].filter(Boolean).join(' · ') || '—';
  }

  function botonesPdf(fila) {
    if (!fila.id_adjunto) {
      return '<span class="ser-detalle-nota"><i class="bx bx-file"></i> Sin PDF adjunto.</span>';
    }
    const url = urlAdjunto(fila.id_adjunto);
    return '<a class="ser-btn ser-btn-secondary ser-btn-sm" href="' + escaparHtml(url) +
      '" target="_blank" rel="noopener"><i class="bx bx-show"></i> Ver PDF</a>' +
      '<a class="ser-btn ser-btn-ghost ser-btn-sm" href="' + escaparHtml(url) +
      '?descargar=1"><i class="bx bx-download"></i> Descargar PDF</a>';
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
    let heads = '';
    let cells = '';
    for (let i = 0; i < 19; i += 1) {
      const valor = Math.max(0, Math.trunc(Number(gs[i]) || 0));
      heads += '<th class="ser-xls-th ser-xls-ghead num' +
        (i === 0 ? ' ser-col-gfirst' : '') + (i === 18 ? ' ser-col-glast' : '') +
        '" title="Grupo de título ' + i + '">' + i + '</th>';
      cells += '<td class="ser-xls-td ser-xls-gcell num' +
        (i === 0 ? ' ser-col-gfirst' : '') + (i === 18 ? ' ser-col-glast' : '') +
        '" data-g="g' + i + '">' + (valor > 0 ? escaparHtml(String(valor)) : '') + '</td>';
    }
    return '<div class="ser-individual-g-wrap">' +
      '<table class="ser-table ser-xls-table ser-individual-g-table" aria-label="Valores g0 a g18 de la medición">' +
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
                return 'Edad S' + fila.semana + ' · ' + (fila.fecha_display || '—');
              },
              label: function (ctx) {
                const fila = ordenadas[ctx.dataIndex];
                return [
                  'Código: ' + (fila.codigo_historia || '—'),
                  'Edad: ' + fila.semana + ' sem',
                  'PG: ' + numeroODash(fila.media_g),
                  'CV: ' + numeroODash(fila.cv_pct, 1) + '%'
                ];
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
          data: fila.histograma || [],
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

  function tarjetaDetalle(titulo, icono, contenido, claseExtra) {
    return '<section class="ser-detalle-card' + (claseExtra ? ' ' + claseExtra : '') + '">' +
      '<h4 class="ser-detalle-card-title"><i class="bx ' + icono + '"></i> ' + escaparHtml(titulo) + '</h4>' +
      contenido +
      '</section>';
  }

  function renderizarDetalleLectura(fila, mantenerModal) {
    estadoDetalle = fila;
    estadoDetalleEditando = false;
    datosEdicionDetalle = null;
    if (modalMedicionTitulo) {
      modalMedicionTitulo.textContent = 'Evaluación ' + fila.codigo_historia +
        ' · Lote ' + fila.lote;
    }
    renderizarAccionesDetalle(fila, false);

    const enfermedad = [fila.enfermedad_codigo, fila.enfermedad_nombre].filter(Boolean).join(' · ');
    const granja = granjaVariedad(fila);
    const pdfAcciones = fila.id_adjunto ? botonesPdf(fila) : '';

    const sinPositividad = fila.muestras_negativas == null &&
      fila.muestras_dudosas == null &&
      fila.muestras_positivas == null;
    const alertaPositivos = fila.alerta_positivos
      ? '<div class="ser-pos-alert-badge"><i class="bx bx-error-circle"></i> ' +
        'Alerta: hay muestras positivas en ' + escaparHtml(fila.enfermedad_codigo) +
        ' (enfermedad de seguimiento especial).</div>'
      : '';
    const cardPositividad = tarjetaDetalle(
      'Resumen de positividad', 'bx-test-tube',
      '<div class="ser-detalle-grid">' +
        itemDetalle('Muestras negativas', enteroDetalle(fila.muestras_negativas)) +
        itemDetalle('Muestras dudosas', enteroDetalle(fila.muestras_dudosas)) +
        itemDetalle('Muestras positivas', enteroDetalle(fila.muestras_positivas)) +
        itemDetalle('% Positivos', textoDetalle(fila.porcentaje_positivos_fmt)) +
      '</div>' + alertaPositivos +
      (sinPositividad
        ? '<p class="ser-detalle-nota">Sin datos de positividad registrados (histórico de Excel).</p>'
        : '')
    );

    const cardLaboratorio = tarjetaDetalle(
      'Fechas de laboratorio', 'bxs-flask',
      '<div class="ser-detalle-grid ser-detalle-grid-3">' +
        itemDetalle('Fecha ingreso laboratorio', textoDetalle(fila.fecha_ingreso_lab_display)) +
        itemDetalle('Fecha análisis laboratorio', textoDetalle(fila.fecha_analisis_lab_display)) +
        itemDetalle('Fecha de emisión resultado laboratorio', textoDetalle(fila.fecha_emision_lab_display)) +
      '</div>'
    );

    const cardContexto = tarjetaDetalle(
      'Contexto sanitario', 'bx-building-house',
      '<div class="ser-detalle-grid">' +
        itemDetalle('Sede', textoDetalle(fila.granja_sede || fila.granja_prod || fila.granja_lev)) +
        itemDetalle('Cut-off S/P', textoDetalle(fila.cutoff_sp)) +
        itemDetalle('PDF adjunto', textoDetalle(fila.adjunto_nombre || 'Sin PDF adjunto'), true) +
      '</div>' +
      '<div class="ser-detalle-obs">' +
        '<p class="ser-detalle-obs-titulo">Observaciones</p>' +
        '<div>' + escaparHtml(fila.observaciones || 'Sin observaciones.') + '</div>' +
      '</div>'
    );

    const cardResponsables = tarjetaDetalle(
      'Responsables', 'bx-user-check',
      '<div class="ser-detalle-grid">' +
        itemDetalle('Quién diligencia', fila.quien_diligencia_nombre || '-') +
        itemDetalle('Técnico', fila.tecnico_nombre || '-') +
      '</div>'
    );

    modalMedicionBody.innerHTML =
      '<div class="ser-detalle-grid">' +
        itemDetalle('Fecha ingreso / sangrado', fila.fecha_display) +
        itemDetalle('Lote', fila.lote) +
        itemDetalle('Código / Historia', fila.codigo_historia) +
        itemDetalle('Granja / Variedad', granja, true) +
        itemDetalle('Edad (Semana)', String(fila.semana)) +
        itemDetalle('Enfermedad', enfermedad) +
        itemDetalle('Laboratorio', fila.laboratorio_nombre) +
        itemDetalle('Kit ELISA', fila.kit_nombre) +
        itemDetalle('Total sueros', formatMiles(fila.total_sueros)) +
        itemDetalle('PG (MediaG)', fila.media_g_fmt) +
        itemDetalle('% CV', fila.cv_pct_fmt) +
        itemDetalle('Mín', fila.minimo_fmt) +
        itemDetalle('Máx', fila.maximo_fmt) +
        itemDetalle('Media aritmética', textoDetalle(fila.media_aritmetica_fmt)) +
        itemDetalle('Desviación estándar', textoDetalle(fila.desviacion_estandar_fmt)) +
      '</div>' +
      '<div class="ser-detalle-cards">' +
        cardPositividad +
        cardLaboratorio +
        cardContexto +
        cardResponsables +
      '</div>' +
      '<div class="ser-modal-subtitle"><i class="bx bx-table"></i> Valores g0–g18 de la medición</div>' +
      tablaGIndividual(fila) +
      '<div class="ser-modal-subtitle"><i class="bx bx-bar-chart-alt-2"></i> Histograma 0-18 de la medición</div>' +
      '<div class="ser-detalle-chart-wrap">' +
        '<canvas id="serGraficoDetalleMedicion" role="img" aria-label="Histograma de grupos 0 a 18 de la medición"></canvas>' +
      '</div>' +
      (pdfAcciones
        ? '<div class="ser-detalle-acciones">' + pdfAcciones + '</div>'
        : '');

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

  function abrirDetalleMedicion(id, filaExterna) {
    const fila = filaExterna || filasPorId.get(Number(id));
    if (!fila || !modalMedicionEl || !modalMedicionBody || !modalMedicion) return;
    renderizarDetalleLectura(fila, true);
  }

  function etiquetaPersonaInline(item) {
    const nombre = String(item.nombre || '');
    return nombre + (item.cargo ? ' · ' + item.cargo : '');
  }

  function opcionesInline(items, valorActual, claveValor, etiqueta, placeholder) {
    const actual = String(valorActual == null ? '' : valorActual);
    let html = '<option value="">' + escaparHtml(placeholder || '-- Seleccione --') + '</option>';
    (items || []).forEach(function (item) {
      const valor = String(claveValor === 'codigo'
        ? (item.codigo == null ? '' : item.codigo)
        : (item.id == null ? '' : item.id));
      if (!valor) return;
      const texto = etiqueta(item) + (!item.activo ? ' (inactivo)' : '');
      html += '<option value="' + escaparHtml(valor) + '"' +
        (valor === actual ? ' selected' : '') + '>' + escaparHtml(texto) + '</option>';
    });
    return html;
  }

  function campoInline(etiqueta, controlHtml, campo, claseExtra, idControl) {
    return '<div class="ser-inline-field' + (claseExtra ? ' ' + claseExtra : '') + '">' +
      '<label for="' + escaparHtml(idControl || ('serInline_' + (campo || ''))) + '">' +
        escaparHtml(etiqueta) + '</label>' +
      controlHtml +
      '<div class="ser-inline-error" data-inline-error="' + escaparHtml(campo || '') + '"></div>' +
    '</div>';
  }

  function construirFormularioInline(data) {
    const v = (data && data.valores) || {};
    const cat = (data && data.catalogos) || {};
    const med = (data && data.medicion) || {};
    const fechaMax = (data && data.fecha_max) || '';
    const valor = function (clave) { return v[clave] == null ? '' : String(v[clave]); };
    const idLote = String(valor('id_lote'));
    const opcionesLotes = (data && data.lotes || []).map(function (lote) {
      return {
        id: lote.id,
        lote: lote.lote,
        estado: lote.estado,
        activo: String(lote.estado || 'ACTIVO').toUpperCase() === 'ACTIVO'
      };
    });
    const selSede = opcionesInline(cat.sede, valor('granja_sede'), 'codigo',
      function (s) { return s.nombre || s.codigo; }, '-- Seleccione sede --');
    const selLote = '<option value="">-- Seleccione un lote --</option>' + opcionesLotes.map(function (l) {
      const id = String(l.id);
      const etiqueta = 'LOTE ' + (l.lote || id) +
        (!l.activo ? ' (' + (l.estado || 'INACTIVO') + ')' : '');
      return '<option value="' + escaparHtml(id) + '"' + (id === idLote ? ' selected' : '') + '>' +
        escaparHtml(etiqueta) + '</option>';
    }).join('');
    const selEnfermedad = opcionesInline(cat.enfermedad, valor('id_enfermedad'), 'id',
      function (e) { return (e.codigo || '') + ' · ' + (e.nombre || ''); }, '-- Seleccione --');
    const selLaboratorio = opcionesInline(cat.laboratorio, valor('id_laboratorio'), 'id',
      function (l) { return l.nombre || l.codigo || ''; }, '-- Seleccione --');
    const selKit = opcionesInline(cat.kit, valor('id_kit'), 'id',
      function (k) { return k.nombre || k.codigo || ''; }, '-- Seleccione --');
    const selQuien = opcionesInline(cat.quienes_diligencia, valor('id_quien_diligencia'), 'id',
      etiquetaPersonaInline, 'Sin asignar');
    const selTecnico = opcionesInline(cat.responsables, valor('id_tecnico'), 'id',
      etiquetaPersonaInline, 'Sin asignar');

    let gCamposHtml = '';
    let totalInicial = 0;
    for (let i = 0; i < 19; i += 1) {
      const gVal = valor('g' + i);
      const gNum = Math.max(0, Math.trunc(Number(gVal) || 0));
      totalInicial += gNum;
      gCamposHtml +=
        '<div class="ser-inline-g-cell">' +
          '<label for="serInlineG' + i + '">g' + i + '</label>' +
          '<input type="number" class="form-control ser-input ser-inline-g-input" id="serInlineG' + i +
            '" name="g' + i + '" value="' + escaparHtml(gVal === '' ? '0' : gVal) +
            '" min="0" max="32767" step="1" inputmode="numeric" autocomplete="off">' +
        '</div>';
    }
    const negInicial = Number(valor('muestras_negativas'));
    const posInicial = Number(valor('muestras_positivas'));
    const pctInicial = (totalInicial > 0 && isFinite(posInicial))
      ? ((Math.max(0, posInicial) / totalInicial) * 100).toFixed(1) + ' %'
      : '—';
    const pdfActual = med.id_adjunto
      ? '<div class="ser-inline-pdf-actual">' +
          '<i class="bx bxs-file-pdf" aria-hidden="true"></i>' +
          '<strong>' + escaparHtml(med.adjunto_nombre || 'documento.pdf') + '</strong>' +
          '<a class="ser-btn ser-btn-ghost ser-btn-xs" href="' +
            escaparHtml(urlAdjunto(med.id_adjunto)) + '" target="_blank" rel="noopener">Ver PDF</a>' +
        '</div>'
      : '<span class="ser-detalle-nota">Sin PDF adjunto.</span>';

    return '<form id="serInlineEditForm" class="ser-inline-edit" novalidate enctype="multipart/form-data" data-form-propio>' +
      '<div class="ser-inline-banner"><i class="bx bx-edit" aria-hidden="true"></i>' +
        '<span>Edición inline de la evaluación ' + escaparHtml(med.codigo_historia || '') +
        ' · Lote ' + escaparHtml(med.lote || '') +
        '. Los cambios se guardan con las mismas validaciones del módulo.</span></div>' +
      '<div class="ser-inline-general-error" id="serInlineErrorGeneral" role="alert"></div>' +
      '<section class="ser-inline-group">' +
        '<h3 class="ser-inline-group-title"><i class="bx bx-detail"></i> Datos principales y catálogos</h3>' +
        '<div class="ser-inline-grid">' +
          campoInline('Fecha de ingreso / Fecha de sangrado *',
            '<input type="date" class="form-control ser-input" id="serInlineFecha" name="fecha" max="' +
              escaparHtml(fechaMax) + '" value="' + escaparHtml(valor('fecha')) + '">',
            'fecha', '', 'serInlineFecha') +
          campoInline('Código / Historia *',
            '<input type="text" class="form-control ser-input" id="serInlineCodigo" name="codigo_historia" maxlength="80" value="' +
              escaparHtml(valor('codigo_historia')) + '">',
            'codigo_historia', '', 'serInlineCodigo') +
          campoInline('Granja / Sede',
            '<select class="form-select ser-input" id="serInlineSede" name="granja_sede">' + selSede + '</select>',
            'granja_sede', '', 'serInlineSede') +
          campoInline('Lote *',
            '<select class="form-select ser-input" id="serInlineLote" name="id_lote">' + selLote + '</select>',
            'id_lote', '', 'serInlineLote') +
          campoInline('Semana / Edad *',
            '<input type="number" class="form-control ser-input" id="serInlineSemana" name="semana" min="1" max="120" step="1" inputmode="numeric" value="' +
              escaparHtml(valor('semana')) + '">',
            'semana', '', 'serInlineSemana') +
          campoInline('Enfermedad *',
            '<select class="form-select ser-input" id="serInlineEnfermedad" name="id_enfermedad">' + selEnfermedad + '</select>',
            'id_enfermedad', '', 'serInlineEnfermedad') +
          campoInline('Laboratorio *',
            '<select class="form-select ser-input" id="serInlineLaboratorio" name="id_laboratorio">' + selLaboratorio + '</select>',
            'id_laboratorio', '', 'serInlineLaboratorio') +
          campoInline('Kit ELISA *',
            '<select class="form-select ser-input" id="serInlineKit" name="id_kit">' + selKit + '</select>',
            'id_kit', '', 'serInlineKit') +
        '</div>' +
      '</section>' +
      '<section class="ser-inline-group">' +
        '<h3 class="ser-inline-group-title"><i class="bx bx-line-chart"></i> Resultados de laboratorio</h3>' +
        '<div class="ser-inline-grid">' +
          campoInline('PG / MediaG *',
            '<input type="number" class="form-control ser-input" id="serInlineMediaG" name="media_g" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('media_g')) + '">',
            'media_g', '', 'serInlineMediaG') +
          campoInline('% CV *',
            '<input type="number" class="form-control ser-input" id="serInlineCv" name="cv_pct" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('cv_pct')) + '">',
            'cv_pct', '', 'serInlineCv') +
          campoInline('MIN *',
            '<input type="number" class="form-control ser-input" id="serInlineMin" name="minimo" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('minimo')) + '">',
            'minimo', '', 'serInlineMin') +
          campoInline('MAX *',
            '<input type="number" class="form-control ser-input" id="serInlineMax" name="maximo" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('maximo')) + '">',
            'maximo', '', 'serInlineMax') +
          campoInline('Media aritmética',
            '<input type="number" class="form-control ser-input" id="serInlineMediaArit" name="media_aritmetica" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('media_aritmetica')) + '">',
            'media_aritmetica', '', 'serInlineMediaArit') +
          campoInline('Desviación estándar / SD',
            '<input type="number" class="form-control ser-input" id="serInlineSd" name="desviacion_estandar" min="0" step="0.01" inputmode="decimal" value="' +
              escaparHtml(valor('desviacion_estandar')) + '">',
            'desviacion_estandar', '', 'serInlineSd') +
          campoInline('Cut-off S/P',
            '<input type="text" class="form-control ser-input" id="serInlineCutoff" name="cutoff_sp" maxlength="40" value="' +
              escaparHtml(valor('cutoff_sp')) + '">',
            'cutoff_sp', '', 'serInlineCutoff') +
        '</div>' +
      '</section>' +
      '<section class="ser-inline-group">' +
        '<h3 class="ser-inline-group-title"><i class="bx bx-bar-chart-alt-2"></i> Distribución de títulos 0–18</h3>' +
        '<div class="ser-inline-g-wrap"><div class="ser-inline-g-grid">' + gCamposHtml + '</div></div>' +
        '<div class="ser-inline-live">' +
          '<span>Total de aves / sueros: <output id="serInlineTotalAves">' + formatMiles(totalInicial) + '</output></span>' +
        '</div>' +
        '<div class="ser-error" data-inline-error="histograma"></div>' +
        '<div class="ser-inline-grid" style="margin-top:8px">' +
          campoInline('NEG (negativas)',
            '<input type="number" class="form-control ser-input" id="serInlineNeg" name="muestras_negativas" min="0" step="1" inputmode="numeric" value="' +
              escaparHtml(valor('muestras_negativas')) + '">',
            'muestras_negativas', '', 'serInlineNeg') +
          campoInline('DUD (dudosas)',
            '<input type="number" class="form-control ser-input" id="serInlineDud" name="muestras_dudosas" min="0" step="1" inputmode="numeric" value="' +
              escaparHtml(valor('muestras_dudosas')) + '">',
            'muestras_dudosas', '', 'serInlineDud') +
          campoInline('POS (positivas)',
            '<input type="number" class="form-control ser-input" id="serInlinePos" name="muestras_positivas" min="0" step="1" inputmode="numeric" value="' +
              escaparHtml(valor('muestras_positivas')) + '">',
            'muestras_positivas', '', 'serInlinePos') +
        '</div>' +
        '<div class="ser-inline-live">' +
          '<span>% Positivos: <output id="serInlinePctPos">' + escaparHtml(pctInicial) + '</output></span>' +
          '<span>NEG + DUD + POS debe ser igual al total 0–18.</span>' +
        '</div>' +
        '<div class="ser-inline-error" data-inline-error="positividad"></div>' +
      '</section>' +
      '<section class="ser-inline-group">' +
        '<h3 class="ser-inline-group-title"><i class="bx bx-calendar"></i> Fechas de laboratorio</h3>' +
        '<div class="ser-inline-grid">' +
          campoInline('Fecha ingreso laboratorio',
            '<input type="date" class="form-control ser-input" id="serInlineFechaIngresoLab" name="fecha_ingreso_lab" max="' +
              escaparHtml(fechaMax) + '" value="' + escaparHtml(valor('fecha_ingreso_lab')) + '">',
            'fecha_ingreso_lab', '', 'serInlineFechaIngresoLab') +
          campoInline('Fecha análisis laboratorio',
            '<input type="date" class="form-control ser-input" id="serInlineFechaAnalisisLab" name="fecha_analisis_lab" max="' +
              escaparHtml(fechaMax) + '" value="' + escaparHtml(valor('fecha_analisis_lab')) + '">',
            'fecha_analisis_lab', '', 'serInlineFechaAnalisisLab') +
          campoInline('Fecha emisión laboratorio',
            '<input type="date" class="form-control ser-input" id="serInlineFechaEmisionLab" name="fecha_emision_lab" max="' +
              escaparHtml(fechaMax) + '" value="' + escaparHtml(valor('fecha_emision_lab')) + '">',
            'fecha_emision_lab', '', 'serInlineFechaEmisionLab') +
        '</div>' +
      '</section>' +
      '<section class="ser-inline-group">' +
        '<h3 class="ser-inline-group-title"><i class="bx bx-user-check"></i> Responsables, observaciones y PDF</h3>' +
        '<div class="ser-inline-grid">' +
          campoInline('Quién diligencia',
            '<div class="ser-inline-personas-row">' +
              '<select class="form-select ser-input" id="serInlineQuien" name="id_quien_diligencia" data-catalogo="quien_diligencia">' + selQuien + '</select>' +
              '<button type="button" class="ser-catalogo-btn js-ser-admin-personas" data-tipo="quien_diligencia" title="Administrar quién diligencia" aria-label="Administrar quién diligencia"><i class="bx bx-cog"></i></button>' +
            '</div>',
            'id_quien_diligencia', '', 'serInlineQuien') +
          campoInline('Técnico',
            '<div class="ser-inline-personas-row">' +
              '<select class="form-select ser-input" id="serInlineTecnico" name="id_tecnico" data-catalogo="responsable">' + selTecnico + '</select>' +
              '<button type="button" class="ser-catalogo-btn js-ser-admin-personas" data-tipo="responsable" title="Administrar técnicos" aria-label="Administrar técnicos"><i class="bx bx-cog"></i></button>' +
            '</div>',
            'id_tecnico', '', 'serInlineTecnico') +
          campoInline('Observaciones',
            '<textarea class="form-control ser-input" id="serInlineObservaciones" name="observaciones" maxlength="500" rows="2">' +
              escaparHtml(valor('observaciones')) + '</textarea>',
            'observaciones', 'ser-inline-wide', 'serInlineObservaciones') +
          '<div class="ser-inline-field ser-inline-wide">' +
            '<label for="serInlinePdf">Adjunto PDF (ver / reemplazar)</label>' +
            '<div class="ser-inline-pdf">' + pdfActual +
              '<input type="file" class="form-control ser-input" id="serInlinePdf" name="pdf" accept=".pdf,application/pdf">' +
              '<div class="ser-inline-error" data-inline-error="pdf"></div>' +
            '</div>' +
          '</div>' +
        '</div>' +
      '</section>' +
      '<div class="ser-inline-actions">' +
        '<button type="button" class="ser-btn ser-btn-ghost ser-btn-sm js-cancelar-edicion-inline">' +
          '<i class="bx bx-x"></i> Cancelar</button>' +
        '<button type="submit" class="ser-btn ser-btn-primary ser-btn-sm" id="serInlineGuardar">' +
          '<i class="bx bx-save"></i> Guardar cambios</button>' +
      '</div>' +
    '</form>';
  }

  function actualizarCalculosInline(form) {
    if (!form) return;
    let total = 0;
    form.querySelectorAll('.ser-inline-g-input').forEach(function (input) {
      const texto = String(input.value || '').trim();
      if (/^\d+$/.test(texto)) total += Number(texto);
    });
    const outTotal = form.querySelector('#serInlineTotalAves');
    if (outTotal) outTotal.textContent = formatMiles(total);
    const posInput = form.querySelector('[name="muestras_positivas"]');
    const posTexto = posInput ? String(posInput.value || '').trim() : '';
    const outPct = form.querySelector('#serInlinePctPos');
    if (outPct) {
      if (total > 0 && /^\d+$/.test(posTexto)) {
        outPct.textContent = ((Number(posTexto) / total) * 100).toFixed(1) + ' %';
      } else {
        outPct.textContent = '—';
      }
    }
  }

  function limpiarErroresInline(form) {
    if (!form) return;
    form.querySelectorAll('.is-invalid').forEach(function (el) { el.classList.remove('is-invalid'); });
    form.querySelectorAll('[data-inline-error]').forEach(function (el) { el.textContent = ''; });
    const general = form.querySelector('#serInlineErrorGeneral');
    if (general) {
      general.textContent = '';
      general.classList.remove('is-visible');
    }
  }

  function limpiarErrorInlineCampo(form, nombre) {
    if (!form || !nombre) return;
    const input = form.querySelector('[name="' + nombre + '"]');
    if (input) input.classList.remove('is-invalid');
    const cont = form.querySelector('[data-inline-error="' + nombre + '"]');
    if (cont) cont.textContent = '';
  }

  function mostrarErroresInline(form, data) {
    limpiarErroresInline(form);
    if (!form) return;
    const errores = (data && data.errores && typeof data.errores === 'object') ? data.errores : {};
    const llaves = Object.keys(errores);
    let primero = null;
    let mostrados = 0;
    llaves.forEach(function (campo) {
      const mensaje = String(errores[campo] == null ? '' : errores[campo]);
      if (!mensaje) return;
      let clave = campo;
      if (campo === 'rango') clave = 'media_g';
      const cont = form.querySelector('[data-inline-error="' + clave + '"]') ||
        form.querySelector('[data-inline-error="' + campo + '"]');
      if (cont) {
        cont.textContent = mensaje;
        mostrados += 1;
      }
      if (campo === 'rango') {
        ['media_g', 'minimo', 'maximo'].forEach(function (n) {
          const el = form.querySelector('[name="' + n + '"]');
          if (el) el.classList.add('is-invalid');
          if (!primero && el) primero = el;
        });
      } else if (campo === 'positividad') {
        ['muestras_negativas', 'muestras_dudosas', 'muestras_positivas'].forEach(function (n) {
          const el = form.querySelector('[name="' + n + '"]');
          if (el) el.classList.add('is-invalid');
          if (!primero && el) primero = el;
        });
      } else {
        const el = form.querySelector('[name="' + campo + '"]');
        if (el) {
          el.classList.add('is-invalid');
          if (!primero) primero = el;
        }
      }
    });
    const general = form.querySelector('#serInlineErrorGeneral');
    if (general && data && data.msg && mostrados === 0) {
      general.textContent = String(data.msg);
      general.classList.add('is-visible');
    }
    if (primero) {
      try { primero.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (error) { /* sin scroll */ }
      try { primero.focus({ preventScroll: true }); } catch (error) { primero.focus(); }
    }
  }

  function inicializarFormularioInline() {
    const form = modalMedicionBody ? modalMedicionBody.querySelector('#serInlineEditForm') : null;
    if (!form) return;
    form.addEventListener('submit', function (evento) {
      evento.preventDefault();
      evento.stopPropagation();
      guardarEdicionInline(form);
    });
    form.addEventListener('input', function (evento) {
      const nombre = evento.target && evento.target.name ? evento.target.name : '';
      if (evento.target && (evento.target.classList.contains('ser-inline-g-input') ||
          nombre === 'muestras_negativas' || nombre === 'muestras_dudosas' ||
          nombre === 'muestras_positivas')) {
        actualizarCalculosInline(form);
      }
      limpiarErrorInlineCampo(form, nombre);
      if (nombre === 'observaciones') {
        const contador = form.querySelector('#serInlineObsContador');
        if (contador) contador.textContent = String((evento.target.value || '').length);
      }
    });
    form.addEventListener('change', function (evento) {
      if (evento.target && evento.target.name) limpiarErrorInlineCampo(form, evento.target.name);
    });
    actualizarCalculosInline(form);
  }

  async function iniciarEdicionInlineDetalle(id) {
    if (!puedeEditar || !modalMedicionBody || !modalMedicionEl) return;
    const filaBase = filasPorId.get(Number(id));
    if (!filaBase || !filaBase.activa) return;
    const token = ++tokenEdicionDetalle;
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
      modalMedicionBody.innerHTML = construirFormularioInline(data);
      inicializarFormularioInline();
      const form = modalMedicionBody.querySelector('#serInlineEditForm');
      if (form) {
        const primerCampo = form.querySelector('input:not([type="hidden"]),select,textarea');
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
      renderizarDetalleLectura(filaBase, true);
    }
  }

  function cancelarEdicionInline() {
    if (!estadoDetalle) return;
    const fila = filasPorId.get(Number(estadoDetalle.id)) || estadoDetalle;
    estadoDetalleEditando = false;
    datosEdicionDetalle = null;
    renderizarDetalleLectura(fila, true);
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
    if (!form || !estadoDetalle || !estadoDetalle.id) return;
    const id = Number(estadoDetalle.id);
    const boton = form.querySelector('#serInlineGuardar');
    if (boton && boton.disabled) return;
    if (boton) {
      boton.disabled = true;
      boton.innerHTML = '<span class="ser-spinner" aria-hidden="true"></span> Guardando…';
    }
    limpiarErroresInline(form);
    try {
      const datos = new FormData(form);
      const respuesta = await fetch(apiBase + '/' + encodeURIComponent(String(id)), {
        method: 'POST',
        body: datos,
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        if (data && (data.errores || data.msg)) {
          mostrarErroresInline(form, data);
        } else {
          throw new Error(data.msg || 'No se pudo actualizar la medición.');
        }
        return;
      }
      await actualizarVistaDesdeServidor();
      let nuevaFila = filasPorId.get(id) || null;
      if (!nuevaFila) {
        try {
          const respDetalle = await fetch(urlEdicionMedicion(id), {
            credentials: 'same-origin',
            headers: { 'X-Requested-With': 'XMLHttpRequest' }
          });
          const dataDetalle = await respDetalle.json();
          if (respDetalle.ok && dataDetalle.status === 'ok' && dataDetalle.medicion) {
            nuevaFila = dataDetalle.medicion;
          }
        } catch (error) { /* sin fallback */ }
      }
      estadoDetalleEditando = false;
      datosEdicionDetalle = null;
      if (nuevaFila && modalMedicionEl && modalMedicionEl.classList.contains('show')) {
        renderizarDetalleLectura(nuevaFila, true);
      } else if (modalMedicion) {
        modalMedicion.hide();
      }
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          toast: true,
          position: 'top-end',
          icon: 'success',
          title: data.msg || 'Medición actualizada correctamente.',
          showConfirmButton: false,
          timer: 1800
        });
      }
    } catch (error) {
      const general = form.querySelector('#serInlineErrorGeneral');
      if (general) {
        general.textContent = error && error.message ? error.message : 'No se pudo actualizar la medición.';
        general.classList.add('is-visible');
      }
    } finally {
      if (boton && document.body.contains(boton)) {
        boton.disabled = false;
        boton.innerHTML = '<i class="bx bx-save"></i> Guardar cambios';
      }
    }
  }

  // --------------------------------------------------------------------------
  // Modal ampliado de un bloque de lote
  // --------------------------------------------------------------------------
  function filasDelBloque(clave) {
    return (datosVista.filas || [])
      .filter(function (fila) { return String(fila.bloque_clave) === String(clave); })
      .sort(function (a, b) {
        return Number(a.semana) - Number(b.semana) ||
          String(a.fecha_iso).localeCompare(String(b.fecha_iso)) ||
          Number(a.id) - Number(b.id);
      });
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
    const enfermedadCabecera = [bloque.enfermedad_codigo, bloque.enfermedad_nombre]
      .filter(Boolean).join(' · ');
    const cabecera = [
      '<span class="ser-block-lote"><i class="bx bx-package"></i> LOTE ' + escaparHtml(bloque.lote) + '</span>',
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
          escaparHtml(fila.laboratorio_nombre || '—') + '">' + escaparHtml(fila.laboratorio_nombre || '—') + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-left ser-col-kit ser-kit-cell ser-kit-tone-' +
          escaparHtml(String(fila.kit_tono || 0)) + '" title="' +
          escaparHtml(fila.kit_nombre || '—') + '">' + escaparHtml(fila.kit_nombre || '—') + '</td>' +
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
    let filas = (datosVista.filas || []).filter(function (fila) {
      return Number(fila.id_lote) === id;
    });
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
      const kit = String(fila.kit_nombre || '').trim();
      if (kit && kits.indexOf(kit) === -1) kits.push(kit);
      const lab = String(fila.laboratorio_nombre || '').trim();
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

  function urlPgResaltado(id) {
    const plantilla = pgResaltadoTpl || '/proceso-seguimiento-lotes/serologias/api/mediciones/0/pg-resaltado';
    const sufijo = '/0/pg-resaltado';
    if (plantilla.indexOf(sufijo) !== -1) {
      return plantilla.replace(sufijo, '/' + encodeURIComponent(String(id)) + '/pg-resaltado');
    }
    return '/proceso-seguimiento-lotes/serologias/api/mediciones/' +
      encodeURIComponent(String(id)) + '/pg-resaltado';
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

  function abrirPopoverPg(celda) {
    abrirPopoverResaltado(celda);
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

  async function guardarPgResaltado(celda, valor) {
    return guardarResaltado(celda, valor);
  }

  if (modalMedicionEl) {
    modalMedicionEl.addEventListener('shown.bs.modal', function () {
      if (estadoDetalle) crearGraficoDetalle(estadoDetalle);
    });
    modalMedicionEl.addEventListener('hidden.bs.modal', function () {
      tokenEdicionDetalle += 1;
      estadoDetalleEditando = false;
      datosEdicionDetalle = null;
      destruirGrafico('detalle');
      cerrarPopoverPg();
      if (modalMedicionAcciones) {
        modalMedicionAcciones.innerHTML = '';
        modalMedicionAcciones.hidden = true;
      }
      if (modalMedicionBody) modalMedicionBody.innerHTML = '';
      estadoDetalle = null;
    });
  }
  if (modalBloqueEl) {
    modalBloqueEl.addEventListener('shown.bs.modal', function () {
      if (estadoBloque) crearGraficosBloque(estadoBloque);
    });
    modalBloqueEl.addEventListener('hidden.bs.modal', function () {
      destruirGrafico('bloqueHist');
      destruirGrafico('bloqueEvolucion');
      if (modalBloqueBody) modalBloqueBody.innerHTML = '';
      estadoBloque = null;
    });
  }
  if (modalHistogramaEl) {
    modalHistogramaEl.addEventListener('shown.bs.modal', function () {
      if (estadoHistograma) crearGraficoHistogramaIndividual(estadoHistograma);
    });
    modalHistogramaEl.addEventListener('hidden.bs.modal', function () {
      destruirGrafico('histogramaIndividual');
      if (modalHistogramaBody) modalHistogramaBody.innerHTML = '';
      estadoHistograma = null;
    });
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
      const btnGraficoGrupo = evento.target.closest ? evento.target.closest('.js-grafico-grupo') : null;
      if (btnGraficoGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        ocultarTooltipExterno('gruposTabla');
        abrirResumenLote(btnGraficoGrupo.dataset.loteId);
        return;
      }
      const filaTotalGrupo = evento.target.closest ? evento.target.closest('tr.js-total-grupo') : null;
      if (filaTotalGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        ocultarTooltipExterno('gruposTabla');
        abrirResumenLote(filaTotalGrupo.dataset.loteId);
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

      const btnDetalle = evento.target.closest ? evento.target.closest('.js-ampliar-medicion') : null;
      if (btnDetalle) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirDetalleMedicion(btnDetalle.dataset.id);
        return;
      }
      const btnLote = evento.target.closest ? evento.target.closest('.js-ampliar-lote') : null;
      if (btnLote) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirResumenLote(btnLote.dataset.loteId);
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
      const btnLote = evento.target.closest ? evento.target.closest('.js-ampliar-lote') : null;
      if (btnLote) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirResumenLote(btnLote.dataset.loteId);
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
      const btnGraficoGrupo = evento.target.closest ? evento.target.closest('.js-grafico-grupo') : null;
      if (btnGraficoGrupo) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirResumenLote(btnGraficoGrupo.dataset.loteId);
        return;
      }
      const filaTotalGrupo = evento.target.closest ? evento.target.closest('tr.js-total-grupo') : null;
      if (filaTotalGrupo && (evento.target === filaTotalGrupo || evento.target.closest('td.ser-total-label'))) {
        evento.preventDefault();
        evento.stopPropagation();
        abrirResumenLote(filaTotalGrupo.dataset.loteId);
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
  function iniciarCalendarioFechas(urlFechas, obtenerParams) {
    const fechaInput = document.getElementById('serFiltroFecha');
    const trigger = document.getElementById('serFiltroFechaTrigger');
    const valorEl = document.getElementById('serFiltroFechaValor');
    const clearBtn = document.getElementById('serFiltroFechaClear');
    const popover = document.getElementById('serFiltroFechaPopover');
    const mesEl = document.getElementById('serFiltroFechaMes');
    const diasEl = document.getElementById('serFiltroFechaDias');
    const prevBtn = document.getElementById('serFiltroFechaPrev');
    const nextBtn = document.getElementById('serFiltroFechaNext');
    const hoyBtn = document.getElementById('serFiltroFechaHoy');
    const limpiarBtn = document.getElementById('serFiltroFechaLimpiar');
    const estadoEl = document.getElementById('serFiltroFechaEstado');
    if (!fechaInput || !trigger || !valorEl || !popover || !mesEl || !diasEl) return;

    const MESES = [
      'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
      'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
    ];
    let abierto = false;
    let mesVisible = null;
    let fechasPorIso = new Map();
    let ultimaConsulta = null;
    let tokenCarga = 0;

    function dosDigitos(numero) {
      return String(numero).padStart(2, '0');
    }

    function isoDesdeDate(fecha) {
      return fecha.getFullYear() + '-' + dosDigitos(fecha.getMonth() + 1) + '-' +
        dosDigitos(fecha.getDate());
    }

    function parseIso(iso) {
      const coincidencia = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || '').trim());
      if (!coincidencia) return null;
      const anio = Number(coincidencia[1]);
      const mes = Number(coincidencia[2]) - 1;
      const dia = Number(coincidencia[3]);
      const fecha = new Date(anio, mes, dia);
      if (fecha.getFullYear() !== anio || fecha.getMonth() !== mes || fecha.getDate() !== dia) {
        return null;
      }
      return fecha;
    }

    function formatoVisible(iso) {
      const fecha = parseIso(iso);
      if (!fecha) return '';
      return dosDigitos(fecha.getDate()) + '/' + dosDigitos(fecha.getMonth() + 1) + '/' +
        fecha.getFullYear();
    }

    function actualizarValorFecha() {
      const iso = (fechaInput.value || '').trim();
      const fecha = parseIso(iso);
      valorEl.textContent = fecha ? formatoVisible(iso) : 'dd/mm/aaaa';
      valorEl.classList.toggle('ser-date-placeholder', !fecha);
      if (clearBtn) clearBtn.hidden = !fecha;
      trigger.title = fecha ? 'Cambiar fecha: ' + formatoVisible(iso) : 'Seleccionar fecha';
    }

    function actualizarEstado(texto) {
      if (estadoEl) estadoEl.textContent = texto || '';
    }

    function pintarCalendario() {
      if (!mesVisible) {
        const base = parseIso(fechaInput.value) || new Date();
        mesVisible = new Date(base.getFullYear(), base.getMonth(), 1);
      }
      const anio = mesVisible.getFullYear();
      const mes = mesVisible.getMonth();
      mesEl.textContent = MESES[mes].charAt(0).toUpperCase() + MESES[mes].slice(1) + ' ' + anio;
      const primerDia = new Date(anio, mes, 1);
      const desplazamiento = (primerDia.getDay() + 6) % 7;
      const totalDias = new Date(anio, mes + 1, 0).getDate();
      const hoyIso = isoDesdeDate(new Date());
      const seleccionIso = (fechaInput.value || '').trim();
      const fragmento = document.createDocumentFragment();

      for (let i = 0; i < desplazamiento; i += 1) {
        const vacio = document.createElement('span');
        vacio.className = 'ser-date-dia ser-date-dia-vacio';
        vacio.setAttribute('aria-hidden', 'true');
        fragmento.appendChild(vacio);
      }

      for (let dia = 1; dia <= totalDias; dia += 1) {
        const iso = anio + '-' + dosDigitos(mes + 1) + '-' + dosDigitos(dia);
        const total = fechasPorIso.get(iso) || 0;
        const boton = document.createElement('button');
        boton.type = 'button';
        let clase = 'ser-date-dia ';
        clase += total > 0 ? 'con-mediciones ' : 'sin-mediciones ';
        if (iso === seleccionIso) clase += 'seleccionado ';
        if (iso === hoyIso) clase += 'hoy ';
        boton.className = clase.trim();
        boton.dataset.fecha = iso;
        boton.dataset.total = String(total);
        boton.setAttribute('role', 'gridcell');
        boton.setAttribute('aria-selected', iso === seleccionIso ? 'true' : 'false');
        const etiqueta = dia + ' de ' + MESES[mes] + ' de ' + anio + ', ' +
          (total > 0 ? total + ' ' + (total === 1 ? 'medición' : 'mediciones') : 'sin mediciones');
        boton.setAttribute('aria-label', etiqueta);
        boton.title = etiqueta;

        const numero = document.createElement('span');
        numero.className = 'ser-date-num';
        numero.textContent = String(dia);
        boton.appendChild(numero);
        if (total > 0) {
          const cuenta = document.createElement('span');
          cuenta.className = 'ser-date-cuenta';
          cuenta.textContent = total > 99 ? '99+' : String(total);
          boton.appendChild(cuenta);
        }
        boton.addEventListener('click', function (evento) {
          evento.preventDefault();
          seleccionarFecha(iso);
        });
        fragmento.appendChild(boton);
      }

      diasEl.innerHTML = '';
      diasEl.appendChild(fragmento);
    }

    function seleccionarFecha(iso) {
      if (!parseIso(iso)) return;
      fechaInput.value = iso;
      actualizarValorFecha();
      fechaInput.dispatchEvent(new Event('change', { bubbles: true }));
      cerrarCalendario(true);
    }

    function limpiarFecha() {
      if ((fechaInput.value || '').trim()) {
        fechaInput.value = '';
        actualizarValorFecha();
        fechaInput.dispatchEvent(new Event('change', { bubbles: true }));
      }
      pintarCalendario();
    }

    function cargarFechas() {
      const token = ++tokenCarga;
      const params = typeof obtenerParams === 'function' ? obtenerParams() : new URLSearchParams();
      const consulta = params ? params.toString() : '';
      actualizarEstado('Cargando fechas...');
      const separador = urlFechas.indexOf('?') === -1 ? '?' : '&';
      const url = urlFechas + (consulta ? separador + consulta : '');
      fetch(url, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin'
      })
        .then(async function (respuesta) {
          let data = {};
          try { data = await respuesta.json(); } catch (e) { data = {}; }
          if (!respuesta.ok || data.status !== 'ok') {
            throw new Error(data.msg || 'No se pudieron cargar las fechas.');
          }
          return data;
        })
        .then(function (data) {
          if (token !== tokenCarga) return;
          const lista = Array.isArray(data.fechas) ? data.fechas : [];
          const nuevoMapa = new Map();
          let ultimaIso = '';
          lista.forEach(function (item) {
            const iso = String(item && item.fecha || '').slice(0, 10);
            if (!parseIso(iso)) return;
            const total = Math.max(0, Number(item.total || 0));
            nuevoMapa.set(iso, total);
            if (!ultimaIso || iso > ultimaIso) ultimaIso = iso;
          });
          fechasPorIso = nuevoMapa;
          const consultaCambio = ultimaConsulta !== consulta;
          ultimaConsulta = consulta;
          if (consultaCambio && !parseIso(fechaInput.value)) {
            const base = parseIso(ultimaIso) || new Date();
            mesVisible = new Date(base.getFullYear(), base.getMonth(), 1);
          }
          if (!mesVisible) {
            const base = parseIso(fechaInput.value) || parseIso(ultimaIso) || new Date();
            mesVisible = new Date(base.getFullYear(), base.getMonth(), 1);
          }
          if (lista.length) {
            actualizarEstado(lista.length + (lista.length === 1 ? ' día con mediciones' : ' días con mediciones'));
          } else {
            actualizarEstado('Sin mediciones para los filtros actuales.');
          }
          pintarCalendario();
        })
        .catch(function (error) {
          if (token !== tokenCarga) return;
          fechasPorIso = new Map();
          actualizarEstado(error && error.message ? error.message : 'No se pudieron cargar las fechas.');
          pintarCalendario();
        });
    }

    function abrirCalendario() {
      if (abierto) return;
      abierto = true;
      popover.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      if (!mesVisible) {
        const seleccion = parseIso(fechaInput.value) || new Date();
        mesVisible = new Date(seleccion.getFullYear(), seleccion.getMonth(), 1);
      }
      pintarCalendario();
      cargarFechas();
    }

    function cerrarCalendario(devolverFoco) {
      if (!abierto) return;
      abierto = false;
      popover.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      if (devolverFoco) {
        try { trigger.focus(); } catch (error) { /* sin foco */ }
      }
    }

    trigger.addEventListener('click', function (evento) {
      evento.preventDefault();
      evento.stopPropagation();
      if (abierto) cerrarCalendario(); else abrirCalendario();
    });
    if (clearBtn) {
      clearBtn.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        limpiarFecha();
        cerrarCalendario();
      });
    }
    if (prevBtn) {
      prevBtn.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        if (!mesVisible) return;
        mesVisible = new Date(mesVisible.getFullYear(), mesVisible.getMonth() - 1, 1);
        pintarCalendario();
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        if (!mesVisible) return;
        mesVisible = new Date(mesVisible.getFullYear(), mesVisible.getMonth() + 1, 1);
        pintarCalendario();
      });
    }
    if (hoyBtn) {
      hoyBtn.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        seleccionarFecha(isoDesdeDate(new Date()));
      });
    }
    if (limpiarBtn) {
      limpiarBtn.addEventListener('click', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        limpiarFecha();
        cerrarCalendario(true);
      });
    }
    document.addEventListener('click', function (evento) {
      if (!abierto) return;
      if (popover.contains(evento.target) || trigger.contains(evento.target) ||
          (clearBtn && clearBtn.contains(evento.target))) return;
      cerrarCalendario();
    });
    document.addEventListener('keydown', function (evento) {
      if (!abierto || evento.key !== 'Escape') return;
      evento.preventDefault();
      cerrarCalendario(true);
    });
    fechaInput.addEventListener('change', function () {
      actualizarValorFecha();
      if (abierto) pintarCalendario();
    });
    actualizarValorFecha();
  }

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
      limpiarNodo(enfermedadBotones);
      const actual = String(seleccionado || '');
      const todas = document.createElement('button');
      todas.type = 'button';
      todas.className = 'ser-enf-btn' + (!actual ? ' is-active' : '');
      todas.dataset.idEnfermedad = '';
      todas.setAttribute('aria-pressed', !actual ? 'true' : 'false');
      todas.title = 'Todas las enfermedades';
      todas.textContent = 'Todas';
      enfermedadBotones.appendChild(todas);
      (enfermedades || []).forEach(function (e) {
        const id = String(e.id || '');
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.className = 'ser-enf-btn' + (actual === id ? ' is-active' : '');
        boton.dataset.idEnfermedad = id;
        boton.setAttribute('aria-pressed', actual === id ? 'true' : 'false');
        boton.title = String(e.codigo || '') + ' · ' + String(e.nombre || '') +
          (e.activo === false ? ' (inactivo)' : '');
        const cod = document.createElement('span');
        cod.className = 'ser-enf-codigo';
        cod.textContent = String(e.codigo || '');
        const nom = document.createElement('span');
        nom.className = 'ser-enf-nombre';
        nom.textContent = String(e.nombre || '');
        boton.appendChild(cod);
        boton.appendChild(nom);
        enfermedadBotones.appendChild(boton);
      });
    }

    function pintarLotes(lotes, seleccionadosPrevios) {
      const previos = new Set((seleccionadosPrevios || []).map(String));
      limpiarNodo(loteSelect);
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
        loteSelect.appendChild(opt);
      });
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
      select.appendChild(opcionSimple('', placeholder, !previo));
      (items || []).forEach(function (item) {
        const valor = valueKey == null
          ? String(item == null ? '' : item)
          : String(item[valueKey] == null ? '' : item[valueKey]);
        if (!valor) return;
        select.appendChild(opcionSimple(valor, labelFn(item), valor === previo));
      });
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
      kitSelect.appendChild(opcionSimple('', 'Todos', !previo));
      (kits || []).forEach(function (kit) {
        const valor = String(kit.id == null ? '' : kit.id);
        if (!valor) return;
        const etiqueta = String(kit.nombre || '') + (kit.activo === false ? ' (inactivo)' : '');
        kitSelect.appendChild(opcionSimple(valor, etiqueta, valor === previo));
      });
      const disponible = Array.from(kitSelect.options).some(function (o) { return o.value === previo; });
      kitSelect.value = previo && disponible ? previo : '';
      return kitSelect.value;
    }

    function pintarFechas(fechas, seleccionPrevia) {
      if (!fechaSelect) return '';
      const previo = String(seleccionPrevia == null ? '' : seleccionPrevia);
      limpiarNodo(fechaSelect);
      fechaSelect.appendChild(opcionSimple('', 'Todas', !previo));
      (fechas || []).forEach(function (f) {
        const iso = String(f && f.fecha || '').slice(0, 10);
        if (!iso) return;
        fechaSelect.appendChild(opcionSimple(iso, f.fecha_display || iso, iso === previo));
      });
      const disponible = Array.from(fechaSelect.options).some(function (o) { return o.value === previo; });
      fechaSelect.value = previo && disponible ? previo : '';
      return fechaSelect.value;
    }

    function pintarCodigos(codigos) {
      if (!codigosList) return;
      limpiarNodo(codigosList);
      (codigos || []).forEach(function (codigo) {
        const texto = String(codigo || '').trim();
        if (!texto) return;
        const opcion = document.createElement('option');
        opcion.value = texto;
        codigosList.appendChild(opcion);
      });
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
        const labFinal = pintarSelect(
          laboratorioSelect, 'Todos', data.laboratorios || [], 'id',
          function (lab) {
            return String(lab.nombre || '') + (lab.activo === false ? ' (inactivo)' : '');
          },
          labPrevio
        );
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
      const params = paramsDesdeSeleccion();
      const consulta = params.toString();
      const url = urlFiltrosDisponibles + (consulta ? '?' + consulta : '');
      fetch(url, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin'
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
        .catch(function () {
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

    // Sincroniza opciones y respeta la regla Kit => Enfermedad al cargar.
    cargarOpciones('inicio');
  }

  // --------------------------------------------------------------------------
  // Pestaña Análisis Enfermedad-Lote (hoja SEROLOGIAS-PRODUCCION)
  // --------------------------------------------------------------------------
  function estiloSerieAnalisis(indice, total) {
    return { fondo: AZUL_BARRA, borde: AZUL_BARRA_BORDE, hover: AZUL_BARRA_HOVER };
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
    idsLotesSeleccionadosAnalisis().forEach(function (id) {
      params.append('lote_ids', String(id));
    });
    if (estadoAnalisis.kitId != null) {
      params.set('kit_id', String(estadoAnalisis.kitId));
    }
    const consulta = params.toString();
    return urlAnalisis + (consulta ? '?' + consulta : '');
  }

  function cargarAnalisis() {
    const token = ++estadoAnalisis.token;
    estadoAnalisis.cargando = true;
    const vacio = document.getElementById('serAnalisisVacio');
    if (vacio) {
      vacio.hidden = false;
      vacio.textContent = 'Cargando analisis...';
    }
    fetch(construirUrlAnalisis(), {
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      credentials: 'same-origin'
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
        estadoAnalisis.kitId = seleccion.kit_id != null
          ? Number(seleccion.kit_id) : null;
        renderizarAnalisis();
      })
      .catch(function (error) {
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
      while (select.firstChild) select.removeChild(select.firstChild);
      lotes.forEach(function (lote) {
        const opt = document.createElement('option');
        opt.value = String(lote.id);
        opt.textContent = 'LOTE ' + String(lote.nombre || '');
        opt.dataset.etiqueta = String(lote.nombre || '');
        opt.dataset.estado = String(lote.estado || 'ACTIVO');
        opt.dataset.prefijo = String(lote.prefijo || 'Otros');
        opt.dataset.fecha = String(lote.fecha_base || '');
        opt.dataset.variedad = String(lote.variedad || '');
        if (seleccionadosSet.has(String(lote.id))) opt.selected = true;
        select.appendChild(opt);
      });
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
    const botonLimpiar = document.getElementById('serAnalisisLimpiarLotes');
    const lotes = (data && data.lotes) || [];
    const series = obtenerSeriesAnalisis(data);
    const seleccion = (data && data.seleccion_actual) || {};
    let ids = Array.isArray(seleccion.lote_ids)
      ? seleccion.lote_ids.map(Number) : [];
    if (!ids.length && seleccion.lote_id != null) {
      ids = [Number(seleccion.lote_id)];
    }
    const nombresPorId = new Map();
    lotes.forEach(function (lote) {
      nombresPorId.set(Number(lote.id), String(lote.nombre || ''));
    });
    series.forEach(function (serie) {
      const id = Number(serie.lote_id);
      if (!nombresPorId.has(id) && serie.lote_nombre) {
        nombresPorId.set(id, String(serie.lote_nombre));
      }
    });
    const idsSeries = series.map(function (serie) { return Number(serie.lote_id); })
      .filter(function (id) { return isFinite(id) && id > 0; });
    const orden = idsSeries.length ? idsSeries : ids;
    const seleccionados = [];
    orden.forEach(function (id) {
      if (isFinite(id) && id > 0 && seleccionados.indexOf(id) === -1) {
        seleccionados.push(id);
      }
    });
    if (contador) {
      contador.textContent = seleccionados.length === 1
        ? '1 lote'
        : seleccionados.length + ' lotes';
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
    if (botonLimpiar) {
      const recienteId = lotes.length ? Number(lotes[0].id) : null;
      botonLimpiar.disabled = !recienteId ||
        (seleccionados.length <= 1 && seleccionados[0] === recienteId);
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
      contenedorEnf.innerHTML = (data.enfermedades || []).map(function (enf) {
        const activa = Number(enf.id) === Number(seleccion.enfermedad_id);
        const vacia = Number(enf.conteo_mediciones || 0) === 0;
        const titulo = enf.codigo + ' · ' + enf.nombre + ' · ' +
          enf.conteo_mediciones + ' mediciones';
        return '<button type="button" class="ser-analisis-enf-btn' +
          (activa ? ' is-active' : '') + (vacia ? ' is-empty' : '') +
          '" data-enfermedad-id="' + escaparHtml(enf.id) +
          '" aria-pressed="' + (activa ? 'true' : 'false') +
          '" title="' + escaparHtml(titulo) + '">' +
          '<strong>' + escaparHtml(enf.codigo) + '</strong>' +
          '<span>' + escaparHtml(enf.nombre) + '</span>' +
          '<em>' + escaparHtml(String(enf.conteo_mediciones)) + ' med.</em></button>';
      }).join('');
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
    const refsEl = document.getElementById('serAnalisisReferencias');
    if (refsEl) {
      refsEl.innerHTML =
        '<span><b>Min:</b> <strong>' + escaparHtml(numeroODash(refs.ref_min, 1)) + '</strong></span>' +
        '<span><b>Promedio MediaG:</b> <strong>' + escaparHtml(numeroODash(refs.ref_prom_pg, 1)) + '</strong></span>' +
        '<span><b>Max:</b> <strong>' + escaparHtml(numeroODash(refs.ref_max, 1)) + '</strong></span>' +
        '<span class="ser-analisis-base">Base: ' +
        escaparHtml(String(refs.total_mediciones_ref || 0)) + ' mediciones / ' +
        escaparHtml(String(refs.total_lotes_ref || 0)) + ' lotes</span>';
    }

    const aviso = document.getElementById('serAnalisisAvisoEscalas');
    if (aviso) aviso.hidden = !seleccion.escalas_mezcladas;

    renderizarGraficoAnalisis();
  }

  function abrirDetalleAnalisis(punto) {
    if (!punto) return;
    const detalle = punto.detalle;
    if (detalle && detalle.id) {
      filasPorId.set(Number(detalle.id), detalle);
      abrirDetalleMedicion(detalle.id);
      return;
    }
    if (punto.medicion_id) abrirDetalleMedicion(punto.medicion_id);
  }

  function ajustarAnchoGraficoAnalisis(cantidadSemanas) {
    const wrap = document.getElementById('serAnalisisChartWrap');
    const scroll = document.getElementById('serAnalisisChartScroll');
    const inner = document.getElementById('serAnalisisChartInner');
    if (!scroll || !inner) return;
    const disponible = scroll.clientWidth || (wrap ? wrap.clientWidth : 0) || 0;
    const total = Math.max(0, Number(cantidadSemanas) || 0);
    const minimoPorSemana = 14;
    const anchoMinimo = total > 0 ? total * minimoPorSemana : 0;
    if (!disponible) {
      inner.style.width = '100%';
      return;
    }
    const ancho = Math.max(disponible, anchoMinimo);
    inner.style.width = Math.round(ancho) + 'px';
  }

  function restablecerAnchoGraficoAnalisis() {
    const scroll = document.getElementById('serAnalisisChartScroll');
    const inner = document.getElementById('serAnalisisChartInner');
    if (inner) inner.style.width = '100%';
    if (scroll) scroll.scrollLeft = 0;
  }

  function contarSemanasGraficadasAnalisis(data) {
    const series = obtenerSeriesAnalisis(data);
    if (!series.length) return 0;
    const listas = series.map(function (serie) {
      return (Array.isArray(serie.puntos) ? serie.puntos : [])
        .map(function (punto) { return Number(punto.semana); })
        .filter(function (semana) { return isFinite(semana); });
    });
    const totalPuntos = listas.reduce(function (acumulado, lista) {
      return acumulado + lista.length;
    }, 0);
    if (!totalPuntos) return 0;
    if (estadoAnalisis.escala !== 'lote') return series.length * 100;
    if (series.length > 1) {
      let minimo = Infinity;
      let maximo = -Infinity;
      listas.forEach(function (lista) {
        lista.forEach(function (semana) {
          if (semana < minimo) minimo = semana;
          if (semana > maximo) maximo = semana;
        });
      });
      if (!isFinite(minimo) || !isFinite(maximo) || maximo < minimo) {
        return series.length * 100;
      }
      return series.length * (maximo - minimo + 1);
    }
    const semanas = listas[0];
    if (!semanas.length) return 100;
    return Math.max.apply(null, semanas) - Math.min.apply(null, semanas) + 1;
  }

  function esLeyendaHtmlAnalisis() {
    return Boolean(
      window.matchMedia && window.matchMedia('(max-width: 992px)').matches
    );
  }

  function actualizarLeyendaHtmlAnalisis(chart) {
    const contenedor = document.getElementById('serAnalisisLeyenda');
    if (!contenedor) return;
    contenedor.querySelectorAll('[data-dataset-index]').forEach(function (boton) {
      const indice = Number(boton.dataset.datasetIndex);
      const visible = chart ? chart.isDatasetVisible(indice) : true;
      boton.classList.toggle('is-off', !visible);
      boton.setAttribute('aria-pressed', visible ? 'true' : 'false');
    });
  }

  function diferenciaPorcentualAnalisis(valor, referencia) {
    const numero = Number(valor);
    const ref = Number(referencia);
    if (!isFinite(numero) || !isFinite(ref) || ref === 0) return null;
    return ((numero - ref) / ref) * 100;
  }

  function formatearDiferenciaAnalisis(valor) {
    if (valor == null || !isFinite(valor)) return '—';
    const signo = valor > 0 ? '+' : (valor < 0 ? '-' : '');
    return signo + Math.abs(valor).toFixed(1) + '%';
  }

  function construirTramosGraficoAnalisis(seriesInfo, escala) {
    const etiquetas = [];
    const metaPuntos = [];
    const datos = [];
    const tramos = [];
    let rangoComun = null;
    if (seriesInfo.length > 1 && escala === 'lote') {
      let minimo = Infinity;
      let maximo = -Infinity;
      seriesInfo.forEach(function (serie) {
        serie.puntos.forEach(function (punto) {
          if (punto.semana < minimo) minimo = punto.semana;
          if (punto.semana > maximo) maximo = punto.semana;
        });
      });
      if (isFinite(minimo) && isFinite(maximo) && maximo >= minimo) {
        rangoComun = { minimo: minimo, maximo: maximo };
      }
    }
    seriesInfo.forEach(function (serie, indice) {
      let semanaInicio = 1;
      let semanaFin = 100;
      if (escala === 'lote') {
        if (rangoComun) {
          semanaInicio = rangoComun.minimo;
          semanaFin = rangoComun.maximo;
        } else if (serie.puntos.length) {
          const semanas = serie.puntos.map(function (punto) {
            return Number(punto.semana);
          }).filter(function (semana) { return isFinite(semana); });
          if (semanas.length) {
            semanaInicio = Math.min.apply(null, semanas);
            semanaFin = Math.max.apply(null, semanas);
          }
        }
      }
      if (!isFinite(semanaInicio) || !isFinite(semanaFin) || semanaFin < semanaInicio) {
        semanaInicio = 1;
        semanaFin = 100;
      }
      const inicioIdx = etiquetas.length;
      for (let semana = semanaInicio; semana <= semanaFin; semana += 1) {
        const punto = serie.mapa.get(semana) || null;
        etiquetas.push(String(semana));
        metaPuntos.push({
          loteIndex: indice,
          loteId: serie.lote_id,
          loteNombre: serie.lote_nombre,
          semana: semana,
          punto: punto
        });
        datos.push(punto && punto.media_g != null ? Number(punto.media_g) : null);
      }
      const finIdx = etiquetas.length - 1;
      tramos.push({
        loteIndex: indice,
        loteId: serie.lote_id,
        loteNombre: serie.lote_nombre,
        inicioIdx: inicioIdx,
        finIdx: finIdx,
        semanaInicio: semanaInicio,
        semanaFin: semanaFin
      });
    });
    return {
      etiquetas: etiquetas,
      metaPuntos: metaPuntos,
      datos: datos,
      tramos: tramos
    };
  }

  function calcularBordesTramosAnalisis(tramos, chart) {
    const area = chart.chartArea;
    const x = chart.scales && chart.scales.x;
    const bordes = [];
    if (!area || !x || !tramos.length) return bordes;
    for (let i = 0; i <= tramos.length; i += 1) {
      if (i === 0) {
        bordes.push(area.left);
      } else if (i === tramos.length) {
        bordes.push(area.right);
      } else {
        const anterior = tramos[i - 1];
        const actual = tramos[i];
        bordes.push(
          (x.getPixelForValue(anterior.finIdx) + x.getPixelForValue(actual.inicioIdx)) / 2
        );
      }
    }
    return bordes;
  }

  function crearPluginComparacionLotesAnalisis(metaGrafico) {
    return {
      id: 'serComparacionLotes',
      beforeDatasetsDraw: function (chart) {
        const area = chart.chartArea;
        const bordes = calcularBordesTramosAnalisis(metaGrafico.tramos, chart);
        if (!area || bordes.length < 2) return;
        const ctx = chart.ctx;
        ctx.save();
        metaGrafico.tramos.forEach(function (tramo, indice) {
          if (indice % 2 !== 1) return;
          ctx.fillStyle = metaGrafico.oscuro
            ? 'rgba(147, 197, 253, 0.032)'
            : 'rgba(37, 99, 235, 0.022)';
          ctx.fillRect(
            bordes[indice],
            area.top,
            bordes[indice + 1] - bordes[indice],
            area.height
          );
        });
        if (metaGrafico.tramos.length > 1) {
          ctx.strokeStyle = metaGrafico.oscuro
            ? 'rgba(184, 195, 207, 0.30)'
            : 'rgba(70, 80, 90, 0.24)';
          ctx.lineWidth = 1;
          ctx.setLineDash([4, 4]);
          for (let i = 1; i < bordes.length - 1; i += 1) {
            ctx.beginPath();
            ctx.moveTo(bordes[i], area.top);
            ctx.lineTo(bordes[i], area.bottom);
            ctx.stroke();
          }
          ctx.setLineDash([]);
        }
        ctx.restore();
      },
      afterDatasetsDraw: function (chart) {
        const area = chart.chartArea;
        const x = chart.scales && chart.scales.x;
        const y = chart.scales && chart.scales.y;
        const bordes = calcularBordesTramosAnalisis(metaGrafico.tramos, chart);
        if (!area || !x || !y || bordes.length < 2) return;
        const ctx = chart.ctx;
        const cantidadLotes = metaGrafico.tramos.length;
        ctx.save();
        metaGrafico.lineasReferencia.forEach(function (linea) {
          const valor = Number(linea.valor);
          if (linea.valor == null || !isFinite(valor)) return;
          if (!chart.isDatasetVisible(linea.datasetIndex)) return;
          const py = y.getPixelForValue(valor);
          if (!isFinite(py)) return;
          ctx.beginPath();
          ctx.strokeStyle = linea.color;
          ctx.lineWidth = 2;
          ctx.setLineDash([]);
          ctx.moveTo(area.left, py);
          ctx.lineTo(area.right, py);
          ctx.stroke();
        });
        ctx.strokeStyle = metaGrafico.oscuro
          ? 'rgba(184, 195, 207, 0.42)'
          : 'rgba(70, 80, 90, 0.34)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(area.left, area.bottom);
        ctx.lineTo(area.right, area.bottom);
        ctx.stroke();
        const inicioZonaSuperior = Math.max(2, area.top - 28);
        if (cantidadLotes > 1) {
          ctx.strokeStyle = metaGrafico.oscuro
            ? 'rgba(184, 195, 207, 0.68)'
            : 'rgba(70, 80, 90, 0.64)';
          ctx.lineWidth = 1.5;
          ctx.setLineDash([]);
          for (let i = 1; i < bordes.length - 1; i += 1) {
            ctx.beginPath();
            ctx.moveTo(bordes[i], inicioZonaSuperior);
            ctx.lineTo(bordes[i], area.top);
            ctx.stroke();
          }
        }
        const yNombreLote = Math.max(12, area.top - 15);
        ctx.font = '700 11px system-ui, -apple-system, "Segoe UI", Arial, sans-serif';
        ctx.fillStyle = metaGrafico.colorTexto;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        metaGrafico.tramos.forEach(function (tramo, indice) {
          const izquierda = bordes[indice];
          const derecha = bordes[indice + 1];
          const centro = izquierda + (derecha - izquierda) / 2;
          ctx.fillText(
            String(tramo.loteNombre || ''),
            centro,
            yNombreLote,
            Math.max(20, derecha - izquierda - 10)
          );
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

    const seriesRaw = obtenerSeriesAnalisis(data);
    const nombresLotes = new Map();
    ((data && data.lotes) || []).forEach(function (lote) {
      nombresLotes.set(Number(lote.id), String(lote.nombre || ''));
    });
    const seriesInfo = seriesRaw.map(function (serie, indice) {
      const loteId = Number(serie.lote_id);
      const nombre = String(
        serie.lote_nombre || nombresLotes.get(loteId) || loteId || ''
      );
      const puntos = (Array.isArray(serie.puntos) ? serie.puntos : [])
        .map(function (punto) {
          return Object.assign({}, punto, { semana: Number(punto.semana) });
        })
        .filter(function (punto) { return isFinite(punto.semana); })
        .sort(function (a, b) { return a.semana - b.semana; });
      const mapa = new Map();
      puntos.forEach(function (punto) { mapa.set(punto.semana, punto); });
      return {
        lote_id: loteId,
        lote_nombre: nombre,
        indice: indice,
        puntos: puntos,
        mapa: mapa
      };
    });
    const totalPuntos = seriesInfo.reduce(function (acumulado, serie) {
      return acumulado + serie.puntos.length;
    }, 0);
    const leyendaHtml = document.getElementById('serAnalisisLeyenda');
    if (!seriesInfo.length || !totalPuntos) {
      restablecerAnchoGraficoAnalisis();
      if (leyendaHtml) leyendaHtml.hidden = true;
      if (vacio) {
        vacio.hidden = false;
        vacio.textContent = 'No hay mediciones activas para la seleccion actual.';
      }
      return;
    }
    if (vacio) vacio.hidden = true;

    const usarLeyendaHtml = esLeyendaHtmlAnalisis();
    if (leyendaHtml) leyendaHtml.hidden = !usarLeyendaHtml;
    const escala = estadoAnalisis.escala === 'lote' ? 'lote' : '1-100';
    const construccion = construirTramosGraficoAnalisis(seriesInfo, escala);
    const labels = construccion.etiquetas;
    const metaPuntos = construccion.metaPuntos;
    const datosBarras = construccion.datos;
    const tramos = construccion.tramos;
    ajustarAnchoGraficoAnalisis(labels.length);
    const refs = data.referencias_historicas || {};
    const datosMax = labels.map(function () {
      return refs.ref_max != null ? Number(refs.ref_max) : null;
    });
    const datosProm = labels.map(function () {
      return refs.ref_prom_pg != null ? Number(refs.ref_prom_pg) : null;
    });
    const datosMin = labels.map(function () {
      return refs.ref_min != null ? Number(refs.ref_min) : null;
    });

    const color = coloresTema();
    const oscuro = temaOscuro();
    const colorMax = '#DC2626';
    const colorProm = '#16A34A';
    const colorMin = '#D97706';

    const datasets = [
      {
        type: 'bar',
        label: 'MediaG (PG)',
        data: datosBarras,
        backgroundColor: AZUL_BARRA,
        borderColor: AZUL_BARRA_BORDE,
        hoverBackgroundColor: AZUL_BARRA_HOVER,
        borderWidth: 1,
        borderRadius: 2,
        maxBarThickness: 26,
        categoryPercentage: 1,
        barPercentage: 0.95,
        minBarLength: 2,
        order: 1
      },
      {
        type: 'line',
        label: 'Max',
        data: datosMax,
        borderColor: colorMax,
        backgroundColor: colorMax,
        borderWidth: 2,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: false,
        tension: 0,
        spanGaps: true,
        order: 2
      },
      {
        type: 'line',
        label: 'Promedio MediaG',
        data: datosProm,
        borderColor: colorProm,
        backgroundColor: colorProm,
        borderWidth: 2,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: false,
        tension: 0,
        spanGaps: true,
        order: 3
      },
      {
        type: 'line',
        label: 'Min',
        data: datosMin,
        borderColor: colorMin,
        backgroundColor: colorMin,
        borderWidth: 2,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: false,
        tension: 0,
        spanGaps: true,
        order: 4
      }
    ];
    const metaGrafico = {
      tramos: tramos,
      metaPuntos: metaPuntos,
      totalCategorias: labels.length,
      colorTexto: color.text,
      oscuro: oscuro,
      lineasReferencia: [
        { datasetIndex: 1, valor: refs.ref_max, color: colorMax },
        { datasetIndex: 2, valor: refs.ref_prom_pg, color: colorProm },
        { datasetIndex: 3, valor: refs.ref_min, color: colorMin }
      ]
    };

    graficos.analisis = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: datasets
      },
      plugins: [crearPluginComparacionLotesAnalisis(metaGrafico)],
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        layout: { padding: { top: 30, right: 10, bottom: 6, left: 4 } },
        scales: {
          x: {
            position: 'bottom',
            offset: true,
            grid: { display: false, drawBorder: false },
            border: { display: true, color: color.grid },
            ticks: {
              display: true,
              color: color.text,
              font: { size: 9 },
              minRotation: 90,
              maxRotation: 90,
              padding: 3,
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
              text: 'Semanas',
              color: color.text,
              font: { size: 10, weight: '600' },
              padding: 4
            }
          },
          y: {
            beginAtZero: true,
            grid: { color: color.grid, drawBorder: false },
            ticks: {
              color: color.text,
              font: { size: 10 },
              callback: function (valor) { return formatMiles(valor); }
            },
            title: {
              display: true,
              text: 'MediaG (PG)',
              color: color.text,
              font: { size: 10, weight: '600' }
            }
          }
        },
        plugins: {
          legend: {
            display: !usarLeyendaHtml,
            position: 'right',
            align: 'center',
            labels: {
              color: color.text,
              boxWidth: 12,
              boxHeight: 8,
              font: { size: 11 },
              sort: function (a, b) {
                const indiceA = a.datasetIndex == null ? 0 : a.datasetIndex;
                const indiceB = b.datasetIndex == null ? 0 : b.datasetIndex;
                return indiceA - indiceB;
              }
            }
          },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            filter: function (item) {
              if (item.datasetIndex !== 0) return false;
              const info = metaPuntos[item.dataIndex];
              return Boolean(info && info.punto && info.punto.media_g != null);
            },
            callbacks: {
              title: function (items) {
                if (!items || !items.length) return '';
                const info = metaPuntos[items[0].dataIndex];
                if (!info) return '';
                return 'LOTE ' + info.loteNombre + ' · Semana ' + info.semana;
              },
              label: function (ctx) {
                if (ctx.datasetIndex !== 0) return '';
                const info = metaPuntos[ctx.dataIndex];
                const punto = info ? info.punto : null;
                if (!info || !punto) return '';
                const diferencia = diferenciaPorcentualAnalisis(
                  punto.media_g, refs.ref_prom_pg
                );
                return [
                  'Lote: ' + info.loteNombre,
                  'Semana: ' + info.semana,
                  'Fecha: ' + (punto.fecha_display || punto.fecha || '—'),
                  'Código: ' + (punto.codigo_historia || '—'),
                  'MediaG (PG): ' + numeroODash(punto.media_g, 2),
                  '%CV: ' + (punto.cv_pct != null
                    ? numeroODash(punto.cv_pct, 2) + '%' : '—'),
                  'Min: ' + numeroODash(punto.minimo, 2),
                  'Max: ' + numeroODash(punto.maximo, 2),
                  'Kit: ' + (punto.kit_nombre || '—'),
                  'Diferencia vs Promedio MediaG: ' +
                    formatearDiferenciaAnalisis(diferencia)
                ];
              }
            }
          })
        },
        onClick: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          if (!activos || !activos.length) return;
          const activo = activos[0];
          if (activo.datasetIndex !== 0) return;
          const info = metaPuntos[activo.index];
          if (info && info.punto) abrirDetalleAnalisis(info.punto);
        },
        onHover: function (evento, elementos, chart) {
          const activos = chart.getElementsAtEventForMode(
            evento, 'nearest', { intersect: true }, true
          );
          const sobreBarra = activos.length > 0 && activos[0].datasetIndex === 0 &&
            Boolean(metaPuntos[activos[0].index] && metaPuntos[activos[0].index].punto);
          chart.canvas.style.cursor = sobreBarra ? 'pointer' : 'default';
        }
      }
    });
    canvas.setAttribute(
      'aria-label',
      'Grafico de MediaG por semana con ' + seriesInfo.length +
      ' lote(s) consecutivo(s) y referencias historicas Min, Promedio MediaG y Max'
    );
    actualizarLeyendaHtmlAnalisis(graficos.analisis);
  }

  function actualizarUrlVista(vista) {
    try {
      const url = new URL(window.location.href);
      if (vista === 'analisis') url.searchParams.set('vista', 'analisis');
      else url.searchParams.delete('vista');
      if (url.href !== window.location.href) {
        window.history.pushState({ vista: vista }, '', url.href);
      }
    } catch (error) {
      /* Sin History API: la vista sigue funcionando en memoria. */
    }
  }

  function mostrarVistaSerologias(vista, actualizarUrl) {
    const esAnalisis = vista === 'analisis';
    estadoAnalisis.vistaActual = esAnalisis ? 'analisis' : 'listado';
    const panelListado = document.getElementById('serVistaListado');
    const panelAnalisis = document.getElementById('serVistaAnalisis');
    if (panelListado) panelListado.hidden = esAnalisis;
    if (panelAnalisis) panelAnalisis.hidden = !esAnalisis;
    document.querySelectorAll('.ser-tab-vista').forEach(function (boton) {
      const activo = boton.dataset.vista === estadoAnalisis.vistaActual;
      boton.classList.toggle('is-active', activo);
      boton.setAttribute('aria-selected', activo ? 'true' : 'false');
    });
    if (actualizarUrl) actualizarUrlVista(estadoAnalisis.vistaActual);
    if (esAnalisis) {
      if (!estadoAnalisis.datos && !estadoAnalisis.cargando) cargarAnalisis();
      else if (estadoAnalisis.datos) window.setTimeout(renderizarGraficoAnalisis, 30);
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
        const boton = evento.target.closest('[data-enfermedad-id]');
        if (!boton) return;
        const id = Number(boton.dataset.enfermedadId);
        if (!id || id === estadoAnalisis.enfermedadId) return;
        estadoAnalisis.enfermedadId = id;
        estadoAnalisis.loteIds = [];
        estadoAnalisis.kitId = null;
        cargarAnalisis();
      });
    }
    const kitSelect = document.getElementById('serAnalisisKit');
    if (kitSelect) {
      kitSelect.addEventListener('change', function () {
        const valor = kitSelect.value;
        estadoAnalisis.kitId = valor ? Number(valor) : null;
        estadoAnalisis.loteIds = [];
        cargarAnalisis();
      });
    }
    const loteSelect = document.getElementById('serAnalisisLotes');
    if (loteSelect) {
      loteSelect.addEventListener('change', function () {
        const anteriores = idsLotesSeleccionadosAnalisis();
        const lotes = (estadoAnalisis.datos && estadoAnalisis.datos.lotes) || [];
        let ids = leerLotesSeleccionadosSelect();
        if (!ids.length && lotes.length) {
          const reciente = Number(lotes[0].id);
          if (reciente) {
            ids = [reciente];
            aplicarSeleccionLotesAnalisis(ids);
          }
        }
        if (!ids.length) return;
        const igual = ids.length === anteriores.length &&
          ids.every(function (id, indice) { return id === anteriores[indice]; });
        if (igual) return;
        estadoAnalisis.loteIds = ids;
        cargarAnalisis();
      });
    }
    const chipsLotes = document.getElementById('serAnalisisLotesChips');
    if (chipsLotes) {
      chipsLotes.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-quitar-lote]');
        if (!boton) return;
        const id = Number(boton.dataset.quitarLote);
        if (!id) return;
        const lotes = (estadoAnalisis.datos && estadoAnalisis.datos.lotes) || [];
        let ids = idsLotesSeleccionadosAnalisis().filter(function (actual) {
          return actual !== id;
        });
        if (!ids.length && lotes.length) {
          ids = [Number(lotes[0].id)];
        }
        if (!ids.length) return;
        aplicarSeleccionLotesAnalisis(ids);
        cargarAnalisis();
      });
    }
    const botonLimpiar = document.getElementById('serAnalisisLimpiarLotes');
    if (botonLimpiar) {
      botonLimpiar.addEventListener('click', function () {
        const lotes = (estadoAnalisis.datos && estadoAnalisis.datos.lotes) || [];
        if (!lotes.length) return;
        const reciente = Number(lotes[0].id);
        if (!reciente) return;
        const actuales = idsLotesSeleccionadosAnalisis();
        if (actuales.length === 1 && actuales[0] === reciente) return;
        aplicarSeleccionLotesAnalisis([reciente]);
        cargarAnalisis();
      });
    }
    const botonesEscala = document.querySelectorAll('.ser-analisis-escala-btn');
    botonesEscala.forEach(function (boton) {
      boton.addEventListener('click', function () {
        estadoAnalisis.escala = boton.dataset.escala === 'lote' ? 'lote' : '1-100';
        botonesEscala.forEach(function (otro) {
          const activo = otro === boton;
          otro.classList.toggle('is-active', activo);
          otro.setAttribute('aria-pressed', activo ? 'true' : 'false');
        });
        renderizarGraficoAnalisis();
      });
    });
    const leyendaHtml = document.getElementById('serAnalisisLeyenda');
    if (leyendaHtml) {
      leyendaHtml.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-dataset-index]');
        if (!boton || !graficos.analisis) return;
        const indice = Number(boton.dataset.datasetIndex);
        if (!isFinite(indice)) return;
        const visible = graficos.analisis.isDatasetVisible(indice);
        graficos.analisis.setDatasetVisibility(indice, !visible);
        graficos.analisis.update();
        actualizarLeyendaHtmlAnalisis(graficos.analisis);
      });
    }
    window.addEventListener('popstate', function () {
      const vista = new URLSearchParams(window.location.search).get('vista') === 'analisis'
        ? 'analisis' : 'listado';
      mostrarVistaSerologias(vista, false);
    });
    window.addEventListener('resize', function () {
      if (!graficos.analisis) return;
      const angosto = esLeyendaHtmlAnalisis();
      const leyendaHtmlActiva = !graficos.analisis.options.plugins.legend.display;
      const datos = estadoAnalisis.datos;
      if (datos) {
        ajustarAnchoGraficoAnalisis(contarSemanasGraficadasAnalisis(datos));
      }
      window.clearTimeout(temporizadorResizeAnalisis);
      temporizadorResizeAnalisis = window.setTimeout(function () {
        if (!graficos.analisis) return;
        if (angosto !== leyendaHtmlActiva) {
          if (estadoAnalisis.datos) renderizarGraficoAnalisis();
          return;
        }
        try { graficos.analisis.resize(); } catch (error) { /* grafico oculto */ }
      }, 80);
    });
    const vistaInicial = (
      pagina.dataset.vistaInicial === 'analisis' ||
      new URLSearchParams(window.location.search).get('vista') === 'analisis'
    ) ? 'analisis' : 'listado';
    mostrarVistaSerologias(vistaInicial, false);
  }

  function iniciarTema() {
    if (typeof MutationObserver === 'undefined') return;
    const observador = new MutationObserver(function () {
      renderizarResumen();
      crearGraficosLaterales();
      if (estadoAnalisis.datos) renderizarGraficoAnalisis();
      if (estadoDetalle && modalMedicionEl && modalMedicionEl.classList.contains('show')) {
        crearGraficoDetalle(estadoDetalle);
      }
      if (estadoBloque && modalBloqueEl && modalBloqueEl.classList.contains('show')) {
        crearGraficosBloque(estadoBloque);
      }
    });
    observador.observe(document.documentElement, { attributes: true, attributeFilter: ['data-bs-theme'] });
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

    function aplicarEstado() {
      grupos.forEach(function (item) {
        const activo = !!estado[item.grupo];
        tabla.classList.toggle(item.clase, activo);
        if (item.boton) {
          item.boton.classList.toggle('is-active', activo);
          item.boton.setAttribute('aria-pressed', activo ? 'true' : 'false');
        }
      });
      actualizarOffsetSticky();
      actualizarScrollTabla();
      window.requestAnimationFrame(function () {
        actualizarOffsetSticky();
        actualizarScrollTabla();
        programarAjusteLaterales();
      });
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
    window.addEventListener('resize', function () {
      actualizarOffsetSticky();
      actualizarScrollTabla();
    });
    if (typeof ResizeObserver !== 'undefined') {
      const observadorToolbar = new ResizeObserver(function () {
        actualizarOffsetSticky();
      });
      observadorToolbar.observe(toolbar);
    }
    if (document.fonts && document.fonts.ready && typeof document.fonts.ready.then === 'function') {
      document.fonts.ready.then(function () {
        actualizarOffsetSticky();
        actualizarScrollTabla();
      }).catch(function () {});
    }
    aplicarEstado();
  }

  function iniciar() {
    iniciarAccionesPagina();
    iniciarFiltros();
    iniciarControlesTabla();
    renderizarResumen();
    crearGraficosLaterales();
    iniciarTema();
    iniciarAnalisis();
    window.addEventListener('resize', programarAjusteLaterales);
    window.addEventListener('resize', ocultarTooltipsResumen);
    window.addEventListener('scroll', ocultarTooltipsResumen, true);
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
