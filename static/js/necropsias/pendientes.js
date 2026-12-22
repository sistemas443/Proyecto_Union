/* Indicador y sincronización de los registros guardados sin conexión. */
(function () {
  let iniciado = false;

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

  /* Muestra las necropsias pendientes como tarjetas dentro del listado. */
  async function pintarPendientes() {
    const zona = document.querySelector('.nec-cards');
    if (!zona) return;

    let contenedor = document.getElementById('necPendientes');
    let lista = [];
    try { lista = await NecOffline.pendientes(); } catch (e) { lista = []; }

    if (!lista.length) {
      if (contenedor) contenedor.remove();
      return;
    }

    if (!contenedor) {
      contenedor = document.createElement('div');
      contenedor.id = 'necPendientes';
      contenedor.style.cssText = 'grid-column:1/-1;display:flex;flex-direction:column;gap:8px;margin-bottom:4px';
      zona.parentNode.insertBefore(contenedor, zona);
    }

    contenedor.innerHTML = '';
    const aviso = document.createElement('div');
    aviso.style.cssText = 'background:#fff8e1;border:1px solid #ffe9a8;border-radius:8px;' +
      'padding:8px 12px;font-size:.78rem;color:#8a5d00;font-weight:600';
    aviso.textContent = 'Necropsias guardadas en esta tablet, pendientes de enviar: ' + lista.length;
    contenedor.appendChild(aviso);

    lista.forEach(function (i) {
      const f = i.datos.fecha || '';
      const partes = String(f).slice(0, 10).split('-');
      const fecha = partes.length === 3 ? partes[2] + '/' + partes[1] + '/' + partes[0] : f;
      const tarjeta = document.createElement('div');
      tarjeta.style.cssText = 'background:#fff;border:1px solid #f0e0bb;border-left:4px solid #ce951a;' +
        'border-radius:8px;padding:10px 12px;display:flex;align-items:center;gap:10px;flex-wrap:wrap';
      tarjeta.innerHTML =
        '<span style="font-weight:700">' + escapar(i.datos.lote) + '</span>' +
        '<span style="color:#5c646d;font-size:.82rem">' + escapar(fecha) + '</span>' +
        '<span style="margin-left:auto;background:#fdf7e6;color:#8a5a00;border:1px solid #f0e0bb;' +
        'border-radius:999px;padding:2px 9px;font-size:.7rem;font-weight:700">Sin enviar</span>';
      contenedor.appendChild(tarjeta);
    });
  }

  async function refrescarTodo() {
    await refrescar();
    await pintarPendientes();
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
      await refrescarTodo();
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
    await refrescarTodo();
    if (!navigator.onLine) return;
    try {
      await NecOffline.guardarCatalogos();
      const r = await NecOffline.sincronizar();
      await refrescarTodo();
      if (r && r.subidos) {
        Swal.fire({
          toast: true, position: 'top-end', icon: 'success',
          title: r.subidos + ' registro(s) sincronizado(s)',
          showConfirmButton: false, timer: 2500
        });
      }
    } catch (e) {
      // silencioso: se reintenta en la próxima visita o al volver la conexión
    }
  }

  function revisarParametroPendientes() {
    // Llegada desde el asistente: abre la lista de pendientes.
    const params = new URLSearchParams(location.search);
    if (params.get('pendientes') === '1') {
      setTimeout(function () { abrirModal(); }, 600);
      history.replaceState(null, '', location.pathname);
    }
  }

  function iniciar() {
    if (iniciado) return;
    if (!window.NecOffline) {
      window.addEventListener('load', iniciar, { once: true });
      return;
    }
    iniciado = true;
    window.addEventListener('online', arrancar);
    window.addEventListener('offline', refrescarTodo);
    window.addEventListener('necropsias:offline-cambio', function () { refrescarTodo(); });
    const listo = function () { arrancar().then(revisarParametroPendientes); };
    if (document.readyState === 'complete') listo();
    else window.addEventListener('load', listo, { once: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
