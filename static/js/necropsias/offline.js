/* Cola offline del módulo de mortalidad.
   Guarda en el dispositivo lo capturado sin conexión y lo sube al volver la red. */
(function () {
  const DB_NOMBRE = 'necropsias_offline';
  const DB_VERSION = 2;
  const API = '/api/necropsias';

  let promesaDb = null;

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
      aves: aves || [],
      creado_en: new Date().toISOString(),
      estado: 'pendiente',
      intentos: 0,
      servidor_id: null,
      aves_hechas: 0
    };
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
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
  }

  async function enviar(item) {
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
      const da = await ra.json();
      if (!ra.ok || da.status !== 'ok') {
        throw new Error(da.msg || 'No se pudo guardar un ave');
      }

      const idAve = da.data.id;
      if (ave.hallazgos && ave.hallazgos.length) {
        await fetch('/api/necropsias/aves/' + idAve + '/hallazgos', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ hallazgos: ave.hallazgos, reemplazar: true })
        });
      }

      // Fotos del ave: se suben una por una.
      for (const foto of (ave.imagenes || [])) {
        if (!foto || !foto.blob) continue;
        const fd = new FormData();
        if (foto.id_sistema) fd.append('id_sistema', foto.id_sistema);
        fd.append('orden', foto.orden || 1);
        fd.append('foto', foto.blob, foto.nombre || 'foto.jpg');
        const rf = await fetch('/api/necropsias/aves/' + idAve + '/imagenes', {
          method: 'POST',
          body: fd
        });
        if (!rf.ok) {
          let mensaje = 'No se pudo subir una foto';
          try {
            const df = await rf.json();
            mensaje = df.msg || mensaje;
          } catch (e) {}
          throw new Error(mensaje);
        }
      }

      item.aves_hechas = i + 1;
      await guardarItem(item);
    }

    return { id: idNec };
  }

  async function sincronizar() {
    if (!navigator.onLine) return { subidos: 0, fallidos: 0, pendientes: await contar(), ids: [] };
    const lista = await pendientes();
    let subidos = 0;
    let fallidos = 0;
    const ids = [];
    for (const item of lista) {
      try {
        const r = await enviar(item);
        if (r && r.id) ids.push(r.id);
        await borrar(item.id_cliente);
        subidos++;
      } catch (e) {
        await marcarError(item.id_cliente, e.message || 'Error de red');
        fallidos++;
        if (!navigator.onLine) break;
      }
    }
    return { subidos: subidos, fallidos: fallidos, pendientes: await contar(), ids: ids };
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

  window.NecOffline = {
    encolar: encolar,
    pendientes: pendientes,
    contar: contar,
    sincronizar: sincronizar,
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
