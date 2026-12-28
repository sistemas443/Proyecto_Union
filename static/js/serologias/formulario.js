/* Formulario manual de Serologías: captura completa y 100% manual. */
(function () {
  'use strict';

  const form = document.getElementById('serFormulario');
  if (!form) return;

  const fechaInput = form.querySelector('[name="fecha"]');
  const codigoInput = form.querySelector('[name="codigo_historia"]');
  const granjaInput = form.querySelector('[name="granja_sede"]');
  const loteSelect = document.getElementById('serLote');
  const semanaInput = document.getElementById('serSemana');
  const enfermedadSelect = document.getElementById('serEnfermedad');
  const laboratorioSelect = document.getElementById('serLaboratorio');
  const kitSelect = document.getElementById('serKit');
  const mediaInput = document.getElementById('serMediaG');
  const cvInput = document.getElementById('serCv');
  const minimoInput = document.getElementById('serMinimo');
  const maximoInput = document.getElementById('serMaximo');
  const gInputs = Array.from(document.querySelectorAll('.ser-g-input'));
  const totalOutput = document.getElementById('serTotalSueros');
  const histError = document.getElementById('serHistError');
  const muestrasNegInput = document.getElementById('serMuestrasNegativas');
  const muestrasPosInput = document.getElementById('serMuestrasPositivas');
  const mediaAritInput = document.getElementById('serMediaAritmetica');
  const desviacionInput = document.getElementById('serDesviacion');
  const fechaIngresoLabInput = document.getElementById('serFechaIngresoLab');
  const fechaAnalisisLabInput = document.getElementById('serFechaAnalisisLab');
  const fechaEmisionLabInput = document.getElementById('serFechaEmisionLab');
  const obsInput = document.getElementById('serObservaciones');
  const obsContador = document.getElementById('serObsContador');
  const pdfInput = document.getElementById('serPdf');
  const loteInfo = document.getElementById('serLoteInfo');
  const semanaAyuda = document.getElementById('serSemanaAyuda');
  const btnGuardar = document.getElementById('btnGuardar');
  const btnGuardarOtra = document.getElementById('btnGuardarOtra');
  const idHidden = document.getElementById('serIdMedicion');
  const quienDiligenciaSelect = document.getElementById('serQuienDiligencia');
  const tecnicoSelect = document.getElementById('serTecnico');
  const valorPorDefectoQuien = form.dataset.quienDiligenciaDefault || '';

  const urlCrear = form.dataset.urlCrear || '/api/serologias/mediciones';
  let urlEditar = form.dataset.urlEditar || '';
  const urlNueva = form.dataset.urlNueva || '/proceso-seguimiento-lotes/serologias/nueva';
  const fechaMax = form.dataset.fechaMax || '';
  const fechaHoy = form.dataset.fechaHoy || fechaMax;
  let modo = form.dataset.modo || 'nuevo';
  let idActual = form.dataset.idMedicion || '';

  const PDF_MAX_BYTES = 10 * 1024 * 1024;
  const NUMERO_MAX = 9999999999.99;
  const CV_MAX = 9999.99;
  const SMALLINT_MAX = 32767;
  const GRANJA_MAX = 100;
  const MENSAJE_AYUDA_BASE = 'Se sugiere según la fecha base del lote; siempre es editable (1-120).';

  let semanaAuto = modo === 'nuevo';
  let enviando = false;

  function escaparHtml(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(icono, titulo) {
    if (typeof Swal === 'undefined') return;
    Swal.fire({
      toast: true,
      position: 'top-end',
      icon: icono,
      title: titulo,
      showConfirmButton: false,
      timer: 2600,
      timerProgressBar: true
    });
  }

  function formatearFecha(iso) {
    if (!iso) return '—';
    const partes = String(iso).slice(0, 10).split('-');
    if (partes.length !== 3) return iso;
    return partes[2] + '/' + partes[1] + '/' + partes[0];
  }

  function limpiarErrorCampo(campo) {
    const cont = form.querySelector('[data-error-for="' + campo + '"]');
    if (cont) cont.textContent = '';
    const input = form.querySelector('[name="' + campo + '"]');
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
      const gInput = document.getElementById('serG' + campo.slice(1));
      if (gInput) gInput.classList.remove('is-invalid');
    }
  }

  function limpiarTodosLosErrores() {
    form.querySelectorAll('.is-invalid').forEach(function (el) {
      el.classList.remove('is-invalid');
    });
    form.querySelectorAll('[data-error-for]').forEach(function (el) {
      el.textContent = '';
    });
  }

  function mostrarErrores(errores, mensajeGeneral) {
    limpiarTodosLosErrores();
    const mapa = errores && typeof errores === 'object' ? errores : {};
    let primero = null;
    let histMensaje = '';
    let mostrados = 0;

    Object.keys(mapa).forEach(function (campo) {
      const mensaje = String(mapa[campo] == null ? '' : mapa[campo]);
      if (!mensaje) return;

      if (campo === 'rango') {
        const cont = form.querySelector('[data-error-for="media_g"]');
        if (cont) cont.textContent = mensaje;
        [mediaInput, minimoInput, maximoInput].forEach(function (inp) {
          if (inp) inp.classList.add('is-invalid');
        });
        if (cont || mediaInput) mostrados += 1;
        if (!primero && mediaInput) primero = mediaInput;
        return;
      }

      if (/^g\d+$/.test(campo)) {
        const gInput = document.getElementById('serG' + campo.slice(1));
        if (gInput) {
          gInput.classList.add('is-invalid');
          mostrados += 1;
          if (!primero) primero = gInput;
        }
        if (!histMensaje) histMensaje = mensaje;
        return;
      }

      const cont = form.querySelector('[data-error-for="' + campo + '"]');
      if (cont) {
        cont.textContent = mensaje;
        mostrados += 1;
      }
      const input = form.querySelector('[name="' + campo + '"]');
      if (input) {
        input.classList.add('is-invalid');
        if (campo === 'id_quien_diligencia' || campo === 'id_tecnico') {
          const selector = input.closest('.nec-select-acciones');
          const trigger = selector ? selector.querySelector('.cs-trigger') : null;
          if (trigger) trigger.classList.add('is-invalid');
        }
        mostrados += 1;
        if (!primero) {
          if (campo === 'id_lote') {
            const trigger = form.querySelector('.lote-picker .lp-trigger');
            if (trigger) {
              trigger.classList.add('is-invalid');
              primero = trigger;
            } else {
              primero = input;
            }
          } else {
            primero = input;
          }
        }
      }
    });

    if (histMensaje && histError) histError.textContent = histMensaje;

    if (primero) {
      if (primero.closest) {
        const detalles = primero.closest('details');
        if (detalles) detalles.open = true;
      }
      try {
        primero.scrollIntoView({ behavior: 'smooth', block: 'center' });
        primero.focus({ preventScroll: true });
      } catch (e) {
        primero.focus();
      }
    }
    if ((mensajeGeneral && Object.keys(mapa).length === 0)
        || (Object.keys(mapa).length > 0 && mostrados === 0)) {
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

  function leerNumeroDecimal(valor) {
    const texto = String(valor == null ? '' : valor).trim().replace(',', '.');
    if (!/^\d+(?:\.\d+)?$/.test(texto)) return null;
    const numero = Number(texto);
    return Number.isFinite(numero) ? numero : null;
  }

  function leerEnteroNoNegativo(valor) {
    const texto = String(valor == null ? '' : valor).trim();
    if (!/^\d+$/.test(texto)) return null;
    const numero = Number(texto);
    return Number.isFinite(numero) ? numero : null;
  }

  function validarFormulario() {
    const errores = {};

    // Fecha de ingreso (día de hoy por defecto en creación)
    const fechaValor = (fechaInput.value || '').trim();
    if (!fechaValor) {
      errores.fecha = 'La fecha de ingreso es obligatoria.';
    } else if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaValor)) {
      errores.fecha = 'La fecha de ingreso debe tener el formato YYYY-MM-DD.';
    } else if (fechaValor > fechaMax) {
      errores.fecha = 'La fecha de ingreso no puede ser futura.';
    } else if (fechaValor < '2020-01-01') {
      errores.fecha = 'La fecha de ingreso no puede ser anterior al 01/01/2020.';
    }

    // Código / Historia
    const codigoValor = (codigoInput.value || '').trim();
    if (!codigoValor) {
      errores.codigo_historia = 'El Código / Historia es obligatorio.';
    } else if (codigoValor.length > 80) {
      errores.codigo_historia = 'El Código / Historia no puede superar 80 caracteres.';
    }

    // Sede (catálogo compartido Lourdes / Vargas)
    const granjaValor = (granjaInput.value || '').trim();
    const requiereGranja = modo === 'nuevo' || form.dataset.granjaExistente === '1';
    if (!granjaValor && requiereGranja) {
      errores.granja_sede = 'La Sede es obligatoria.';
    } else if (granjaValor.length > GRANJA_MAX) {
      errores.granja_sede = 'La Sede no puede superar ' + GRANJA_MAX + ' caracteres.';
    }

    // Lote
    if (!loteSelect.value) {
      errores.id_lote = 'Selecciona un lote.';
    }

    // Semana / Edad
    const semanaValor = (semanaInput.value || '').trim();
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

    // Catálogos
    if (!enfermedadSelect.value) errores.id_enfermedad = 'Selecciona una enfermedad.';
    if (!laboratorioSelect.value) errores.id_laboratorio = 'Selecciona un laboratorio.';
    if (!kitSelect.value) errores.id_kit = 'Selecciona un kit ELISA.';

    // Resultados numéricos obligatorios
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
      const valor = leerNumeroDecimal(input.value);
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

    // Histograma g0..g18
    let totalSueros = 0;
    let gValido = true;
    gInputs.forEach(function (input) {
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

    // Positividad (negativas y positivas)
    const negRaw = (muestrasNegInput.value || '').trim();
    const posRaw = (muestrasPosInput.value || '').trim();
    const posExistente = form.dataset.posExistente === '1';
    const requierePos = modo === 'nuevo' || posExistente ||
      negRaw !== '' || posRaw !== '';
    if (requierePos) {
      let neg = null;
      let pos = null;
      if (negRaw === '') {
        errores.muestras_negativas = 'Las muestras negativas son obligatorias.';
      } else {
        neg = leerEnteroNoNegativo(negRaw);
        if (neg === null) errores.muestras_negativas = 'Las muestras negativas deben ser un número entero ≥ 0.';
      }
      if (posRaw === '') {
        errores.muestras_positivas = 'Las muestras positivas son obligatorias.';
      } else {
        pos = leerEnteroNoNegativo(posRaw);
        if (pos === null) errores.muestras_positivas = 'Las muestras positivas deben ser un número entero ≥ 0.';
      }
      if (neg !== null && pos !== null && gValido) {
        if (neg + pos !== totalSueros) {
          errores.positividad = 'Negativas + positivas (' + (neg + pos) +
            ') debe ser igual al total de sueros del histograma (' + totalSueros + ').';
        }
      }
    }

    // Estadística complementaria opcional
    const validarDecimalOpcional = function (input, campo, etiqueta, maximo) {
      const raw = (input.value || '').trim();
      if (!raw) return;
      const valor = leerNumeroDecimal(raw);
      if (valor === null) {
        errores[campo] = etiqueta + ' debe ser un número mayor o igual a 0.';
      } else if (valor > maximo) {
        errores[campo] = etiqueta + ' supera el valor máximo permitido.';
      }
    };
    validarDecimalOpcional(mediaAritInput, 'media_aritmetica', 'La media aritmética', NUMERO_MAX);
    validarDecimalOpcional(desviacionInput, 'desviacion_estandar', 'La desviación estándar', NUMERO_MAX);

    // Trazabilidad y contexto: fechas opcionales
    const validarFechaOpcional = function (input, campo, etiqueta) {
      const valor = (input.value || '').trim();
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
    const ingresoLab = validarFechaOpcional(fechaIngresoLabInput, 'fecha_ingreso_lab', 'La fecha de ingreso al laboratorio');
    const analisisLab = validarFechaOpcional(fechaAnalisisLabInput, 'fecha_analisis_lab', 'La fecha de análisis del laboratorio');
    const emisionLab = validarFechaOpcional(fechaEmisionLabInput, 'fecha_emision_lab', 'La fecha de emisión resultado laboratorio');
    if (ingresoLab && analisisLab && analisisLab < ingresoLab) {
      errores.fecha_analisis_lab = 'La fecha de análisis no puede ser anterior a la fecha de ingreso.';
    }
    if (analisisLab && emisionLab && emisionLab < analisisLab) {
      errores.fecha_emision_lab = 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de análisis.';
    } else if (ingresoLab && emisionLab && emisionLab < ingresoLab && !errores.fecha_emision_lab) {
      errores.fecha_emision_lab = 'La fecha de emisión resultado laboratorio no puede ser anterior a la fecha de ingreso.';
    }

    // Observaciones
    if ((obsInput.value || '').length > 500) {
      errores.observaciones = 'Las observaciones no pueden superar 500 caracteres.';
    }

    // PDF
    const archivo = pdfInput.files && pdfInput.files[0];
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

  function calcularTotalSueros() {
    let total = 0;
    gInputs.forEach(function (input) {
      if (input.validity && input.validity.badInput) return;
      const valor = (input.value || '').trim();
      if (/^\d+$/.test(valor)) total += Number(valor);
    });
    return total;
  }

  function actualizarTotalSueros() {
    const total = calcularTotalSueros();
    if (totalOutput) totalOutput.textContent = String(total);
  }

  function actualizarContadorObservaciones() {
    if (obsContador) obsContador.textContent = String((obsInput.value || '').length);
  }

  function opcionLoteSeleccionada() {
    if (!loteSelect.value) return null;
    const opciones = Array.from(loteSelect.options);
    const opt = opciones.find(function (o) { return o.value === loteSelect.value; });
    return opt || null;
  }

  function valorData(opt, clave) {
    if (!opt || !opt.dataset) return '';
    const valor = opt.dataset[clave];
    return valor && String(valor).trim() ? String(valor).trim() : '—';
  }

  function actualizarInfoLote() {
    const opt = opcionLoteSeleccionada();
    if (!opt) {
      if (loteInfo) loteInfo.hidden = true;
      actualizarSugerenciaSemana(true);
      return;
    }
    if (loteInfo) {
      loteInfo.hidden = false;
      const loteTxt = opt.dataset.etiqueta || opt.textContent.replace(/^LOTE\s+/i, '').trim();
      const campos = {
        lote: loteTxt ? 'LOTE ' + loteTxt : '—',
        empresa: valorData(opt, 'empresa'),
        variedad: valorData(opt, 'variedad'),
        granja: valorData(opt, 'granja'),
        galpon: valorData(opt, 'galpon'),
        fecha_base: formatearFecha(opt.dataset.fecha || '')
      };
      Object.keys(campos).forEach(function (clave) {
        const el = loteInfo.querySelector('[data-info="' + clave + '"]');
        if (el) el.textContent = campos[clave];
      });
    }
    actualizarSugerenciaSemana(true);
  }

  function calcularSugerenciaSemana() {
    const opt = opcionLoteSeleccionada();
    const baseIso = opt && opt.dataset.fecha ? String(opt.dataset.fecha).slice(0, 10) : '';
    const fechaIso = fechaInput.value ? String(fechaInput.value).slice(0, 10) : '';
    if (!baseIso || !fechaIso) return null;
    const base = new Date(baseIso + 'T00:00:00');
    const fecha = new Date(fechaIso + 'T00:00:00');
    if (isNaN(base.getTime()) || isNaN(fecha.getTime())) return null;
    const dias = Math.round((fecha.getTime() - base.getTime()) / 86400000);
    if (dias < 0) {
      return {
        valor: null,
        texto: 'La fecha es anterior a la fecha base del lote (' + formatearFecha(baseIso) + '); verifica la semana manualmente.'
      };
    }
    let semana = Math.floor(dias / 7);
    if (semana < 1) semana = 1;
    if (semana > 120) semana = 120;
    return {
      valor: semana,
      texto: 'Sugerencia según fecha base del lote (' + formatearFecha(baseIso) + '): semana ' + semana + '. Editable (1–120).'
    };
  }

  function actualizarSugerenciaSemana(permitirAutoRelleno) {
    if (!semanaAyuda) return;
    const sugerencia = calcularSugerenciaSemana();
    if (!sugerencia) {
      semanaAyuda.textContent = MENSAJE_AYUDA_BASE;
      return;
    }
    semanaAyuda.textContent = sugerencia.texto;
    if (permitirAutoRelleno && sugerencia.valor != null
        && (semanaAuto || !(semanaInput.value || '').trim())) {
      semanaInput.value = String(sugerencia.valor);
      semanaAuto = true;
      limpiarErrorCampo('semana');
    }
  }

  function ocultarPdfActual() {
    const bloque = document.getElementById('serPdfActual');
    const nombre = document.getElementById('serPdfNombre');
    const ver = document.getElementById('serPdfVer');
    const descargar = document.getElementById('serPdfDescargar');
    if (bloque) bloque.hidden = true;
    if (nombre) nombre.textContent = '';
    if (ver) ver.setAttribute('href', '#');
    if (descargar) descargar.setAttribute('href', '#');
  }

  function cambiarAModoNuevo() {
    modo = 'nuevo';
    idActual = '';
    urlEditar = '';
    form.dataset.modo = 'nuevo';
    form.dataset.idMedicion = '';
    form.dataset.granjaExistente = '0';
    form.dataset.posExistente = '0';
    form.action = urlCrear;
    if (idHidden) idHidden.value = '';
    ocultarPdfActual();
    try {
      if (window.history && window.history.pushState) {
        window.history.pushState({}, '', urlNueva);
      }
    } catch (e) { /* sin historial disponible */ }
  }

  function asignarSelectPersona(select, valor) {
    if (!select) return;
    const texto = valor == null ? '' : String(valor);
    const existe = Array.from(select.options).some(function (o) {
      return o.value === texto;
    });
    select.value = existe ? texto : '';
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function limpiarCampos(conservarDatosMismoLote) {
    const conservado = conservarDatosMismoLote ? {
      fecha: fechaInput.value,
      codigo_historia: codigoInput.value,
      granja_sede: granjaInput.value,
      id_lote: loteSelect.value,
      semana: semanaInput.value,
      id_laboratorio: laboratorioSelect.value,
      fecha_ingreso_lab: fechaIngresoLabInput.value,
      fecha_analisis_lab: fechaAnalisisLabInput.value,
      fecha_emision_lab: fechaEmisionLabInput.value,
      id_quien_diligencia: quienDiligenciaSelect ? quienDiligenciaSelect.value : '',
      id_tecnico: tecnicoSelect ? tecnicoSelect.value : ''
    } : null;

    [
      'fecha', 'codigo_historia', 'granja_sede', 'semana',
      'media_g', 'cv_pct', 'minimo', 'maximo',
      'muestras_negativas', 'muestras_positivas',
      'media_aritmetica', 'desviacion_estandar',
      'fecha_ingreso_lab', 'fecha_analisis_lab', 'fecha_emision_lab',
      'observaciones'
    ].forEach(function (nombre) {
      const el = form.querySelector('[name="' + nombre + '"]');
      if (el) el.value = '';
    });
    ['id_lote', 'id_enfermedad', 'id_laboratorio', 'id_kit'].forEach(function (nombre) {
      const el = form.querySelector('[name="' + nombre + '"]');
      if (el) el.value = '';
    });
    gInputs.forEach(function (input) { input.value = ''; });
    if (pdfInput) pdfInput.value = '';
    limpiarTodosLosErrores();

    if (conservado) {
      fechaInput.value = conservado.fecha;
      codigoInput.value = conservado.codigo_historia;
      granjaInput.value = conservado.granja_sede;
      loteSelect.value = conservado.id_lote;
      semanaInput.value = conservado.semana;
      laboratorioSelect.value = conservado.id_laboratorio;
      fechaIngresoLabInput.value = conservado.fecha_ingreso_lab;
      fechaAnalisisLabInput.value = conservado.fecha_analisis_lab;
      fechaEmisionLabInput.value = conservado.fecha_emision_lab;
      asignarSelectPersona(quienDiligenciaSelect, conservado.id_quien_diligencia);
      asignarSelectPersona(tecnicoSelect, conservado.id_tecnico);
      semanaAuto = false;
    } else {
      semanaAuto = true;
      fechaInput.value = fechaHoy;
      asignarSelectPersona(quienDiligenciaSelect, valorPorDefectoQuien);
      asignarSelectPersona(tecnicoSelect, '');
    }

    // Refresca el selector de lote y la información heredada.
    loteSelect.dispatchEvent(new Event('change', { bubbles: true }));

    actualizarTotalSueros();
    actualizarContadorObservaciones();
    if (!conservado) {
      if (loteInfo) loteInfo.hidden = true;
      if (semanaAyuda) semanaAyuda.textContent = MENSAJE_AYUDA_BASE;
    }
  }

  function mostrarDuplicado(mensaje, existente) {
    if (typeof Swal === 'undefined') return;
    const resumen = existente && existente.resumen ? String(existente.resumen) : '';
    const url = existente && existente.url_editar ? String(existente.url_editar) : '';
    const id = existente && existente.id != null ? String(existente.id) : '';
    let html = '<div style="text-align:left;font-size:.88rem;line-height:1.45">' + escaparHtml(mensaje) + '</div>';
    if (resumen) {
      html += '<div style="margin-top:9px;font-size:.79rem;color:#6b7480;line-height:1.4">' + escaparHtml(resumen) + '</div>';
    }
    if (url) {
      html += '<div style="margin-top:14px"><a href="' + escaparHtml(url) + '" '
        + 'style="color:#8a5a00;font-weight:700;font-size:.83rem">Abrir la medición existente'
        + (id ? ' #' + escaparHtml(id) : '') + '</a></div>';
    }
    Swal.fire({
      icon: 'warning',
      title: 'Medición duplicada',
      html: html,
      confirmButtonText: 'Entendido',
      confirmButtonColor: '#8a5a00'
    });
  }

  // Alta rápida de enfermedad, laboratorio o kit ELISA sin recargar el formulario.
  const ETIQUETAS_CATALOGO_RAPIDO = {
    enfermedad: 'Enfermedad',
    laboratorio: 'Laboratorio',
    kit: 'Kit ELISA'
  };
  const LIMITES_CATALOGO_RAPIDO = {
    enfermedad: { codigo: 10, nombre: 100 },
    laboratorio: { codigo: 30, nombre: 100 },
    kit: { codigo: 30, nombre: 100 }
  };
  const URLS_CATALOGO_RAPIDO = {
    enfermedad: form.dataset.urlCatalogoEnfermedad || '/api/serologias/catalogos/enfermedad',
    laboratorio: form.dataset.urlCatalogoLaboratorio || '/api/serologias/catalogos/laboratorio',
    kit: form.dataset.urlCatalogoKit || '/api/serologias/catalogos/kit'
  };

  function etiquetaOpcionCatalogo(tipo, data) {
    const codigo = String(data.codigo || '').trim();
    const nombre = String(data.nombre || '').trim();
    if (tipo === 'enfermedad') return codigo + ' · ' + nombre;
    return nombre || codigo;
  }

  function agregarOpcionCatalogoRapido(tipo, boton, data) {
    const select = document.getElementById(boton.dataset.selectDestino || '');
    if (!select) return;
    const option = new Option(etiquetaOpcionCatalogo(tipo, data), String(data.id), true, true);
    if (tipo === 'enfermedad') option.dataset.codigo = data.codigo || '';
    select.add(option);
    select.value = String(data.id);
    select.dispatchEvent(new Event('change', { bubbles: true }));
    limpiarErrorCampo(select.name);
    try { select.focus(); } catch (e) { /* sin foco */ }
  }

  function abrirModalCatalogoRapido(tipo, boton) {
    const etiqueta = ETIQUETAS_CATALOGO_RAPIDO[tipo];
    const limites = LIMITES_CATALOGO_RAPIDO[tipo];
    if (!etiqueta || !limites || typeof Swal === 'undefined') return;
    Swal.fire({
      title: 'Agregar ' + etiqueta,
      html: '<div style="text-align:left">' +
        '<label for="serNuevoCatCodigo" style="display:block;font-size:.78rem;font-weight:600;margin:8px 0 3px">Código *</label>' +
        '<input id="serNuevoCatCodigo" class="swal2-input" style="width:100%;margin:0 0 10px" maxlength="' + limites.codigo +
        '" placeholder="Ej: código corto" autocomplete="off">' +
        '<label for="serNuevoCatNombre" style="display:block;font-size:.78rem;font-weight:600;margin:8px 0 3px">Nombre *</label>' +
        '<input id="serNuevoCatNombre" class="swal2-input" style="width:100%;margin:0" maxlength="' + limites.nombre +
        '" placeholder="Ej: nombre completo" autocomplete="off">' +
        '</div>',
      width: 440,
      focusConfirm: false,
      showCancelButton: true,
      confirmButtonText: 'Agregar',
      cancelButtonText: 'Cancelar',
      confirmButtonColor: '#8a5a00',
      preConfirm: function () {
        const codigo = (document.getElementById('serNuevoCatCodigo').value || '').trim();
        const nombre = (document.getElementById('serNuevoCatNombre').value || '').trim();
        if (!codigo) { Swal.showValidationMessage('Completa el código.'); return false; }
        if (!nombre) { Swal.showValidationMessage('Completa el nombre.'); return false; }
        if (codigo.length > limites.codigo) {
          Swal.showValidationMessage('El código no puede superar ' + limites.codigo + ' caracteres.');
          return false;
        }
        if (nombre.length > limites.nombre) {
          Swal.showValidationMessage('El nombre no puede superar ' + limites.nombre + ' caracteres.');
          return false;
        }
        return { codigo: codigo, nombre: nombre };
      }
    }).then(async function (resultado) {
      if (!resultado.isConfirmed || !resultado.value) return;
      try {
        const respuesta = await fetch(URLS_CATALOGO_RAPIDO[tipo], {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Requested-With': 'XMLHttpRequest'
          },
          body: JSON.stringify(resultado.value)
        });
        let data = {};
        try { data = await respuesta.json(); } catch (e) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok' || !data.data) {
          let mensaje = data.msg || 'No se pudo agregar el registro al catálogo.';
          if (data.errores && typeof data.errores === 'object') {
            const detalle = Object.values(data.errores).filter(Boolean).join(' ');
            if (detalle) mensaje = detalle;
          }
          Swal.fire('No se pudo agregar', mensaje, 'error');
          return;
        }
        agregarOpcionCatalogoRapido(tipo, boton, data.data);
        toast('success', etiqueta + ' agregada y seleccionada');
      } catch (error) {
        Swal.fire('Sin conexión', 'No se pudo guardar el catálogo. Intenta de nuevo.', 'error');
      }
    });
  }

  document.addEventListener('click', function (evento) {
    const boton = evento.target.closest ? evento.target.closest('.js-ser-catalogo-nuevo') : null;
    if (!boton) return;
    evento.preventDefault();
    abrirModalCatalogoRapido(boton.dataset.tipoCatalogo || '', boton);
  });

  // Eventos de campos
  fechaInput.setAttribute('max', fechaMax);
  fechaInput.addEventListener('change', function () {
    limpiarErrorCampo('fecha');
    actualizarSugerenciaSemana(true);
  });
  codigoInput.addEventListener('input', function () { limpiarErrorCampo('codigo_historia'); });
  granjaInput.addEventListener('change', function () { limpiarErrorCampo('granja_sede'); });
  loteSelect.addEventListener('change', function () {
    limpiarErrorCampo('id_lote');
    actualizarInfoLote();
  });
  semanaInput.addEventListener('input', function () {
    semanaAuto = false;
    limpiarErrorCampo('semana');
  });
  [enfermedadSelect, laboratorioSelect, kitSelect].forEach(function (select) {
    select.addEventListener('change', function () {
      limpiarErrorCampo(select.name);
    });
  });
  [quienDiligenciaSelect, tecnicoSelect].forEach(function (select) {
    if (!select) return;
    select.addEventListener('change', function () {
      limpiarErrorCampo(select.name);
    });
  });
  [mediaInput, cvInput, minimoInput, maximoInput].forEach(function (input) {
    input.addEventListener('input', function () {
      limpiarErrorCampo('rango');
      limpiarErrorCampo(input.name);
    });
  });
  gInputs.forEach(function (input) {
    input.addEventListener('input', function () {
      input.classList.remove('is-invalid');
      if (histError) histError.textContent = '';
      limpiarErrorCampo('positividad');
      actualizarTotalSueros();
    });
  });
  [muestrasNegInput, muestrasPosInput].forEach(function (input) {
    input.addEventListener('input', function () {
      limpiarErrorCampo(input.name);
      limpiarErrorCampo('positividad');
    });
  });
  [mediaAritInput, desviacionInput].forEach(function (input) {
    input.addEventListener('input', function () { limpiarErrorCampo(input.name); });
  });
  [fechaIngresoLabInput, fechaAnalisisLabInput, fechaEmisionLabInput].forEach(function (input) {
    input.addEventListener('change', function () { limpiarErrorCampo(input.name); });
  });
  obsInput.addEventListener('input', function () {
    actualizarContadorObservaciones();
    limpiarErrorCampo('observaciones');
  });
  pdfInput.addEventListener('change', function () { limpiarErrorCampo('pdf'); });

  // Envío
  form.addEventListener('submit', async function (evento) {
    evento.preventDefault();
    if (enviando) return;

    const submitter = evento.submitter || btnGuardar;
    const modoGuardado = submitter && submitter.value === 'mismo_lote' ? 'mismo_lote' : 'limpiar';

    const errores = validarFormulario();
    if (Object.keys(errores).length > 0) {
      mostrarErrores(errores);
      toast('warning', 'Revisa los campos marcados.');
      return;
    }
    limpiarTodosLosErrores();

    const botones = [btnGuardar, btnGuardarOtra].filter(Boolean);
    const contenidoOriginal = new Map();
    botones.forEach(function (btn) { contenidoOriginal.set(btn, btn.innerHTML); });
    enviando = true;
    botones.forEach(function (btn) { btn.disabled = true; });
    if (submitter) {
      submitter.innerHTML = '<span class="ser-spinner" aria-hidden="true"></span> Guardando…';
    }

    try {
      const datos = new FormData(form);
      datos.set('modo_guardado', modoGuardado);
      const url = (modo === 'editar' && urlEditar) ? urlEditar : urlCrear;
      const respuesta = await fetch(url, {
        method: 'POST',
        body: datos,
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (e) { data = {}; }

      if (!respuesta.ok || data.status !== 'ok') {
        if (respuesta.status === 409 && data.existente) {
          mostrarDuplicado(data.msg || 'Ya existe una medición activa con esos datos.', data.existente);
        } else if (data.errores && Object.keys(data.errores).length > 0) {
          mostrarErrores(data.errores, data.msg || 'Revisa los campos marcados.');
          toast('warning', data.msg || 'Revisa los campos marcados.');
        } else {
          if (typeof Swal !== 'undefined') {
            Swal.fire({
              icon: 'error',
              title: 'No se pudo guardar',
              text: data.msg || 'Ocurrió un error al guardar la medición.',
              confirmButtonColor: '#8a5a00'
            });
          }
        }
        return;
      }

      toast('success', data.msg || 'Medición guardada correctamente.');

      if (modo === 'editar') {
        cambiarAModoNuevo();
      }

      if (modoGuardado === 'mismo_lote') {
        limpiarCampos(true);
        enfermedadSelect.focus();
      } else {
        limpiarCampos(false);
        fechaInput.focus();
      }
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
      enviando = false;
      botones.forEach(function (btn) {
        btn.disabled = false;
        if (contenidoOriginal.has(btn)) btn.innerHTML = contenidoOriginal.get(btn);
      });
    }
  });

  // Estado inicial
  actualizarTotalSueros();
  actualizarContadorObservaciones();
  actualizarInfoLote();
})();
