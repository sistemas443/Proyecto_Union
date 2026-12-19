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

  function miniaturaEquipo(equipo) {
    if (equipo.imagen_url) {
      return '<span class="hve-thumb"><img src="' + esc(STATIC + equipo.imagen_url) +
        '" alt="" loading="lazy" onerror="this.remove()"></span>';
    }
    return '<span class="hve-thumb" aria-hidden="true"><i class="bx bx-cube"></i></span>';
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

  /* ---------- Inventario ---------- */
  var tbodyEquipos = document.getElementById('hveEquiposBody');
  var buscarEquipo = document.getElementById('hveBuscarEquipo');
  var filtroAreaEquipo = document.getElementById('hveFiltroArea');
  var filtroEstadoEquipo = document.getElementById('hveFiltroEstado');
  var countEquipos = document.getElementById('hveCountEquipos');
  var wrapEquipos = document.getElementById('hveEquiposWrap');
  var vacioEquipos = document.getElementById('hveEquiposVacio');
  var btnLimpiarEquipos = document.getElementById('hveLimpiarEquipos');

  function renderEquipos() {
    if (!tbodyEquipos) return;
    var consulta = buscarEquipo ? buscarEquipo.value : '';
    var area = filtroAreaEquipo ? filtroAreaEquipo.value : '';
    var estado = filtroEstadoEquipo ? filtroEstadoEquipo.value : '';
    var q = normalizar(consulta);

    var lista = equipos.filter(function (equipo) {
      if (area && equipo.area !== area) return false;
      if (estado === 'con_mantenimiento' && !equipo.mantenimientos_count) return false;
      if (estado === 'sin_mantenimiento' && equipo.mantenimientos_count) return false;
      if (estado === 'con_plan' && equipo.estado_mantenimiento !== 'con_plan') return false;
      if (q) {
        var contenido = normalizar([
          equipo.nombre, equipo.codigo, equipo.marca, equipo.referencia,
          equipo.serie, equipo.localizacion, equipo.proveedor, equipo.area,
          equipo.origen
        ].join(' '));
        if (contenido.indexOf(q) === -1) return false;
      }
      return true;
    });

    tbodyEquipos.innerHTML = lista.map(function (equipo) {
      return '<tr data-hve-equipo="' + esc(equipo.id) + '" tabindex="0">' +
        '<td>' + celdaEquipo(equipo, true) + '</td>' +
        '<td>' + etiquetaArea(equipo.area) + '</td>' +
        '<td>' + marcaReferencia(equipo) + '</td>' +
        '<td>' + (equipo.serie ? esc(equipo.serie) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + (equipo.localizacion ? esc(equipo.localizacion) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + (equipo.fecha_adquisicion ? esc(fechaCorta(equipo.fecha_adquisicion)) : '<span class="hve-muted">\u2014</span>') + '</td>' +
        '<td>' + celdaMantenimientosEquipo(equipo) + '</td>' +
        '<td class="hve-col-accion">' + botonVer('Ver hoja de vida de ' + equipo.nombre, 'data-hve-ver-equipo', equipo.id) + '</td>' +
        '</tr>';
    }).join('');

    if (countEquipos) {
      countEquipos.textContent = lista.length === equipos.length
        ? fmtEntero(equipos.length) + ' equipos'
        : fmtEntero(lista.length) + ' de ' + fmtEntero(equipos.length) + ' equipos';
    }
    if (wrapEquipos) wrapEquipos.hidden = lista.length === 0;
    if (vacioEquipos) vacioEquipos.hidden = lista.length > 0;
  }

  if (buscarEquipo) buscarEquipo.addEventListener('input', renderEquipos);
  if (filtroAreaEquipo) filtroAreaEquipo.addEventListener('change', renderEquipos);
  if (filtroEstadoEquipo) filtroEstadoEquipo.addEventListener('change', renderEquipos);
  if (btnLimpiarEquipos) {
    btnLimpiarEquipos.addEventListener('click', function () {
      if (buscarEquipo) buscarEquipo.value = '';
      if (filtroAreaEquipo) filtroAreaEquipo.value = '';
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
        contenido = '<img src="' + esc(STATIC + url) +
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

    if (equipo.imagen_url) {
      html += '<div class="hve-detail-hero">' +
        '<img src="' + esc(STATIC + equipo.imagen_url) + '" alt="Imagen de ' +
        esc(equipo.nombre) + '" loading="lazy" onerror="this.remove()">' +
        '</div>';
    } else if (equipo.imagen_ref) {
      html += '<p class="hve-ref-note">Imagen referenciada en AppSheet: ' +
        '<code>' + esc(equipo.imagen_ref) + '</code></p>';
    }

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
      ['Disponibilidad de manuales', equipo.disponibilidad_manuales],
      ['ID de origen en AppSheet', equipo.id_origen],
      ['ID de producto en AppSheet', equipo.id_producto],
      ['Origen del registro', equipo.origen]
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
      ['Repuestos usados', mtto.repuestos_usados],
      ['Origen del registro', mtto.origen]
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
    if (cuerpo) cuerpo.innerHTML = renderEquipoDetalle(equipo);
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

  function enlazarFilas(tbody, atributo, accion) {
    if (!tbody) return;
    tbody.addEventListener('click', function (evento) {
      var fila = evento.target.closest('tr[' + atributo + ']');
      if (!fila) return;
      accion(fila.getAttribute(atributo));
    });
    tbody.addEventListener('keydown', function (evento) {
      if (evento.key !== 'Enter' && evento.key !== ' ') return;
      var fila = evento.target.closest('tr[' + atributo + ']');
      if (!fila || evento.target !== fila) return;
      evento.preventDefault();
      accion(fila.getAttribute(atributo));
    });
  }

  enlazarFilas(tbodyEquipos, 'data-hve-equipo', abrirEquipo);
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
  renderEquipos();
  renderPlan();
  renderHistorial();
})();
