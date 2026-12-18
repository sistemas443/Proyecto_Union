// Selección de rango tipo Excel: recuento, suma y promedio por columna.
// Funciona sobre tablas con celdas <input data-col="...">, filas <tr data-id>
// y un contenedor .tabla-scroll. El panel se inserta con
// templates/produccion/_panel_seleccion.html.
(function () {
  'use strict';

  var ETIQUETAS = {
    fecha: 'Fecha',
    fecha_dia: 'Fecha',
    fecha_fin_sem: 'Fecha',
    sem: 'Semana',
    sem_prod: 'Semana',
    dias: 'Días',
    produccion: 'Producción',
    consumo_kg: 'Consumo kilos',
    mortalidad: 'Mortalidad',
    sel: 'Sel',
    otros: 'Otros',
    observaciones: 'Observaciones',
    saldo_aves: 'Saldo aves',
    saldo_ave: 'Saldo aves',
    consumo_gr_a_d: 'Cons. Gr.A.D',
    consumo_gr_a_tab: 'Gr.A.D Tab',
    cons_gr_a_d: 'Cons. Gr.A.D',
    cons_gr_a_tab: 'Gr.A.D Tab',
    percent_diario_prod: '% Prod',
    prom_ave_dia_cc: 'Prom. Ave',
    consumo_agua: 'Agua',
    cons_tab: 'Consumo tabla',
    cons_real: 'Consumo real',
    cons_kilos_real: 'Kilos real',
    cons_kilos_ajustado: 'Kilos ajust.',
    cons_k_acum: 'K. acum.',
    cons_gr_ave_tab: 'Gr. ave tabla',
    cons_gr_ave_ao: 'Gr. ave real',
    cons_gr_ave_tab_acum: 'Gr. ave tab. ac.',
    cons_gr_ave_ac: 'Gr. ave real ac.',
    mort_sem: 'Mort. semanal',
    mort_select_sem: 'Sel.',
    mort_venta: 'Venta',
    porc_mort_sem: '% Mort. sem.',
    porc_mort_acm: '% Mort. acum.',
    porc_mort_acum: '% Mort. acum.',
    peso_tab: 'Peso tabla',
    peso_tabla: 'Peso tabla',
    peso_real: 'Peso real',
    unif_10_menos: '10% menos',
    unif_porc_unif: '% uniformidad',
    porc_uniformidad: '% uniformidad',
    unif_10_mas: '10% más',
    coef_variacion: 'Coef. variación',
    ganancia_ave_dia: 'Gan. ave día',
    ganancia_ave: 'Gan. ave',
    conv_sem: 'Conversión sem.',
    conv_sem_tab: 'Conv. tabla',
    conv_sem_real: 'Conv. real',
    conv_acum_real: 'Conv. acum.',
    kg_sem: 'Kilos semana',
    kg_acum: 'Kilos acum.',
    prod_huevo_sem: 'Huevos semana',
    prod_huevo_tab: 'Huevos tabla',
    prod_huevo_real: 'Huevos real',
    h_av_aloj_real: 'Huevos ave alojada',
    h_av_aloj_tab: 'H.A.A. tabla',
    masa_huevo_real_sem: 'Masa semanal',
    masa_huevo_real_acum: 'Masa acumulada',
    sv: 'Semana/valor',
    clas_jum: 'Jumbo',
    clas_extra: 'Extra',
    clas_aa: 'AA',
    clas_a: 'A',
    clas_b: 'B',
    clas_c: 'C',
    clas_pipo: 'Pipo',
    clas_sucio: 'Sucio',
    clas_totiao: 'Totiao',
    clas_yema: 'Yema',
    clas_segundas: 'Segundas',
    clas_ttl: 'Total',
    acum_jum: 'Acum. jumbo',
    acum_extra: 'Acum. extra',
    acum_aa: 'Acum. AA',
    acum_a: 'Acum. A',
    acum_b: 'Acum. B',
    acum_c: 'Acum. C',
    acum_pipo: 'Acum. pipo',
    acum_sucio: 'Acum. sucio',
    acum_totiao: 'Acum. totiao',
    acum_yema: 'Acum. yema',
    acum_segundas: 'Acum. segundas',
    acum_total: 'Acum. total'
  };

  function etiquetaColumna(columna) {
    if (!columna) return '';
    if (ETIQUETAS[columna]) return ETIQUETAS[columna];
    return columna.replace(/_/g, ' ').replace(/\b\w/g, function (letra) {
      return letra.toUpperCase();
    });
  }

  function iniciar() {
    var panel = document.getElementById('panelSeleccion');
    var rangoTexto = document.getElementById('seleccionRango');
    var resultados = document.getElementById('seleccionResultados');
    var datos = document.getElementById('seleccionDatos');
    if (!panel || !rangoTexto || !resultados || !datos) return;

    // Primera Semana normal tiene IDs propios (tabla oficial + Día 2).
    // En el resto de vistas se mantiene el comportamiento de una sola tabla,
    // y en el comparador (varias tablas sin estos IDs) no se inicializa.
    var tablaDia1 = document.getElementById('tablaDia1Contenedor');
    var tablaDia2 = document.getElementById('tablaDia2Contenedor');
    var contenedores = [];

    if (tablaDia1) {
      contenedores.push(tablaDia1);
      if (tablaDia2) contenedores.push(tablaDia2);
    } else {
      var visibles = Array.prototype.filter.call(
        document.querySelectorAll('.tabla-scroll'),
        function (elemento) { return elemento.offsetParent !== null; }
      );
      if (visibles.length !== 1) return;
      contenedores = visibles;
    }

    var controladores = [];
    var activo = null;

    var alturaFrame = 0;
    function ajustarAltura() {
      if (alturaFrame) return;
      alturaFrame = requestAnimationFrame(function () {
        alturaFrame = 0;
        if (typeof window.ajustarAlturaPrimeraSemana === 'function') {
          window.ajustarAlturaPrimeraSemana();
        } else if (typeof window.aplicarAlturaTabla === 'function') {
          window.aplicarAlturaTabla();
        } else {
          window.dispatchEvent(new Event('resize'));
        }
      });
    }

    function ocultarResultados() {
      if (datos.style.display === 'none') return;
      datos.style.display = 'none';
      resultados.innerHTML = '';
      ajustarAltura();
    }

    function activar(controlador) {
      if (activo === controlador) return;
      if (activo) activo.limpiar();
      activo = controlador;
    }

    function limpiarActivo() {
      if (activo) activo.limpiar();
      activo = null;
    }

    function crearControlador(contenedor) {
      var tabla = contenedor.querySelector('table');
      if (!tabla) return null;
      var cuerpo = tabla.querySelector('tbody');
      if (!cuerpo) return null;
      var filas = Array.prototype.slice.call(cuerpo.querySelectorAll('tr[data-id]'));
      if (!filas.length) return null;

      var columnaFecha = -1;
      if (filas[0]) {
        for (var i = 0; i < filas[0].cells.length; i++) {
          if (filas[0].cells[i].querySelector('input[data-fecha-original]')) {
            columnaFecha = i;
            break;
          }
        }
      }

      var ancla = null;
      var rango = null;
      var origen = null;
      var pendiente = false;
      var arrastrando = false;
      var celdasMarcadas = [];
      var marcadasSet = new Set();
      var framePendiente = false;
      var ultimoPunto = null;

      // Referencias cacheadas: evita consultar el DOM por cada celda al
      // calcular promedios o repintar la selección.
      var cacheInputs = filas.map(function (fila) {
        return Array.prototype.map.call(fila.cells, function (celda) {
          return celda.querySelector('input');
        });
      });
      var indiceFila = new Map();
      filas.forEach(function (fila, indice) { indiceFila.set(fila, indice); });
      var cacheValores = new WeakMap();

      function rectangulo(a, b) {
        return {
          r1: Math.min(a.r, b.r), r2: Math.max(a.r, b.r),
          c1: Math.min(a.c, b.c), c2: Math.max(a.c, b.c)
        };
      }

      function inputDe(r, columna) {
        var filaInputs = cacheInputs[r];
        return filaInputs ? (filaInputs[columna] || null) : null;
      }

      function columnaDe(r, columna) {
        var input = inputDe(r, columna);
        return input ? (input.dataset.col || '') : '';
      }

      function parseNumero(valor) {
        if (valor === null || valor === undefined) return null;
        var texto = String(valor).trim();
        if (texto === '') return null;
        if (texto.indexOf(',') !== -1 && texto.indexOf('.') !== -1) {
          texto = texto.replace(/\./g, '').replace(',', '.');
        } else if (texto.indexOf(',') !== -1) {
          texto = texto.replace(',', '.');
        } else if (/^-?\d{1,3}(\.\d{3})+$/.test(texto)) {
          // Formato español de miles sin decimales, por ejemplo 12.345
          texto = texto.replace(/\./g, '');
        }
        if (!/^-?\d+(\.\d+)?$/.test(texto)) return null;
        var numero = parseFloat(texto);
        return isFinite(numero) ? numero : null;
      }

      function valorDeInput(input) {
        if (!input) return null;
        var crudo = input.value;
        var previo = cacheValores.get(input);
        if (previo && previo.crudo === crudo) return previo.valor;
        var valor = parseNumero(crudo);
        cacheValores.set(input, { crudo: crudo, valor: valor });
        return valor;
      }

      function formatear(numero) {
        return numero.toLocaleString('es-CO', {
          minimumFractionDigits: 0,
          maximumFractionDigits: 3
        });
      }

      // El promedio conserva hasta dos decimales (antes se redondeaba a entero
      // y mostraba 43 para un promedio real de 42,78).
      function formatearPromedio(numero) {
        return numero.toLocaleString('es-CO', {
          minimumFractionDigits: 0,
          maximumFractionDigits: 3
        });
      }

      function inputFecha(fila) {
        return fila ? fila.querySelector('input[data-fecha-original]') : null;
      }

      function fechaDeFila(fila) {
        var input = inputFecha(fila);
        var original = input ? (input.getAttribute('data-fecha-original') || '').trim() : '';
        var partes = original.split('-');
        if (partes.length < 3) return null;
        var fecha = new Date(
          parseInt(partes[0], 10),
          parseInt(partes[1], 10) - 1,
          parseInt(partes[2].slice(0, 2), 10)
        );
        return isNaN(fecha.getTime()) ? null : fecha;
      }

      function textoFecha(fecha) {
        if (!fecha) return '';
        return fecha.toLocaleDateString('es-CO', {
          weekday: 'short', day: '2-digit', month: 'short'
        }).replace(/\./g, '');
      }

      function fechaCrudaDe(fila) {
        var input = inputFecha(fila);
        if (!input) return '';
        var original = (input.getAttribute('data-fecha-original') || '').trim();
        return original ? original.split(' ')[0] : String(input.value || '');
      }

      function limpiarMarcas() {
        celdasMarcadas.forEach(function (celda) {
          celda.classList.remove('celda-seleccionada');
          celda.classList.remove('celda-fecha-seleccionada');
          celda.style.boxShadow = '';
          celda._selSombra = '';
        });
        celdasMarcadas = [];
        marcadasSet = new Set();
      }

      function esRangoMultiple() {
        return !!rango && !(rango.r1 === rango.r2 && rango.c1 === rango.c2);
      }

      function resumirColumna(columna, desde, hasta) {
        var suma = 0;
        var cuenta = 0;
        for (var r = desde; r <= hasta; r++) {
          var input = inputDe(r, columna);
          var valor = valorDeInput(input);
          if (valor !== null) {
            suma += valor;
            cuenta += 1;
          }
        }
        if (cuenta === 0) return null;
        return { suma: suma, cuenta: cuenta, promedio: suma / cuenta };
      }

      // Borra el contenido de las celdas seleccionadas que sean editables.
      // Las celdas calculadas o bloqueadas (readonly/disabled) se omiten.
      function borrarSeleccion(e) {
        if (!rango) return false;
        var objetivo = e && e.target;
        if (objetivo && objetivo.closest && objetivo.closest('#panelSeleccion')) return false;

        var esCampo = !!(objetivo && (
          objetivo.tagName === 'INPUT' || objetivo.tagName === 'TEXTAREA' ||
          objetivo.tagName === 'SELECT' || objetivo.isContentEditable
        ));
        if (esCampo) {
          // Si el foco está en otro campo (buscador, etc.) se deja su edición normal.
          if (!tabla.contains(objetivo)) return false;
          // Con una sola celda editable enfocada, Delete/Backspace edita el texto.
          if (!esRangoMultiple() && objetivo.tagName === 'INPUT' &&
              !objetivo.readOnly && !objetivo.disabled) {
            return false;
          }
        }

        var cambios = 0;
        for (var r = rango.r1; r <= rango.r2; r++) {
          for (var c = rango.c1; c <= rango.c2; c++) {
            var input = inputDe(r, c);
            if (!input || input.readOnly || input.disabled) continue;
            var tipo = (input.type || '').toLowerCase();
            if (tipo === 'checkbox' || tipo === 'radio' || tipo === 'file' ||
                tipo === 'button' || tipo === 'submit' || tipo === 'reset' || tipo === 'hidden') {
              continue;
            }
            var tieneFecha = input.hasAttribute('data-fecha-original');
            var teniaValor = input.value !== '' ||
              (tieneFecha && String(input.getAttribute('data-fecha-original') || '') !== '');
            if (!teniaValor) continue;

            input.value = '';
            if (tieneFecha) input.setAttribute('data-fecha-original', '');
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            cambios++;
          }
        }

        if (cambios > 0) actualizarPanel();
        return true;
      }

      function datoHtml(etiqueta, valor) {
        return '<span class="ps-seleccion-dato"><span class="ps-seleccion-etiqueta">' + etiqueta + ':</span>'
          + '<span class="ps-seleccion-valor">' + valor + '</span></span>';
      }

      function actualizarPanel() {
        if (!esRangoMultiple()) {
          ocultarResultados();
          return;
        }

        var primeraFila = filas[rango.r1];
        var ultimaFila = filas[rango.r2];
        var fechaInicio = textoFecha(fechaDeFila(primeraFila));
        var fechaFin = textoFecha(fechaDeFila(ultimaFila));
        var hayFechas = fechaInicio && fechaFin;
        var prefijo = controlador.esDia2 ? 'Día 2 · ' : '';

        rangoTexto.textContent = hayFechas ? prefijo + fechaInicio + ' a ' + fechaFin : (prefijo ? 'Día 2' : '');
        rangoTexto.style.display = (hayFechas || prefijo) ? '' : 'none';

        var gruposHtml = '';
        for (var c = rango.c1; c <= rango.c2; c++) {
          var columna = columnaDe(rango.r1, c);
          if (!columna) continue;

          var resumen = resumirColumna(c, rango.r1, rango.r2);
          if (!resumen) continue;

          gruposHtml += '<span class="ps-seleccion-grupo">'
            + '<span class="ps-seleccion-columna">' + etiquetaColumna(columna) + '</span>'
            + datoHtml('Promedio', formatearPromedio(resumen.promedio))
            + datoHtml('Recuento', resumen.cuenta)
            + datoHtml('Suma', formatear(resumen.suma))
            + '</span>';
        }

        if (!gruposHtml) {
          gruposHtml = '<span class="ps-seleccion-grupo">La selección no contiene valores numéricos</span>';
        }

        resultados.innerHTML = gruposHtml;
        datos.style.display = 'flex';
        ajustarAltura();
      }

      function limpiarSeleccion() {
        rango = null;
        ancla = null;
        pendiente = false;
        arrastrando = false;
        ultimoPunto = null;
        framePendiente = false;
        limpiarMarcas();
        if (activo === controlador) ocultarResultados();
      }

      function sombraBorde(r, c) {
        var sombras = [];
        if (r === rango.r1) sombras.push('inset 0 1px 0 0 var(--action-primary)');
        if (r === rango.r2) sombras.push('inset 0 -1px 0 0 var(--action-primary)');
        if (c === rango.c1) sombras.push('inset 1px 0 0 0 var(--action-primary)');
        if (c === rango.c2) sombras.push('inset -1px 0 0 0 var(--action-primary)');
        return sombras.join(', ');
      }

      function pintar() {
        if (!rango) {
          limpiarMarcas();
          if (activo === controlador) ocultarResultados();
          return;
        }

        // Se calcula el nuevo conjunto y solo se toca lo que cambió: repintar
        // cientos de celdas en cada mousemove era lo que hacía lenta la selección.
        var nuevas = new Set();

        for (var r = rango.r1; r <= rango.r2; r++) {
          var fila = filas[r];
          if (!fila) continue;

          for (var c = rango.c1; c <= rango.c2; c++) {
            var celda = fila.cells[c];
            if (!celda) continue;
            nuevas.add(celda);

            if (!marcadasSet.has(celda)) {
              celda.classList.add('celda-seleccionada');
            }

            var sombra = sombraBorde(r, c);
            if (sombra !== (celda._selSombra || '')) {
              celda.style.boxShadow = sombra;
              celda._selSombra = sombra;
            }
          }

          if (columnaFecha >= 0 && fila.cells[columnaFecha]) {
            var celdaFecha = fila.cells[columnaFecha];
            nuevas.add(celdaFecha);
            if (!marcadasSet.has(celdaFecha)) {
              celdaFecha.classList.add('celda-fecha-seleccionada');
            }
          }
        }

        celdasMarcadas.forEach(function (celda) {
          if (nuevas.has(celda)) return;
          celda.classList.remove('celda-seleccionada');
          celda.classList.remove('celda-fecha-seleccionada');
          celda.style.boxShadow = '';
          celda._selSombra = '';
        });

        celdasMarcadas = Array.from(nuevas);
        marcadasSet = nuevas;

        if (!arrastrando && !pendiente && activo === controlador) actualizarPanel();
      }

      function celdaBajo(x, y) {
        var elemento = document.elementFromPoint(x, y);
        if (!elemento) return null;
        var celda = elemento.closest('td');
        if (!celda) return null;
        var fila = celda.closest('tr[data-id]');
        if (!fila || !cuerpo.contains(fila)) return null;
        var indice = indiceFila.get(fila);
        return { fila: indice === undefined ? -1 : indice, celda: celda };
      }

      function desplazarPorBorde(y) {
        var rect = contenedor.getBoundingClientRect();
        var margen = 32;
        if (y - rect.top < margen) contenedor.scrollTop -= 45;
        else if (rect.bottom - y < margen) contenedor.scrollTop += 45;
      }

      function procesarMovimiento(x, y) {
        if (!arrastrando) return;
        desplazarPorBorde(y);

        var destino = celdaBajo(x, y);
        if (!destino || destino.fila < 0 || !ancla) return;

        var siguiente = rectangulo(ancla, { r: destino.fila, c: destino.celda.cellIndex });
        var cambio = !rango || siguiente.r1 !== rango.r1 || siguiente.r2 !== rango.r2 ||
          siguiente.c1 !== rango.c1 || siguiente.c2 !== rango.c2;
        if (cambio) {
          rango = siguiente;
          pintar();
        }
      }

      function manejarMovimiento(e) {
        if (!pendiente && !arrastrando) return;

        if (!arrastrando) {
          var distancia = Math.hypot(e.clientX - origen.x, e.clientY - origen.y);
          if (distancia < 5) return;

          arrastrando = true;
          pendiente = false;
          var seleccion = window.getSelection();
          if (seleccion) seleccion.removeAllRanges();
          if (document.activeElement && tabla.contains(document.activeElement)) {
            document.activeElement.blur();
          }
        }

        e.preventDefault();

        // Un solo repintado por frame: antes se recalculaba la selección en
        // cada evento mousemove y se sentía pegajoso en tablas largas.
        ultimoPunto = { x: e.clientX, y: e.clientY };
        if (framePendiente) return;
        framePendiente = true;
        requestAnimationFrame(function () {
          framePendiente = false;
          if (ultimoPunto) procesarMovimiento(ultimoPunto.x, ultimoPunto.y);
        });
      }

      function terminarArrastre() {
        if (arrastrando) {
          if (ultimoPunto) procesarMovimiento(ultimoPunto.x, ultimoPunto.y);
          arrastrando = false;
          pintar();
        }
        pendiente = false;
        ultimoPunto = null;
        ajustarAltura();
      }

      var controlador = {
        contenedor: contenedor,
        esDia2: contenedor.getAttribute('data-tabla') === 'dia2',
        get rango() { return rango; },
        get filas() { return filas; },
        resumirColumna: resumirColumna,
        columnaDe: columnaDe,
        fechaCrudaDe: fechaCrudaDe,
        formatear: formatear,
        limpiar: limpiarSeleccion,
        borrar: borrarSeleccion,
        manejarMovimiento: manejarMovimiento,
        terminarArrastre: terminarArrastre
      };

      tabla.addEventListener('mousedown', function (e) {
        if (e.button !== 0) return;
        var celda = e.target.closest('td');
        if (!celda) return;
        var fila = celda.closest('tr[data-id]');
        if (!fila || !cuerpo.contains(fila)) return;

        var r = indiceFila.get(fila);
        var c = celda.cellIndex;
        if (r === undefined || r < 0) return;

        activar(controlador);

        if (e.shiftKey && ancla) {
          pendiente = false;
          arrastrando = false;
          rango = rectangulo(ancla, { r: r, c: c });
          pintar();
          return;
        }

        ancla = { r: r, c: c };
        origen = { x: e.clientX, y: e.clientY };
        pendiente = true;
        arrastrando = false;
        rango = { r1: r, c1: c, r2: r, c2: c };
        pintar();
      });

      return controlador;
    }

    contenedores.forEach(function (contenedor) {
      var controlador = crearControlador(contenedor);
      if (controlador) controladores.push(controlador);
    });
    if (!controladores.length) return;

    document.addEventListener('mousemove', function (e) {
      if (activo) activo.manejarMovimiento(e);
    });

    document.addEventListener('mouseup', function () {
      if (activo) activo.terminarArrastre();
    });

    window.addEventListener('blur', function () {
      if (activo) activo.terminarArrastre();
    });

    document.addEventListener('mousedown', function (e) {
      if (!activo) return;
      if (e.target.closest('#panelSeleccion')) return;
      if (activo.contenedor.contains(e.target)) return;
      limpiarActivo();
    });

    document.addEventListener('keydown', function (e) {
      if (!activo) return;
      if (e.key === 'Escape') {
        limpiarActivo();
        return;
      }
      if (e.key !== 'Delete' && e.key !== 'Backspace') return;
      if (activo.borrar(e)) e.preventDefault();
    });

    function copiarConRespaldo(texto, alTerminar) {
      var area = document.createElement('textarea');
      area.value = texto;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand('copy');
        alTerminar();
      } catch (err) {
        console.error('No se pudo copiar la selección:', err);
      }
      document.body.removeChild(area);
    }

    function copiarAlPortapapeles(texto, boton) {
      var confirmar = function () {
        var original = boton.innerHTML;
        boton.innerHTML = "<i class='fas fa-check'></i>";
        boton.classList.add('ps-seleccion-ok');
        setTimeout(function () {
          boton.innerHTML = original;
          boton.classList.remove('ps-seleccion-ok');
        }, 1500);
      };

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(texto)
          .then(confirmar)
          .catch(function () { copiarConRespaldo(texto, confirmar); });
      } else {
        copiarConRespaldo(texto, confirmar);
      }
    }

    var btnCopiar = document.getElementById('btnCopiarSeleccion');
    if (btnCopiar) {
      btnCopiar.addEventListener('click', function () {
        if (!activo || !activo.rango) return;

        var rango = activo.rango;
        var filas = activo.filas;
        var primeraFila = filas[rango.r1];
        var fechaInicio = activo.fechaCrudaDe(primeraFila);
        var fechaFin = activo.fechaCrudaDe(filas[rango.r2]);
        var hayFechas = !!(fechaInicio || fechaFin);
        var filasTexto = [hayFechas
          ? ['Fecha inicio', 'Fecha fin', 'Columna', 'Promedio', 'Recuento', 'Suma']
          : ['Columna', 'Promedio', 'Recuento', 'Suma']];

        for (var c = rango.c1; c <= rango.c2; c++) {
          var columna = activo.columnaDe(rango.r1, c);
          if (!columna) continue;

          var resumen = activo.resumirColumna(c, rango.r1, rango.r2);
          if (!resumen) continue;

          if (hayFechas) {
            filasTexto.push([
              fechaInicio,
              fechaFin,
              etiquetaColumna(columna),
              formatearPromedio(resumen.promedio),
              String(resumen.cuenta),
              activo.formatear(resumen.suma)
            ]);
          } else {
            filasTexto.push([
              etiquetaColumna(columna),
              formatearPromedio(resumen.promedio),
              String(resumen.cuenta),
              activo.formatear(resumen.suma)
            ]);
          }
        }

        if (filasTexto.length < 2) return;

        var anchos = filasTexto[0].map(function (_, i) {
          return Math.max.apply(null, filasTexto.map(function (fila) {
            return String(fila[i]).length;
          }));
        });
        var lineas = filasTexto.map(function (fila) {
          return fila.map(function (campo, i) {
            return String(campo).padEnd(anchos[i], ' ');
          }).join('   ').trimEnd();
        });

        copiarAlPortapapeles(lineas.join('\n'), this);
      });
    }

    var btnBorrar = document.getElementById('btnBorrarSeleccion');
    if (btnBorrar) {
      btnBorrar.addEventListener('click', function () {
        if (!activo || !activo.rango) return;
        activo.borrar(null);
      });
    }

    var btnCerrar = document.getElementById('btnCerrarSeleccion');
    if (btnCerrar) {
      btnCerrar.addEventListener('click', limpiarActivo);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
