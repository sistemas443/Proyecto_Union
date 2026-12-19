// static/js/hisopados_consolidado.js
// Graficas comparativas del consolidado de hisopados con Plotly.
(function () {
  'use strict';

  var raw = document.getElementById('hpConsolidadoDatos');
  var contBarras = document.getElementById('hpChartBarras');
  var contLineas = document.getElementById('hpChartLineas');
  if (!raw || !window.Plotly) return;

  var datos;
  try {
    datos = JSON.parse(raw.textContent) || {};
  } catch (error) {
    console.error('[hisopados] No se pudieron leer los datos del consolidado', error);
    return;
  }

  var colores = ['#b5761a', '#1f6f8b', '#2f9b69', '#b02a37', '#7c5cbf', '#c9961b', '#4f7cac', '#8a5a00', '#3b7a57', '#9b4d6b'];
  var textoEje = '#4f5a63';
  var grilla = '#e2e6eb';
  var fuente = 'Segoe UI, system-ui, -apple-system, Arial, sans-serif';
  var config = { responsive: true, displaylogo: false };

  function sinDatos(cont, texto) {
    if (cont) cont.innerHTML = '<div class="hp-empty-chart">' + texto + '</div>';
  }

  // 1) Comparativa por zona / lugar / sede / proceso
  var barras = datos.barras || {};
  var categorias = (barras.categorias || []).slice().reverse();
  var valores = (barras.valores || []).slice().reverse();
  var hover = (barras.valores_hover || []).slice().reverse();

  if (contBarras) {
    if (!categorias.length) {
      sinDatos(contBarras, 'No hay datos para los filtros seleccionados.');
    } else {
      var altura = Math.max(320, categorias.length * 36 + 120);
      var trazaBarras = [{
        type: 'bar',
        orientation: 'h',
        x: valores,
        y: categorias,
        text: hover,
        textposition: 'auto',
        marker: { color: '#b5761a' },
        hovertemplate: '%{y}<br>%{text}<extra></extra>',
      }];
      var layoutBarras = {
        title: { text: '' },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { family: fuente, size: 12, color: textoEje },
        margin: { l: 10, r: 34, t: 24, b: 42 },
        height: altura,
        xaxis: {
          title: { text: barras.unidad || '', font: { size: 11 } },
          gridcolor: grilla,
          zeroline: false,
          rangemode: 'tozero',
        },
        yaxis: { automargin: true, tickfont: { size: 11 } },
        hoverlabel: { bgcolor: '#ffffff', bordercolor: '#b5761a', font: { family: fuente, size: 12, color: '#1f2430' } },
      };
      Plotly.newPlot(contBarras, trazaBarras, layoutBarras, config);
    }
  }

  // 2) Evolución por fecha
  var lineas = datos.lineas || {};
  var fechas = lineas.fechas || [];
  var series = lineas.series || [];
  if (contLineas) {
    if (!fechas.length || !series.length) {
      sinDatos(contLineas, 'No hay datos para los filtros seleccionados.');
    } else {
      var trazasLineas = series.map(function (s, i) {
        return {
          type: 'scatter',
          mode: 'lines+markers',
          name: s.nombre,
          x: fechas,
          y: s.valores,
          connectgaps: false,
          line: { width: 2.4, color: colores[i % colores.length] },
          marker: { size: 6, color: colores[i % colores.length] },
          hovertemplate: '%{fullData.name}<br>%{x|%d/%m/%Y}<br>%{y}<extra></extra>',
        };
      });
      var layoutLineas = {
        title: { text: '' },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { family: fuente, size: 12, color: textoEje },
        margin: { l: 56, r: 20, t: 24, b: 58 },
        height: 380,
        xaxis: { type: 'date', tickformat: '%d/%m/%Y', gridcolor: grilla, zeroline: false },
        yaxis: {
          title: { text: lineas.unidad || '', font: { size: 11 } },
          gridcolor: grilla,
          zeroline: false,
          rangemode: 'tozero',
        },
        legend: { orientation: 'h', y: -0.24, x: 0, font: { size: 10.5 } },
        hovermode: 'closest',
        hoverlabel: { bgcolor: '#ffffff', bordercolor: '#b5761a', font: { family: fuente, size: 12, color: '#1f2430' } },
      };
      Plotly.newPlot(contLineas, trazasLineas, layoutLineas, config);
    }
  }
})();
