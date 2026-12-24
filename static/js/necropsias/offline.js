/* Cola offline del módulo de mortalidad.
   Guarda en el dispositivo lo capturado sin conexión y lo sube al volver la red. */
(function () {
  const DB_NOMBRE = 'necropsias_offline';
  const DB_VERSION = 2;
  const API = '/api/necropsias';

  let promesaDb = null;
  let promesaSync = null;

  function notificarCambio(detalle) {
    try {
      window.dispatchEvent(new CustomEvent('necropsias:offline-cambio', {
        detail: detalle || {}
      }));
    } catch (e) {}
  }

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      const r = (Math.random() * 16) | 0;
      const v = c === 'x' ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }

  function abrir() {
    if (promesaDb) return promesaDb;
    promesaDb = new Promise(function (resolver, rechazar) {
      const solicitud = indexedDB.open(DB_NOMBRE, DB_VERSION);
      solicitud.onupgradeneeded = function () {
        const db = solicitud.result;
        if (!db.objectStoreNames.contains('cola')) {
          db.createObjectStore('cola', { keyPath: 'id_cliente' });
        }
        if (!db.objectStoreNames.contains('catalogos')) {
          db.createObjectStore('catalogos', { keyPath: 'clave' });
        }
        if (!db.objectStoreNames.contains('borradores')) {
          db.createObjectStore('borradores', { keyPath: 'id' });
        }
      };
      solicitud.onsuccess = function () { resolver(solicitud.result); };
      solicitud.onerror = function () { rechazar(solicitud.error); };
    });
    return promesaDb;
  }

  async function transaccion(almacen, modo, accion) {
    const db = await abrir();
    return new Promise(function (resolver, rechazar) {
      const tx = db.transaction(almacen, modo);
      const store = tx.objectStore(almacen);
      let resultado;
      try {
        resultado = accion(store);
      } catch (e) {
        rechazar(e);
        return;
      }
      tx.oncomplete = function () { resolver(resultado); };
      tx.onerror = function () { rechazar(tx.error); };
      tx.onabort = function () { rechazar(tx.error); };
    });
  }

  function pedir(store, metodo, arg) {
    return new Promise(function (resolver, rechazar) {
      const peticion = store[metodo](arg);
      peticion.onsuccess = function () { resolver(peticion.result); };
      peticion.onerror = function () { rechazar(peticion.error); };
    });
  }

  async function encolar(datos, aves) {
    const item = {
      id_cliente: uuid(),
      datos: datos,
      aves: (aves || []).map(function (ave) {
        const copia = Object.assign({}, ave);
        if (!copia.id_cliente) copia.id_cliente = uuid();
        return copia;
      }),
      creado_en: new Date().toISOString(),
      estado: 'pendiente',
      intentos: 0,
      servidor_id: null,
      aves_hechas: 0
    };
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
    notificarCambio({ accion: 'encolar' });
    return item;
  }

  async function guardarItem(item) {
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
  }

  async function pendientes() {
    const lista = await transaccion('cola', 'readonly', function (store) {
      return pedir(store, 'getAll');
    });
    return (lista || []).sort(function (a, b) {
      return (a.creado_en || '').localeCompare(b.creado_en || '');
    });
  }

  async function contar() {
    try { return (await pendientes()).length; } catch (e) { return 0; }
  }

  async function borrar(id) {
    await transaccion('cola', 'readwrite', function (store) { store.delete(id); });
  }

  async function marcarError(id, mensaje) {
    const lista = await pendientes();
    const item = lista.find(function (i) { return i.id_cliente === id; });
    if (!item) return;
    item.estado = 'error';
    item.error = mensaje;
    item.intentos = (item.intentos || 0) + 1;
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
    notificarCambio({ accion: 'error', id_cliente: id });
  }

  async function enviar(item) {
    // Los elementos encolados con versiones anteriores pueden no traer
    // id_cliente en las aves. Se asigna y se guarda antes de enviar para que
    // un reintento sea idempotente y no duplique aves.
    let avesCambiadas = false;
    (item.aves || []).forEach(function (ave) {
      if (!ave.id_cliente) {
        ave.id_cliente = uuid();
        avesCambiadas = true;
      }
    });
    if (avesCambiadas) await guardarItem(item);

    const cuerpo = Object.assign({}, item.datos, {
      id_cliente: item.id_cliente,
      origen: 'offline'
    });
    const r = await fetch(API, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cuerpo)
    });
    let datos = {};
    try { datos = await r.json(); } catch (e) { datos = {}; }
    if (!r.ok || datos.status !== 'ok') {
      throw new Error(datos.msg || 'El servidor rechazó el registro (' + r.status + ')');
    }
    const idNec = datos.data.id;
    item.servidor_id = idNec;
    await guardarItem(item);

    // Aves y hallazgos: se guarda el avance para no duplicar al reintentar.
    for (let i = item.aves_hechas || 0; i < (item.aves || []).length; i++) {
      const ave = item.aves[i];
      const cuerpoAve = Object.assign({}, ave);
      delete cuerpoAve.hallazgos;
      delete cuerpoAve.imagenes;

      const ra = await fetch(API + '/' + idNec + '/aves', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cuerpoAve)
      });
      let da = {};
      try { da = await ra.json(); } catch (e) { da = {}; }
      if (!ra.ok || da.status !== 'ok') {
        throw new Error(da.msg || 'No se pudo guardar un ave');
      }

      const idAve = da.data.id;
      if (ave.hallazgos && ave.hallazgos.length) {
        const rh = await fetch('/api/necropsias/aves/' + idAve + '/hallazgos', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ hallazgos: ave.hallazgos, reemplazar: true })
        });
        let dh = {};
        try { dh = await rh.json(); } catch (e) { dh = {}; }
        if (!rh.ok || dh.status !== 'ok') {
          throw new Error(dh.msg || 'No se pudieron guardar los hallazgos del ave');
        }
      }

      // Fotos del ave: se suben una por una.
      for (const foto of (ave.imagenes || [])) {
        if (!foto || !foto.blob) continue;
        let archivo = foto.blob;
        if (archivo.type && !archivo.type.startsWith('image/')) {
          archivo = new Blob([archivo], { type: 'image/jpeg' });
        } else if (!archivo.type) {
          archivo = new Blob([archivo], { type: 'image/jpeg' });
        }
        const fd = new FormData();
        if (foto.id_sistema) fd.append('id_sistema', foto.id_sistema);
        fd.append('orden', foto.orden || 1);
        fd.append('foto', archivo, foto.nombre || 'foto.jpg');
        const rf = await fetch('/api/necropsias/aves/' + idAve + '/imagenes', {
          method: 'POST',
          body: fd
        });
        let df = {};
        try { df = await rf.json(); } catch (e) { df = {}; }
        if (!rf.ok || df.status !== 'ok') {
          throw new Error(df.msg || 'No se pudo subir una foto');
        }
      }

      item.aves_hechas = i + 1;
      await guardarItem(item);
    }

    return { id: idNec };
  }

  async function _sincronizarLista(lista) {
    let subidos = 0;
    let fallidos = 0;
    const ids = [];
    const enviados = [];
    for (const item of lista) {
      try {
        const r = await enviar(item);
        if (r && r.id) {
          ids.push(r.id);
          enviados.push({ id_cliente: item.id_cliente, id: r.id });
        }
        await borrar(item.id_cliente);
        subidos++;
      } catch (e) {
        await marcarError(item.id_cliente, e.message || 'Error de red');
        fallidos++;
        if (!navigator.onLine) break;
      }
    }
    const resultado = {
      subidos: subidos,
      fallidos: fallidos,
      pendientes: await contar(),
      ids: ids,
      enviados: enviados
    };
    notificarCambio({ accion: 'sincronizar', resultado: resultado });
    return resultado;
  }

  function conBloqueo(tarea) {
    if (promesaSync) {
      return promesaSync.then(
        function () { return conBloqueo(tarea); },
        function () { return conBloqueo(tarea); }
      );
    }
    promesaSync = Promise.resolve().then(tarea).then(
      function (resultado) { promesaSync = null; return resultado; },
      function (error) { promesaSync = null; throw error; }
    );
    return promesaSync;
  }

  function sincronizar() {
    return conBloqueo(async function () {
      if (!navigator.onLine) {
        return { subidos: 0, fallidos: 0, pendientes: await contar(), ids: [], enviados: [] };
      }
      const lista = await pendientes();
      return _sincronizarLista(lista);
    });
  }

  async function sincronizarSeleccionados(ids) {
    const seleccion = new Set(ids || []);
    if (!seleccion.size) {
      return { subidos: 0, fallidos: 0, pendientes: await contar(), ids: [], enviados: [] };
    }
    return conBloqueo(async function () {
      if (!navigator.onLine) {
        return { subidos: 0, fallidos: 0, pendientes: await contar(), ids: [], enviados: [] };
      }
      const todas = await pendientes();
      const lista = todas.filter(function (item) { return seleccion.has(item.id_cliente); });
      if (!lista.length) {
        return { subidos: 0, fallidos: 0, pendientes: await contar(), ids: [], enviados: [] };
      }
      for (const item of lista) {
        if (item.estado === 'error' || item.error) {
          item.estado = 'pendiente';
          item.error = null;
          await guardarItem(item);
        }
      }
      return _sincronizarLista(lista);
    });
  }

  async function autoSincronizar() {
    if (!navigator.onLine) return null;
    try {
      if ((await contar()) === 0) return null;
      return await sincronizar();
    } catch (e) {
      return null;
    }
  }

  async function guardarCatalogos() {
    try {
      const [cat, lotes] = await Promise.all([
        fetch('/api/necropsias/catalogos').then(function (r) { return r.json(); }),
        fetch('/api/necropsias/lotes').then(function (r) { return r.json(); })
      ]);
      if (cat.status !== 'ok' || lotes.status !== 'ok') return false;
      await transaccion('catalogos', 'readwrite', function (store) {
        store.put({
          clave: 'general',
          datos: { catalogos: cat.data, lotes: lotes.data },
          actualizado_en: new Date().toISOString()
        });
      });
      return true;
    } catch (e) {
      return false;
    }
  }

  async function leerCatalogos() {
    try {
      const filas = await transaccion('catalogos', 'readonly', function (store) {
        return pedir(store, 'get', 'general');
      });
      return filas || null;
    } catch (e) {
      return null;
    }
  }

  async function guardarBorrador(borrador) {
    await transaccion('borradores', 'readwrite', function (store) {
      store.put(borrador);
    });
    return borrador;
  }

  async function leerBorrador() {
    try {
      const filas = await transaccion('borradores', 'readonly', function (store) {
        return pedir(store, 'getAll');
      });
      return (filas && filas.length) ? filas[0] : null;
    } catch (e) {
      return null;
    }
  }

  async function borrarBorrador(id) {
    await transaccion('borradores', 'readwrite', function (store) { store.delete(id); });
  }

  async function listarBorradores() {
    try {
      const filas = await transaccion('borradores', 'readonly', function (store) {
        return pedir(store, 'getAll');
      });
      return filas || [];
    } catch (e) {
      return [];
    }
  }

  async function exportar() {
    const lista = await pendientes();
    // Las fotos no se incluyen en el archivo: se quedan en la tablet.
    const limpio = lista.map(function (i) {
      return Object.assign({}, i, {
        aves: (i.aves || []).map(function (a) {
          return Object.assign({}, a, {
            imagenes: (a.imagenes || []).map(function (im) {
              return { id_sistema: im.id_sistema, orden: im.orden, nombre: im.nombre };
            })
          });
        })
      });
    });
    const contenido = JSON.stringify({
      modulo: 'necropsias',
      exportado_en: new Date().toISOString(),
      nota: 'Las fotos no se incluyen en este respaldo.',
      registros: limpio
    }, null, 2);
    const blob = new Blob([contenido], { type: 'application/json' });
    const enlace = document.createElement('a');
    enlace.href = URL.createObjectURL(blob);
    enlace.download = 'respaldo-necropsias-' + new Date().toISOString().slice(0, 10) + '.json';
    enlace.click();
    setTimeout(function () { URL.revokeObjectURL(enlace.href); }, 4000);
  }

  // Sincronización automática en cualquier pantalla del módulo:
  // al recuperar conexión, volver a la pestaña o mientras haya pendientes.
  window.addEventListener('online', function () { autoSincronizar(); });
  window.addEventListener('focus', function () { autoSincronizar(); });
  window.addEventListener('pageshow', function () { autoSincronizar(); });
  window.addEventListener('load', function () { autoSincronizar(); });
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) autoSincronizar();
  });
  setInterval(function () {
    if (navigator.onLine) autoSincronizar();
  }, 30000);
  setTimeout(function () { autoSincronizar(); }, 0);

  window.NecOffline = {
    encolar: encolar,
    pendientes: pendientes,
    contar: contar,
    sincronizar: sincronizar,
    sincronizarSeleccionados: sincronizarSeleccionados,
    autoSincronizar: autoSincronizar,
    guardarCatalogos: guardarCatalogos,
    leerCatalogos: leerCatalogos,
    guardarBorrador: guardarBorrador,
    leerBorrador: leerBorrador,
    borrarBorrador: borrarBorrador,
    listarBorradores: listarBorradores,
    exportar: exportar,
    uuid: uuid
  };
})();
