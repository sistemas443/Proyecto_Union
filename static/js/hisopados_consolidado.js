// static/js/hisopados_consolidado.js
// Resultados específicos fecha a fecha por variable y zona (sin porcentajes ni promedios).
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
  var coloresZonaSuave = {
    galpones: 'rgba(181, 118, 26, 0.38)',
    anaconda: 'rgba(31, 111, 139, 0.38)',
    clasificadora: 'rgba(47, 155, 105, 0.38)',
  };
  // Pequeño desfase horizontal para separar zonas en una misma fecha.
  var desfaseZonaHoras = { galpones: -3, anaconda: 0, clasificadora: 3 };
  var simbolosZona = { galpones: 'circle', anaconda: 'diamond', clasificadora: 'triangle-up' };
  var lanes = { sin_dato: 0, negativo: 1, positivo: 2 };
  var textoEje = '#4f5a63';
  var grilla = '#e2e6eb';
  var fuente = 'Segoe UI, system-ui, -apple-system, Arial, sans-serif';
  var config = {
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ['lasso2d', 'select2d', 'toggleSpikelines'],
  };

  function nombreZona(clave) {
    return (zonasInfo[clave] && zonasInfo[clave].etiqueta) || clave;
  }

  function escaparHtml(texto) {
    return String(texto === null || texto === undefined ? '' : texto)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fechaCorta(iso) {
    var partes = String(iso || '').slice(0, 10).split('-');
    if (partes.length !== 3) return String(iso || '');
    return partes[2] + '/' + partes[1] + '/' + partes[0];
  }

  function fechaEje(iso, horas) {
    var partes = String(iso || '').slice(0, 10).split('-');
    if (partes.length !== 3) return iso;
    return new Date(
      Number(partes[0]),
      Number(partes[1]) - 1,
      Number(partes[2]),
      12 + (horas || 0),
      0,
      0
    );
  }

  function hoverEvento(evento) {
    var lineas = [];
    lineas.push('<b>' + escaparHtml(nombreZona(evento.zona)) + '</b> · ' + escaparHtml(fechaCorta(evento.fecha)));
    var contexto = [];
    if (evento.sede) contexto.push(evento.sede);
    if (evento.proceso) contexto.push(evento.proceso);
    if (contexto.length) lineas.push(escaparHtml(contexto.join(' · ')));
    var sitio = [evento.lugar, evento.punto].filter(Boolean).join(' · ');
    if (sitio) lineas.push(escaparHtml(sitio));
    lineas.push('Resultado: <b>' + escaparHtml(evento.valor) + '</b>');
    if (evento.observacion) lineas.push('Obs.: ' + escaparHtml(evento.observacion));
    return lineas.join('<br>');
  }

  function sinDatos(cont) {
    cont.innerHTML = '<div class="hp-empty-chart">Sin resultados para los filtros seleccionados.</div>';
  }

  function layoutBase(variable) {
    return {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { family: fuente, size: 12, color: textoEje },
      margin: { l: 132, r: 18, t: 10, b: 62 },
      height: 380,
      xaxis: {
        type: 'date',
        tickformat: '%d/%m/%Y',
        gridcolor: grilla,
        zeroline: false,
      },
      yaxis: {
        title: { text: 'Resultado reportado', font: { size: 11 } },
        tickmode: 'array',
        tickvals: [0, 1, 2],
        ticktext: ['Sin dato', variable.negativo_label, variable.positivo_label],
        range: [-0.6, 2.6],
        tickfont: { size: 10.5 },
        gridcolor: grilla,
        zeroline: false,
      },
      legend: { orientation: 'h', y: -0.28, x: 0, font: { size: 10.5 } },
      hovermode: 'closest',
      hoverlabel: {
        bgcolor: '#ffffff',
        bordercolor: '#b5761a',
        align: 'left',
        font: { family: fuente, size: 12, color: '#1f2430' },
      },
      shapes: [
        {
          type: 'line', xref: 'paper', x0: 0, x1: 1,
          yref: 'y', y0: 1.5, y1: 1.5,
          line: { color: grilla, width: 1 },
        },
        {
          type: 'line', xref: 'paper', x0: 0, x1: 1,
          yref: 'y', y0: 0.5, y1: 0.5,
          line: { color: grilla, width: 1 },
        },
      ],
    };
  }

  function pintarVariable(variable) {
    var cont = document.getElementById('hpVarChart-' + variable.clave);
    if (!cont) return;
    var eventos = Array.isArray(variable.resultados) ? variable.resultados : [];
    if (!eventos.length) {
      sinDatos(cont);
      return;
    }

    // Reparte verticalmente las muestras que coinciden en zona, fecha y estado.
    var grupos = {};
    eventos.forEach(function (evento) {
      var clave = evento.zona + '|' + evento.fecha + '|' + evento.estado;
      if (!grupos[clave]) grupos[clave] = [];
      grupos[clave].push(evento);
    });
    Object.keys(grupos).forEach(function (clave) {
      var lista = grupos[clave];
      var n = lista.length;
      var paso = n > 1 ? Math.min(0.16, 0.62 / (n - 1)) : 0;
      lista.forEach(function (evento, indice) {
        evento._jitter = n > 1 ? (indice - (n - 1) / 2) * paso : 0;
      });
    });

    var trazas = [];
    ordenZonas.forEach(function (zona) {
      var eventosZona = eventos.filter(function (evento) { return evento.zona === zona; });
      if (!eventosZona.length) return;

      var xs = [];
      var ys = [];
      var colores = [];
      var hovers = [];
      var cantidadSinDato = 0;
      eventosZona.forEach(function (evento) {
        var lane = Object.prototype.hasOwnProperty.call(lanes, evento.estado)
          ? lanes[evento.estado] : 0;
        if (evento.estado === 'sin_dato') cantidadSinDato += 1;
        xs.push(fechaEje(evento.fecha, desfaseZonaHoras[zona] || 0));
        ys.push(lane + (evento._jitter || 0));
        colores.push(evento.estado === 'sin_dato' ? coloresZonaSuave[zona] : coloresZona[zona]);
        hovers.push(hoverEvento(evento));
      });

      trazas.push({
        type: 'scatter',
        mode: 'markers',
        name: nombreZona(zona),
        x: xs,
        y: ys,
        customdata: hovers,
        marker: {
          size: 8,
          symbol: simbolosZona[zona] || 'circle',
          color: colores,
          line: { width: 1, color: '#ffffff' },
        },
        hovertemplate: '%{customdata}<extra></extra>',
        showlegend: true,
      });
    });

    if (!trazas.length) {
      sinDatos(cont);
      return;
    }
    Plotly.react(cont, trazas, layoutBase(variable), config);
  }

  variables.forEach(function (variable) {
    pintarVariable(variable);
  });
})();
