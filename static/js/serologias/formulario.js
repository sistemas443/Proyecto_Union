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
  const pdfEliminarBtn = document.getElementById('serPdfEliminar');
  const pdfFeedback = document.getElementById('serPdfAutocompletado');
  const semanaAyuda = document.getElementById('serSemanaAyuda');
  const btnGuardar = document.getElementById('btnGuardar');
  const quienDiligenciaSelect = document.getElementById('serQuienDiligencia');
  const tecnicoSelect = document.getElementById('serTecnico');
  const valorPorDefectoQuien = form.dataset.quienDiligenciaDefault || '';
  const historicoBody = document.getElementById('serLoteHistoricoBody');
  const historicoSubtitulo = document.getElementById('serHistoricoSubtitulo');
  const duplicadoAviso = document.getElementById('serDuplicadoAviso');

  const urlCrear = form.dataset.urlCrear || '/api/serologias/mediciones';
  let urlEditar = form.dataset.urlEditar || '';
  const urlListado = form.dataset.urlListado || '/proceso-seguimiento-lotes/serologias';
  const TOAST_GUARDADO_KEY = 'asm-serologias-toast-guardado';
  const urlExtraerPdf = form.dataset.urlExtraerPdf || '/api/serologias/extraer-pdf';
  const urlLoteHistorico = form.dataset.urlLoteHistorico || '/api/serologias/lotes/0/historico-reciente';
  const urlVerificarDuplicado = form.dataset.urlVerificarDuplicado || '/api/serologias/mediciones/verificar-duplicado';
  const fechaMax = form.dataset.fechaMax || '';
  const fechaHoy = form.dataset.fechaHoy || fechaMax;
  const fechaRegistroHoy = form.dataset.fechaRegistroHoy || '';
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
  let tokenExtraccionPdf = 0;
  let tokenHistorico = 0;
  let abortHistorico = null;
  let estadoHistorico = { idLote: '', datos: null, cargando: false, error: false };
  let tokenDuplicado = 0;
  let abortDuplicado = null;
  let timerDuplicado = null;
  let estadoDuplicado = { bloqueante: false, permitido: false, mensaje: '', existente: null };
  const MENSAJE_PDF_SIN_CAMPOS = 'No se detectaron campos automáticos en el PDF; diligencia los datos manualmente';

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

    // Fecha de toma de muestras (día de hoy por defecto en creación)
    const fechaValor = (fechaInput.value || '').trim();
    if (!fechaValor) {
      errores.fecha = 'La fecha de toma de muestras es obligatoria.';
    } else if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaValor)) {
      errores.fecha = 'La fecha de toma de muestras debe tener el formato YYYY-MM-DD.';
    } else if (fechaValor > fechaMax) {
      errores.fecha = 'La fecha de toma de muestras no puede ser futura.';
    } else if (fechaValor < '2020-01-01') {
      errores.fecha = 'La fecha de toma de muestras no puede ser anterior al 01/01/2020.';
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
    const permiteLabVacio = modo === 'editar' &&
      String(laboratorioSelect.dataset.valorInicial || '').trim() === '';
    const permiteKitVacio = modo === 'editar' &&
      String(kitSelect.dataset.valorInicial || '').trim() === '';
    if (!laboratorioSelect.value && !permiteLabVacio) {
      errores.id_laboratorio = 'Selecciona un laboratorio.';
    }
    if (!kitSelect.value && !permiteKitVacio) {
      errores.id_kit = 'Selecciona un kit ELISA.';
    }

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

    // Positividad (negativas, dudosas y positivas)
    const negRaw = (muestrasNegInput.value || '').trim();
    const posRaw = (muestrasPosInput.value || '').trim();
    const dudosasInput = document.getElementById('serMuestrasDudosas');
    const dudRaw = dudosasInput ? String(dudosasInput.value || '').trim() : '';
    const posExistente = form.dataset.posExistente === '1';
    const requierePos = modo === 'nuevo' || posExistente ||
      negRaw !== '' || posRaw !== '' || (dudRaw !== '' && dudRaw !== '0');
    if (requierePos) {
      let neg = null;
      let pos = null;
      let dud = 0;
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
      if (dudRaw !== '') {
        dud = leerEnteroNoNegativo(dudRaw);
        if (dud === null) {
          errores.positividad = 'Las muestras dudosas deben ser un número entero ≥ 0.';
          dud = null;
        }
      }
      if (neg !== null && pos !== null && dud !== null && gValido) {
        const totalPositividad = neg + dud + pos;
        if (totalPositividad !== totalSueros) {
          const etiqueta = dud > 0
            ? 'Negativas + dudosas + positivas'
            : 'Negativas + positivas';
          errores.positividad = etiqueta + ' (' + totalPositividad +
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

  function actualizarSugerenciaSemanaLote() {
    // La franja informativa del lote fue retirada; solo se conserva el
    // cálculo automático de semana con los metadatos en memoria del lote.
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
      programarVerificacionDuplicado();
      actualizarCoincidenciasHistorico();
    }
  }

  function mostrarFeedbackPdf(texto, tipo, advertencias) {
    if (!pdfFeedback) return;
    pdfFeedback.hidden = false;
    pdfFeedback.className = 'ser-pdf-feedback' + (tipo ? ' is-' + tipo : '');
    const avisos = (Array.isArray(advertencias) ? advertencias : [])
      .map(function (a) { return String(a == null ? '' : a).trim(); })
      .filter(Boolean);
    let html = '<span>' + escaparHtml(texto) + '</span>';
    if (avisos.length) {
      html += '<ul class="ser-pdf-warnings">' +
        avisos.map(function (a) { return '<li>' + escaparHtml(a) + '</li>'; }).join('') +
        '</ul>';
    }
    pdfFeedback.innerHTML = html;
  }

  function ocultarFeedbackPdf() {
    if (!pdfFeedback) return;
    pdfFeedback.hidden = true;
    pdfFeedback.className = 'ser-pdf-feedback';
    pdfFeedback.innerHTML = '';
  }

  function limpiarCamposParaAutocompletadoPdf() {
    const nombresSimples = [
      'fecha', 'fecha_ingreso_lab', 'fecha_analisis_lab', 'fecha_emision_lab',
      'codigo_historia', 'granja_sede', 'semana', 'media_g', 'cv_pct',
      'minimo', 'maximo', 'muestras_negativas', 'muestras_dudosas',
      'muestras_positivas', 'media_aritmetica', 'desviacion_estandar'
    ];
    nombresSimples.forEach(function (nombre) {
      const el = form.querySelector('[name="' + nombre + '"]');
      if (el) el.value = '';
    });
    ['id_lote', 'id_enfermedad', 'id_laboratorio', 'id_kit'].forEach(function (nombre) {
      const el = form.querySelector('[name="' + nombre + '"]');
      if (el) el.value = '';
    });
    gInputs.forEach(function (input) { input.value = ''; });
    semanaAuto = false;
    limpiarTodosLosErrores();
  }

  function asignarValorAutomatico(campo, valor) {
    if (campo === 'histograma') {
      let aplicado = false;
      for (let i = 0; i < 19; i += 1) {
        const clave = 'g' + i;
        if (valor && valor[clave] != null && valor[clave] !== '') {
          const input = document.getElementById('serG' + i);
          if (input) {
            input.value = String(valor[clave]);
            limpiarErrorCampo(clave);
            aplicado = true;
          }
        }
      }
      return aplicado;
    }
    const texto = valor == null ? '' : String(valor).trim();
    if (!texto) return false;
    const control = form.querySelector('[name="' + campo + '"]');
    if (!control) return false;
    if (control.tagName === 'SELECT') {
      const existe = Array.from(control.options).some(function (opt) {
        return String(opt.value) === texto;
      });
      if (!existe) return false;
      control.value = texto;
    } else {
      control.value = texto;
    }
    limpiarErrorCampo(campo);
    return true;
  }

  function aplicarCamposPdf(data) {
    const campos = (data && data.campos) || {};
    const detectados = (data && Array.isArray(data.detectados)) ? data.detectados : [];
    const advertencias = (data && Array.isArray(data.advertencias)) ? data.advertencias : [];
    if (!detectados.length) {
      mostrarFeedbackPdf(MENSAJE_PDF_SIN_CAMPOS, 'empty', advertencias);
      return;
    }
    if (modo === 'nuevo') {
      limpiarCamposParaAutocompletadoPdf();
    }
    const applied = [];
    let cambioLote = false;
    const histogramaCampos = {};
    for (let i = 0; i < 19; i += 1) {
      if (campos['g' + i] != null) histogramaCampos['g' + i] = campos['g' + i];
    }
    detectados.forEach(function (item) {
      const campo = String(item && item.campo ? item.campo : '');
      const etiqueta = String(item && item.etiqueta ? item.etiqueta : campo);
      if (!campo) return;
      let ok = false;
      if (campo === 'histograma') {
        ok = asignarValorAutomatico('histograma', histogramaCampos);
      } else if (campos[campo] != null) {
        ok = asignarValorAutomatico(campo, campos[campo]);
        if (ok && campo === 'id_lote') cambioLote = true;
        if (ok && campo === 'semana') semanaAuto = false;
      }
      if (ok) applied.push(etiqueta);
    });
    if (cambioLote || modo === 'nuevo') {
      loteSelect.dispatchEvent(new Event('change', { bubbles: true }));
    }
    const granjaSelect = document.getElementById('serGranjaSede');
    if (granjaSelect && applied.indexOf('Sede') !== -1) {
      granjaSelect.dispatchEvent(new Event('change', { bubbles: true }));
    }
    actualizarTotalSueros();
    actualizarContadorObservaciones();
    if (!applied.length) {
      mostrarFeedbackPdf(MENSAJE_PDF_SIN_CAMPOS, 'empty', advertencias);
      return;
    }
    mostrarFeedbackPdf(
      'Se autocompletaron ' + applied.length + ' campo' +
      (applied.length === 1 ? '' : 's') + ': ' + applied.join(', ') + '.',
      'ok',
      advertencias
    );
    if (pdfFeedback) pdfFeedback.title = applied.join(', ');
    cargarHistoricoLote();
    programarVerificacionDuplicado();
    actualizarCoincidenciasHistorico();
  }

  async function extraerPdfSeleccionado() {
    const archivo = pdfInput && pdfInput.files && pdfInput.files[0];
    if (!archivo) {
      ocultarFeedbackPdf();
      return;
    }
    if (!/\.pdf$/i.test(archivo.name || '') || archivo.size <= 0 ||
        archivo.size > PDF_MAX_BYTES) {
      return;
    }
    const token = ++tokenExtraccionPdf;
    mostrarFeedbackPdf('Analizando PDF para detectar campos…', 'loading');
    try {
      const datos = new FormData();
      datos.append('pdf', archivo);
      const respuesta = await fetch(urlExtraerPdf, {
        method: 'POST',
        body: datos,
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (e) { data = {}; }
      if (token !== tokenExtraccionPdf) return;
      if (!respuesta.ok || data.status !== 'ok') {
        mostrarFeedbackPdf(MENSAJE_PDF_SIN_CAMPOS, 'empty');
        return;
      }
      aplicarCamposPdf(data);
    } catch (error) {
      if (token === tokenExtraccionPdf) {
        mostrarFeedbackPdf(MENSAJE_PDF_SIN_CAMPOS, 'empty');
      }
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

  function mostrarDuplicado(mensaje, existente) {
    if (typeof Swal === 'undefined') return;
    const resumen = existente && existente.resumen ? String(existente.resumen) : '';
    let html = '<div style="text-align:left;font-size:.88rem;line-height:1.45">' + escaparHtml(mensaje) + '</div>';
    if (resumen) {
      html += '<div style="margin-top:9px;font-size:.79rem;color:#6b7480;line-height:1.4">' + escaparHtml(resumen) + '</div>';
    }
    Swal.fire({
      icon: 'warning',
      title: 'Medición duplicada',
      html: html,
      confirmButtonText: 'Entendido',
      confirmButtonColor: '#8a5a00'
    });
  }

  // Historial reciente del lote seleccionado.
  function urlHistoricoDeLote(idLote) {
    const base = String(urlLoteHistorico || '/api/serologias/lotes/0/historico-reciente');
    return base.replace(/\/0\/historico-reciente(\?.*)?$/, '/' + encodeURIComponent(String(idLote)) + '/historico-reciente');
  }

  function nombreLoteSeleccionado() {
    const opt = opcionLoteSeleccionada();
    if (!opt) return '';
    return String(opt.dataset.etiqueta || opt.textContent || '').replace(/^LOTE\s+/i, '').trim();
  }

  function actualizarCoincidenciasHistorico() {
    if (!historicoBody) return;
    const loteId = loteSelect ? String(loteSelect.value || '').trim() : '';
    const semana = semanaInput ? String(semanaInput.value || '').trim() : '';
    const enfId = enfermedadSelect ? String(enfermedadSelect.value || '').trim() : '';
    const historia = codigoInput ? String(codigoInput.value || '').trim().toUpperCase() : '';
    const idActualTxt = String(idActual || '').trim();
    historicoBody.querySelectorAll('[data-id-medicion]').forEach(function (el) {
      const coincide = Boolean(
        loteId && semana && enfId &&
        String(el.dataset.semana || '') === semana &&
        String(el.dataset.idEnfermedad || '') === enfId &&
        String(el.dataset.historia || '').trim().toUpperCase() === historia
      );
      const esActual = Boolean(idActualTxt && String(el.dataset.idMedicion || '') === idActualTxt);
      el.classList.toggle('is-coincide', coincide);
      el.classList.toggle('is-permitido', coincide && Boolean(estadoDuplicado.permitido));
      el.classList.toggle('is-actual', esActual);
    });
  }

  function renderizarHistoricoLote() {
    if (!historicoBody) return;
    const idLote = loteSelect ? String(loteSelect.value || '').trim() : '';
    if (!idLote) {
      if (historicoSubtitulo) historicoSubtitulo.textContent = 'Selecciona un lote para ver sus últimas mediciones.';
      historicoBody.innerHTML = '<div class="ser-historico-empty">Selecciona un lote para ver sus últimas mediciones</div>';
      return;
    }
    if (estadoHistorico.cargando && String(estadoHistorico.idLote) === idLote) {
      if (historicoSubtitulo) historicoSubtitulo.textContent = 'Cargando mediciones del lote...';
      historicoBody.innerHTML = '<div class="ser-historico-empty">Cargando historial del lote...</div>';
      return;
    }
    const datos = estadoHistorico.datos;
    if (!datos || String(datos.id_lote) !== idLote) {
      if (estadoHistorico.error && String(estadoHistorico.idLote) === idLote) {
        if (historicoSubtitulo) historicoSubtitulo.textContent = 'No se pudo cargar el historial del lote.';
        historicoBody.innerHTML = '<div class="ser-historico-empty">No se pudo cargar el historial del lote.</div>';
      } else {
        if (historicoSubtitulo) historicoSubtitulo.textContent = 'Selecciona un lote para ver sus últimas mediciones.';
        historicoBody.innerHTML = '<div class="ser-historico-empty">Selecciona un lote para ver sus últimas mediciones</div>';
      }
      return;
    }
    const mediciones = Array.isArray(datos.mediciones) ? datos.mediciones : [];
    const total = Number(datos.total || mediciones.length || 0);
    const nombreLote = nombreLoteSeleccionado() || (mediciones[0] && mediciones[0].lote_codigo) || '';
    if (!mediciones.length) {
      if (historicoSubtitulo) historicoSubtitulo.textContent = 'Este lote aún no tiene mediciones registradas.';
      historicoBody.innerHTML = '<div class="ser-historico-empty">Este lote aún no tiene mediciones registradas</div>';
      return;
    }
    if (historicoSubtitulo) {
      historicoSubtitulo.textContent = 'Lote ' + nombreLote + ' · ' + total +
        (total === 1 ? ' medición activa' : ' mediciones activas') +
        ' · últimas ' + mediciones.length;
    }
    const filasHtml = mediciones.map(function (m) {
      const historia = String(m.codigo_historia || '').trim();
      const enfCodigo = String(m.enfermedad_codigo || '').trim();
      const enfNombre = String(m.enfermedad_nombre || '').trim();
      const enfTexto = enfCodigo || enfNombre || '—';
      const enfTitle = [enfCodigo, enfNombre].filter(Boolean).join(' · ') || '—';
      const idMed = String(m.id_medicion || m.id || '');
      return '<tr data-id-medicion="' + escaparHtml(idMed) +
        '" data-semana="' + escaparHtml(String(m.semana == null ? '' : m.semana)) +
        '" data-id-enfermedad="' + escaparHtml(String(m.id_enfermedad == null ? '' : m.id_enfermedad)) +
        '" data-historia="' + escaparHtml(historia) + '">' +
        '<td>' + escaparHtml(m.fecha_display || m.fecha || '—') + '</td>' +
        '<td>' + escaparHtml(m.semana == null ? '—' : String(m.semana)) + '</td>' +
        '<td>' + escaparHtml(m.lote_codigo || nombreLote || '—') + '</td>' +
        '<td title="' + escaparHtml(enfTitle) + '">' + escaparHtml(enfTexto) + '</td>' +
        '<td class="ser-hist-col-historia" title="' + escaparHtml(historia || '(sin historia)') + '">' +
        escaparHtml(historia || '—') + '</td></tr>';
    }).join('');
    historicoBody.innerHTML =
      '<div class="ser-historico-tabla-wrap">' +
      '<table class="ser-historico-table" aria-label="Últimas mediciones del lote">' +
      '<thead><tr><th>Fecha</th><th>Semana</th><th>Lote</th><th>Enfermedad</th><th>Historia</th></tr></thead>' +
      '<tbody>' + filasHtml + '</tbody></table></div>';
    actualizarCoincidenciasHistorico();
  }

  function cargarHistoricoLote() {
    const idLote = loteSelect ? String(loteSelect.value || '').trim() : '';
    if (abortHistorico) {
      try { abortHistorico.abort(); } catch (error) { /* sin petición previa */ }
    }
    abortHistorico = null;
    const token = ++tokenHistorico;
    if (!idLote) {
      estadoHistorico = { idLote: '', datos: null, cargando: false, error: false };
      renderizarHistoricoLote();
      return;
    }
    const datosPrevios = (estadoHistorico && String(estadoHistorico.idLote) === idLote)
      ? estadoHistorico.datos : null;
    estadoHistorico = { idLote: idLote, datos: datosPrevios, cargando: true, error: false };
    renderizarHistoricoLote();
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    abortHistorico = controlador;
    fetch(urlHistoricoDeLote(idLote), {
      method: 'GET',
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
      signal: controlador ? controlador.signal : undefined
    })
      .then(async function (respuesta) {
        let data = {};
        try { data = await respuesta.json(); } catch (error) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo cargar el historial del lote.');
        }
        return data;
      })
      .then(function (data) {
        if (token !== tokenHistorico) return;
        estadoHistorico = { idLote: idLote, datos: data, cargando: false, error: false };
        renderizarHistoricoLote();
      })
      .catch(function (error) {
        if (error && error.name === 'AbortError') return;
        if (token !== tokenHistorico) return;
        estadoHistorico = { idLote: idLote, datos: null, cargando: false, error: true };
        renderizarHistoricoLote();
      });
  }

  // Verificación preventiva de duplicados activos.
  function parametrosVerificacionDuplicado() {
    const idLote = loteSelect ? String(loteSelect.value || '').trim() : '';
    const semana = semanaInput ? String(semanaInput.value || '').trim() : '';
    const idEnfermedad = enfermedadSelect ? String(enfermedadSelect.value || '').trim() : '';
    const codigo = codigoInput ? String(codigoInput.value || '').trim() : '';
    const excluir = (modo === 'editar' && idActual) ? String(idActual).trim() : '';
    return {
      idLote: idLote,
      semana: semana,
      idEnfermedad: idEnfermedad,
      codigo: codigo,
      excluir: excluir
    };
  }

  function aplicarBloqueoBotonesDuplicado() {
    if (!btnGuardar) return;
    btnGuardar.disabled = Boolean(estadoDuplicado.bloqueante) || enviando;
  }

  function renderizarAvisoDuplicado() {
    if (!duplicadoAviso) return;
    const activo = estadoDuplicado.bloqueante || estadoDuplicado.permitido;
    if (!activo || !estadoDuplicado.mensaje) {
      duplicadoAviso.hidden = true;
      duplicadoAviso.innerHTML = '';
      duplicadoAviso.className = 'ser-dup-alert';
      return;
    }
    const icono = estadoDuplicado.bloqueante ? 'bx-error-circle' : 'bx-info-circle';
    const titulo = estadoDuplicado.bloqueante
      ? 'Medición duplicada'
      : 'Duplicado histórico permitido';
    const html = '<i class="bx ' + icono + '" aria-hidden="true"></i>' +
      '<div class="ser-dup-alert-body"><strong>' + escaparHtml(titulo) + '</strong>' +
      '<p>' + escaparHtml(estadoDuplicado.mensaje) + '</p></div>';
    duplicadoAviso.innerHTML = html;
    duplicadoAviso.className = 'ser-dup-alert ' + (estadoDuplicado.bloqueante ? 'is-block' : 'is-info');
    duplicadoAviso.hidden = false;
  }

  function establecerEstadoDuplicado(data) {
    const activo = Boolean(data && data.duplicado);
    estadoDuplicado = {
      bloqueante: Boolean(activo && !data.permitido_por_historico),
      permitido: Boolean(activo && data.permitido_por_historico),
      mensaje: activo && data.mensaje ? String(data.mensaje) : '',
      existente: activo && data.existente ? data.existente : null
    };
    renderizarAvisoDuplicado();
    aplicarBloqueoBotonesDuplicado();
    actualizarCoincidenciasHistorico();
  }

  async function consultarDuplicado() {
    if (timerDuplicado) {
      window.clearTimeout(timerDuplicado);
      timerDuplicado = null;
    }
    const token = ++tokenDuplicado;
    if (abortDuplicado) {
      try { abortDuplicado.abort(); } catch (error) { /* sin petición previa */ }
    }
    abortDuplicado = null;
    const datos = parametrosVerificacionDuplicado();
    if (!datos.idLote || !datos.semana || !datos.idEnfermedad) {
      if (token === tokenDuplicado) establecerEstadoDuplicado(null);
      return null;
    }
    const controlador = typeof AbortController !== 'undefined' ? new AbortController() : null;
    abortDuplicado = controlador;
    const params = new URLSearchParams();
    params.set('id_lote', datos.idLote);
    params.set('semana', datos.semana);
    params.set('id_enfermedad', datos.idEnfermedad);
    params.set('codigo_historia', datos.codigo);
    if (datos.excluir) params.set('excluir_id', datos.excluir);
    try {
      const respuesta = await fetch(urlVerificarDuplicado + '?' + params.toString(), {
        method: 'GET',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
        signal: controlador ? controlador.signal : undefined
      });
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (token !== tokenDuplicado) return null;
      if (!respuesta.ok || data.status !== 'ok') return null;
      establecerEstadoDuplicado(data);
      return estadoDuplicado;
    } catch (error) {
      if (error && error.name === 'AbortError') return null;
      return null;
    }
  }

  function programarVerificacionDuplicado() {
    if (timerDuplicado) window.clearTimeout(timerDuplicado);
    timerDuplicado = window.setTimeout(function () {
      timerDuplicado = null;
      consultarDuplicado();
    }, 250);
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

  // Gestión completa (editar, activar/inactivar y eliminar) de los catálogos del formulario.
  const modalCatalogos = document.getElementById('serModalCatalogos');
  const valoresInicialesCatalogo = {
    enfermedad: enfermedadSelect ? String(enfermedadSelect.value || '') : '',
    laboratorio: laboratorioSelect ? String(laboratorioSelect.value || '') : '',
    kit: kitSelect ? String(kitSelect.value || '') : ''
  };
  const CONFIG_CATALOGO_GESTION = {
    enfermedad: {
      etiqueta: 'Enfermedad', singular: 'enfermedad', plural: 'Enfermedades',
      titulo: 'Gestionar enfermedades', selectId: 'serEnfermedad',
      maxCodigo: 10, maxNombre: 100,
      placeholderCodigo: 'Ej: NDV', placeholderNombre: 'Ej: Newcastle'
    },
    laboratorio: {
      etiqueta: 'Laboratorio', singular: 'laboratorio', plural: 'Laboratorios',
      titulo: 'Gestionar laboratorios', selectId: 'serLaboratorio',
      maxCodigo: 30, maxNombre: 100,
      placeholderCodigo: 'Ej: SERVET', placeholderNombre: 'Ej: SERVET'
    },
    kit: {
      etiqueta: 'Kit ELISA', singular: 'kit ELISA', plural: 'Kits ELISA',
      titulo: 'Gestionar kits ELISA', selectId: 'serKit',
      maxCodigo: 30, maxNombre: 100,
      placeholderCodigo: 'Ej: IDEXX', placeholderNombre: 'Ej: IDEXX'
    }
  };

  if (modalCatalogos) {
    const catalogosPuedeEliminar = modalCatalogos.dataset.puedeEliminar === '1';
    const catalogosTitulo = document.getElementById('serCatalogosTitulo');
    const catalogosNuevoForm = document.getElementById('serCatalogosNuevoForm');
    const catalogosNuevoLabel = document.getElementById('serCatalogosNuevoLabel');
    const catalogosNuevoCodigo = document.getElementById('serCatalogoNuevoCodigo');
    const catalogosNuevoNombre = document.getElementById('serCatalogoNuevoNombre');
    const catalogosNuevoBtn = document.getElementById('serCatalogoNuevoBtn');
    const catalogosListado = document.getElementById('serCatalogosListado');
    const catalogosMensaje = document.getElementById('serCatalogosMensaje');
    const catalogosResumen = document.getElementById('serCatalogosResumen');
    const estadoCatalogos = {
      tipo: '',
      selectId: '',
      items: [],
      editando: null,
      abierto: false,
      cargando: false,
      guardando: false,
      opener: null
    };

    function urlCatalogoBase(tipo) {
      return URLS_CATALOGO_RAPIDO[tipo] || ('/api/serologias/catalogos/' + encodeURIComponent(tipo));
    }

    function mostrarMensajeCatalogos(texto, tipo) {
      if (!catalogosMensaje) return;
      catalogosMensaje.textContent = texto || '';
      catalogosMensaje.className = 'ser-catalogos-msg' + (tipo ? ' is-' + tipo : '');
      if (!texto) catalogosMensaje.classList.remove('is-ok', 'is-error');
    }

    function limpiarMensajeCatalogos() {
      mostrarMensajeCatalogos('');
    }

    async function peticionCatalogoJson(url, opciones) {
      const respuesta = await fetch(url, Object.assign({
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest'
        }
      }, opciones || {}));
      let data = {};
      try { data = await respuesta.json(); } catch (error) { data = {}; }
      if (!respuesta.ok || data.status !== 'ok') {
        let detalle = data.msg || 'No se pudo completar la operación en el catálogo.';
        if (data.errores && typeof data.errores === 'object') {
          const extras = Object.values(data.errores).filter(Boolean);
          if (extras.length && extras[0] !== detalle) detalle = extras.join(' ');
        }
        const error = new Error(detalle);
        error.status = respuesta.status;
        error.data = data;
        throw error;
      }
      return data;
    }

    function normalizarItemCatalogo(item) {
      return {
        id: Number(item && item.id),
        codigo: String(item && item.codigo != null ? item.codigo : ''),
        nombre: String(item && item.nombre != null ? item.nombre : ''),
        activo: Boolean(item && item.activo),
        orden: Number(item && item.orden ? item.orden : 0),
        total_mediciones: Number(item && item.total_mediciones ? item.total_mediciones : 0)
      };
    }

    function renderCatalogoLista() {
      if (!catalogosListado) return;
      const items = estadoCatalogos.items || [];
      if (catalogosResumen) {
        const activos = items.filter(function (item) { return item.activo; }).length;
        const inactivos = items.length - activos;
        catalogosResumen.textContent = items.length
          ? items.length + ' registro(s) · ' + activos + ' activo(s)' +
            (inactivos ? ' · ' + inactivos + ' inactivo(s)' : '')
          : 'Sin registros en este catálogo.';
      }
      if (estadoCatalogos.cargando) {
        catalogosListado.innerHTML = '<tr><td colspan="5" class="ser-catalogos-vacio">Cargando catálogo…</td></tr>';
        return;
      }
      if (!items.length) {
        catalogosListado.innerHTML = '<tr><td colspan="5" class="ser-catalogos-vacio">No hay registros en este catálogo.</td></tr>';
        return;
      }
      const cfg = CONFIG_CATALOGO_GESTION[estadoCatalogos.tipo] || CONFIG_CATALOGO_GESTION.enfermedad;
      catalogosListado.innerHTML = items.map(function (item) {
        const id = String(item.id);
        const editando = estadoCatalogos.editando != null && String(estadoCatalogos.editando) === id;
        const total = Math.max(0, Number(item.total_mediciones || 0));
        let tituloEliminar = 'Eliminar registro';
        let deshabilitarEliminar = false;
        if (total > 0) {
          deshabilitarEliminar = true;
          tituloEliminar = 'No se puede eliminar porque tiene ' + total + ' mediciones asociadas; usa Inactivar';
        }
        const acciones = editando
          ? '<button type="button" class="ser-btn ser-btn-primary ser-btn-xs js-catalogo-guardar-edicion" data-id="' + escaparHtml(id) + '">' +
              '<i class="bx bx-check" aria-hidden="true"></i> Guardar</button>' +
            '<button type="button" class="ser-btn ser-btn-ghost ser-btn-xs js-catalogo-cancelar-edicion" data-id="' + escaparHtml(id) + '">Cancelar</button>'
          : '<button type="button" class="ser-btn ser-btn-ghost ser-btn-xs js-catalogo-editar" data-id="' + escaparHtml(id) + '" title="Editar código y nombre" aria-label="Editar ' + escaparHtml(item.codigo) + '">' +
              '<i class="bx bx-pencil" aria-hidden="true"></i> Editar</button>' +
            '<button type="button" class="ser-btn ' + (item.activo ? 'ser-btn-danger-ghost' : 'ser-btn-ghost') + ' ser-btn-xs js-catalogo-estado" ' +
              'data-id="' + escaparHtml(id) + '" data-activo="' + (item.activo ? '1' : '0') + '" ' +
              'title="' + (item.activo ? 'Inactivar registro' : 'Activar registro') + '" aria-label="' + (item.activo ? 'Inactivar ' : 'Activar ') + escaparHtml(item.codigo) + '">' +
              '<i class="bx ' + (item.activo ? 'bx-block' : 'bx-check-circle') + '" aria-hidden="true"></i> ' + (item.activo ? 'Inactivar' : 'Activar') + '</button>';
        let eliminar = '';
        if (catalogosPuedeEliminar) {
          const botonEliminar = '<button type="button" class="ser-btn ser-btn-danger-ghost ser-btn-xs js-catalogo-eliminar" ' +
            'data-id="' + escaparHtml(id) + '" title="' + escaparHtml(tituloEliminar) + '" aria-label="' + escaparHtml(tituloEliminar) + '" ' +
            (deshabilitarEliminar ? 'disabled ' : '') + '>' +
            '<i class="bx bx-trash" aria-hidden="true"></i> Eliminar</button>';
          eliminar = deshabilitarEliminar
            ? '<span class="ser-catalogo-eliminar-wrap" title="' + escaparHtml(tituloEliminar) + '">' + botonEliminar + '</span>'
            : botonEliminar;
        }
        const codigoCelda = editando
          ? '<input type="text" class="form-control form-control-sm ser-input ser-catalogo-edit-input ser-catalogo-edit-codigo" ' +
              'data-campo="codigo" maxlength="' + cfg.maxCodigo + '" value="' + escaparHtml(item.codigo) + '" ' +
              'aria-label="Editar código de ' + escaparHtml(item.codigo) + '">'
          : '<span class="ser-catalogo-codigo">' + escaparHtml(item.codigo) + '</span>';
        const nombreCelda = editando
          ? '<input type="text" class="form-control form-control-sm ser-input ser-catalogo-edit-input ser-catalogo-edit-nombre" ' +
              'data-campo="nombre" maxlength="' + cfg.maxNombre + '" value="' + escaparHtml(item.nombre) + '" ' +
              'aria-label="Editar nombre de ' + escaparHtml(item.codigo) + '">'
          : '<span class="ser-catalogo-nombre">' + escaparHtml(item.nombre) + '</span>';
        return '<tr class="ser-catalogo-row' + (item.activo ? '' : ' is-inactivo') + (editando ? ' is-editing' : '') + '" data-id="' + escaparHtml(id) + '">' +
          '<td class="ser-catalogo-col-codigo">' + codigoCelda + '</td>' +
          '<td class="ser-catalogo-col-nombre">' + nombreCelda + '</td>' +
          '<td><span class="ser-catalogo-badge ' + (item.activo ? 'is-activo' : 'is-inactivo') + '">' +
            (item.activo ? 'Activo' : 'Inactivo') + '</span></td>' +
          '<td class="num ser-catalogo-col-mediciones">' + total + '</td>' +
          '<td class="ser-catalogo-col-acciones"><div class="ser-catalogo-acciones">' + acciones + eliminar + '</div></td>' +
        '</tr>';
      }).join('');
    }

    async function cargarCatalogo(tipo) {
      estadoCatalogos.cargando = true;
      renderCatalogoLista();
      try {
        const data = await peticionCatalogoJson(urlCatalogoBase(tipo), { method: 'GET' });
        estadoCatalogos.items = Array.isArray(data.items)
          ? data.items.map(normalizarItemCatalogo)
          : [];
      } catch (error) {
        estadoCatalogos.items = [];
        mostrarMensajeCatalogos(error.message || 'No se pudo cargar el catálogo.', 'error');
      } finally {
        estadoCatalogos.cargando = false;
        renderCatalogoLista();
      }
    }

    function sincronizarSelectCatalogo(tipo, opciones) {
      opciones = opciones || {};
      const cfg = CONFIG_CATALOGO_GESTION[tipo];
      if (!cfg) return;
      const select = document.getElementById(estadoCatalogos.selectId || cfg.selectId);
      if (!select) return;
      let valor = opciones.seleccionarId != null
        ? String(opciones.seleccionarId)
        : String(select.value || '');
      let limpiar = false;
      if (opciones.limpiarSiId != null && String(opciones.limpiarSiId) === valor) {
        valor = '';
        limpiar = true;
      }
      const valorInicialEdicion = String(valoresInicialesCatalogo[tipo] || '');
      select.innerHTML = '';
      select.add(new Option('-- Seleccione --', ''));
      (estadoCatalogos.items || []).forEach(function (item) {
        const id = String(item.id);
        const esActual = id === valor;
        const conservarInactivoEdicion = modo === 'editar' && id === valorInicialEdicion;
        if (!item.activo && !esActual && !conservarInactivoEdicion) return;
        const texto = etiquetaOpcionCatalogo(tipo, item) + (!item.activo ? ' (inactivo)' : '');
        const option = new Option(texto, id, false, esActual);
        if (tipo === 'enfermedad') option.dataset.codigo = item.codigo || '';
        select.add(option);
      });
      const existe = Array.from(select.options).some(function (option) {
        return option.value === valor;
      });
      select.value = existe ? valor : '';
      select.dispatchEvent(new Event('change', { bubbles: true }));
      if (existe) limpiarErrorCampo(select.name);
      if (limpiar) {
        const aviso = 'La opción seleccionada fue ' + (opciones.motivo || 'inactivada o eliminada') +
          '. Selecciona otra opción.';
        const cont = form.querySelector('[data-error-for="' + select.name + '"]');
        if (cont) cont.textContent = aviso;
        toast('warning', aviso);
      }
    }

    async function crearCatalogoDesdeModal() {
      if (estadoCatalogos.guardando) return;
      const tipo = estadoCatalogos.tipo;
      const cfg = CONFIG_CATALOGO_GESTION[tipo];
      if (!cfg) return;
      const codigo = String(catalogosNuevoCodigo ? catalogosNuevoCodigo.value : '').trim();
      const nombre = String(catalogosNuevoNombre ? catalogosNuevoNombre.value : '').trim();
      if (!codigo) {
        mostrarMensajeCatalogos('Completa el código del nuevo registro.', 'error');
        if (catalogosNuevoCodigo) catalogosNuevoCodigo.focus();
        return;
      }
      if (!nombre) {
        mostrarMensajeCatalogos('Completa el nombre del nuevo registro.', 'error');
        if (catalogosNuevoNombre) catalogosNuevoNombre.focus();
        return;
      }
      if (codigo.length > cfg.maxCodigo) {
        mostrarMensajeCatalogos('El código no puede superar ' + cfg.maxCodigo + ' caracteres.', 'error');
        return;
      }
      if (nombre.length > cfg.maxNombre) {
        mostrarMensajeCatalogos('El nombre no puede superar ' + cfg.maxNombre + ' caracteres.', 'error');
        return;
      }
      estadoCatalogos.guardando = true;
      if (catalogosNuevoBtn) catalogosNuevoBtn.disabled = true;
      limpiarMensajeCatalogos();
      try {
        const data = await peticionCatalogoJson(urlCatalogoBase(tipo), {
          method: 'POST',
          body: JSON.stringify({ codigo: codigo, nombre: nombre })
        });
        if (catalogosNuevoCodigo) catalogosNuevoCodigo.value = '';
        if (catalogosNuevoNombre) catalogosNuevoNombre.value = '';
        estadoCatalogos.editando = null;
        await cargarCatalogo(tipo);
        const nuevoId = data.data && data.data.id != null ? data.data.id : null;
        sincronizarSelectCatalogo(tipo, { seleccionarId: nuevoId });
        mostrarMensajeCatalogos('“' + nombre + '” se agregó correctamente y quedó disponible en el formulario.', 'ok');
        toast('success', cfg.etiqueta + ' agregada y seleccionada');
      } catch (error) {
        mostrarMensajeCatalogos(error.message || 'No se pudo agregar el registro.', 'error');
      } finally {
        estadoCatalogos.guardando = false;
        if (catalogosNuevoBtn) catalogosNuevoBtn.disabled = false;
      }
    }

    async function guardarEdicionCatalogo(id) {
      if (estadoCatalogos.guardando) return;
      const fila = catalogosListado
        ? catalogosListado.querySelector('tr[data-id="' + String(id) + '"]')
        : null;
      if (!fila) return;
      const inputCodigo = fila.querySelector('.ser-catalogo-edit-codigo');
      const inputNombre = fila.querySelector('.ser-catalogo-edit-nombre');
      const codigo = inputCodigo ? String(inputCodigo.value || '').trim() : '';
      const nombre = inputNombre ? String(inputNombre.value || '').trim() : '';
      const cfg = CONFIG_CATALOGO_GESTION[estadoCatalogos.tipo] || CONFIG_CATALOGO_GESTION.enfermedad;
      if (!codigo) {
        mostrarMensajeCatalogos('El código es obligatorio.', 'error');
        if (inputCodigo) inputCodigo.focus();
        return;
      }
      if (!nombre) {
        mostrarMensajeCatalogos('El nombre es obligatorio.', 'error');
        if (inputNombre) inputNombre.focus();
        return;
      }
      if (codigo.length > cfg.maxCodigo) {
        mostrarMensajeCatalogos('El código no puede superar ' + cfg.maxCodigo + ' caracteres.', 'error');
        return;
      }
      if (nombre.length > cfg.maxNombre) {
        mostrarMensajeCatalogos('El nombre no puede superar ' + cfg.maxNombre + ' caracteres.', 'error');
        return;
      }
      estadoCatalogos.guardando = true;
      limpiarMensajeCatalogos();
      try {
        await peticionCatalogoJson(urlCatalogoBase(estadoCatalogos.tipo) + '/' + encodeURIComponent(String(id)), {
          method: 'PATCH',
          body: JSON.stringify({ codigo: codigo, nombre: nombre })
        });
        estadoCatalogos.editando = null;
        await cargarCatalogo(estadoCatalogos.tipo);
        sincronizarSelectCatalogo(estadoCatalogos.tipo, {});
        mostrarMensajeCatalogos('Registro actualizado correctamente en el catálogo y en los selectores.', 'ok');
      } catch (error) {
        mostrarMensajeCatalogos(error.message || 'No se pudo actualizar el registro.', 'error');
      } finally {
        estadoCatalogos.guardando = false;
      }
    }

    async function cambiarEstadoCatalogo(id, activoActual) {
      if (estadoCatalogos.guardando) return;
      estadoCatalogos.guardando = true;
      limpiarMensajeCatalogos();
      try {
        const data = await peticionCatalogoJson(
          urlCatalogoBase(estadoCatalogos.tipo) + '/' + encodeURIComponent(String(id)),
          {
            method: 'PATCH',
            body: JSON.stringify({ activo: !activoActual })
          }
        );
        await cargarCatalogo(estadoCatalogos.tipo);
        const seInactivo = activoActual === true;
        sincronizarSelectCatalogo(estadoCatalogos.tipo, seInactivo
          ? { limpiarSiId: String(id), motivo: 'inactivada' }
          : {});
        const activo = data.data ? Boolean(data.data.activo) : !activoActual;
        mostrarMensajeCatalogos(
          activo
            ? 'Registro activado correctamente y disponible en el selector.'
            : 'Registro inactivado; se conserva en el historial y se actualizaron los selectores.',
          'ok'
        );
      } catch (error) {
        mostrarMensajeCatalogos(error.message || 'No se pudo cambiar el estado.', 'error');
      } finally {
        estadoCatalogos.guardando = false;
      }
    }

    function confirmarEliminacionCatalogo(item, cfg) {
      const texto = '¿Eliminar ' + cfg.etiqueta.toLowerCase() + ' ' + item.codigo + ' · ' + item.nombre +
        '? Esta acción no se puede deshacer.';
      if (typeof Swal === 'undefined') {
        return Promise.resolve(window.confirm(texto));
      }
      return Swal.fire({
        icon: 'warning',
        title: 'Eliminar ' + cfg.etiqueta.toLowerCase(),
        html: '<div style="text-align:left;font-size:.88rem;line-height:1.45">' +
          '¿Eliminar <strong>' + escaparHtml(item.codigo) + ' · ' + escaparHtml(item.nombre) + '</strong>? ' +
          'Esta acción no se puede deshacer.</div>',
        showCancelButton: true,
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar',
        confirmButtonColor: '#b02a37',
        didOpen: function () {
          const contenedor = document.querySelector('.swal2-container');
          if (contenedor) contenedor.style.zIndex = '3000';
        }
      }).then(function (resultado) {
        return Boolean(resultado && resultado.isConfirmed);
      });
    }

    async function eliminarCatalogo(id) {
      if (estadoCatalogos.guardando) return;
      const item = (estadoCatalogos.items || []).find(function (actual) {
        return String(actual.id) === String(id);
      });
      if (!item) return;
      const cfg = CONFIG_CATALOGO_GESTION[estadoCatalogos.tipo] || CONFIG_CATALOGO_GESTION.enfermedad;
      if (!catalogosPuedeEliminar) {
        mostrarMensajeCatalogos('Solo Superadmin puede eliminar registros del catálogo.', 'error');
        return;
      }
      const total = Math.max(0, Number(item.total_mediciones || 0));
      if (total > 0) {
        mostrarMensajeCatalogos(
          'No se puede eliminar porque tiene ' + total + ' mediciones asociadas; usa Inactivar.',
          'error'
        );
        return;
      }
      const confirmado = await confirmarEliminacionCatalogo(item, cfg);
      if (!confirmado) return;
      estadoCatalogos.guardando = true;
      limpiarMensajeCatalogos();
      try {
        await peticionCatalogoJson(
          urlCatalogoBase(estadoCatalogos.tipo) + '/' + encodeURIComponent(String(id)),
          { method: 'DELETE' }
        );
        estadoCatalogos.editando = null;
        await cargarCatalogo(estadoCatalogos.tipo);
        sincronizarSelectCatalogo(estadoCatalogos.tipo, {
          limpiarSiId: String(id),
          motivo: 'eliminada'
        });
        mostrarMensajeCatalogos('Registro eliminado correctamente del catálogo.', 'ok');
      } catch (error) {
        if (error.status === 409) {
          await cargarCatalogo(estadoCatalogos.tipo);
        }
        mostrarMensajeCatalogos(error.message || 'No se pudo eliminar el registro.', 'error');
      } finally {
        estadoCatalogos.guardando = false;
      }
    }

    function enfocarEdicionCatalogo() {
      if (!catalogosListado) return;
      const input = catalogosListado.querySelector('.ser-catalogo-edit-input');
      if (input) {
        input.focus();
        try { input.select(); } catch (error) { /* sin selección */ }
      }
    }

    function abrirModalCatalogos(tipo, boton) {
      const cfg = CONFIG_CATALOGO_GESTION[tipo];
      if (!cfg) return;
      estadoCatalogos.tipo = tipo;
      estadoCatalogos.selectId = (boton && boton.dataset.selectDestino) || cfg.selectId;
      estadoCatalogos.opener = boton || document.activeElement;
      estadoCatalogos.editando = null;
      estadoCatalogos.abierto = true;
      estadoCatalogos.items = [];
      limpiarMensajeCatalogos();
      if (catalogosTitulo) catalogosTitulo.textContent = cfg.titulo;
      if (catalogosNuevoLabel) catalogosNuevoLabel.textContent = 'Agregar ' + cfg.singular;
      if (catalogosNuevoCodigo) {
        catalogosNuevoCodigo.maxLength = cfg.maxCodigo;
        catalogosNuevoCodigo.placeholder = cfg.placeholderCodigo;
        catalogosNuevoCodigo.value = '';
      }
      if (catalogosNuevoNombre) {
        catalogosNuevoNombre.maxLength = cfg.maxNombre;
        catalogosNuevoNombre.placeholder = cfg.placeholderNombre;
        catalogosNuevoNombre.value = '';
      }
      modalCatalogos.hidden = false;
      document.body.classList.add('ser-catalogos-abierto');
      const dialogo = modalCatalogos.querySelector('.ser-catalogos-dialog');
      if (dialogo) {
        try { dialogo.focus({ preventScroll: true }); } catch (error) { dialogo.focus(); }
      }
      renderCatalogoLista();
      cargarCatalogo(tipo);
    }

    function cerrarModalCatalogos() {
      if (!estadoCatalogos.abierto) return;
      estadoCatalogos.abierto = false;
      estadoCatalogos.editando = null;
      estadoCatalogos.guardando = false;
      modalCatalogos.hidden = true;
      document.body.classList.remove('ser-catalogos-abierto');
      limpiarMensajeCatalogos();
      const opener = estadoCatalogos.opener;
      estadoCatalogos.opener = null;
      if (opener && typeof opener.focus === 'function' && document.body.contains(opener)) {
        try { opener.focus({ preventScroll: true }); } catch (error) { opener.focus(); }
      }
    }

    function enfocablesCatalogos() {
      return Array.from(modalCatalogos.querySelectorAll('button,input,select,textarea,[tabindex]:not([tabindex="-1"])'))
        .filter(function (el) {
          return !el.disabled && !el.hidden && el.offsetParent !== null;
        });
    }

    document.addEventListener('click', function (evento) {
      const boton = evento.target.closest ? evento.target.closest('.js-ser-catalogo-gestion') : null;
      if (!boton) return;
      evento.preventDefault();
      evento.stopPropagation();
      abrirModalCatalogos(boton.dataset.tipoCatalogo || '', boton);
    }, true);

    modalCatalogos.addEventListener('click', function (evento) {
      evento.stopPropagation();
      if (evento.target === modalCatalogos) {
        cerrarModalCatalogos();
        return;
      }
      const cerrarBtn = evento.target.closest('.js-catalogos-cerrar');
      if (cerrarBtn) {
        cerrarModalCatalogos();
        return;
      }
      const editarBtn = evento.target.closest('.js-catalogo-editar');
      if (editarBtn) {
        estadoCatalogos.editando = String(editarBtn.dataset.id || '');
        limpiarMensajeCatalogos();
        renderCatalogoLista();
        enfocarEdicionCatalogo();
        return;
      }
      const guardarBtn = evento.target.closest('.js-catalogo-guardar-edicion');
      if (guardarBtn) {
        guardarEdicionCatalogo(guardarBtn.dataset.id);
        return;
      }
      const cancelarBtn = evento.target.closest('.js-catalogo-cancelar-edicion');
      if (cancelarBtn) {
        estadoCatalogos.editando = null;
        limpiarMensajeCatalogos();
        renderCatalogoLista();
        return;
      }
      const estadoBtn = evento.target.closest('.js-catalogo-estado');
      if (estadoBtn) {
        cambiarEstadoCatalogo(estadoBtn.dataset.id, estadoBtn.dataset.activo === '1');
        return;
      }
      const eliminarBtn = evento.target.closest('.js-catalogo-eliminar');
      if (eliminarBtn && !eliminarBtn.disabled) {
        eliminarCatalogo(eliminarBtn.dataset.id);
      }
    });

    modalCatalogos.addEventListener('keydown', function (evento) {
      evento.stopPropagation();
      const inputEdit = evento.target.closest ? evento.target.closest('.ser-catalogo-edit-input') : null;
      if (inputEdit && evento.key === 'Enter') {
        evento.preventDefault();
        const fila = inputEdit.closest('tr.ser-catalogo-row');
        if (fila) guardarEdicionCatalogo(fila.dataset.id);
        return;
      }
      if (evento.key === 'Escape') {
        evento.preventDefault();
        if (estadoCatalogos.editando != null) {
          estadoCatalogos.editando = null;
          renderCatalogoLista();
        } else {
          cerrarModalCatalogos();
        }
        return;
      }
      if (evento.key === 'Tab') {
        const lista = enfocablesCatalogos();
        if (!lista.length) return;
        const primero = lista[0];
        const ultimo = lista[lista.length - 1];
        if (evento.shiftKey && document.activeElement === primero) {
          evento.preventDefault();
          ultimo.focus();
        } else if (!evento.shiftKey && document.activeElement === ultimo) {
          evento.preventDefault();
          primero.focus();
        }
      }
    });

    if (catalogosNuevoForm) {
      catalogosNuevoForm.addEventListener('submit', function (evento) {
        evento.preventDefault();
        evento.stopPropagation();
        crearCatalogoDesdeModal();
      });
    }
    [catalogosNuevoCodigo, catalogosNuevoNombre].forEach(function (input) {
      if (!input) return;
      input.addEventListener('input', function () { limpiarMensajeCatalogos(); });
    });
  }

  // Eventos de campos
  fechaInput.setAttribute('max', fechaMax);
  fechaInput.addEventListener('change', function () {
    limpiarErrorCampo('fecha');
    actualizarSugerenciaSemana(true);
  });
  codigoInput.addEventListener('input', function () {
    limpiarErrorCampo('codigo_historia');
    programarVerificacionDuplicado();
    actualizarCoincidenciasHistorico();
  });
  granjaInput.addEventListener('change', function () { limpiarErrorCampo('granja_sede'); });
  loteSelect.addEventListener('change', function () {
    limpiarErrorCampo('id_lote');
    actualizarSugerenciaSemanaLote();
    cargarHistoricoLote();
    programarVerificacionDuplicado();
    actualizarCoincidenciasHistorico();
  });
  semanaInput.addEventListener('input', function () {
    semanaAuto = false;
    limpiarErrorCampo('semana');
    programarVerificacionDuplicado();
    actualizarCoincidenciasHistorico();
  });
  [enfermedadSelect, laboratorioSelect, kitSelect].forEach(function (select) {
    select.addEventListener('change', function () {
      limpiarErrorCampo(select.name);
    });
  });
  if (enfermedadSelect) {
    enfermedadSelect.addEventListener('change', function () {
      programarVerificacionDuplicado();
      actualizarCoincidenciasHistorico();
    });
  }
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
  pdfInput.addEventListener('change', function () {
    limpiarErrorCampo('pdf');
    extraerPdfSeleccionado();
  });

  if (pdfEliminarBtn) {
    let eliminandoPdf = false;
    const ejecutarEliminacionPdf = async function () {
      if (eliminandoPdf) return;
      const url = pdfEliminarBtn.dataset.url || '';
      if (!url) return;
      eliminandoPdf = true;
      pdfEliminarBtn.disabled = true;
      try {
        const respuesta = await fetch(url, {
          method: 'DELETE',
          credentials: 'same-origin',
          headers: {
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': 'application/json'
          }
        });
        let data = {};
        try { data = await respuesta.json(); } catch (e) { data = {}; }
        if (!respuesta.ok || data.status !== 'ok') {
          throw new Error(data.msg || 'No se pudo eliminar el PDF adjunto.');
        }
        ocultarPdfActual();
        if (pdfInput) pdfInput.value = '';
        limpiarErrorCampo('pdf');
        toast('success', data.msg || 'PDF adjunto eliminado correctamente.');
      } catch (error) {
        if (typeof Swal !== 'undefined') {
          Swal.fire({
            icon: 'error',
            title: 'No se pudo eliminar el PDF',
            text: error && error.message ? error.message : 'Intenta de nuevo.',
            confirmButtonColor: '#8a5a00'
          });
        }
      } finally {
        eliminandoPdf = false;
        pdfEliminarBtn.disabled = false;
      }
    };
    pdfEliminarBtn.addEventListener('click', function () {
      if (typeof Swal !== 'undefined') {
        Swal.fire({
          icon: 'warning',
          title: 'Eliminar PDF adjunto',
          text: '¿Eliminar el PDF adjunto de esta medición? Esta acción no se puede deshacer.',
          showCancelButton: true,
          confirmButtonText: 'Sí, eliminar',
          cancelButtonText: 'Cancelar',
          confirmButtonColor: '#b02a37'
        }).then(function (resultado) {
          if (resultado && resultado.isConfirmed) ejecutarEliminacionPdf();
        });
      } else if (window.confirm('¿Eliminar el PDF adjunto de esta medición?')) {
        ejecutarEliminacionPdf();
      }
    });
  }

  // Envío
  form.addEventListener('submit', async function (evento) {
    evento.preventDefault();
    if (enviando) return;

    const estadoDuplicadoAhora = await consultarDuplicado();
    if (estadoDuplicadoAhora && estadoDuplicadoAhora.bloqueante) {
      renderizarAvisoDuplicado();
      toast('warning', 'Corrige el duplicado antes de guardar.');
      return;
    }

    const errores = validarFormulario();
    if (Object.keys(errores).length > 0) {
      mostrarErrores(errores);
      toast('warning', 'Revisa los campos marcados.');
      return;
    }
    limpiarTodosLosErrores();

    const botones = btnGuardar ? [btnGuardar] : [];
    const contenidoOriginal = new Map();
    botones.forEach(function (btn) { contenidoOriginal.set(btn, btn.innerHTML); });
    enviando = true;
    if (btnGuardar) {
      btnGuardar.disabled = true;
      btnGuardar.innerHTML = '<span class="ser-spinner" aria-hidden="true"></span> Guardando…';
    }

    try {
      const datos = new FormData(form);
      const url = (modo === 'editar' && urlEditar) ? urlEditar : urlCrear;
      const respuesta = await fetch(url, {
        method: 'POST',
        body: datos,
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      let data = {};
      try { data = await respuesta.json(); } catch (e) { data = {}; }

      if (!respuesta.ok || data.status !== 'ok') {
        if (respuesta.status === 409) {
          const existente = data.existente || null;
          const mensaje = data.msg || 'Ya existe una medición activa con esos datos.';
          establecerEstadoDuplicado({
            duplicado: true,
            permitido_por_historico: false,
            mensaje: mensaje,
            existente: existente
          });
          mostrarDuplicado(mensaje, existente || {});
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

      let destino = urlListado;
      try {
        window.sessionStorage.setItem(TOAST_GUARDADO_KEY, '1');
      } catch (errorStorage) {
        destino += (destino.indexOf('?') >= 0 ? '&' : '?') + 'guardado=1';
      }
      window.location.assign(destino);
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
        if (contenidoOriginal.has(btn)) btn.innerHTML = contenidoOriginal.get(btn);
      });
      aplicarBloqueoBotonesDuplicado();
    }
  });

  // Estado inicial
  actualizarTotalSueros();
  actualizarContadorObservaciones();
  actualizarSugerenciaSemanaLote();
  cargarHistoricoLote();
  programarVerificacionDuplicado();
})();
