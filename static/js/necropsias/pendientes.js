/* Indicador y sincronización de los registros guardados sin conexión. */
(function () {
  if (!window.NecOffline) return;

  function crearBoton() {
    const contenedor = document.querySelector('.nec-cards-top-der');
    if (!contenedor) return null;
    let boton = document.getElementById('btnPendientes');
    if (boton) return boton;
    boton = document.createElement('button');
    boton.type = 'button';
    boton.id = 'btnPendientes';
    boton.className = 'nec-btn nec-btn-ghost nec-btn-sm';
    boton.style.display = 'none';
    boton.innerHTML = "<i class='bx bx-cloud-upload'></i> <span>Pendientes</span>";
    boton.addEventListener('click', abrirModal);
    contenedor.insertBefore(boton, contenedor.firstChild);
    return boton;
  }

  async function refrescar() {
    const boton = crearBoton();
    if (!boton) return;
    let total = 0;
    try { total = await NecOffline.contar(); } catch (e) { total = 0; }
    boton.style.display = total ? '' : 'none';
    const texto = boton.querySelector('span');
    if (texto) texto.textContent = 'Pendientes (' + total + ')';
  }

  function escapar(t) {
    return String(t == null ? '' : t)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  async function abrirModal() {
    const lista = await NecOffline.pendientes();
    if (!lista.length) {
      await refrescar();
      return;
    }

    const filas = lista.map(function (i) {
      const estado = i.estado === 'error'
        ? '<span style="color:#b02a37;font-weight:700">Error</span>'
        : '<span style="color:#8a5a00;font-weight:700">Pendiente</span>';
      return '<tr><td>' + escapar(i.datos.lote) + '</td><td>' +
        escapar(i.datos.fecha) + '</td><td>' + estado + '</td></tr>';
    }).join('');

    const res = await Swal.fire({
      title: 'Registros sin enviar',
      html:
        '<div style="max-height:300px;overflow:auto;text-align:left">' +
        '<table style="width:100%;border-collapse:collapse;font-size:.82rem">' +
        '<thead><tr style="background:#f7f3e8">' +
        '<th style="padding:6px;text-align:left">Lote</th>' +
        '<th style="padding:6px;text-align:left">Fecha</th>' +
        '<th style="padding:6px;text-align:left">Estado</th>' +
        '</tr></thead><tbody>' + filas + '</tbody></table>' +
        '<p style="margin:10px 0 0;font-size:.78rem;color:#5c646d">' +
        'Se envían solos al recuperar la conexión. También puedes respaldarlos.</p></div>',
      width: 520,
      showDenyButton: true,
      showCancelButton: true,
      confirmButtonText: 'Sincronizar ahora',
      denyButtonText: 'Exportar respaldo',
      cancelButtonText: 'Cerrar',
      confirmButtonColor: '#8a5a00',
      denyButtonColor: '#495057'
    });

    if (res.isConfirmed) {
      const r = await NecOffline.sincronizar();
      await refrescar();
      Swal.fire({
        icon: r.fallidos ? 'warning' : 'success',
        title: r.subidos ? 'Enviados: ' + r.subidos : 'Nada enviado',
        text: r.pendientes
          ? 'Quedan ' + r.pendientes + ' pendientes. Revisa la conexión.'
          : 'Todos los registros quedaron en el servidor.',
        confirmButtonColor: '#8a5a00'
      });
    } else if (res.isDenied) {
      await NecOffline.exportar();
    }
  }

  async function arrancar() {
    crearBoton();
    await refrescar();
    if (!navigator.onLine) return;
    try {
      await NecOffline.guardarCatalogos();
      const r = await NecOffline.sincronizar();
      await refrescar();
      if (r.subidos) {
        Swal.fire({
          toast: true, position: 'top-end', icon: 'success',
          title: r.subidos + ' registro(s) sincronizado(s)',
          showConfirmButton: false, timer: 2500
        });
      }
    } catch (e) {
      // silencioso: se reintenta en la próxima visita
    }
  }

  window.addEventListener('online', arrancar);
  window.addEventListener('offline', refrescar);
  window.addEventListener('load', arrancar);
})();
