/* Indicador y sincronización de los registros guardados sin conexión.
   La vista de registros pendientes es /necropsias/rescate (enlace en el listado). */
(function () {
  let iniciado = false;

  function escapar(t) {
    return String(t == null ? '' : t)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  async function refrescar() {
    let total = 0;
    try { total = await NecOffline.contar(); } catch (e) { total = 0; }
    const boton = document.getElementById('btnRegistrosPendientes');
    if (!boton) return;
    const texto = boton.querySelector('span');
    if (texto) {
      texto.textContent = total ? 'Pendientes (' + total + ')' : 'Registros pendientes';
    }
    boton.classList.toggle('has-pending', total > 0);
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
    aviso.innerHTML = 'Necropsias guardadas en esta tablet, pendientes de enviar: ' + lista.length +
      ' · <a href="/necropsias/rescate" style="color:#8a5d00;text-decoration:underline">Ver registros pendientes</a>';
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

  async function arrancar() {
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
    if (document.readyState === 'complete') arrancar();
    else window.addEventListener('load', arrancar, { once: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
