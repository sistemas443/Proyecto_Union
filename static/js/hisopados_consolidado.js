// static/js/hisopados_consolidado.js
// Indicadores y evolución por variable y por zona en el consolidado de hisopados.
(function () {
  'use strict';

  var raw = document.getElementById('hpConsolidadoDatos');
  if (!raw || !window.Plotly) return;

  var datos;
  try {
    datos = JSON.parse(raw.textContent) || {};
  } catch (error) {
    console.error('[hisopados] No se pudieron leer los datos del consolidado', error);
    return;
  }

  var variables = datos.variables || [];
  var zonasInfo = datos.zonas || {};
  var ordenZonas = ['galpones', 'anaconda', 'clasificadora'];
  var coloresZona = {
    galpones: '#b5761a',
    anaconda: '#1f6f8b',
    clasificadora: '#2f9b69',
  };
  var textoEje = '#4f5a63';
  var grilla = '#e2e6eb';
  var fuente = 'Segoe UI, system-ui, -apple-system, Arial, sans-serif';
  var config = { responsive: true, displaylogo: false };

  function nombreZona(clave) {
    return (zonasInfo[clave] && zonasInfo[clave].etiqueta) || clave;
  }

  function sinDatos(cont) {
    cont.innerHTML = '<div class="hp-empty-chart">Sin datos para los filtros seleccionados.</div>';
  }

  function layoutBase(metric) {
    var esPct = metric === 'porcentaje';
    return {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { family: fuente, size: 12, color: textoEje },
      margin: { l: 56, r: 18, t: 12, b: 62 },
      height: 330,
      xaxis: {
        type: 'date',
        tickformat: '%d/%m/%Y',
        gridcolor: grilla,
        zeroline: false,
      },
      yaxis: {
        title: { text: esPct ? '% muestras positivas' : 'UFC (promedio)', font: { size: 11 } },
        gridcolor: grilla,
        zeroline: false,
        rangemode: 'tozero',
        tickformat: ',.0f',
        range: esPct ? [0, 100] : undefined,
      },
      legend: { orientation: 'h', y: -0.28, x: 0, font: { size: 10.5 } },
      hovermode: 'closest',
      hoverlabel: {
        bgcolor: '#ffffff',
        bordercolor: '#b5761a',
        font: { family: fuente, size: 12, color: '#1f2430' },
      },
    };
  }

  function formatoNumero(valor) {
    if (valor === null || valor === undefined || valor === '') return '—';
    return Number(valor).toLocaleString('es-CO', { maximumFractionDigits: 1 });
  }

  function formatoPct(valor) {
    if (valor === null || valor === undefined || valor === '') return '—';
    return Number(valor).toFixed(1).replace('.', ',') + ' %';
  }

  function actualizarResumenZonas(variable, metric) {
    var card = document.querySelector('.hp-var-card[data-variable="' + variable.clave + '"]');
    if (!card) return;
    var usarPromedio = metric === 'promedio' && variable.tiene_recuento;
    card.querySelectorAll('.hp-var-zone[data-zona]').forEach(function (caja) {
      var n = parseInt(caja.dataset.n || '0', 10);
      if (!n) return;
      var valorEl = caja.querySelector('.hp-var-zone-val');
      var subEl = caja.querySelector('.hp-var-zone-sub');
      if (!valorEl || !subEl) return;
      var muestras = n + (n === 1 ? ' muestra' : ' muestras');
      if (usarPromedio && caja.dataset.prom !== '') {
        valorEl.textContent = formatoNumero(caja.dataset.prom) + ' UFC';
        subEl.textContent = formatoPct(caja.dataset.pct) + ' positivas · ' + muestras;
      } else {
        valorEl.textContent = formatoPct(caja.dataset.pct);
        var detalle = '';
        if (variable.tiene_recuento && caja.dataset.prom !== '') {
          detalle = 'Prom. ' + formatoNumero(caja.dataset.prom) + ' UFC · ';
        }
        subEl.textContent = detalle + muestras;
      }
    });
  }

  function pintarVariable(variable, metric) {
    actualizarResumenZonas(variable, metric);
    var cont = document.getElementById('hpVarChart-' + variable.clave);
    if (!cont) return;
    var fechas = variable.fechas || [];
    var series = (variable.series && variable.series[metric]) || {};
    var trazas = [];
    ordenZonas.forEach(function (zona) {
      var valores = series[zona];
      if (!Array.isArray(valores)) return;
      // Solo los puntos con dato de esta zona, para unir su propia secuencia
      // cronológica sin cortar la línea en fechas de otras zonas.
      var xZona = [];
      var yZona = [];
      fechas.forEach(function (fecha, indice) {
        var valor = valores[indice];
        if (valor !== null && valor !== undefined) {
          xZona.push(fecha);
          yZona.push(valor);
        }
      });
      if (!yZona.length) return;
      var color = coloresZona[zona] || '#b5761a';
      var fmt = metric === 'porcentaje' ? '%{y:.1f} %' : '%{y:,.1f} UFC';
      trazas.push({
        type: 'scatter',
        mode: 'lines+markers',
        name: nombreZona(zona),
        x: xZona,
        y: yZona,
        line: { width: 2.4, color: color },
        marker: { size: 6, color: color },
        hovertemplate: '%{fullData.name}<br>%{x|%d/%m/%Y}<br>' + fmt + '<extra></extra>',
      });
    });

    if (!trazas.length) {
      sinDatos(cont);
      return;
    }
    var layout = layoutBase(metric);
    if (layout.yaxis.range === undefined) delete layout.yaxis.range;
    Plotly.react(cont, trazas, layout, config);
  }

  variables.forEach(function (variable) {
    var cont = document.getElementById('hpVarChart-' + variable.clave);
    if (!cont) return;
    var botones = document.querySelectorAll('.hp-metric-btn[data-var="' + variable.clave + '"]');
    var metricInicial = variable.default_metric || 'porcentaje';

    botones.forEach(function (btn) {
      btn.addEventListener('click', function () {
        botones.forEach(function (otro) { otro.classList.remove('active'); });
        btn.classList.add('active');
        pintarVariable(variable, btn.dataset.metric);
      });
    });

    pintarVariable(variable, metricInicial);
  });
})();
