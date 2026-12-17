/* Cola offline del modulo de evaluacion de sistema digestivo.
   Replica el patron de /necropsias/: IndexedDB + sincronizacion al volver la red. */
(function () {
  const DB_NOMBRE = 'digestivo_offline';
  const DB_VERSION = 1;
  const API = '/api/digestivo';
  const CAMPOS_NUMERICOS = [
    'peso_ave_g', 'longitud_ave_cm', 'longitud_patas_cm', 'peso_bolsa_g',
    'tamano_bolsa', 'peso_bazo_g', 'longitud_intestino_cm', 'peso_molleja_g',
  ];
  const CAMPOS_MILES = { peso_ave_g: true };

  // Los campos de miles pueden venir como "1.250" o "1.250,50": se limpian los
  // puntos de miles antes de encolar o enviar al backend (1500, no 1.5).
  function limpiarNumero(valor, miles) {
    if (valor === '' || valor == null) return valor;
    let t = String(valor).trim();
    if (!t) return '';
    if (miles) {
      if (t.indexOf(',') !== -1) {
        t = t.replace(/\./g, '').replace(/,/g, '.');
      } else if (/^\d{1,3}(\.\d{3})+$/.test(t)) {
        t = t.replace(/\./g, '');
      }
    } else {
      t = t.replace(/,/g, '.');
    }
    return t;
  }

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
          db.createObjectStore('borradores', { keyPath: 'clave' });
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

  function fotosDeAve(ave) {
    const salida = [];
    const usados = {};
    (ave.fotosPendientes || []).forEach(function (foto) {
      if (!foto || !foto.file) return;
      const item = foto.item;
      usados[item] = usados[item] || 0;
      let orden = Number(foto.orden);
      if (!orden || orden < 1 || orden > 3) {
        usados[item] += 1;
        orden = usados[item];
      } else {
        usados[item] = Math.max(usados[item], orden);
      }
      salida.push({
        item: item,
        orden: orden,
        nombre: foto.file.name || 'foto.jpg',
        blob: foto.file,
      });
    });
    return salida;
  }

  function normalizarAve(ave) {
    const copia = {
      numero_ave: ave.numero_ave,
      peso_ave_g: ave.peso_ave_g,
      longitud_ave_cm: ave.longitud_ave_cm,
      longitud_patas_cm: ave.longitud_patas_cm,
      peso_bolsa_g: ave.peso_bolsa_g,
      tamano_bolsa: ave.tamano_bolsa,
      peso_bazo_g: ave.peso_bazo_g,
      longitud_intestino_cm: ave.longitud_intestino_cm,
      peso_molleja_g: ave.peso_molleja_g,
      observacion: String(ave.observacion || '').slice(0, 400),
      id_cliente: ave.id_cliente || uuid(),
      fotos: fotosDeAve(ave),
    };
    CAMPOS_NUMERICOS.forEach(function (campo) {
      copia[campo] = limpiarNumero(copia[campo], !!CAMPOS_MILES[campo]);
    });
    return copia;
  }

  async function encolar(datos, aves, semana) {
    const item = {
      id_cliente: datos.id_cliente || uuid(),
      semana: Number(semana),
      datos: {
        id_lote: datos.id_lote,
        lote: datos.lote || datos.id_lote,
        variedad: datos.variedad || '',
        fecha: datos.fecha,
        observaciones: String(datos.observaciones || '').slice(0, 400),
        id_cuidador: datos.id_cuidador || null,
        id_responsable: datos.id_responsable || null,
        id_quien_diligencia: datos.id_quien_diligencia || null,
      },
      aves: (aves || []).map(normalizarAve),
      creado_en: new Date().toISOString(),
      estado: 'pendiente',
      intentos: 0,
      servidor_id: null,
      error: null,
    };
    await transaccion('cola', 'readwrite', function (store) {
      store.put(item);
    });
    return item;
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
    await transaccion('cola', 'readwrite', function (store) {
      store.delete(id);
    });
  }

  async function guardarItem(item) {
    await transaccion('cola', 'readwrite', function (store) {
      store.put(item);
    });
  }

  async function marcarError(id, mensaje, estado) {
    const lista = await pendientes();
    const item = lista.find(function (i) { return i.id_cliente === id; });
    if (!item) return;
    item.estado = estado || 'error';
    item.error = mensaje;
    item.intentos = (item.intentos || 0) + 1;
    await guardarItem(item);
  }

  async function marcarConflicto(id, mensaje, idExistente) {
    const lista = await pendientes();
    const item = lista.find(function (i) { return i.id_cliente === id; });
    if (!item) return;
    item.estado = 'conflicto';
    item.error = mensaje;
    item.id_existente = idExistente || null;
    await guardarItem(item);
  }

  function errorConflicto(mensaje, idExistente) {
    const error = new Error(mensaje);
    error.esConflicto = true;
    error.idExistente = idExistente || null;
    return error;
  }

  async function enviar(item) {
    const cuerpo = Object.assign({}, item.datos, {
      id_cliente: item.id_cliente,
      origen: 'offline',
      aves: item.aves.map(function (ave) {
        const copia = Object.assign({}, ave);
        delete copia.fotos;
        CAMPOS_NUMERICOS.forEach(function (campo) {
          copia[campo] = limpiarNumero(copia[campo], !!CAMPOS_MILES[campo]);
        });
        return copia;
      }),
    });

    const respuesta = await fetch(API + '/semana-' + item.semana, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cuerpo),
    });
    let datos = {};
    try { datos = await respuesta.json(); } catch (e) { datos = {}; }
    if (respuesta.status === 409) {
      throw errorConflicto(
        datos.msg || 'Ya existe una evaluación para este lote y semana.',
        datos.id_existente);
    }
    if (!respuesta.ok || datos.status !== 'ok') {
      throw new Error(datos.msg || 'El servidor rechazó la evaluación (' + respuesta.status + ')');
    }

    const idEvaluacion = datos.id;
    let mapa = {};
    (datos.aves || []).forEach(function (ave) {
      mapa[ave.numero_ave] = ave.id;
    });
    if (!Object.keys(mapa).length) {
      const detalle = await fetch(API + '/semana-' + item.semana + '/evaluacion/' + idEvaluacion);
      const json = await detalle.json();
      (json.evaluacion && json.evaluacion.aves || []).forEach(function (ave) {
        mapa[ave.numero_ave] = ave.id;
      });
    }

    for (const ave of item.aves) {
      const idAve = mapa[ave.numero_ave];
      if (!idAve) continue;
      for (const foto of (ave.fotos || [])) {
        const formulario = new FormData();
        formulario.append('id_ave', idAve);
        formulario.append('item', foto.item);
        formulario.append('orden', foto.orden || 1);
        formulario.append('archivo', foto.blob, foto.nombre || 'foto.jpg');
        const subida = await fetch(
          API + '/evaluacion/' + idEvaluacion + '/fotos',
          { method: 'POST', body: formulario });
        let errorFoto = {};
        try { errorFoto = await subida.json(); } catch (e) { errorFoto = {}; }
        if (!subida.ok || errorFoto.status === 'error') {
          throw new Error(errorFoto.msg || 'No se pudo subir una foto');
        }
      }
    }
    return { id: idEvaluacion };
  }

  async function sincronizar() {
    if (!navigator.onLine) {
      return { subidos: 0, fallidos: 0, conflictos: 0, pendientes: await contar(), ids: [] };
    }
    const lista = await pendientes();
    let subidos = 0;
    let fallidos = 0;
    let conflictos = 0;
    const ids = [];
    for (const item of lista) {
      try {
        const r = await enviar(item);
        if (r && r.id) ids.push(r.id);
        await borrar(item.id_cliente);
        subidos++;
      } catch (e) {
        if (e.esConflicto) {
          await marcarConflicto(item.id_cliente, e.message, e.idExistente);
          conflictos++;
        } else {
          await marcarError(item.id_cliente, e.message || 'Error de red');
          fallidos++;
          if (!navigator.onLine) break;
        }
      }
    }
    return {
      subidos: subidos,
      fallidos: fallidos,
      conflictos: conflictos,
      pendientes: await contar(),
      ids: ids,
    };
  }

  async function guardarCatalogos(semana, datos) {
    await transaccion('catalogos', 'readwrite', function (store) {
      store.put({
        clave: 'semana-' + semana,
        datos: datos,
        actualizado_en: new Date().toISOString(),
      });
    });
  }

  async function leerCatalogos(semana) {
    try {
      return await transaccion('catalogos', 'readonly', function (store) {
        return pedir(store, 'get', 'semana-' + semana);
      });
    } catch (e) {
      return null;
    }
  }

  async function guardarBorrador(semana, borrador) {
    await transaccion('borradores', 'readwrite', function (store) {
      store.put({ clave: 'semana-' + semana, borrador: borrador,
                  actualizado_en: new Date().toISOString() });
    });
  }

  async function leerBorrador(semana) {
    try {
      const fila = await transaccion('borradores', 'readonly', function (store) {
        return pedir(store, 'get', 'semana-' + semana);
      });
      return fila ? fila.borrador : null;
    } catch (e) {
      return null;
    }
  }

  async function borrarBorrador(semana) {
    await transaccion('borradores', 'readwrite', function (store) {
      store.delete('semana-' + semana);
    });
  }

  async function existeDuplicado(semana, idLote) {
    const lista = await pendientes();
    return lista.some(function (item) {
      return Number(item.semana) === Number(semana) &&
        Number(item.datos.id_lote) === Number(idLote);
    });
  }

  async function exportar() {
    const lista = await pendientes();
    const limpio = lista.map(function (item) {
      return Object.assign({}, item, {
        aves: (item.aves || []).map(function (ave) {
          return Object.assign({}, ave, {
            fotos: (ave.fotos || []).map(function (foto) {
              return { item: foto.item, orden: foto.orden, nombre: foto.nombre };
            }),
          });
        }),
      });
    });
    const contenido = JSON.stringify({
      modulo: 'digestivo',
      exportado_en: new Date().toISOString(),
      nota: 'Las fotos no se incluyen en este respaldo.',
      registros: limpio,
    }, null, 2);
    const blob = new Blob([contenido], { type: 'application/json' });
    const enlace = document.createElement('a');
    enlace.href = URL.createObjectURL(blob);
    enlace.download = 'respaldo-digestivo-' + new Date().toISOString().slice(0, 10) + '.json';
    enlace.click();
    setTimeout(function () { URL.revokeObjectURL(enlace.href); }, 4000);
  }

  window.DigestivoOffline = {
    encolar: encolar,
    pendientes: pendientes,
    contar: contar,
    sincronizar: sincronizar,
    guardarCatalogos: guardarCatalogos,
    leerCatalogos: leerCatalogos,
    guardarBorrador: guardarBorrador,
    leerBorrador: leerBorrador,
    borrarBorrador: borrarBorrador,
    existeDuplicado: existeDuplicado,
    exportar: exportar,
    uuid: uuid,
  };
})();
