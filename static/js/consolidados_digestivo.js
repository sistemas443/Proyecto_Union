/* Vista Consolidados - Evaluacion del Sistema Digestivo (Semana 6 y 12) */
(function () {
  'use strict';

  var app = document.getElementById('digestivoApp');
  var fuente = document.getElementById('digestivoDatos');
  if (!app || !fuente) return;

  var datos;
  try { datos = JSON.parse(fuente.textContent); } catch (e) { return; }
  if (!datos || !datos.variables) return;

  var semana = Number(datos.semana) || 6;
  var columnas = {};
  datos.variables.forEach(function (v) { columnas[v.clave] = true; });

  var pendiente = null;
  var graficoFs = null;
  var nodosMovidosFs = [];

  var MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
               'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

  function $(sel, raiz) { return (raiz || document).querySelector(sel); }
  function $$(sel, raiz) {
    return Array.prototype.slice.call((raiz || document).querySelectorAll(sel));
  }
  function esc(texto) {
    return String(texto === null || texto === undefined ? '' : texto)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmt(valor, decimales) {
    if (valor === null || valor === undefined || valor === '') return '—';
    var numero = Number(valor);
    if (isNaN(numero)) return '—';
    return numero.toLocaleString('en-US', {
      minimumFractionDigits: decimales,
      maximumFractionDigits: decimales
    });
  }
  function fmtFecha(iso) {
    if (!iso) return '—';
    var partes = String(iso).slice(0, 10).split('-');
    if (partes.length !== 3) return iso;
    return partes[2] + ' ' + (MESES[parseInt(partes[1], 10) - 1] || partes[1]) +
      ' ' + String(partes[0]).slice(2);
  }
  function variable(clave) {
    return datos.variables.find(function (v) { return v.clave === clave; });
  }
  function esTemaOscuro() {
    if (window.asmTema && typeof window.asmTema.actual === 'function') {
      return window.asmTema.actual() === 'dark';
    }
    return document.documentElement.getAttribute('data-bs-theme') === 'dark';
  }
  function geneticaDe(variedad) {
    var v = String(variedad || '').toUpperCase();
    if (v.indexOf('HY LINE') !== -1) return 'hyline';
    if (v.indexOf('LOHMANN') !== -1) return 'lohmann';
    return 'otro';
  }

  // Colores por lote: tonos de la genetica para que cada barra sea distinguible.
  var PALETA_HYLINE = ['#1E3A8A', '#1D4ED8', '#2563EB', '#3B82F6',
                       '#1E40AF', '#0C4A6E', '#075985', '#0369A1'];
  var PALETA_LOHMANN = ['#7C2D12', '#9A3412', '#C2410C', '#EA580C',
                        '#B45309', '#D97706', '#92400E', '#A16207'];
  var PALETA_OTRO = ['#1F2937', '#4B5563', '#6B7280', '#0F766E',
                     '#7C3AED', '#9D174D', '#92400E', '#365314', '#0E7490'];
  var COLORES_LOTE = {};
  (function prepararColoresLote() {
    var grupos = { hyline: [], lohmann: [], otro: [] };
    (datos.filas || []).forEach(function (f) {
      grupos[geneticaDe(f.variedad)].push(f.lote);
    });
    Object.keys(grupos).forEach(function (g) {
      grupos[g].sort(function (a, b) {
        return String(a).localeCompare(String(b), 'es', { numeric: true });
      });
      var paleta = g === 'hyline' ? PALETA_HYLINE
        : g === 'lohmann' ? PALETA_LOHMANN : PALETA_OTRO;
      grupos[g].forEach(function (lote, i) {
        COLORES_LOTE[lote] = paleta[i % paleta.length];
      });
    });
  })();
  function colorLote(lote, variedad) {
    if (COLORES_LOTE[lote]) return COLORES_LOTE[lote];
    var g = geneticaDe(variedad);
    return g === 'hyline' ? PALETA_HYLINE[0]
      : g === 'lohmann' ? PALETA_LOHMANN[0] : PALETA_OTRO[0];
  }
  function anotacionesEjeX(puntos, colores, grande) {
    var salida = [];
    puntos.forEach(function (p, i) {
      salida.push({
        x: p.lote,
        y: 0,
        yshift: grande ? -8 : -6,
        xref: 'x',
        yref: 'paper',
        text: p.lote,
        showarrow: false,
        textangle: -90,
        xanchor: 'center',
        yanchor: 'top',
        font: { size: grande ? 10 : 8, color: colores[i] },
        cliponaxis: false
      });
      salida.push({
        x: p.lote,
        y: 0,
        yshift: grande ? -44 : -38,
        xref: 'x',
        yref: 'paper',
        text: '▮',
        showarrow: false,
        textangle: 0,
        xanchor: 'center',
        yanchor: 'top',
        font: { size: grande ? 20 : 18, color: colores[i], family: 'Arial' },
        cliponaxis: false
      });
    });
    return salida;
  }
  function claseColor(color) {
    var mapa = {
      rojo: 'dg-val-red', amarillo: 'dg-val-yellow', verde: 'dg-val-green',
      red: 'dg-val-red', yellow: 'dg-val-yellow', green: 'dg-val-green'
    };
    return mapa[color] || '';
  }
  function colorReglaGeomean(valor) {
    if (valor === null || valor === undefined || valor === '') return null;
    var numero = Number(valor);
    if (!isFinite(numero)) return null;
    if (numero >= 2.00 && numero < 3.50) return 'red';
    if (numero >= 3.50 && numero < 4.00) return 'yellow';
    if (numero >= 4.00 && numero <= 5.50) return 'green';
    return null;
  }
  function programarRender() {
    if (pendiente) return;
    pendiente = window.requestAnimationFrame(function () {
      pendiente = null;
      renderTodo();
    });
  }

  function lotesSeleccionados() {
    var set = {};
    $$('#digestivoChecks .chk-incluir').forEach(function (chk) {
      if (chk.checked) set[chk.dataset.lote] = true;
    });
    return set;
  }

  function filasFiltradas() {
    var seleccion = lotesSeleccionados();
    return (datos.filas || []).filter(function (f) {
      return !!seleccion[f.lote];
    }).sort(function (a, b) {
      // Orden cronologico: lotes mas antiguos a la izquierda.
      var fa = String(a.fecha || '9999-99-99');
      var fb = String(b.fecha || '9999-99-99');
      if (fa !== fb) return fa < fb ? -1 : 1;
      return String(a.lote || '').localeCompare(String(b.lote || ''), 'es', { numeric: true });
    });
  }

  function tieneAvesEvaluadas(f) {
    if (!f || !f.ya_evaluado) return false;
    var n = f.n_aves;
    if (n !== null && n !== undefined && Number(n) <= 0) return false;
    return !!(f.aves && f.aves.length > 0);
  }

  function totalAvesEvaluadas(filas) {
    return (filas || []).reduce(function (total, f) {
      return total + ((f && f.aves) ? f.aves.length : 0);
    }, 0);
  }

  function columnasActivas() {
    return datos.variables.filter(function (v) { return columnas[v.clave]; });
  }

  var COLOR_GEOM = '#8e24aa';

  function paletaGrafico(oscuro) {
    if (oscuro) {
      return {
        oscuro: true,
        fondo: '#1e242b',
        texto: '#c9d3dd',
        rejilla: '#2b343d',
        linea: '#b8c3cf',
        fondoAnotacion: 'rgba(30,36,43,0.94)',
        minimo: '#f87171',
        promedio: '#60a5fa',
        maximo: '#4ade80',
        geom: '#d8b4fe'
      };
    }
    return {
      oscuro: false,
      fondo: '#ffffff',
      texto: '#4a5462',
      rejilla: '#eef1f4',
      linea: '#495057',
      fondoAnotacion: 'rgba(255,255,255,0.94)',
      minimo: '#dc3545',
      promedio: '#0d6efd',
      maximo: '#198754',
      geom: COLOR_GEOM
    };
  }

  function mediaGeometrica(valores) {
    var productoLog = 0;
    var n = 0;
    valores.forEach(function (valor) {
      var numero = Number(valor);
      if (!isFinite(numero) || numero <= 0) return;
      productoLog += Math.log(numero);
      n++;
    });
    if (!n) return null;
    return Math.exp(productoLog / n);
  }

  function esEvaluacionGeomean(f) {
    if (!f || !f.ya_evaluado) return false;
    if (f.incompleta || f.desfasada) return false;
    if (!f.aves || !f.aves.length) return false;
    var p = f.promedios || {};
    if (p.porc_molleja === null || p.porc_molleja === undefined) return false;
    if (p.ratio_intestino === null || p.ratio_intestino === undefined) return false;
    return true;
  }

  // Mismo criterio que el backend: promedios por evaluacion incluida y
  // media geometrica de esos promedios, ahora sobre los lotes filtrados.
  function calcularGeomean(filas) {
    var incluidas = [];
    var excluidas = 0;
    (filas || []).forEach(function (f) {
      if (!f.ya_evaluado) return;
      if (esEvaluacionGeomean(f)) incluidas.push(f);
      else excluidas++;
    });
    var valores = {};
    datos.variables.forEach(function (v) {
      var lista = [];
      incluidas.forEach(function (f) {
        var valor = f.promedios ? f.promedios[v.clave] : null;
        if (valor !== null && valor !== undefined) lista.push(Number(valor));
      });
      valores[v.clave] = mediaGeometrica(lista);
    });
    return { valores: valores, incluidas: incluidas.length, excluidas: excluidas };
  }

  function pintarColumnas() {
    var botones = $$('#digestivoColumnas .clasif-cat[data-col]');
    var todas = botones.find(function (b) { return b.dataset.col === 'TODAS'; });
    var variables = botones.filter(function (b) { return b.dataset.col !== 'TODAS'; });
    var activas = variables.filter(function (b) { return columnas[b.dataset.col]; }).length;
    var todasActivas = activas === variables.length;
    variables.forEach(function (b) {
      b.classList.toggle('activo', !todasActivas && !!columnas[b.dataset.col]);
    });
    if (todas) todas.classList.toggle('activo', todasActivas);
  }

  function actualizarEstado(filas) {
    var estado = document.getElementById('clasifEstado');
    var resumen = document.getElementById('dgResumenFiltro');
    var seleccion = lotesSeleccionados();
    var total = (datos.filas || []).length;
    var seleccionados = (datos.filas || []).filter(function (f) {
      return !!seleccion[f.lote];
    }).length;
    var evaluadas = (filas || filasFiltradas()).filter(tieneAvesEvaluadas);
    var visibles = evaluadas.length;
    var aves = totalAvesEvaluadas(evaluadas);
    var textoLotes = visibles === 1 ? '1 lote' : visibles + ' lotes';
    var textoAves = aves === 1 ? '1 ave evaluada' : aves + ' aves evaluadas';
    if (resumen) resumen.textContent = textoLotes + ' · ' + textoAves;
    if (!estado) return;
    var activas = columnasActivas();
    var detalle = activas.length === datos.variables.length
      ? 'todas las columnas'
      : 'columnas: ' + activas.map(function (v) { return v.titulo; }).join(', ');
    estado.textContent = seleccionados
      ? 'Mostrando ' + visibles + ' de ' + total + ' lotes · ' + aves + ' aves evaluadas · ' + detalle + '.'
      : 'No hay lotes seleccionados para los filtros actuales.';
  }

  function pintarGeomean(geo) {
    if (!geo) geo = calcularGeomean(filasFiltradas());
    var tabla = document.getElementById('digestivoGeomean');
    if (tabla) {
      var titulo = $('.dg-geomean-table thead th', tabla);
      if (titulo) titulo.textContent = 'Promedios Geométricos · Semana ' + semana;
      var pie = $('.dg-geomean-pie', tabla);
      if (pie) {
        pie.textContent = geo.incluidas + ' incluidas · ' + geo.excluidas + ' excluidas';
      }
      var decimales = Number(datos.decimales_geomean);
      if (!isFinite(decimales)) decimales = 2;
      $$('.dg-geomean-valor[data-clave]', tabla).forEach(function (celda) {
        var clave = celda.dataset.clave;
        var valor = geo.valores[clave];
        var texto = fmt(valor, decimales);
        var clase = '';
        if (clave === 'porc_molleja' || clave === 'ratio_intestino') {
          clase = claseColor(colorReglaGeomean(valor));
        }
        if (clase && valor !== null && valor !== undefined) {
          celda.innerHTML = '<span class="dg-val ' + clase + '">' + texto + '</span>';
        } else {
          celda.textContent = texto;
        }
      });
    }
    var badgeSemana = $('.dg-dig-semana');
    if (badgeSemana) badgeSemana.textContent = 'Semana ' + semana;
  }

  function celdaValor(valor, v, colorMolleja, colorIntestino) {
    var clase = '';
    if (v.clave === 'porc_molleja') clase = claseColor(colorMolleja);
    if (v.clave === 'ratio_intestino') clase = claseColor(colorIntestino);
    var texto = fmt(valor, v.decimales);
    if (clase && valor !== null && valor !== undefined) {
      return '<span class="dg-val ' + clase + '">' + texto + '</span>';
    }
    return texto;
  }

  function pintarTabla(filasBase) {
    var thead = document.getElementById('digestivoThead');
    var tbody = document.getElementById('digestivoTbody');
    if (!thead || !tbody) return;
    var activas = columnasActivas();
    // La tabla general solo muestra lotes con evaluacion y al menos un ave evaluada.
    var filas = (filasBase || filasFiltradas()).filter(tieneAvesEvaluadas);

    if (!activas.length) {
      thead.innerHTML = '';
      tbody.innerHTML = '<tr><td class="dg-empty">Selecciona al menos una columna.</td></tr>';
      return;
    }

    var maxAves = 0;
    filas.forEach(function (f) {
      maxAves = Math.max(maxAves, (f.aves || []).length);
    });

    var cabecera = '<tr><th class="dg-ave-head" rowspan="2">AVE</th>';
    filas.forEach(function (f) {
      var gen = geneticaDe(f.variedad);
      var fecha = f.fecha ? fmtFecha(f.fecha) : 'Sin evaluación';
      var avesLote = (f.aves || []).length;
      cabecera += '<th class="dg-lote-head dg-fondo-' + gen + '" colspan="' +
        activas.length + '">' +
        '<span class="dg-lote-head-name">' + esc(f.lote) + '</span>' +
        '<span class="dg-lote-head-fecha">' + esc(fecha) + '</span>' +
        (avesLote ? '<span class="dg-lote-head-aves">' + avesLote +
          (avesLote === 1 ? ' ave' : ' aves') + '</span>' : '') +
        '</th>';
    });
    cabecera += '</tr><tr>';
    filas.forEach(function (f) {
      activas.forEach(function (v) {
        var etiqueta = v.titulo + (v.unidad ? ' (' + v.unidad + ')' : '');
        cabecera += '<th class="dg-var-head" title="' + esc(etiqueta) + '"' +
          ' style="border-top:4px solid ' + esc(v.color) + ';">' +
          esc(etiqueta) + '</th>';
      });
    });
    cabecera += '</tr>';
    thead.innerHTML = cabecera;

    if (!filas.length) {
      tbody.innerHTML = '<tr><td class="dg-empty" colspan="' +
        (1 + activas.length) + '">No hay lotes que coincidan con los filtros.</td></tr>';
      return;
    }

    var html = '';
    if (!maxAves) {
      html += '<tr><td class="dg-ave-col">—</td><td class="dg-empty" colspan="' +
        (filas.length * activas.length) +
        '">Los lotes seleccionados no tienen aves evaluadas.</td></tr>';
    } else {
      for (var i = 0; i < maxAves; i++) {
        html += '<tr><td class="dg-ave-col">AVE ' + (i + 1) + '</td>';
        filas.forEach(function (f) {
          var ave = (f.aves || [])[i];
          activas.forEach(function (v) {
            html += '<td class="dg-val-celda">' +
              celdaValor(ave ? ave[v.clave] : null, v,
                ave && ave.color_molleja, ave && ave.color_intestino) +
              '</td>';
          });
        });
        html += '</tr>';
      }
    }

    html += '<tr class="dg-prom-row"><td class="dg-ave-col">PROMEDIOS</td>';
    filas.forEach(function (f) {
      activas.forEach(function (v) {
        html += '<td class="dg-prom-celda">' +
          celdaValor(f.promedios ? f.promedios[v.clave] : null, v,
            f.promedios && f.promedios.color_molleja,
            f.promedios && f.promedios.color_intestino) +
          '</td>';
      });
    });
    html += '</tr>';
    tbody.innerHTML = html;

    window.requestAnimationFrame(function () {
      var primera = thead.rows[0];
      var segunda = thead.rows[1];
      if (!primera || !segunda) return;
      var alto = Math.ceil(primera.getBoundingClientRect().height);
      Array.prototype.forEach.call(segunda.cells, function (th) {
        th.style.top = alto + 'px';
      });
    });
  }

  function puntosDeVariable(v, filas) {
    var puntos = [];
    (filas || filasFiltradas()).forEach(function (f) {
      if (!tieneAvesEvaluadas(f)) return;
      var valor = f.promedios ? f.promedios[v.clave] : null;
      if (valor === null || valor === undefined) return;
      puntos.push({
        lote: f.lote,
        fecha: f.fecha,
        valor: Number(valor),
        variedad: f.variedad,
        marca: f.marca_galpon,
        aves: (f.aves || []).length
      });
    });
    return puntos;
  }

  function construirGrafico(v, puntos, grande, valorGeom, altoPx) {
    var titulo = v.titulo + (v.unidad ? ' (' + v.unidad + ')' : '');
    var tema = paletaGrafico(esTemaOscuro());
    var valores = puntos.map(function (p) { return p.valor; });
    var minimo = Math.min.apply(null, valores);
    var maximo = Math.max.apply(null, valores);
    var promedio = valores.reduce(function (a, b) { return a + b; }, 0) / valores.length;
    var coloresPunto = puntos.map(function (p) { return colorLote(p.lote, p.variedad); });

    var geom = (valorGeom === null || valorGeom === undefined) ? null : Number(valorGeom);
    if (geom === null || !isFinite(geom)) geom = null;

    var rango = maximo - minimo;
    var margen = rango > 0 ? rango * 0.08 : Math.max(Math.abs(maximo) * 0.05, 1);
    var yMin = minimo - margen;
    var yMax = maximo + margen;

    var datosHover = puntos.map(function (p) {
      return {
        lote: esc(p.lote),
        valor: esc(fmt(p.valor, v.decimales) + (v.unidad ? ' ' + v.unidad : '')),
        fecha: esc(fmtFecha(p.fecha) || '-'),
        variedad: esc(p.variedad || '-'),
        marca: esc(p.marca || '-'),
        aves: esc(p.aves + (p.aves === 1 ? ' ave' : ' aves'))
      };
    });
    var plantillaHover = '<b>Lote %{customdata.lote}</b><br>' +
      esc(titulo) + ': %{customdata.valor}<br>' +
      'Fecha: %{customdata.fecha}<br>' +
      'Variedad: %{customdata.variedad}<br>' +
      'Marca galpón: %{customdata.marca}<br>' +
      'Aves evaluadas: %{customdata.aves}' +
      '<extra></extra>';

    var traza = {
      x: puntos.map(function (p) { return p.lote; }),
      y: valores,
      customdata: datosHover,
      name: v.titulo,
      type: 'scatter',
      mode: 'lines+markers',
      line: { color: tema.linea, width: grande ? 2 : 1.8 },
      connectgaps: true,
      marker: { color: coloresPunto, size: grande ? 9 : 7 },
      hovertemplate: plantillaHover
    };

    var margenes = grande
      ? { l: 58, r: 112, t: 16, b: 78 }
      : { l: 46, r: 84, t: 8, b: 68 };
    var altoTotal = altoPx || (grande ? 600 : 200);
    var altoPlot = Math.max(altoTotal - margenes.t - margenes.b, 60);

    var coloresRef = [
      { valor: minimo, color: tema.minimo, width: 1, dash: 'dot' },
      { valor: promedio, color: tema.promedio, width: grande ? 2.8 : 2.2, dash: 'dash' },
      { valor: maximo, color: tema.maximo, width: 1, dash: 'dot' }
    ];
    var shapes = coloresRef.map(function (r) {
      return {
        type: 'line', xref: 'paper', x0: 0, x1: 1,
        y0: r.valor, y1: r.valor,
        line: { color: r.color, width: r.width, dash: r.dash }
      };
    });
    if (geom !== null) {
      shapes.push({
        type: 'line', xref: 'paper', x0: 0, x1: 1,
        y0: geom, y1: geom,
        line: { color: tema.geom, width: grande ? 3.4 : 2.8, dash: 'dashdot' }
      });
    }

    var anotaciones = anotacionesEjeX(puntos, coloresPunto, grande);
    function etiquetaLinea(texto, color, valor, desplaza) {
      return {
        x: 1, xref: 'paper', xanchor: 'left', xshift: grande ? 8 : 6,
        y: valor, yref: 'y', yanchor: 'middle', yshift: desplaza || 0,
        text: '<b>' + texto + '</b>',
        showarrow: false,
        font: { size: grande ? 7.5 : 5.5, color: color, family: 'Arial' },
        bgcolor: tema.fondoAnotacion,
        bordercolor: color,
        borderwidth: 0.6,
        borderpad: 1.2
      };
    }
    var desplazaProm = 0;
    var desplazaGeom = 0;
    if (geom !== null) {
      var separacionPx = Math.abs(promedio - geom) / (yMax - yMin) * altoPlot;
      if (separacionPx < 9) {
        if (geom >= promedio) {
          // El promedio geometrico esta arriba: su etiqueta sube y la general baja.
          desplazaGeom = 5;
          desplazaProm = -5;
        } else {
          desplazaGeom = -5;
          desplazaProm = 5;
        }
      }
      anotaciones.push(etiquetaLinea('PROMEDIO GENERAL', tema.promedio, promedio, desplazaProm));
      anotaciones.push(etiquetaLinea('PROMEDIO GEOMÉTRICO', tema.geom, geom, desplazaGeom));
    } else {
      anotaciones.push(etiquetaLinea('PROMEDIO GENERAL', tema.promedio, promedio, 0));
    }

    var layout = {
      margin: margenes,
      showlegend: false,
      xaxis: {
        type: 'category',
        showticklabels: false,
        ticks: '',
        ticklen: 0,
        gridcolor: tema.rejilla,
        zeroline: false,
        automargin: false
      },
      yaxis: {
        title: {
          text: titulo,
          font: {
            size: grande ? 12 : 9,
            color: tema.oscuro ? tema.texto : (v.color || '#41505f')
          }
        },
        tickfont: { size: grande ? 10 : 9, color: tema.texto },
        gridcolor: tema.rejilla,
        zeroline: false,
        range: [yMin, yMax],
        autorange: false
      },
      font: { color: tema.texto },
      hovermode: 'closest',
      hoverlabel: {
        bgcolor: tema.oscuro ? '#2b333c' : '#ffffff',
        bordercolor: tema.oscuro ? '#46515c' : '#e2e6ea',
        font: { color: tema.oscuro ? '#e8edf3' : '#2b2f33' }
      },
      paper_bgcolor: tema.fondo,
      plot_bgcolor: tema.fondo,
      shapes: shapes,
      annotations: anotaciones
    };

    return {
      traza: traza,
      layout: layout,
      config: { responsive: true, displaylogo: false, displayModeBar: false },
      minimo: minimo,
      promedio: promedio,
      geom: geom,
      maximo: maximo
    };
  }

  function textoReferencia(g, v) {
    var tema = paletaGrafico(esTemaOscuro());
    function item(color, etiqueta, valor, clase) {
      return '<span class="dg-ref-item' + (clase ? ' ' + clase : '') + '">' +
        '<i class="dg-ref-chip" style="background:' + color + ';"></i>' +
        etiqueta + ' ' + esc(fmt(valor, v.decimales)) + '</span>';
    }
    var partes = [
      item(tema.minimo, 'Mín', g.minimo),
      item(tema.promedio, 'Prom', g.promedio),
      item(tema.geom, 'Prom geom', g.geom, 'dg-ref-geom'),
      item(tema.maximo, 'Máx', g.maximo)
    ];
    return partes.join(' · ') + (v.unidad ? ' ' + esc(v.unidad) : '');
  }

  function pintarGraficos(filas, geo) {
    var grid = document.getElementById('digestivoGraficos');
    if (!grid) return;
    var activas = columnasActivas();
    if (!filas) filas = filasFiltradas();
    if (!geo) geo = calcularGeomean(filas);
    grid.innerHTML = '';

    activas.forEach(function (v) {
      var puntos = puntosDeVariable(v, filas);
      var col = document.createElement('div');
      col.className = 'col-12 col-md-6 col-xl-4';
      var titulo = v.titulo + (v.unidad ? ' (' + v.unidad + ')' : '');
      var cardId = 'dgCard_' + v.clave;
      var fsId = 'dgFs_' + v.clave;
      col.innerHTML = '<div class="dg-chart-card card-pantalla-completa" id="' + cardId + '"' +
        ' data-fs-boton="' + fsId + '" style="--dg-chart-color:' + esc(v.color) + ';">' +
        '<div class="card-body">' +
        '<div class="dg-chart-head">' +
        '<h6 class="dg-chart-title">' + esc(titulo) + '</h6>' +
        '<button type="button" class="dg-chart-fs" id="' + fsId + '"' +
        ' data-clave="' + esc(v.clave) + '"' +
        ' title="Pantalla completa" aria-label="Pantalla completa de ' + esc(titulo) + '">' +
        '<i class="fas fa-expand" aria-hidden="true"></i></button>' +
        '</div>' +
        '<div class="dg-chart" id="dgChart_' + esc(v.clave) + '"></div>' +
        '<div class="dg-chart-ref" id="dgRef_' + esc(v.clave) + '"></div>' +
        '</div></div>';
      grid.appendChild(col);

      var caja = document.getElementById('dgChart_' + v.clave);
      var ref = document.getElementById('dgRef_' + v.clave);
      if (!caja) return;
      if (!puntos.length || !window.Plotly) {
        caja.className = 'dg-chart-empty';
        caja.textContent = 'Sin datos para esta variable.';
        if (ref) ref.textContent = '';
        return;
      }

      var g = construirGrafico(v, puntos, false, geo.valores[v.clave], caja.clientHeight);
      window.Plotly.react(caja, [g.traza], g.layout, g.config);
      if (ref) ref.innerHTML = textoReferencia(g, v);
    });
  }

  // Pantalla completa individual por grafico, con filtros reutilizados del DOM.
  function crearOverlayFs() {
    var existente = document.getElementById('digestivoGraficoFs');
    if (existente) return existente;
    var overlay = document.createElement('div');
    overlay.id = 'digestivoGraficoFs';
    overlay.className = 'dg-fs-overlay';
    overlay.hidden = true;
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-labelledby', 'dgFsTitulo');
    overlay.innerHTML =
      '<div class="dg-fs-head">' +
        '<div class="dg-fs-head-top">' +
          '<h5 class="dg-fs-titulo" id="dgFsTitulo"></h5>' +
          '<button type="button" class="dg-fs-salir" id="dgFsSalir">' +
            '<i class="fas fa-compress" aria-hidden="true"></i> Salir de pantalla completa' +
          '</button>' +
        '</div>' +
        '<div class="dg-fs-filtros" id="dgFsFiltros"></div>' +
      '</div>' +
      '<div class="dg-fs-cuerpo">' +
        '<div class="dg-chart dg-chart-grande" id="dgFsChart"></div>' +
        '<div class="dg-chart-ref" id="dgFsRef"></div>' +
      '</div>';
    document.body.appendChild(overlay);
    document.getElementById('dgFsSalir').addEventListener('click', cerrarGraficoFs);
    return overlay;
  }

  function moverNodoFs(nodo, destino) {
    if (!nodo) return;
    nodosMovidosFs.push({ nodo: nodo, padre: nodo.parentNode, siguiente: nodo.nextSibling });
    destino.appendChild(nodo);
  }

  function restaurarNodosFs() {
    for (var i = nodosMovidosFs.length - 1; i >= 0; i--) {
      var r = nodosMovidosFs[i];
      if (!r.padre) continue;
      if (r.siguiente && r.siguiente.parentNode === r.padre) {
        r.padre.insertBefore(r.nodo, r.siguiente);
      } else {
        r.padre.appendChild(r.nodo);
      }
    }
    nodosMovidosFs = [];
  }

  function pintarGraficoFs(filas, geo) {
    if (!graficoFs) return;
    var overlay = document.getElementById('digestivoGraficoFs');
    if (!overlay || overlay.hidden) return;
    if (!filas) filas = filasFiltradas();
    if (!geo) geo = calcularGeomean(filas);
    var activas = columnasActivas();
    var v = activas.find(function (x) { return x.clave === graficoFs; });
    if (!v) {
      v = activas[0];
      graficoFs = v ? v.clave : null;
    }
    var titulo = document.getElementById('dgFsTitulo');
    var caja = document.getElementById('dgFsChart');
    var ref = document.getElementById('dgFsRef');
    if (!v) {
      if (titulo) titulo.textContent = 'Sin variable seleccionada';
      if (caja) {
        if (window.Plotly) {
          try { window.Plotly.purge(caja); } catch (e) { /* sin efecto */ }
        }
        caja.className = 'dg-chart dg-chart-grande dg-chart-empty';
        caja.textContent = 'Selecciona al menos una columna.';
      }
      if (ref) ref.innerHTML = '';
      return;
    }
    if (titulo) titulo.textContent = v.titulo + (v.unidad ? ' (' + v.unidad + ')' : '');
    if (!caja) return;
    var puntos = puntosDeVariable(v, filas);
    if (!puntos.length || !window.Plotly) {
      if (window.Plotly) {
        try { window.Plotly.purge(caja); } catch (e) { /* sin efecto */ }
      }
      caja.className = 'dg-chart dg-chart-grande dg-chart-empty';
      caja.textContent = 'Sin datos para esta variable.';
      if (ref) ref.innerHTML = '';
      return;
    }
    caja.className = 'dg-chart dg-chart-grande';
    var g = construirGrafico(v, puntos, true, geo.valores[v.clave], caja.clientHeight);
    window.Plotly.react(caja, [g.traza], g.layout, g.config);
    if (ref) ref.innerHTML = textoReferencia(g, v);
    window.requestAnimationFrame(function () {
      if (window.Plotly && window.Plotly.Plots) window.Plotly.Plots.resize(caja);
    });
  }

  function pantallaCompletaNativa(overlay) {
    var pedir = overlay.requestFullscreen || overlay.webkitRequestFullscreen;
    if (!pedir) return;
    try {
      var promesa = pedir.call(overlay);
      if (promesa && typeof promesa.catch === 'function') {
        promesa.catch(function (error) {
          // Si el navegador bloquea la pantalla completa, el overlay fijo sigue cubriendo la vista.
          console.warn('[pantalla completa] no se pudo activar:', error);
        });
      }
    } catch (error) {
      console.warn('[pantalla completa] no disponible:', error);
    }
  }

  function salirPantallaCompletaNativa(overlay) {
    var actual = document.fullscreenElement || document.webkitFullscreenElement;
    if (!actual || actual !== overlay) return;
    var salir = document.exitFullscreen || document.webkitExitFullscreen;
    if (!salir) return;
    try {
      var promesa = salir.call(document);
      if (promesa && typeof promesa.catch === 'function') promesa.catch(function () {});
    } catch (error) {
      /* sin efecto */
    }
  }

  function abrirGraficoFs(clave) {
    if (!clave || !variable(clave)) return;
    var overlay = crearOverlayFs();
    graficoFs = clave;
    if (!nodosMovidosFs.length) {
      var destino = document.getElementById('dgFsFiltros');
      moverNodoFs(document.getElementById('clLotes'), destino);
      moverNodoFs(document.getElementById('digestivoColumnas'), destino);
      moverNodoFs(document.getElementById('clasifEstado'), destino);
    }
    overlay.hidden = false;
    document.body.classList.add('dg-fs-abierto');
    // Pantalla completa real del navegador (oculta pestanas y barra) en el mismo clic.
    pantallaCompletaNativa(overlay);
    pintarGraficoFs();
    var salir = document.getElementById('dgFsSalir');
    if (salir) salir.focus();
  }

  function cerrarGraficoFs() {
    var overlay = document.getElementById('digestivoGraficoFs');
    if (!overlay || overlay.hidden) return;
    var clave = graficoFs;
    restaurarNodosFs();
    overlay.hidden = true;
    document.body.classList.remove('dg-fs-abierto');
    graficoFs = null;
    salirPantallaCompletaNativa(overlay);
    var caja = document.getElementById('dgFsChart');
    if (caja && window.Plotly) {
      try { window.Plotly.purge(caja); } catch (e) { /* sin efecto */ }
      caja.innerHTML = '';
    }
    pintarGraficos();
    window.requestAnimationFrame(function () {
      if (!window.Plotly || !window.Plotly.Plots) return;
      $$('#digestivoGraficos .js-plotly-plot').forEach(function (gd) {
        try { window.Plotly.Plots.resize(gd); } catch (e) { /* sin efecto */ }
      });
    });
    if (clave) {
      var boton = document.querySelector('#digestivoGraficos .dg-chart-fs[data-clave="' + clave + '"]');
      if (boton) boton.focus();
    }
  }

  function renderTodo() {
    var filas = filasFiltradas();
    var geo = calcularGeomean(filas);
    pintarGeomean(geo);
    pintarColumnas();
    actualizarEstado(filas);
    pintarTabla(filas);
    pintarGraficos(filas, geo);
    pintarGraficoFs(filas, geo);
  }

  document.addEventListener('DOMContentLoaded', function () {
    $$('#digestivoColumnas .clasif-cat[data-col]').forEach(function (boton) {
      boton.addEventListener('click', function () {
        var clave = boton.dataset.col;
        if (clave === 'TODAS') {
          datos.variables.forEach(function (v) { columnas[v.clave] = true; });
        } else {
          var activas = datos.variables.filter(function (v) { return columnas[v.clave]; }).length;
          if (activas === datos.variables.length) {
            datos.variables.forEach(function (v) { columnas[v.clave] = false; });
            columnas[clave] = true;
          } else if (columnas[clave]) {
            if (activas > 1) columnas[clave] = false;
          } else {
            columnas[clave] = true;
          }
        }
        renderTodo();
      });
    });

    $$('#digestivoChecks .chk-incluir').forEach(function (chk) {
      chk.addEventListener('change', programarRender);
    });

    var botonVistaFs = document.getElementById('digestivoFullscreen');
    if (botonVistaFs) {
      botonVistaFs.addEventListener('click', function () {
        window.digestivoPantallaCompletaVista(false);
      });
    }

    var gridGraficos = document.getElementById('digestivoGraficos');
    if (gridGraficos) {
      gridGraficos.addEventListener('click', function (e) {
        var boton = e.target.closest ? e.target.closest('.dg-chart-fs') : null;
        if (!boton) return;
        abrirGraficoFs(boton.dataset.clave);
      });
    }

    document.addEventListener('asm:tema', programarRender);

    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || !graficoFs) return;
      var panelLotes = document.getElementById('clPanel');
      if (panelLotes && panelLotes.classList.contains('abierto')) return;
      cerrarGraficoFs();
    }, true);

    function alCambiarPantallaCompleta() {
      var elemento = document.fullscreenElement || document.webkitFullscreenElement;
      var scope = document.getElementById('digestivoFsScope');
      var overlayGrafico = document.getElementById('digestivoGraficoFs');
      var activo = elemento === scope;
      if (!activo && scope) scope.classList.remove('dg-fs-grafico');
      if (botonVistaFs) {
        botonVistaFs.innerHTML = activo
          ? '<i class="fas fa-compress" aria-hidden="true"></i> Salir de pantalla completa'
          : '<i class="fas fa-expand" aria-hidden="true"></i> Pantalla completa';
      }
      // Si el navegador sale de pantalla completa (ESC del navegador) con el
      // grafico individual abierto, se cierra tambien el overlay.
      if (graficoFs && overlayGrafico && !overlayGrafico.hidden && elemento !== overlayGrafico) {
        cerrarGraficoFs();
      }
      setTimeout(function () {
        if (!window.Plotly || !window.Plotly.Plots) return;
        var cajaFs = document.getElementById('dgFsChart');
        if (cajaFs && cajaFs.data) {
          try { window.Plotly.Plots.resize(cajaFs); } catch (e) { /* sin efecto */ }
        }
        $$('#digestivoGraficos .js-plotly-plot').forEach(function (gd) {
          try { window.Plotly.Plots.resize(gd); } catch (e) { /* sin efecto */ }
        });
      }, 180);
    }
    document.addEventListener('fullscreenchange', alCambiarPantallaCompleta);
    document.addEventListener('webkitfullscreenchange', alCambiarPantallaCompleta);

    renderTodo();
  });

  window.digestivoPantallaCompletaVista = function (soloGraficos) {
    var scope = document.getElementById('digestivoFsScope');
    if (!scope) return;
    var activo = document.fullscreenElement || document.webkitFullscreenElement;
    if (activo === scope) {
      var salir = document.exitFullscreen || document.webkitExitFullscreen;
      if (salir) salir.call(document);
      return;
    }
    scope.classList.toggle('dg-fs-grafico', !!soloGraficos);
    var pedir = scope.requestFullscreen || scope.webkitRequestFullscreen;
    if (pedir) {
      var promesa = pedir.call(scope);
      if (promesa && typeof promesa.catch === 'function') {
        promesa.catch(function (error) {
          console.warn('[pantalla completa] no se pudo activar:', error);
        });
      }
    }
  };
})();
