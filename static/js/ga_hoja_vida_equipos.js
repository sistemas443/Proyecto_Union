/* Hoja de vida de equipos - General / Gestion Ambiental */
(function () {
  'use strict';

  var nodoDatos = document.getElementById('hveDatos');
  if (!nodoDatos) return;

  var datos;
  try {
    datos = JSON.parse(nodoDatos.textContent || '{}');
  } catch (error) {
    return;
  }
  if (!datos || datos.error) return;

  var equipos = Array.isArray(datos.equipos) ? datos.equipos : [];
  var mantenimientos = Array.isArray(datos.mantenimientos) ? datos.mantenimientos : [];
  var resumen = datos.resumen || {};
  var STATIC = window.HVE_STATIC_URL || '/static/';
  var FOTO_PLACEHOLDER = STATIC + 'img/equipos/sin_foto.svg';

  /* Los modales se mueven a <body> para que ningun ancestro con
     animacion/transform los convierta en fixed relativo a la pagina. */
  ['hveModalEquipo', 'hveModalMantenimiento'].forEach(function (idModal) {
    var modalNodo = document.getElementById(idModal);
    if (modalNodo && modalNodo.parentElement !== document.body) {
      document.body.appendChild(modalNodo);
    }
  });

  var equiposPorId = {};
  equipos.forEach(function (equipo) { equiposPorId[equipo.id] = equipo; });

  var mttoPorId = {};
  var mttoPorEquipo = {};
  mantenimientos.forEach(function (mtto) {
    mttoPorId[mtto.id] = mtto;
    if (!mttoPorEquipo[mtto.id_equipo]) mttoPorEquipo[mtto.id_equipo] = [];
    mttoPorEquipo[mtto.id_equipo].push(mtto);
  });

  function $(selector, contexto) {
    return (contexto || document).querySelector(selector);
  }

  function $$(selector, contexto) {
    return Array.prototype.slice.call((contexto || document).querySelectorAll(selector));
  }

  function esc(texto) {
    return String(texto == null ? '' : texto).replace(/[&<>"']/g, function (caracter) {
      return {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
      }[caracter];
    });
  }

  function normalizar(texto) {
    return String(texto == null ? '' : texto)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  function textoOguion(valor) {
    if (valor === null || valor === undefined) return '\u2014';
    var texto = String(valor).trim();
    return texto || '\u2014';
  }

  function fechaCorta(valor) {
    if (!valor) return '\u2014';
    var coincide = String(valor).match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!coincide) return String(valor);
    return coincide[3] + '/' + coincide[2] + '/' + coincide[1];
  }

  function fmtEntero(valor) {
    var numero = Number(valor);
    if (!isFinite(numero)) return '\u2014';
    return new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 }).format(numero);
  }

  function fmtMoneda(valor) {
    if (valor === null || valor === undefined || valor === '') return '\u2014';
    var numero = Number(valor);
    if (!isFinite(numero)) return '\u2014';
    return new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0
    }).format(numero);
  }

  function claseTipo(tipo) {
    var normalizado = normalizar(tipo);
    if (normalizado.indexOf('prevent') !== -1) return 'preventivo';
    if (normalizado.indexOf('correct') !== -1) return 'correctivo';
    return 'otro';
  }

  function etiquetaTipo(tipo) {
    if (!tipo) return '<span class="hve-muted">\u2014</span>';
    var clase = claseTipo(tipo);
    return '<span class="hve-tag hve-tag-' + clase + '">' + esc(tipo) + '</span>';
  }

  function etiquetaArea(area) {
    return '<span class="hve-tag hve-tag-area">' + esc(area || 'General') + '</span>';
  }

  function infoEstadoPlan(estado) {
    if (estado === 'con_plan') return { texto: 'Con plan', clase: 'con-plan' };
    if (estado === 'sin_programar') return { texto: 'Sin programar', clase: 'sin-programar' };
    return { texto: 'Sin mantenimientos', clase: 'sin-mantenimiento' };
  }

  function etiquetaEstadoPlan(estado) {
    var info = infoEstadoPlan(estado);
    return '<span class="hve-tag hve-tag-' + info.clase + '">' + info.texto + '</span>';
  }

  function origenFotoEquipo(equipo) {
    if (!equipo.imagen_url) return FOTO_PLACEHOLDER;
    if (/^(data:|blob:|https?:|\/)/i.test(String(equipo.imagen_url))) {
      return equipo.imagen_url;
    }
    return STATIC + equipo.imagen_url;
  }

  function imagenEquipoHtml(equipo, alt, clase) {
    return '<img src="' + esc(origenFotoEquipo(equipo)) + '" alt="' + esc(alt || '') + '"' +
      (clase ? ' class="' + esc(clase) + '"' : '') +
      ' loading="lazy" data-placeholder="' + esc(FOTO_PLACEHOLDER) +
      '" onerror="this.onerror=null;this.src=this.dataset.placeholder">';
  }

  function miniaturaEquipo(equipo) {
    return '<span class="hve-thumb">' +
      imagenEquipoHtml(equipo, '', equipo.imagen_url ? '' : 'is-placeholder') +
      '</span>';
  }

  function celdaEquipo(equipo, conMiniatura) {
    var mini = conMiniatura ? miniaturaEquipo(equipo) : '';
    return '<div class="hve-equipo-cell">' + mini +
      '<span class="hve-equipo-text">' +
      '<span class="hve-equipo-name">' + esc(equipo.nombre) + '</span>' +
      (equipo.codigo ? '<span class="hve-equipo-code">' + esc(equipo.codigo) + '</span>' : '') +
      '</span></div>';
  }

  function marcaReferencia(equipo) {
    var marca = equipo.marca
      ? '<span class="hve-cell-main">' + esc(equipo.marca) + '</span>'
      : '';
    var referencia = equipo.referencia
      ? '<span class="' + (equipo.marca ? 'hve-cell-sub' : 'hve-cell-main') + '">' +
        esc(equipo.referencia) + '</span>'
      : '';
    if (!marca && !referencia) return '<span class="hve-muted">\u2014</span>';
    return marca + referencia;
  }

  function celdaMantenimientosEquipo(equipo) {
    if (!equipo.mantenimientos_count) {
      return '<span class="hve-muted">Sin registros</span>';
    }
    var html = '<span class="hve-mtto-count"><i class="bx bx-wrench" aria-hidden="true"></i>' +
      esc(equipo.mantenimientos_count) + '</span>';
    if (equipo.proximo_mantenimiento) {
      html += '<small class="hve-cell-sub">Pr\u00f3x.: ' + esc(equipo.proximo_mantenimiento) + '</small>';
    }
    return html;
  }

  function botonVer(titulo, atributo, valor) {
    return '<button type="button" class="hve-action-btn" ' + atributo + '="' + esc(valor) +
      '" title="' + esc(titulo) + '" aria-label="' + esc(titulo) + '">' +
      '<i class="bx bx-show" aria-hidden="true"></i></button>';
  }

  /* ---------- Resumen ---------- */
  function actualizarResumen() {
    function poner(id, valor) {
      var nodo = document.getElementById(id);
      if (nodo) nodo.textContent = valor;
    }
    poner('hveKpiEquipos', fmtEntero(resumen.total_equipos));
    poner('hveKpiEquiposSub', fmtEntero(resumen.total_areas) + ' \u00e1reas');
    poner('hveKpiMantenimientos', fmtEntero(resumen.total_mantenimientos));
    poner('hveKpiMantenimientosSub',
      fmtEntero(resumen.preventivos) + ' preventivos \u00b7 ' +
      fmtEntero(resumen.correctivos) + ' correctivos');
    poner('hveKpiPlan', fmtEntero(resumen.equipos_con_plan));
    poner('hveKpiPlanSub',
      fmtEntero(resumen.equipos_con_mantenimiento) + ' con historial \u00b7 ' +
      fmtEntero(resumen.equipos_sin_mantenimiento) + ' sin historial');
    poner('hveKpiInversion', fmtMoneda(resumen.inversion_total));
    poner('hveKpiCosto', fmtMoneda(resumen.costo_mantenimientos));
  }

  /* ---------- Inventario: zonas (iconos) y equipos de la zona ---------- */
  var ZONAS_CONFIG = {
    'Oficina': { titulo: 'Equipos Oficina', icono: 'bx-buildings', clase: 'oficina' },
    'Laboratorio': { titulo: 'Equipos Laboratorio', icono: 'bx-test-tube', clase: 'laboratorio' },
    'PTAP': { titulo: 'Equipos PTAP', icono: 'bx-droplet', clase: 'ptap' },
    'Mortalidad': { titulo: 'Equipos Mortalidad', icono: 'bx-wrench', clase: 'mortalidad' },
    'Jardinería': { titulo: 'Equipos Jardinería', icono: 'bx-leaf', clase: 'jardineria' },
    'Invernadero': { titulo: 'Equipos Invernadero', icono: 'bx-home-alt', clase: 'invernadero' }
  };

  function configZona(area) {
    return ZONAS_CONFIG[area] || {
      titulo: 'Equipos ' + area,
      icono: 'bx-cube',
      clase: 'general'
    };
  }

  var zonasVista = document.getElementById('hveZonasVista');
  var zonasGrid = document.getElementById('hveZonasGrid');
  var zonaDetalle = document.getElementById('hveZonaDetalle');
  var zonaTitulo = document.getElementById('hveZonaTitulo');
  var zonaMeta = document.getElementById('hveZonaMeta');
  var btnVolverZonas = document.getElementById('hveVolverZonas');
  var gridEquipos = document.getElementById('hveEquiposGrid');
  var buscarEquipo = document.getElementById('hveBuscarEquipo');
  var filtroEstadoEquipo = document.getElementById('hveFiltroEstado');
  var countEquipos = document.getElementById('hveCountEquipos');
  var vacioEquipos = document.getElementById('hveEquiposVacio');
  var btnLimpiarEquipos = document.getElementById('hveLimpiarEquipos');
  var zonaActiva = '';

  function zonasDisponibles() {
    var areas = Array.isArray(resumen.areas) ? resumen.areas.slice() : [];
    equipos.forEach(function (equipo) {
      if (equipo.area && areas.indexOf(equipo.area) === -1) areas.push(equipo.area);
    });
    return areas.filter(Boolean);
  }

  function renderZonas() {
    if (!zonasGrid) return;
    zonasGrid.innerHTML = zonasDisponibles().map(function (area) {
      var conf = configZona(area);
      var lista = equipos.filter(function (equipo) { return equipo.area === area; });
      var conFoto = lista.filter(function (equipo) { return !!equipo.imagen_url; }).length;
      return '<button type="button" class="hve-zona-card" data-hve-zona="' + esc(area) + '">' +
        '<span class="hve-zona-art hve-zona-' + esc(conf.clase) + '" aria-hidden="true">' +
        '<span class="hve-zona-clip"></span>' +
        '<span class="hve-zona-icon"><i class="bx ' + esc(conf.icono) + '"></i></span>' +
        '</span>' +
        '<span class="hve-zona-name">' + esc(conf.titulo) + '</span>' +
        '<span class="hve-zona-meta">' + fmtEntero(lista.length) + ' equipos \u00b7 ' +
        fmtEntero(conFoto) + ' con foto</span>' +
        '</button>';
    }).join('');
  }

  function renderZonaMeta(area) {
    if (!zonaMeta) return;
    var lista = equipos.filter(function (equipo) { return equipo.area === area; });
    var conFoto = lista.filter(function (equipo) { return !!equipo.imagen_url; }).length;
    zonaMeta.textContent = fmtEntero(lista.length) + ' equipos \u00b7 ' +
      fmtEntero(conFoto) + ' con foto';
  }

  function tarjetaEquipo(equipo) {
    var conf = configZona(equipo.area);
    var marca = [equipo.marca, equipo.referencia].filter(Boolean).join(' \u00b7 ');
    var lineaUbicacion = equipo.localizacion
      ? '<span class="hve-equipo-linea"><i class="bx bx-map" aria-hidden="true"></i> ' +
        esc(equipo.localizacion) + '</span>'
      : '';
    var badgeMant = equipo.mantenimientos_count
      ? '<span class="hve-mtto-pill"><i class="bx bx-wrench" aria-hidden="true"></i>' +
        fmtEntero(equipo.mantenimientos_count) + ' mant.</span>'
      : '<span class="hve-mtto-pill"><i class="bx bx-minus-circle" aria-hidden="true"></i>Sin mant.</span>';
    var badgePlan = equipo.estado_mantenimiento === 'con_plan'
      ? '<span class="hve-tag hve-tag-con-plan">Con plan</span>'
      : '';
    return '<button type="button" class="hve-equipo-card" data-hve-equipo="' + esc(equipo.id) +
      '" aria-label="Ver hoja de vida de ' + esc(equipo.nombre) + '">' +
      '<span class="hve-equipo-foto' + (equipo.imagen_url ? '' : ' is-empty') + '">' +
      imagenEquipoHtml(equipo, 'Foto de ' + equipo.nombre) +
      '</span>' +
      '<span class="hve-equipo-info">' +
      '<span class="hve-equipo-code">' + esc(equipo.codigo || conf.titulo) + '</span>' +
      '<span class="hve-equipo-nombre">' + esc(equipo.nombre) + '</span>' +
      (marca ? '<span class="hve-equipo-linea">' + esc(marca) + '</span>' : '') +
      lineaUbicacion +
      '<span class="hve-equipo-footer">' + badgeMant + badgePlan + '</span>' +
      '</span>' +
      '</button>';
  }

  function renderEquipos() {
    if (!gridEquipos) return;
    if (!zonaActiva) {
      gridEquipos.innerHTML = '';
      if (vacioEquipos) vacioEquipos.hidden = true;
      return;
    }
    var consulta = buscarEquipo ? buscarEquipo.value : '';
    var estado = filtroEstadoEquipo ? filtroEstadoEquipo.value : '';
    var q = normalizar(consulta);
    var base = equipos.filter(function (equipo) { return equipo.area === zonaActiva; });
    var lista = base.filter(function (equipo) {
      if (estado === 'con_mantenimiento' && !equipo.mantenimientos_count) return false;
      if (estado === 'sin_mantenimiento' && equipo.mantenimientos_count) return false;
      if (estado === 'con_plan' && equipo.estado_mantenimiento !== 'con_plan') return false;
      if (q) {
        var contenido = normalizar([
          equipo.nombre, equipo.codigo, equipo.marca, equipo.referencia,
          equipo.serie, equipo.localizacion, equipo.proveedor, equipo.area
        ].join(' '));
        if (contenido.indexOf(q) === -1) return false;
      }
      return true;
    });

    gridEquipos.innerHTML = lista.map(tarjetaEquipo).join('');
    if (countEquipos) {
      countEquipos.textContent = lista.length === base.length
        ? fmtEntero(base.length) + ' equipos'
        : fmtEntero(lista.length) + ' de ' + fmtEntero(base.length) + ' equipos';
    }
    gridEquipos.hidden = lista.length === 0;
    if (vacioEquipos) vacioEquipos.hidden = lista.length > 0;
  }

  function abrirZona(area) {
    zonaActiva = area;
    var conf = configZona(area);
    if (zonasVista) zonasVista.hidden = true;
    if (zonaDetalle) zonaDetalle.hidden = false;
    if (zonaTitulo) zonaTitulo.textContent = conf.titulo;
    renderZonaMeta(area);
    if (buscarEquipo) buscarEquipo.value = '';
    if (filtroEstadoEquipo) filtroEstadoEquipo.value = '';
    renderEquipos();
  }

  function volverZonas() {
    zonaActiva = '';
    if (zonaDetalle) zonaDetalle.hidden = true;
    if (zonasVista) zonasVista.hidden = false;
    if (gridEquipos) gridEquipos.innerHTML = '';
    renderZonas();
  }

  if (zonasGrid) {
    zonasGrid.addEventListener('click', function (evento) {
      var card = evento.target.closest('[data-hve-zona]');
      if (!card) return;
      abrirZona(card.getAttribute('data-hve-zona'));
    });
  }
  if (btnVolverZonas) btnVolverZonas.addEventListener('click', volverZonas);
  if (buscarEquipo) buscarEquipo.addEventListener('input', renderEquipos);
  if (filtroEstadoEquipo) filtroEstadoEquipo.addEventListener('change', renderEquipos);
  if (btnLimpiarEquipos) {
    btnLimpiarEquipos.addEventListener('click', function () {
      if (buscarEquipo) buscarEquipo.value = '';
      if (filtroEstadoEquipo) filtroEstadoEquipo.value = '';
      renderEquipos();
    });
  }

  /* ---------- Plan de mantenimiento ---------- */
  var tbodyPlan = document.getElementById('hvePlanBody');
  var buscarPlan = document.getElementById('hveBuscarPlan');
  var filtroAreaPlan = document.getElementById('hvePlanArea');
  var filtroEstadoPlan = document.getElementById('hvePlanEstado');
  var countPlan = document.getElementById('hveCountPlan');
  var wrapPlan = document.getElementById('hvePlanWrap');
  var vacioPlan = document.getElementById('hvePlanVacio');

  function renderPlan() {
    if (!tbodyPlan) return;
    var consulta = buscarPlan ? buscarPlan.value : '';
    var area = filtroAreaPlan ? filtroAreaPlan.value : '';
    var estado = filtroEstadoPlan ? filtroEstadoPlan.value : '';
    var q = normalizar(consulta);

    var lista = equipos.filter(function (equipo) {
      if (area && equipo.area !== area) return false;
      if (estado && equipo.estado_mantenimiento !== estado) return false;
      if (q) {
        var contenido = normalizar([
          equipo.nombre, equipo.codigo, equipo.area, equipo.marca,
          equipo.referencia, equipo.ultimo_responsable,
          equipo.proximo_mantenimiento, equipo.localizacion
        ].join(' '));
        if (contenido.indexOf(q) === -1) return false;
      }
      return true;
    });

    tbodyPlan.innerHTML = lista.map(function (equipo) {
      return '<tr data-hve-equipo="' + esc(equipo.id) + '" tabindex="0">' +
        '<td>' + celdaEquipo(equipo, false) + '</td>' +
        '<td>' + etiquetaArea(equipo.area) + '</td>' +
        '<td>' + (equipo.ultimo_mantenimiento ? esc(fechaCorta(equipo.ultimo_mantenimiento)) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + etiquetaTipo(equipo.ultimo_tipo) + '</td>' +
        '<td>' + (equipo.proximo_mantenimiento
          ? esc(equipo.proximo_mantenimiento)
          : '<span class="hve-muted">Sin programar</span>') + '</td>' +
        '<td>' + (equipo.ultimo_responsable
          ? esc(equipo.ultimo_responsable)
          : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + etiquetaEstadoPlan(equipo.estado_mantenimiento) + '</td>' +
        '<td class="hve-col-accion">' + botonVer('Ver hoja de vida de ' + equipo.nombre, 'data-hve-ver-equipo', equipo.id) + '</td>' +
        '</tr>';
    }).join('');

    if (countPlan) {
      countPlan.textContent = lista.length === equipos.length
        ? fmtEntero(equipos.length) + ' equipos'
        : fmtEntero(lista.length) + ' de ' + fmtEntero(equipos.length) + ' equipos';
    }
    if (wrapPlan) wrapPlan.hidden = lista.length === 0;
    if (vacioPlan) vacioPlan.hidden = lista.length > 0;
  }

  if (buscarPlan) buscarPlan.addEventListener('input', renderPlan);
  if (filtroAreaPlan) filtroAreaPlan.addEventListener('change', renderPlan);
  if (filtroEstadoPlan) filtroEstadoPlan.addEventListener('change', renderPlan);

  /* ---------- Historial de intervenciones ---------- */
  var tbodyHistorial = document.getElementById('hveHistorialBody');
  var buscarHistorial = document.getElementById('hveBuscarHistorial');
  var filtroAreaHistorial = document.getElementById('hveHistArea');
  var filtroTipoHistorial = document.getElementById('hveHistTipo');
  var countHistorial = document.getElementById('hveCountHistorial');
  var wrapHistorial = document.getElementById('hveHistorialWrap');
  var vacioHistorial = document.getElementById('hveHistorialVacio');

  function llenarTiposHistorial() {
    if (!filtroTipoHistorial) return;
    var tipos = [];
    mantenimientos.forEach(function (mtto) {
      var tipo = mtto.tipo_mantenimiento;
      if (tipo && tipos.indexOf(tipo) === -1) tipos.push(tipo);
    });
    tipos.sort(function (a, b) { return a.localeCompare(b, 'es'); });
    tipos.forEach(function (tipo) {
      var opcion = document.createElement('option');
      opcion.value = tipo;
      opcion.textContent = tipo;
      filtroTipoHistorial.appendChild(opcion);
    });
  }

  function renderHistorial() {
    if (!tbodyHistorial) return;
    var consulta = buscarHistorial ? buscarHistorial.value : '';
    var area = filtroAreaHistorial ? filtroAreaHistorial.value : '';
    var tipo = filtroTipoHistorial ? filtroTipoHistorial.value : '';
    var q = normalizar(consulta);

    var lista = mantenimientos.filter(function (mtto) {
      if (area && mtto.area !== area) return false;
      if (tipo && mtto.tipo_mantenimiento !== tipo) return false;
      if (q) {
        var contenido = normalizar([
          mtto.equipo_nombre, mtto.equipo_codigo, mtto.area,
          mtto.tipo_mantenimiento, mtto.componente_reparado,
          mtto.persona_que_realiza, mtto.observaciones,
          mtto.repuestos_usados, mtto.proximo_mantenimiento,
          mtto.garantia
        ].join(' '));
        if (contenido.indexOf(q) === -1) return false;
      }
      return true;
    });

    tbodyHistorial.innerHTML = lista.map(function (mtto) {
      var costo = (mtto.costo_reparacion === null || mtto.costo_reparacion === undefined)
        ? '\u2014' : fmtMoneda(mtto.costo_reparacion);
      var componente = mtto.componente_reparado
        ? '<span class="hve-cell-main">' + esc(mtto.componente_reparado) + '</span>'
        : '<span class="hve-muted">\u2014</span>';
      return '<tr data-hve-mtto="' + esc(mtto.id) + '" tabindex="0">' +
        '<td>' + esc(fechaCorta(mtto.fecha)) + '</td>' +
        '<td><span class="hve-cell-main">' + esc(mtto.equipo_nombre) + '</span>' +
        (mtto.equipo_codigo ? '<span class="hve-cell-sub">' + esc(mtto.equipo_codigo) + '</span>' : '') +
        '</td>' +
        '<td>' + etiquetaArea(mtto.area) + '</td>' +
        '<td>' + etiquetaTipo(mtto.tipo_mantenimiento) + '</td>' +
        '<td>' + componente + '</td>' +
        '<td>' + (mtto.persona_que_realiza ? esc(mtto.persona_que_realiza) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + esc(costo) + '</td>' +
        '<td>' + (mtto.proximo_mantenimiento ? esc(mtto.proximo_mantenimiento) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td class="hve-col-accion">' + botonVer('Ver detalle del mantenimiento', 'data-hve-ver-mtto', mtto.id) + '</td>' +
        '</tr>';
    }).join('');

    if (countHistorial) {
      countHistorial.textContent = lista.length === mantenimientos.length
        ? fmtEntero(mantenimientos.length) + ' mantenimientos'
        : fmtEntero(lista.length) + ' de ' + fmtEntero(mantenimientos.length) + ' mantenimientos';
    }
    if (wrapHistorial) wrapHistorial.hidden = lista.length === 0;
    if (vacioHistorial) vacioHistorial.hidden = lista.length > 0;
  }

  if (buscarHistorial) buscarHistorial.addEventListener('input', renderHistorial);
  if (filtroAreaHistorial) filtroAreaHistorial.addEventListener('change', renderHistorial);
  if (filtroTipoHistorial) filtroTipoHistorial.addEventListener('change', renderHistorial);

  /* ---------- Modales ---------- */
  function itemDetalle(etiqueta, valor) {
    if (valor === null || valor === undefined || String(valor).trim() === '') return '';
    return '<div class="hve-detail-item">' +
      '<span class="hve-detail-label">' + esc(etiqueta) + '</span>' +
      '<span class="hve-detail-value">' + esc(valor) + '</span>' +
      '</div>';
  }

  function seccionProsa(titulo, valor) {
    if (!valor) return '';
    return '<div class="hve-detail-section">' +
      '<h4>' + esc(titulo) + '</h4>' +
      '<p class="hve-prose">' + esc(valor) + '</p>' +
      '</div>';
  }

  function bloqueEvidencias(mtto) {
    var tieneFoto = mtto.foto_evidencia_url || mtto.foto_evidencia_ref;
    var tieneFirma = mtto.firma_url || mtto.firma_ref;
    if (!tieneFoto && !tieneFirma) return '';

    function evidencia(titulo, url, ref) {
      var contenido = '';
      if (url) {
        var origen = /^(data:|blob:|https?:|\/)/i.test(String(url))
          ? url : STATIC + url;
        contenido = '<img src="' + esc(origen) +
          '" alt="' + esc(titulo) + '" loading="lazy" onerror="this.remove()">';
      } else if (ref) {
        contenido = '<code>' + esc(ref) + '</code>';
      } else {
        contenido = '<span class="hve-muted">No disponible</span>';
      }
      return '<div class="hve-evidencia"><span>' + esc(titulo) + '</span>' + contenido + '</div>';
    }

    return '<div class="hve-detail-section">' +
      '<h4>Evidencias y firma</h4>' +
      '<div class="hve-evidencia-grid">' +
      evidencia('Evidencia fotogr\u00e1fica', mtto.foto_evidencia_url, mtto.foto_evidencia_ref) +
      evidencia('Firma', mtto.firma_url, mtto.firma_ref) +
      '</div>' +
      '</div>';
  }

  function tarjetaMantenimiento(mtto) {
    var items = [
      itemDetalle('Realizado por', mtto.persona_que_realiza),
      itemDetalle('Componente reparado', mtto.componente_reparado),
      itemDetalle('Pr\u00f3ximo mantenimiento', mtto.proximo_mantenimiento),
      itemDetalle('Garant\u00eda', mtto.garantia),
      itemDetalle('Costo de reparaci\u00f3n',
        (mtto.costo_reparacion === null || mtto.costo_reparacion === undefined)
          ? null : fmtMoneda(mtto.costo_reparacion)),
      itemDetalle('Repuestos usados', mtto.repuestos_usados)
    ].filter(Boolean).join('');

    var html = '<article class="hve-mtto-card">' +
      '<div class="hve-mtto-head">' +
      '<span class="hve-mtto-date">' + esc(fechaCorta(mtto.fecha)) + '</span>' +
      etiquetaTipo(mtto.tipo_mantenimiento) +
      '</div>';
    if (items) html += '<div class="hve-mtto-grid">' + items + '</div>';
    if (mtto.observaciones) {
      html += '<div class="hve-detail-section"><h4>Observaciones</h4>' +
        '<p class="hve-prose">' + esc(mtto.observaciones) + '</p></div>';
    }
    html += '</article>';
    return html;
  }

  function renderEquipoDetalle(equipo) {
    var html = '';
    var tieneFoto = !!equipo.imagen_url;
    var origenFoto = origenFotoEquipo(equipo);
    var estadoFoto = tieneFoto ? 'Foto registrada en la hoja de vida.' : 'Este equipo todavía no tiene foto asignada.';

    html += '<div class="hve-detail-hero">' +
      '<div class="hve-detail-photo' + (tieneFoto ? '' : ' is-empty') + '">' +
      '<img src="' + esc(origenFoto) + '" alt="Foto de ' + esc(equipo.nombre) +
      '" loading="lazy" data-placeholder="' + esc(FOTO_PLACEHOLDER) +
      '" onerror="this.onerror=null;this.src=this.dataset.placeholder">' +
      '</div>' +
      '<div class="hve-detail-hero-note">' +
      '<p>' + esc(estadoFoto) + '</p>' +
      '<label class="ga-btn ga-btn-sm hve-foto-upload">' +
      '<i class="bx bx-upload" aria-hidden="true"></i>' +
      '<span>' + (tieneFoto ? 'Cambiar foto' : 'Subir foto') + '</span>' +
      '<input type="file" accept="image/jpeg,image/png,image/webp" data-hve-foto-input hidden>' +
      '</label>' +
      '<span class="hve-foto-status" id="hveFotoEstado" role="status"></span>' +
      (equipo.imagen_ref &&
       String(equipo.imagen_ref).indexOf('uploads/ga/equipos/') !== 0
        ? '<p class="hve-ref-note">Referencia de imagen en AppSheet: <code>' +
          esc(equipo.imagen_ref) + '</code></p>'
        : '') +
      '</div>' +
      '</div>';

    var campos = [
      ['C\u00f3digo de identificaci\u00f3n', equipo.codigo],
      ['\u00c1rea', equipo.area],
      ['Marca', equipo.marca],
      ['Referencia', equipo.referencia],
      ['Serie / Modelo', equipo.serie],
      ['Localizaci\u00f3n', equipo.localizacion],
      ['Proveedor', equipo.proveedor],
      ['Fecha de adquisici\u00f3n', equipo.fecha_adquisicion ? fechaCorta(equipo.fecha_adquisicion) : null],
      ['Fecha de registro', equipo.fecha_registro ? fechaCorta(equipo.fecha_registro) : null],
      ['Precio de compra', (equipo.precio === null || equipo.precio === undefined) ? null : fmtMoneda(equipo.precio)],
      ['Garant\u00eda de compra', equipo.garantia_compra],
      ['Capacidad', equipo.capacidad],
      ['Voltaje', equipo.voltaje],
      ['Amperaje', equipo.amperaje],
      ['Fase', equipo.fase],
      ['RPM entrada / salida', equipo.rpm],
      ['Disponibilidad de manuales', equipo.disponibilidad_manuales]
    ];
    var items = campos.map(function (campo) {
      return itemDetalle(campo[0], campo[1]);
    }).join('');

    if (items) {
      html += '<div class="hve-detail-section">' +
        '<h4>Datos del equipo</h4>' +
        '<div class="hve-detail-grid">' + items + '</div>' +
        '</div>';
    }

    html += seccionProsa('Funci\u00f3n y detalles del equipo', equipo.detalles_funcion);
    html += seccionProsa('Especificaciones', equipo.especificaciones);
    html += seccionProsa('Repuestos y lubricantes necesarios', equipo.repuestos_lubricantes);
    html += seccionProsa('Fallas comunes de este equipo', equipo.fallas_comunes);

    var listaMtto = mttoPorEquipo[equipo.id] || [];
    var htmlMtto = listaMtto.length
      ? '<div class="hve-mtto-list">' + listaMtto.map(tarjetaMantenimiento).join('') + '</div>'
      : '<p class="hve-prose hve-muted">Sin mantenimientos registrados.</p>';
    html += '<div class="hve-detail-section">' +
      '<h4>Historial de mantenimientos (' + esc(listaMtto.length) + ')</h4>' +
      htmlMtto +
      '</div>';

    return html;
  }

  function renderMantenimientoDetalle(mtto) {
    var html = '';
    var campos = [
      ['Fecha', mtto.fecha ? fechaCorta(mtto.fecha) : null],
      ['Equipo', mtto.equipo_nombre],
      ['C\u00f3digo del equipo', mtto.equipo_codigo],
      ['\u00c1rea', mtto.area],
      ['Localizaci\u00f3n', mtto.equipo_localizacion],
      ['Tipo de mantenimiento', mtto.tipo_mantenimiento],
      ['Realizado por', mtto.persona_que_realiza],
      ['Componente reparado', mtto.componente_reparado],
      ['Garant\u00eda', mtto.garantia],
      ['Pr\u00f3ximo mantenimiento', mtto.proximo_mantenimiento],
      ['Costo de reparaci\u00f3n',
        (mtto.costo_reparacion === null || mtto.costo_reparacion === undefined)
          ? null : fmtMoneda(mtto.costo_reparacion)],
      ['Repuestos usados', mtto.repuestos_usados]
    ];
    var items = campos.map(function (campo) {
      return itemDetalle(campo[0], campo[1]);
    }).join('');

    html += '<div class="hve-detail-section">' +
      '<h4>Datos del mantenimiento</h4>' +
      '<div class="hve-detail-grid">' + items + '</div>' +
      '</div>';
    html += seccionProsa('Observaciones', mtto.observaciones);
    html += bloqueEvidencias(mtto);
    return html;
  }

  function mostrarEstadoFoto(cuerpo, mensaje, esError) {
    var estado = cuerpo ? cuerpo.querySelector('#hveFotoEstado') : null;
    if (!estado) return;
    estado.textContent = mensaje || '';
    estado.classList.toggle('is-error', !!esError);
  }

  function enlazarSubidaFoto(equipo, cuerpo) {
    if (!cuerpo) return;
    var input = cuerpo.querySelector('[data-hve-foto-input]');
    if (!input) return;

    function aplicarFotoLocal(dataUrl) {
      equipo.imagen_url = dataUrl;
      equipo.imagen_ref = dataUrl;
      equipo.imagen_pendiente = true;
      cuerpo.innerHTML = renderEquipoDetalle(equipo);
      enlazarSubidaFoto(equipo, cuerpo);
      renderEquipos();
      renderZonas();
      if (zonaActiva) renderZonaMeta(zonaActiva);
      renderPlan();
    }

    function guardarFotoOffline(archivo) {
      if (!window.GAOffline) {
        mostrarEstadoFoto(cuerpo, 'No hay almacenamiento offline disponible.', true);
        return;
      }
      mostrarEstadoFoto(cuerpo, 'Guardando foto sin conexión…', false);
      var lector = new FileReader();
      lector.onload = function () {
        var dataUrl = lector.result;
        window.GAOffline.encolarFotoEquipo(equipo.id, {
          data_url: dataUrl,
          nombre: archivo.name || 'foto.jpg',
          tipo: archivo.type || 'image/jpeg',
          nombre_equipo: equipo.nombre
        }).then(function () {
          aplicarFotoLocal(dataUrl);
          mostrarEstadoFoto(cuerpo,
            'Foto guardada sin conexión; se enviará al recuperar internet.', false);
        }).catch(function (error) {
          mostrarEstadoFoto(cuerpo,
            'No se pudo guardar la foto en el dispositivo: ' +
            (error && error.message ? error.message : 'error de almacenamiento.'),
            true);
        });
      };
      lector.onerror = function () {
        mostrarEstadoFoto(cuerpo, 'No se pudo leer la imagen seleccionada.', true);
      };
      lector.readAsDataURL(archivo);
    }

    input.addEventListener('change', function () {
      var archivo = input.files && input.files[0];
      if (!archivo) return;
      if (archivo.size > 5 * 1024 * 1024) {
        mostrarEstadoFoto(cuerpo, 'La imagen debe pesar máximo 5 MB.', true);
        input.value = '';
        return;
      }
      if (['image/jpeg', 'image/png', 'image/webp'].indexOf(archivo.type) === -1) {
        mostrarEstadoFoto(cuerpo, 'Formato no permitido. Usa JPG, PNG o WEBP.', true);
        input.value = '';
        return;
      }
      if (!navigator.onLine) {
        guardarFotoOffline(archivo);
        return;
      }
      mostrarEstadoFoto(cuerpo, 'Subiendo foto…', false);
      var datos = new FormData();
      datos.append('foto', archivo);
      var plantilla = window.HVE_FOTO_URL ||
        '/ga/api/hoja-vida-equipos/__ID__/foto';
      var url = plantilla.replace('__ID__', encodeURIComponent(equipo.id));
      fetch(url, {
        method: 'POST',
        body: datos,
        credentials: 'same-origin'
      }).then(function (respuesta) {
        return respuesta.json().catch(function () { return {}; }).then(function (json) {
          return { ok: respuesta.ok, json: json };
        });
      }).then(function (resultado) {
        if (!resultado.ok || !resultado.json || resultado.json.status !== 'ok') {
          mostrarEstadoFoto(cuerpo,
            (resultado.json && resultado.json.msg) || 'No se pudo subir la foto.',
            true);
          return;
        }
        equipo.imagen_url = resultado.json.imagen_url;
        equipo.imagen_ref = resultado.json.imagen_ref || resultado.json.imagen_url;
        equipo.imagen_pendiente = false;
        cuerpo.innerHTML = renderEquipoDetalle(equipo);
        enlazarSubidaFoto(equipo, cuerpo);
        mostrarEstadoFoto(cuerpo, 'Foto actualizada.', false);
        renderEquipos();
        renderZonas();
        if (zonaActiva) renderZonaMeta(zonaActiva);
        renderPlan();
      }).catch(function () {
        guardarFotoOffline(archivo);
      });
    });
  }

  function abrirEquipo(id) {
    var equipo = equiposPorId[String(id)];
    if (!equipo || !window.bootstrap) return;
    var modalEl = document.getElementById('hveModalEquipo');
    if (!modalEl) return;
    var titulo = document.getElementById('hveModalEquipoTitulo');
    var kicker = document.getElementById('hveModalEquipoArea');
    var cuerpo = document.getElementById('hveModalEquipoBody');
    if (titulo) titulo.textContent = equipo.nombre;
    if (kicker) {
      kicker.textContent = [equipo.area, equipo.codigo].filter(Boolean).join(' \u00b7 ') || 'Equipo';
    }
    if (cuerpo) {
      cuerpo.innerHTML = renderEquipoDetalle(equipo);
      enlazarSubidaFoto(equipo, cuerpo);
    }
    window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
  }

  function abrirMantenimiento(id) {
    var mtto = mttoPorId[String(id)];
    if (!mtto || !window.bootstrap) return;
    var modalEl = document.getElementById('hveModalMantenimiento');
    if (!modalEl) return;
    var titulo = document.getElementById('hveModalMantenimientoTitulo');
    var kicker = document.getElementById('hveModalMantenimientoKicker');
    var cuerpo = document.getElementById('hveModalMantenimientoBody');
    if (titulo) titulo.textContent = 'Mantenimiento \u00b7 ' + mtto.equipo_nombre;
    if (kicker) {
      kicker.textContent = [mtto.area, mtto.fecha ? fechaCorta(mtto.fecha) : null]
        .filter(Boolean).join(' \u00b7 ') || 'Mantenimiento';
    }
    if (cuerpo) cuerpo.innerHTML = renderMantenimientoDetalle(mtto);
    window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
  }

  function enlazarFilas(contenedor, atributo, accion) {
    if (!contenedor) return;
    contenedor.addEventListener('click', function (evento) {
      var item = evento.target.closest('[' + atributo + ']');
      if (!item || !contenedor.contains(item)) return;
      accion(item.getAttribute(atributo));
    });
    contenedor.addEventListener('keydown', function (evento) {
      if (evento.key !== 'Enter' && evento.key !== ' ') return;
      var fila = evento.target.closest('tr[' + atributo + ']');
      if (!fila || evento.target !== fila) return;
      evento.preventDefault();
      accion(fila.getAttribute(atributo));
    });
  }

  enlazarFilas(gridEquipos, 'data-hve-equipo', abrirEquipo);
  enlazarFilas(tbodyPlan, 'data-hve-equipo', abrirEquipo);
  enlazarFilas(tbodyHistorial, 'data-hve-mtto', abrirMantenimiento);

  /* ---------- Pestanas ---------- */
  var paneles = {
    inventario: document.getElementById('hvePanelInventario'),
    plan: document.getElementById('hvePanelPlan'),
    historial: document.getElementById('hvePanelHistorial')
  };

  function activarTab(nombre) {
    if (!paneles[nombre]) return;
    $$('[data-hve-tab]').forEach(function (boton) {
      var activo = boton.getAttribute('data-hve-tab') === nombre;
      boton.classList.toggle('is-active', activo);
      boton.setAttribute('aria-selected', activo ? 'true' : 'false');
    });
    Object.keys(paneles).forEach(function (clave) {
      var panel = paneles[clave];
      if (!panel) return;
      var activo = clave === nombre;
      panel.hidden = !activo;
      panel.classList.toggle('is-active', activo);
    });
  }

  $$('[data-hve-tab]').forEach(function (boton) {
    boton.addEventListener('click', function () {
      activarTab(boton.getAttribute('data-hve-tab'));
    });
  });

  var hashInicial = (window.location.hash || '').replace('#', '').toLowerCase();
  if (paneles[hashInicial]) activarTab(hashInicial);

  /* ---------- Inicio ---------- */
  actualizarResumen();
  llenarTiposHistorial();
  renderZonas();
  renderPlan();
  renderHistorial();
})();
