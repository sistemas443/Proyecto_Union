/* Listado histórico de Serologías: bloques tipo Excel, gráficos y modales. */
(function () {
  'use strict';

  const pagina = document.getElementById('serPaginaListado');
  if (!pagina) return;

  const apiBase = pagina.dataset.apiMediciones || '/api/serologias/mediciones';
  const puedeEditar = pagina.dataset.puedeEditar === '1';
  const puedeAnular = pagina.dataset.puedeAnular === '1';

  let datosVista = { filas: [], bloques: [], pares_enfermedad_kit: 0 };
  const datosEl = document.getElementById('serDatosVista');
  if (datosEl) {
    try {
      datosVista = JSON.parse(datosEl.textContent || '{}');
    } catch (error) {
      datosVista = { filas: [], bloques: [], pares_enfermedad_kit: 0 };
    }
  }
  datosVista.filas = Array.isArray(datosVista.filas) ? datosVista.filas : [];
  datosVista.bloques = Array.isArray(datosVista.bloques) ? datosVista.bloques : [];

  const filasPorId = new Map();
  datosVista.filas.forEach(function (fila) {
    filasPorId.set(Number(fila.id), fila);
  });
  const bloquesPorClave = new Map();
  datosVista.bloques.forEach(function (bloque) {
    bloquesPorClave.set(String(bloque.clave), bloque);
  });

  const LABELS_HIST = Array.from({ length: 19 }, function (_, i) { return String(i); });
  const AZUL_BARRA = '#2563EB';
  const AZUL_BARRA_BORDE = '#1D4ED8';
  const AZUL_BARRA_HOVER = '#1E40AF';
  const AZUL_PALETA = ['#93C5FD', '#60A5FA', '#3B82F6', '#2563EB', '#1D4ED8', '#1E40AF', '#1E3A8A'];
  const BREAKPOINT_LATERAL = 1100;
  const ALTURA_LATERAL_MIN = 135;
  const ALTURA_LATERAL_MAX = 240;
  const ALTURA_LATERAL_APILADA = 156;
  const graficos = {
    resumenHist: null,
    resumenEvolucion: null,
    detalle: null,
    bloqueHist: null,
    bloqueEvolucion: null,
    laterales: []
  };
  let estadoDetalle = null;
  let estadoBloque = null;
  let observadorResizeBloques = null;
  let temporizadorAjusteLaterales = null;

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
          escaparHtml(String(prefijo || 'g') + indice) + ': ' + valor + ' aves</title>' +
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

  function urlAdjunto(idAdjunto) {
    const tpl = pagina.dataset.urlAdjuntoTpl || '';
    return tpl.replace(/\/0$/, '/' + encodeURIComponent(String(idAdjunto)));
  }

  function temaOscuro() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark';
  }

  function colorSemana(indice, total) {
    return AZUL_PALETA[indice % AZUL_PALETA.length];
  }

  function destruirGrafico(clave) {
    if (graficos[clave]) {
      graficos[clave].destroy();
      graficos[clave] = null;
    }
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

  function promedio(lista) {
    if (!lista.length) return null;
    const suma = lista.reduce(function (a, b) { return a + b; }, 0);
    return suma / lista.length;
  }

  function calcularEvolucion(filas) {
    const mapa = new Map();
    filas.forEach(function (fila) {
      const semana = Number(fila.semana);
      if (!mapa.has(semana)) {
        mapa.set(semana, { pg: [], min: [], max: [], cv: [] });
      }
      const acumulado = mapa.get(semana);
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
    if (modo === 'semana') {
      const semanas = Array.from(new Set(filas.map(function (f) { return Number(f.semana); })))
        .sort(function (a, b) { return a - b; });
      return {
        labels: LABELS_HIST,
        datasets: semanas.map(function (semana, indice) {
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
            backgroundColor: colorSemana(indice, semanas.length),
            borderColor: AZUL_BARRA_BORDE,
            hoverBackgroundColor: AZUL_BARRA_HOVER,
            borderWidth: 1,
            borderRadius: 2,
            borderSkipped: false,
            stack: 'semanas'
          };
        }),
        semanas: semanas
      };
    }

    const totales = Array(19).fill(0);
    filas.forEach(function (fila) {
      (fila.histograma || []).forEach(function (valor, i) {
        totales[i] += Number(valor) || 0;
      });
    });
    const color = coloresTema();
    return {
      labels: LABELS_HIST,
      datasets: [{
        label: 'Aves (total filtrado)',
        data: totales,
        backgroundColor: AZUL_BARRA,
        borderColor: AZUL_BARRA_BORDE,
        hoverBackgroundColor: AZUL_BARRA_HOVER,
        borderWidth: 1,
        borderRadius: 3,
        maxBarThickness: 34
      }],
      totales: totales
    };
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
      if (esSemana) {
        leyenda.textContent = 'Comparación por semana/edad: ' + datos.semanas.length +
          ' semana' + (datos.semanas.length === 1 ? '' : 's') +
          ' apilada' + (datos.semanas.length === 1 ? '' : 's') + ' en cada grupo de título.';
      } else {
        const total = (datos.totales || []).reduce(function (a, b) { return a + b; }, 0);
        let maximo = 0;
        let indiceMax = 0;
        (datos.totales || []).forEach(function (valor, i) {
          if (valor > maximo) { maximo = valor; indiceMax = i; }
        });
        leyenda.textContent = 'Total filtrado: ' + formatMiles(total) +
          ' aves · Grupo predominante: g' + indiceMax + ' (' + formatMiles(maximo) + ' aves).';
      }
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
            title: { display: true, text: 'Aves', color: color.text, font: { size: 10, weight: '600' } }
          }
        },
        plugins: {
          legend: {
            display: esSemana,
            position: 'bottom',
            labels: { color: color.text, boxWidth: 10, boxHeight: 10, font: { size: 10 } }
          },
          tooltip: Object.assign(opcionesTooltipBase(color), {
            callbacks: {
              title: function (items) {
                return 'Grupo g' + (items[0] ? items[0].label : '');
              },
              label: function (ctx) {
                return ctx.dataset.label + ': ' + formatMiles(ctx.parsed.y) + ' aves';
              },
              footer: function (items) {
                if (!items.length) return '';
                const total = items.reduce(function (a, item) { return a + (Number(item.parsed.y) || 0); }, 0);
                return 'Total del grupo: ' + formatMiles(total) + ' aves';
              }
            }
          })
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
          tooltip: Object.assign(opcionesTooltipBase(color), {
            callbacks: {
              title: function (items) {
                if (!items.length) return '';
                const idx = items[0].dataIndex;
                const n = evolucion.n && evolucion.n[idx] ? evolucion.n[idx] : 0;
                return 'Edad ' + evolucion.labels[idx] + (n ? ' (n=' + n + ')' : '');
              },
              label: function (ctx) {
                const idx = ctx.dataIndex;
                return [
                  'PG (MediaG): ' + numeroODash(evolucion.pg[idx]),
                  'Mín: ' + numeroODash(evolucion.minimo[idx]),
                  'Máx: ' + numeroODash(evolucion.maximo[idx]),
                  '% CV: ' + numeroODash(evolucion.cv[idx], 1) + '%'
                ];
              }
            }
          })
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
    document.querySelectorAll('.ser-bloques .ser-xls-table').forEach(function (tabla) {
      observadorResizeBloques.observe(tabla);
    });
  }

  function crearGraficosLaterales() {
    destruirGraficosLaterales();
    if (typeof Chart === 'undefined') return;
    ajustarAlturaGraficosLaterales();
    document.querySelectorAll('.js-grafico-pg-bloque').forEach(function (canvas) {
      const clave = canvas.dataset ? canvas.dataset.bloqueId : '';
      const filas = filasDelBloque(clave);
      if (!filas.length) return;
      const configPG = crearConfigPGMediciones(filas, true);
      try {
        const chart = new Chart(canvas, {
          type: 'bar',
          data: configPG.data,
          options: configPG.options
        });
        graficos.laterales.push(chart);
      } catch (error) {
        /* Un canvas sin dimensiones no debe romper el listado. */
      }
    });
    iniciarResizeObserverLaterales();
  }

  // --------------------------------------------------------------------------
  // Modal de detalle de una evaluación individual
  // --------------------------------------------------------------------------
  const modalMedicionEl = document.getElementById('serModalMedicion');
  const modalMedicionBody = document.getElementById('serModalMedicionBody');
  const modalMedicionTitulo = document.getElementById('serModalMedicionTitulo');
  const modalBloqueEl = document.getElementById('serModalBloque');
  const modalBloqueBody = document.getElementById('serModalBloqueBody');
  const modalBloqueTitulo = document.getElementById('serModalBloqueTitulo');
  const modalMedicion = modalMedicionEl && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(modalMedicionEl) : null;
  const modalBloque = modalBloqueEl && window.bootstrap
    ? window.bootstrap.Modal.getOrCreateInstance(modalBloqueEl) : null;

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
    if (!fila.activa || !puedeEditar) return '';
    return '<a class="ser-btn ser-btn-ghost ser-btn-sm" href="' + escaparHtml(urlEditar(fila.id)) +
      '"><i class="bx bx-pencil"></i> Editar</a>';
  }

  function botonAnular(fila) {
    if (!fila.activa || !puedeAnular) return '';
    return '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-sm js-anular"' +
      ' data-id="' + escaparHtml(fila.id) + '"' +
      ' data-codigo="' + escaparHtml(fila.codigo_historia) + '"' +
      ' data-lote="' + escaparHtml(fila.lote) + '"' +
      ' data-semana="' + escaparHtml(fila.semana) + '"' +
      ' data-enfermedad="' + escaparHtml(fila.enfermedad_codigo) + '"' +
      ' data-kit="' + escaparHtml(fila.kit_nombre) + '"' +
      ' data-fecha="' + escaparHtml(fila.fecha_display) + '">' +
      '<i class="bx bx-trash"></i> Eliminar</button>';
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
            grid: { display: false },
            ticks: {
              color: color.text,
              font: { size: compacta ? 10 : 9 },
              maxRotation: 0,
              autoSkip: true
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
          label: 'Aves',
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
            title: { display: true, text: 'Aves', color: color.text, font: { size: 10, weight: '600' } }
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
                return formatMiles(ctx.parsed.y) + ' aves';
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

  function abrirDetalleMedicion(id) {
    const fila = filasPorId.get(Number(id));
    if (!fila || !modalMedicionEl || !modalMedicionBody || !modalMedicion) return;

    estadoDetalle = fila;
    if (modalMedicionTitulo) {
      modalMedicionTitulo.textContent = 'Evaluación ' + fila.codigo_historia +
        ' · Lote ' + fila.lote;
    }

    const estado = fila.activa
      ? 'Activa'
      : 'Anulada' + (fila.motivo_anulacion ? ' · Motivo: ' + fila.motivo_anulacion : '');
    const enfermedad = [fila.enfermedad_codigo, fila.enfermedad_nombre].filter(Boolean).join(' · ');
    const granja = granjaVariedad(fila);
    const trazabilidad = 'Creado por: ' + (fila.creado_por_display || '—') +
      ' · Creado en: ' + (fila.creado_en_display || '—');
    const acciones = [
      botonesPdf(fila),
      botonEditar(fila),
      botonAnular(fila)
    ].filter(Boolean).join('');
    const tieneAcciones = fila.id_adjunto || (fila.activa && puedeEditar) || (fila.activa && puedeAnular);

    const sinPositividad = fila.muestras_negativas == null &&
      fila.muestras_dudosas == null && fila.muestras_positivas == null;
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

    const cardEstadistica = tarjetaDetalle(
      'Estadística completa', 'bx-bar-chart-alt-2',
      '<div class="ser-detalle-grid">' +
        itemDetalle('PG (MediaG)', textoDetalle(fila.media_g_fmt)) +
        itemDetalle('Media aritmética', textoDetalle(fila.media_aritmetica_fmt)) +
        itemDetalle('Desviación estándar (SD)', textoDetalle(fila.desviacion_estandar_fmt)) +
        itemDetalle('% CV', textoDetalle(fila.cv_pct_fmt)) +
        itemDetalle('Mín', textoDetalle(fila.minimo_fmt)) +
        itemDetalle('Máx', textoDetalle(fila.maximo_fmt)) +
        itemDetalle('Cut-off S/P', textoDetalle(fila.cutoff_sp)) +
      '</div>'
    );

    const cardLaboratorio = tarjetaDetalle(
      'Fechas de laboratorio', 'bxs-flask',
      '<div class="ser-detalle-grid ser-detalle-grid-3">' +
        itemDetalle('Fecha ingreso laboratorio', textoDetalle(fila.fecha_ingreso_lab_display)) +
        itemDetalle('Fecha análisis laboratorio', textoDetalle(fila.fecha_analisis_lab_display)) +
        itemDetalle('Fecha emisión laboratorio', textoDetalle(fila.fecha_emision_lab_display)) +
      '</div>'
    );

    const cardContexto = tarjetaDetalle(
      'Contexto sanitario', 'bx-building-house',
      '<div class="ser-detalle-grid">' +
        itemDetalle('Granja / Sede', textoDetalle(fila.granja_sede)) +
        itemDetalle('PDF adjunto', textoDetalle(fila.adjunto_nombre || 'Sin PDF adjunto'), true) +
      '</div>' +
      '<div class="ser-detalle-obs">' +
        '<p class="ser-detalle-obs-titulo">Observaciones</p>' +
        '<div>' + escaparHtml(fila.observaciones || 'Sin observaciones.') + '</div>' +
      '</div>'
    );

    const cardTrazabilidad = tarjetaDetalle(
      'Trazabilidad', 'bx-time',
      '<div class="ser-detalle-grid">' +
        itemDetalle('Quien diligencia', fila.quien_diligencia_nombre || '-') +
        itemDetalle('Tecnico', fila.tecnico_nombre || '-') +
        itemDetalle('Creado por', textoDetalle(fila.creado_por_display)) +
        itemDetalle('Creado en', textoDetalle(fila.creado_en_display)) +
        itemDetalle('Actualizado en', textoDetalle(fila.actualizado_en_display)) +
      '</div>'
    );

    modalMedicionBody.innerHTML =
      '<div class="ser-detalle-grid">' +
        itemDetalle('Fecha', fila.fecha_display) +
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
        itemDetalle('Estado', estado) +
        itemDetalle('Trazabilidad', trazabilidad, true) +
      '</div>' +
      '<div class="ser-detalle-cards">' +
        cardPositividad +
        cardEstadistica +
        cardLaboratorio +
        cardContexto +
        cardTrazabilidad +
      '</div>' +
      '<div class="ser-modal-subtitle"><i class="bx bx-bar-chart-alt-2"></i> Histograma 0–18 de la medición</div>' +
      '<div class="ser-detalle-chart-wrap">' +
        '<canvas id="serGraficoDetalleMedicion" role="img" aria-label="Histograma de grupos 0 a 18 de la medición"></canvas>' +
      '</div>' +
      '<div class="ser-detalle-acciones">' +
        (tieneAcciones ? acciones : '<span class="ser-detalle-nota">Sin acciones adicionales disponibles para tu rol.</span>') +
      '</div>';

    if (!modalMedicionEl.classList.contains('show')) {
      modalMedicion.show();
    } else if (estadoDetalle) {
      window.setTimeout(function () { crearGraficoDetalle(estadoDetalle); }, 40);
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
            label: 'Aves acumuladas',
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
              title: { display: true, text: 'Aves', color: color.text, font: { size: 10, weight: '600' } }
            }
          },
          plugins: {
            legend: { display: false },
            tooltip: Object.assign(opcionesTooltipBase(color), {
              callbacks: {
                title: function (items) { return 'Grupo g' + (items[0] ? items[0].label : ''); },
                label: function (ctx) { return 'Total: ' + formatMiles(ctx.parsed.y) + ' aves'; }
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

  function abrirBloque(clave) {
    const bloque = bloquesPorClave.get(String(clave));
    if (!bloque || !modalBloqueEl || !modalBloqueBody || !modalBloque) return;
    const filas = filasDelBloque(clave);
    estadoBloque = { bloque: bloque, filas: filas };

    if (modalBloqueTitulo) {
      modalBloqueTitulo.textContent = 'LOTE ' + bloque.lote + ' · ' +
        bloque.enfermedad_codigo + ' · Kit ' + bloque.kit_nombre;
    }

    const laboratorios = (bloque.laboratorios || []).join(', ');
    const cabecera = [
      '<span class="ser-block-lote"><i class="bx bx-package"></i> LOTE ' + escaparHtml(bloque.lote) + '</span>',
      '<span class="ser-block-chip ser-block-chip-enf"><i class="bx bx-test-tube"></i> ' +
        escaparHtml(bloque.enfermedad_codigo + ' · ' + bloque.enfermedad_nombre) + '</span>',
      '<span class="ser-block-chip ser-block-chip-kit"><i class="bx bx-purchase-tag"></i> Kit ' +
        escaparHtml(bloque.kit_nombre) + '</span>',
      '<span class="ser-block-chip ser-block-chip-lab"><i class="bx bx-building-house"></i> ' +
        escaparHtml(laboratorios) + '</span>',
      '<span class="ser-block-chip">' + escaparHtml(String(bloque.n_mediciones)) + ' mediciones</span>',
      '<span class="ser-block-chip">' + escaparHtml(formatMiles(bloque.total_aves)) + ' aves</span>',
      '<span class="ser-block-chip">Semanas ' + escaparHtml(String(bloque.semana_min)) + '–' +
        escaparHtml(String(bloque.semana_max)) + '</span>'
    ].filter(Boolean).join('');

    const sumasBloque = Array.isArray(bloque.sumas_g) ? bloque.sumas_g : Array(19).fill(0);
    const sumasFmt = Array.isArray(bloque.sumas_g_fmt) ? bloque.sumas_g_fmt : [];
    const refClass = claseSombraBloque(bloque);

    const gHeads = LABELS_HIST.map(function (label, indice) {
      return '<th class="ser-xls-th ser-xls-ghead num' +
        (enRangoSombra(bloque, indice) ? ' ser-xls-ref-head' : '') +
        (indice === 0 ? ' ser-col-gfirst' : '') +
        (indice === 18 ? ' ser-col-glast' : '') +
        '" title="Grupo de título ' + indice + '">' + indice + '</th>';
    }).join('');

    const gSumasHtml = LABELS_HIST.map(function (label, indice) {
      const texto = sumasFmt[indice] != null && sumasFmt[indice] !== ''
        ? sumasFmt[indice]
        : (Number(sumasBloque[indice]) > 0 ? formatMiles(sumasBloque[indice]) : '');
      return '<td class="ser-xls-td ser-xls-totals-g num' +
        (indice === 0 ? ' ser-col-gfirst' : '') +
        (indice === 18 ? ' ser-col-glast' : '') +
        '">' + escaparHtml(texto) + '</td>';
    }).join('');

    const filasHtml = filas.map(function (fila) {
      const histograma = Array.isArray(fila.histograma) && fila.histograma.length
        ? fila.histograma
        : Array(19).fill(0);
      const celdasG = LABELS_HIST.map(function (label, indice) {
        const valorG = Number(histograma[indice]) || 0;
        return '<td class="ser-xls-td ser-xls-gcell num' +
          (enRangoSombra(bloque, indice) ? ' ser-xls-ref-cell' : '') +
          (indice === 0 ? ' ser-col-gfirst' : '') +
          (indice === 18 ? ' ser-col-glast' : '') +
          '" data-g="g' + indice + '">' + (valorG > 0 ? escaparHtml(valorG) : '') + '</td>';
      }).join('');

      const loteVisible = String(fila.lote || '');
      const loteTitle = 'Lote ' + loteVisible;

      const pdf = fila.id_adjunto
        ? '<a class="ser-xls-action-btn" title="Ver PDF" aria-label="Ver PDF de ' + escaparHtml(fila.codigo_historia) +
          '" href="' + escaparHtml(urlAdjunto(fila.id_adjunto)) + '" target="_blank" rel="noopener">' +
          '<i class="bx bx-show"></i></a>' +
          '<a class="ser-xls-action-btn" title="Descargar PDF" aria-label="Descargar PDF de ' + escaparHtml(fila.codigo_historia) +
          '" href="' + escaparHtml(urlAdjunto(fila.id_adjunto)) + '?descargar=1">' +
          '<i class="bx bx-download"></i></a>'
        : '—';

      const acciones = [
        '<button type="button" class="ser-xls-action-btn js-detalle-desde-bloque" data-id="' +
          escaparHtml(fila.id) + '" title="Ver detalle de la evaluación" aria-label="Ver detalle de la evaluación">' +
          '<i class="bx bx-expand-alt"></i></button>',
        (fila.activa && puedeEditar)
          ? '<a class="ser-xls-action-link" href="' + escaparHtml(urlEditar(fila.id)) +
            '" title="Editar medición"><i class="bx bx-pencil"></i> Editar</a>'
          : '',
        (fila.activa && puedeAnular)
          ? '<button type="button" class="ser-xls-action-link ser-xls-action-danger js-anular"' +
            ' data-id="' + escaparHtml(fila.id) + '"' +
            ' data-codigo="' + escaparHtml(fila.codigo_historia) + '"' +
            ' data-lote="' + escaparHtml(fila.lote) + '"' +
            ' data-semana="' + escaparHtml(fila.semana) + '"' +
            ' data-enfermedad="' + escaparHtml(fila.enfermedad_codigo) + '"' +
            ' data-kit="' + escaparHtml(fila.kit_nombre) + '"' +
            ' data-fecha="' + escaparHtml(fila.fecha_display) + '"' +
            ' title="Eliminar medición"><i class="bx bx-trash"></i> Eliminar</button>'
          : ''
      ].filter(Boolean).join('');

      return '<tr class="ser-xls-row' + (fila.activa ? '' : ' ser-row-anulada') + '"' +
        ' data-id="' + escaparHtml(fila.id) + '"' +
        (fila.activa ? '' : ' title="Medición anulada: ' + escaparHtml(fila.motivo_anulacion || 'sin motivo registrado') + '"') + '>' +
        '<td class="ser-xls-td ser-col-fecha"><span class="ser-xls-date">' + escaparHtml(fila.fecha_display) + '</span></td>' +
        '<td class="ser-xls-td ser-col-lote" title="' + escaparHtml(loteTitle) + '"><span class="ser-xls-lote">' +
          escaparHtml(loteVisible) + '</span></td>' +
        '<td class="ser-xls-td ser-col-codigo" title="' + escaparHtml(fila.codigo_historia) + '"><span class="ser-xls-code">' +
          escaparHtml(fila.codigo_historia) + '</span></td>' +
        '<td class="ser-xls-td ser-col-edad num"><span class="ser-xls-edad">' +
          escaparHtml(String(fila.semana)) + '</span></td>' +
        celdasG +
        '<td class="ser-xls-td ser-col-hist ser-xls-histcell">' + miniHistograma(histograma, 'g') + '</td>' +
        '<td class="ser-xls-td ser-col-metric-first num ser-xls-metric ser-xls-pg">' + escaparHtml(fila.media_g_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric">' + escaparHtml(fila.cv_pct_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric">' + escaparHtml(fila.minimo_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-col-metric num ser-xls-metric">' + escaparHtml(fila.maximo_fmt || '') + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-left ser-col-lab" title="' +
          escaparHtml(fila.laboratorio_nombre || '—') + '">' + escaparHtml(fila.laboratorio_nombre || '—') + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-left ser-col-kit" title="' +
          escaparHtml(fila.kit_nombre || '—') + '">' + escaparHtml(fila.kit_nombre || '—') + '</td>' +
        '<td class="ser-xls-td ser-xls-totals-total num ser-col-total">' +
          escaparHtml(formatMiles(fila.total_sueros)) + '</td>' +
        '<td class="ser-xls-td ser-xls-ext-cell ser-xls-ext-obs ser-col-obs" title="' +
          escaparHtml(fila.observaciones || 'Sin observaciones') + '">' +
          escaparHtml(fila.observaciones || '—') + '</td>' +
        '<td class="ser-xls-td ser-col-pdf"><div class="ser-pdf-actions">' + pdf + '</div></td>' +
        '<td class="ser-xls-td ser-col-acciones"><div class="ser-xls-acciones">' + (acciones || '—') + '</div></td>' +
        '</tr>';
    }).join('');

    const tablaExcelBloque =
      '<table class="ser-table ser-xls-table ser-xls-modal-table' + refClass + '">' +
        '<thead><tr>' +
          '<th class="ser-xls-th ser-col-fecha" title="Fecha de toma de muestra">FECHA</th>' +
          '<th class="ser-xls-th ser-col-lote" title="Lote">LOTE</th>' +
          '<th class="ser-xls-th ser-col-codigo" title="Código / Historia">CÓDIGO</th>' +
          '<th class="ser-xls-th ser-col-edad num" title="Edad / Semana">EDAD</th>' +
          gHeads +
          '<th class="ser-xls-th ser-col-hist" title="Histograma de distribución 0–18">HISTOGRAMAS</th>' +
          '<th class="ser-xls-th ser-col-metric-first num" title="MediaG / PG">PG</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="% CV">CV</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="Mínimo">MIN</th>' +
          '<th class="ser-xls-th ser-col-metric num" title="Máximo">MAX</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-lab" title="Laboratorio">LABORATORIO</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-kit" title="Kit ELISA">KIT ELISA</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-total num" title="Total de sueros">TOTAL SUEROS</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-obs" title="Observaciones">OBSERVACIONES</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-pdf" title="PDF adjunto">PDF</th>' +
          '<th class="ser-xls-th ser-xls-ext-th ser-col-acciones" title="Acciones">ACCIONES</th>' +
        '</tr></thead>' +
        '<tbody>' + filasHtml + '</tbody>' +
        '<tfoot><tr class="ser-xls-totals">' +
          '<td class="ser-xls-td ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-xls-totals-blank ser-col-edad" aria-hidden="true"></td>' +
          gSumasHtml +
          '<td class="ser-xls-td ser-col-hist ser-xls-totals-hist">' +
            miniHistograma(sumasBloque, 'Total g') + '</td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-metric ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-lab ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-kit ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-total ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-obs ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-pdf ser-xls-totals-blank" aria-hidden="true"></td>' +
          '<td class="ser-xls-td ser-col-acciones ser-xls-totals-blank" aria-hidden="true"></td>' +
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

  if (modalMedicionEl) {
    modalMedicionEl.addEventListener('shown.bs.modal', function () {
      if (estadoDetalle) crearGraficoDetalle(estadoDetalle);
    });
    modalMedicionEl.addEventListener('hidden.bs.modal', function () {
      destruirGrafico('detalle');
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
      estadoBloque = null;
    });
  }

  // --------------------------------------------------------------------------
  // Anulación lógica (delegada para filas estáticas y modales)
  // --------------------------------------------------------------------------
  function ejecutarAnulacion(boton) {
    if (!puedeAnular) return;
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
    const contenedor = boton.closest('.modal-body') || boton.closest('.ser-page') || document.body;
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
      const btnDetalle = evento.target.closest('.js-ampliar-medicion');
      if (btnDetalle) {
        abrirDetalleMedicion(btnDetalle.dataset.id);
        return;
      }
      const btnBloque = evento.target.closest('.js-ampliar-bloque');
      if (btnBloque) {
        abrirBloque(btnBloque.dataset.bloqueId);
        return;
      }
      const btnAnular = evento.target.closest('.js-anular');
      if (btnAnular) {
        evento.preventDefault();
        ejecutarAnulacion(btnAnular);
        return;
      }
      const btnDetalleBloque = evento.target.closest('.js-detalle-desde-bloque');
      if (btnDetalleBloque) {
        cerrarBloqueYVerDetalle(btnDetalleBloque.dataset.id);
      }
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

    const semanaSelect = document.getElementById('serFiltroSemana');
    const urlSemanas = pagina.dataset.urlSemanas || '/api/serologias/semanas';
    if (!semanaSelect || !urlSemanas) return;

    const loteSelect = document.getElementById('serFiltroLotes');
    const enfermedadSelect = document.getElementById('serFiltroEnfermedad');
    const enfermedadBotones = document.getElementById('serEnfermedadBotones');
    const laboratorioSelect = document.getElementById('serFiltroLaboratorio');
    const kitSelect = document.getElementById('serFiltroKit');
    const fechaInput = document.getElementById('serFiltroFecha');
    const codigoInput = document.getElementById('serFiltroCodigo');
    const ordenSelect = document.getElementById('serFiltroOrden');

    const lotePicker = loteSelect ? loteSelect.closest('.lote-picker') : null;
    const lotePopover = lotePicker ? lotePicker.querySelector('.lp-popover') : null;

    let token = 0;
    let recargando = false;
    let resetPendienteLote = false;

    function construirParams() {
      const params = new URLSearchParams();
      if (loteSelect) {
        Array.from(loteSelect.options).forEach(function (opt) {
          if (opt.selected && opt.value) params.append('lote', opt.value);
        });
      }
      if (fechaInput && fechaInput.value) params.append('fecha', fechaInput.value.trim());
      if (enfermedadSelect && enfermedadSelect.value) {
        params.append('id_enfermedad', enfermedadSelect.value);
      }
      if (laboratorioSelect && laboratorioSelect.value) {
        params.append('id_laboratorio', laboratorioSelect.value);
      }
      if (kitSelect && kitSelect.value) params.append('id_kit', kitSelect.value);
      if (codigoInput && codigoInput.value.trim()) {
        params.append('codigo', codigoInput.value.trim());
      }
      if (ordenSelect) params.append('orden', ordenSelect.value || 'desc');
      return params;
    }

    function enviarFiltros() {
      if (recargando) return;
      recargando = true;
      if (typeof form.requestSubmit === 'function') form.requestSubmit();
      else form.submit();
    }

    function pintarSemanas(semanas) {
      const previo = semanaSelect.value;
      semanaSelect.innerHTML = '';
      const opcionTodas = document.createElement('option');
      opcionTodas.value = '';
      opcionTodas.textContent = 'Todas';
      semanaSelect.appendChild(opcionTodas);

      semanas.forEach(function (numero) {
        const opcion = document.createElement('option');
        opcion.value = String(numero);
        opcion.textContent = String(numero);
        semanaSelect.appendChild(opcion);
      });

      const disponibles = semanas.map(String);
      if (previo && disponibles.indexOf(previo) !== -1) {
        semanaSelect.value = previo;
      } else {
        semanaSelect.value = '';
      }
      return {
        previo: previo,
        seReseteo: previo !== '' && semanaSelect.value === ''
      };
    }

    function cargarSemanas(origen) {
      const actual = ++token;
      const params = construirParams();
      const consulta = params.toString();
      const url = urlSemanas + (consulta ? '?' + consulta : '');

      fetch(url, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin'
      })
        .then(async function (respuesta) {
          let data = {};
          try { data = await respuesta.json(); } catch (e) { data = {}; }
          if (!respuesta.ok || data.status !== 'ok') {
            throw new Error(data.msg || 'No se pudieron cargar las semanas.');
          }
          return data;
        })
        .then(function (data) {
          if (actual !== token) return;
          const semanas = Array.isArray(data.semanas) ? data.semanas : [];
          const estado = pintarSemanas(semanas);
          if (!estado.seReseteo) return;

          if (origen === 'lote') {
            const popoverAbierto = lotePopover && !lotePopover.hidden;
            if (popoverAbierto) {
              resetPendienteLote = true;
            } else {
              enviarFiltros();
            }
            return;
          }
          enviarFiltros();
        })
        .catch(function () {
          /* Si falla la consulta de semanas se conservan las opciones actuales. */
        });
    }

    if (loteSelect) loteSelect.addEventListener('change', function () { cargarSemanas('lote'); });
    if (enfermedadBotones && enfermedadSelect) {
      enfermedadBotones.addEventListener('click', function (evento) {
        const boton = evento.target.closest('[data-id-enfermedad]');
        if (!boton || !enfermedadBotones.contains(boton)) return;
        enfermedadSelect.value = boton.dataset.idEnfermedad || '';
        enfermedadBotones.querySelectorAll('[data-id-enfermedad]').forEach(function (opcion) {
          const activo = opcion === boton;
          opcion.classList.toggle('is-active', activo);
          opcion.setAttribute('aria-pressed', activo ? 'true' : 'false');
        });
        // Solo selecciona: la consulta se aplica al pulsar el boton Filtrar.
      });
    } else if (enfermedadSelect) {
      enfermedadSelect.addEventListener('change', function () { cargarSemanas('enfermedad'); });
    }
    if (laboratorioSelect) laboratorioSelect.addEventListener('change', function () { cargarSemanas('laboratorio'); });
    if (kitSelect) kitSelect.addEventListener('change', function () { cargarSemanas('kit'); });
    if (fechaInput) fechaInput.addEventListener('change', function () { cargarSemanas('fecha'); });
    if (codigoInput) {
      codigoInput.addEventListener('change', function () { cargarSemanas('codigo'); });
      codigoInput.addEventListener('search', function () { cargarSemanas('codigo'); });
    }
    if (ordenSelect) {
      ordenSelect.addEventListener('change', function () { enviarFiltros(); });
    }
    semanaSelect.addEventListener('change', function () { enviarFiltros(); });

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
      if (evento.persisted) cargarSemanas('inicio');
    });
  }

  function iniciarTema() {
    if (typeof MutationObserver === 'undefined') return;
    const observador = new MutationObserver(function () {
      renderizarResumen();
      crearGraficosLaterales();
      if (estadoDetalle && modalMedicionEl && modalMedicionEl.classList.contains('show')) {
        crearGraficoDetalle(estadoDetalle);
      }
      if (estadoBloque && modalBloqueEl && modalBloqueEl.classList.contains('show')) {
        crearGraficosBloque(estadoBloque);
      }
    });
    observador.observe(document.documentElement, { attributes: true, attributeFilter: ['data-bs-theme'] });
  }

  function iniciar() {
    iniciarAccionesPagina();
    iniciarFiltros();
    renderizarResumen();
    crearGraficosLaterales();
    iniciarTema();
    window.addEventListener('resize', programarAjusteLaterales);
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
