/* Indicador y sincronizacion de evaluaciones digestivas guardadas offline. */
(function () {
  if (!window.DigestivoOffline) return;

  const BASE = '/proceso-seguimiento-lotes/evaluacion-sistema-digestivo';
  const cfg = window.DG_CONFIG || {};
  const SEMANA = Number(cfg.semana || 6);

  function crearBoton() {
    let boton = document.getElementById('dgPendientes');
    if (boton) return boton;
    const contenedor = document.querySelector('.dg-page-actions') ||
                       document.querySelector('.dg-panel-head') ||
                       document.querySelector('.dg-page');
    if (!contenedor) return null;
    boton = document.createElement('button');
    boton.type = 'button';
    boton.id = 'dgPendientes';
    boton.className = 'btn btn-sm btn-outline-secondary dg-pendientes-btn';
    boton.style.display = 'none';
    boton.innerHTML = '<i class="fas fa-cloud-upload-alt me-1"></i> Pendientes';
    boton.addEventListener('click', abrirModal);
    contenedor.insertBefore(boton, contenedor.firstChild);
    return boton;
  }

  async function refrescar() {
    const boton = crearBoton();
    if (!boton) return;
    let total = 0;
    try { total = await DigestivoOffline.contar(); } catch (e) { total = 0; }
    boton.style.display = total ? '' : 'none';
    boton.innerHTML = '<i class="fas fa-cloud-upload-alt me-1"></i> Pendientes (' + total + ')';
  }

  function escapar(texto) {
    return String(texto == null ? '' : texto)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  async function pintarPendientes() {
    let zona = document.getElementById('dgPendientesLista');
    const ancla = document.querySelector('.dg-panel') ||
                  document.querySelector('.dg-card') ||
                  document.querySelector('.dg-page');
    if (!ancla) return;
    let lista = [];
    try { lista = await DigestivoOffline.pendientes(); } catch (e) { lista = []; }
    if (!lista.length) {
      if (zona) zona.remove();
      return;
    }
    if (!zona) {
      zona = document.createElement('div');
      zona.id = 'dgPendientesLista';
      zona.className = 'dg-pendientes-lista';
      ancla.parentNode.insertBefore(zona, ancla);
    }
    zona.innerHTML =
      '<div class="dg-pendientes-aviso">' +
      'Evaluaciones guardadas en este dispositivo, pendientes de enviar: ' +
      lista.length + '</div>' +
      lista.map(function (item) {
        const estado = item.estado === 'conflicto' ? 'Conflicto' :
                       item.estado === 'error' ? 'Error' : 'Pendiente de sincronizar';
        const clase = item.estado === 'conflicto' ? 'is-conflicto' :
                      item.estado === 'error' ? 'is-error' : 'is-pendiente';
        const lote = (item.datos && (item.datos.lote || item.datos.id_lote)) || '—';
        return '<div class="dg-pendiente-card">' +
          '<strong>Lote ' + escapar(lote) + '</strong>' +
          '<span>Semana ' + escapar(item.semana) + '</span>' +
          '<span>' + escapar(item.datos && item.datos.fecha || '') + '</span>' +
          '<span class="dg-pendiente-estado ' + clase + '">' + estado + '</span>' +
          '</div>';
      }).join('');
  }

  async function refrescarTodo() {
    await refrescar();
    await pintarPendientes();
  }

  async function abrirModal() {
    const lista = await DigestivoOffline.pendientes();
    if (!lista.length) {
      await refrescar();
      return;
    }
    const filas = lista.map(function (item) {
      const datos = item.datos || {};
      const estado = item.estado === 'conflicto'
        ? '<span style="color:#b02a37;font-weight:700">Conflicto</span>'
        : item.estado === 'error'
          ? '<span style="color:#b02a37;font-weight:700">Error</span>'
          : '<span style="color:#8a5a00;font-weight:700">Pendiente</span>';
      return '<tr><td>' + escapar(datos.lote || datos.id_lote || '-') +
             '</td><td>Semana ' + escapar(item.semana) + '</td><td>' +
             escapar(datos.fecha || '') + '</td><td>' +
             estado + '</td></tr>';
    }).join('');

    const res = await Swal.fire({
      title: 'Evaluaciones sin enviar',
      html: '<div style="max-height:300px;overflow:auto;text-align:left">' +
        '<table style="width:100%;border-collapse:collapse;font-size:.82rem">' +
        '<thead><tr style="background:#eef1f5">' +
        '<th style="padding:6px;text-align:left">Lote</th>' +
        '<th style="padding:6px;text-align:left">Semana</th>' +
        '<th style="padding:6px;text-align:left">Fecha</th>' +
        '<th style="padding:6px;text-align:left">Estado</th>' +
        '</tr></thead><tbody>' + filas + '</tbody></table>' +
        '<p style="margin:10px 0 0;font-size:.78rem;color:#5c646d">' +
        'Se envían solos al recuperar la conexión. También puedes respaldarlos.</p></div>',
      width: 560,
      showDenyButton: true,
      showCancelButton: true,
      confirmButtonText: 'Sincronizar ahora',
      denyButtonText: 'Exportar respaldo',
      cancelButtonText: 'Cerrar',
      confirmButtonColor: '#2c3e50',
      denyButtonColor: '#495057',
    });

    if (res.isConfirmed) {
      const r = await DigestivoOffline.sincronizar();
      await refrescarTodo();
      Swal.fire({
        icon: r.fallidos || r.conflictos ? 'warning' : 'success',
        title: r.subidos ? 'Enviadas: ' + r.subidos : 'Nada enviado',
        text: r.pendientes
          ? 'Quedan ' + r.pendientes + ' pendientes. Revisa la conexión o los conflictos.'
          : 'Todos los registros quedaron en el servidor.',
        confirmButtonColor: '#2c3e50',
      }).then(function () {
        if (r.subidos) window.location.reload();
      });
    } else if (res.isDenied) {
      await DigestivoOffline.exportar();
    }
  }

  async function guardarCatalogosSemana(semana) {
    try {
      const [registro, consulta, evaluaciones] = await Promise.all([
        fetch('/api/digestivo/semana-' + semana + '/lotes?modo=registro&incluir_peso=1')
          .then(function (r) { return r.json(); }),
        fetch('/api/digestivo/semana-' + semana + '/lotes?modo=consulta&incluir_peso=1')
          .then(function (r) { return r.json(); }),
        fetch('/api/digestivo/semana-' + semana + '/evaluaciones')
          .then(function (r) { return r.json(); }),
      ]);
      if (registro.status !== 'ok' || consulta.status !== 'ok' ||
          evaluaciones.status !== 'ok') return;
      await DigestivoOffline.guardarCatalogos(semana, {
        lotesRegistro: registro.lotes || [],
        lotesConsulta: consulta.lotes || [],
        evaluaciones: evaluaciones.evaluaciones || [],
      });
    } catch (e) {
      /* sin red: se conserva el cache anterior */
    }
  }

  async function guardarCatalogos() {
    if (!navigator.onLine) return;
    await Promise.all([guardarCatalogosSemana(6), guardarCatalogosSemana(12)]);
  }

  async function arrancar() {
    await refrescarTodo();
    if (!navigator.onLine) return;
    await guardarCatalogos();
    const r = await DigestivoOffline.sincronizar();
    await refrescarTodo();
    if (r.fallidos) {
      window.dispatchEvent(new Event('digestivo:offline'));
    } else {
      window.dispatchEvent(new Event('digestivo:online'));
    }
    if (r.subidos) {
      Swal.fire({
        toast: true, position: 'top-end', icon: 'success',
        title: r.subidos + ' evaluación(es) sincronizada(s)',
        showConfirmButton: false, timer: 2500,
      }).then(function () { window.location.reload(); });
    }
  }

  window.addEventListener('online', arrancar);
  window.addEventListener('offline', refrescarTodo);
  window.addEventListener('load', function () {
    arrancar().then(function () {
      const params = new URLSearchParams(location.search);
      if (params.get('pendientes') === '1') {
        setTimeout(function () { abrirModal(); }, 600);
        history.replaceState(null, '', location.pathname);
      }
    });
  });

  window.DigestivoPendientes = { refrescar: refrescarTodo, sincronizar: arrancar };
})();
