/* Cola offline de Gestion Ambiental.
   Guarda capturas, ediciones, eliminaciones y fotos en IndexedDB y las
   sincroniza con el servidor al recuperar la conexion. */
(function () {
  'use strict';

  const DB_NOMBRE = 'ga_offline';
  const DB_VERSION = 1;
  let promesaDb = null;

  const ETIQUETAS = {
    'residuos-produccion': 'Residuos solidos - Produccion',
    'residuos-levante': 'Residuos solidos - Levante',
    'combustible-produccion': 'Combustible - Produccion',
    'combustible-levante': 'Combustible - Levante',
    'agua-insitu-produccion': 'Mediciones in situ - Produccion',
    'agua-insitu-levante': 'Mediciones in situ - Levante',
    'pollinaza-traz-levante': 'Trazabilidad pollinaza',
    'gallinaza-produccion': 'Parametros gallinaza',
    'agua-lab-levante': 'Analisis de agua - Levante',
    'agua-lab-produccion': 'Analisis de agua - Produccion',
    'agua-residual-levante': 'Aguas residuales - Levante',
    'agua-residual-produccion': 'Aguas residuales - Produccion',
    'pollinaza-lab-levante': 'Analisis pollinaza',
    'abono-lab-produccion': 'Analisis de abono - Produccion'
  };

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

  async function guardarItem(item) {
    await transaccion('cola', 'readwrite', function (store) {
      store.put(item);
    });
  }

  function notificar() {
    try {
      window.dispatchEvent(new CustomEvent('ga:offline-cambio'));
    } catch (e) { /* navegadores antiguos */ }
  }

  async function pendientes() {
    const lista = await transaccion('cola', 'readonly', function (store) {
      return pedir(store, 'getAll');
    });
    return (lista || []).sort(function (a, b) {
      return String(a.creado_en || '').localeCompare(String(b.creado_en || ''));
    });
  }

  async function contar() {
    try { return (await pendientes()).length; } catch (e) { return 0; }
  }

  async function eliminar(id) {
    await transaccion('cola', 'readwrite', function (store) {
      store.delete(id);
    });
    notificar();
  }

  function copiarDatos(datos) {
    try {
      return JSON.parse(JSON.stringify(datos || {}));
    } catch (e) {
      return Object.assign({}, datos || {});
    }
  }

  function claveDeItem(item) {
    if (item.clave_cola) return item.clave_cola;
    return [item.tipo, item.referencia, item.fecha || ''].join('|');
  }

  async function encolar(tipo, referencia, datos, extra) {
    const copia = copiarDatos(datos);
    const opciones = extra || {};
    const fecha = opciones.sin_fecha ? '' :
      (copia.fecha ? String(copia.fecha).slice(0, 10) : '');
    const claveCola = opciones.clave_cola ||
      [tipo, referencia, fecha].join('|');
    const lista = await pendientes();
    let existente = null;
    for (let i = 0; i < lista.length; i++) {
      const item = lista[i];
      if (claveDeItem(item) === claveCola && item.estado !== 'enviado') {
        existente = item;
        break;
      }
    }
    const ahora = new Date().toISOString();
    const item = {
      id_cliente: existente ? existente.id_cliente : uuid(),
      clave_cola: claveCola,
      tipo: tipo,
      referencia: String(referencia || ''),
      fecha: fecha,
      datos: copia,
      meta: Object.assign({}, (existente && existente.meta) || {},
                          opciones.meta || {}),
      estado: 'pendiente',
      intentos: existente ? (existente.intentos || 0) : 0,
      error: null,
      creado_en: existente ? existente.creado_en : ahora,
      actualizado_en: ahora
    };
    if (tipo === 'consumo_agua' && item.datos) item.datos.sede = referencia;
    if (existente && existente.estado === 'conflicto' && !item.datos.actualizar) {
      item.estado = 'pendiente';
    }
    await guardarItem(item);
    notificar();
    return item;
  }

  function encolarRegistro(clave, datos) {
    return encolar('registro', String(clave || ''), datos);
  }

  function encolarConsumoAgua(sede, datos) {
    const copia = Object.assign({}, datos || {}, { sede: sede });
    return encolar('consumo_agua', String(sede || ''), copia);
  }

  function encolarEliminarRegistro(clave, id) {
    return encolar('eliminar_registro', String(clave || ''), { id: id }, {
      clave_cola: 'eliminar_registro|' + String(clave || '') + '|' + String(id),
      sin_fecha: true
    });
  }

  function encolarEliminarAgua(sede, id) {
    return encolar('eliminar_agua', String(sede || ''), { sede: sede, id: id }, {
      clave_cola: 'eliminar_agua|' + String(sede || '') + '|' + String(id),
      sin_fecha: true
    });
  }

  function encolarFotoEquipo(equipoId, datosFoto) {
    const copia = Object.assign({}, datosFoto || {}, {
      equipo_id: String(equipoId || '')
    });
    const meta = {
      nombre_equipo: copia.nombre_equipo || ''
    };
    return encolar('foto_equipo', String(equipoId || ''), copia, {
      clave_cola: 'foto_equipo|' + String(equipoId || ''),
      sin_fecha: true,
      meta: meta
    });
  }

  function etiqueta(item) {
    if (!item) return 'Registro';
    if (item.tipo === 'foto_equipo') {
      const nombre = (item.meta && item.meta.nombre_equipo) ||
        (item.datos && item.datos.nombre_equipo) || '';
      return 'Foto de equipo' + (nombre ? ' - ' + nombre : '');
    }
    if (item.tipo === 'eliminar_registro') {
      return 'Eliminar - ' + (ETIQUETAS[item.referencia] || item.referencia);
    }
    if (item.tipo === 'eliminar_agua') {
      const sede = item.referencia === 'lourdes' ? 'Lourdes' : 'Vargas';
      return 'Eliminar consumo de agua - ' + sede;
    }
    if (item.tipo === 'consumo_agua') {
      const sede = item.referencia === 'lourdes' ? 'Lourdes' : 'Vargas';
      return 'Consumo de agua - ' + sede;
    }
    return ETIQUETAS[item.referencia] || ('Modulo ' + item.referencia);
  }

  async function leerJson(respuesta) {
    let datos = {};
    try { datos = await respuesta.json(); } catch (e) { datos = {}; }
    return datos || {};
  }

  function dataUrlABlob(dataUrl) {
    const partes = String(dataUrl || '').split(',');
    if (partes.length < 2) return null;
    const coincide = partes[0].match(/data:([^;]+)/);
    const mime = coincide ? coincide[1] : 'image/jpeg';
    const binario = atob(partes[1]);
    const bytes = new Uint8Array(binario.length);
    for (let i = 0; i < binario.length; i++) {
      bytes[i] = binario.charCodeAt(i);
    }
    return new Blob([bytes], { type: mime });
  }

  async function enviarFoto(item) {
    const datos = item.datos || {};
    const blob = dataUrlABlob(datos.data_url);
    if (!blob) throw new Error('La foto guardada en el dispositivo no es valida.');
    const formulario = new FormData();
    formulario.append('foto', blob, datos.nombre || 'foto.jpg');
    const respuesta = await fetch(
      '/ga/api/hoja-vida-equipos/' + encodeURIComponent(item.referencia) + '/foto',
      { method: 'POST', body: formulario, credentials: 'same-origin' }
    );
    const data = await leerJson(respuesta);
    if (respuesta.ok && data.status === 'ok') return data;
    throw new Error(data.msg || ('No se pudo subir la foto (' + respuesta.status + ').'));
  }

  async function enviarEliminar(item) {
    const datos = item.datos || {};
    const esAgua = item.tipo === 'eliminar_agua';
    const url = esAgua
      ? '/ga/api/captura/consumo-agua/eliminar'
      : '/ga/api/registros/' + encodeURIComponent(item.referencia) + '/eliminar';
    const cuerpo = esAgua
      ? { sede: item.referencia, id: datos.id }
      : { id: datos.id };
    const respuesta = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(cuerpo)
    });
    const data = await leerJson(respuesta);
    if (respuesta.ok && data.status === 'ok') return data;
    if (respuesta.status === 400 && /no existe|ya fue eliminado/i.test(data.msg || '')) {
      return { status: 'ok', msg: 'El registro ya no existia.' };
    }
    throw new Error(data.msg || ('No se pudo eliminar (' + respuesta.status + ').'));
  }

  function urlDe(item, forzar) {
    const datos = Object.assign({}, item.datos || {});
    if (forzar) datos.actualizar = true;
    if (item.tipo === 'consumo_agua') {
      datos.sede = item.referencia;
      return { url: '/ga/api/captura/consumo-agua', datos: datos };
    }
    return {
      url: '/ga/api/registros/' + encodeURIComponent(item.referencia),
      datos: datos
    };
  }

  async function enviar(item, forzar) {
    if (item.tipo === 'foto_equipo') return enviarFoto(item);
    if (item.tipo === 'eliminar_registro' || item.tipo === 'eliminar_agua') {
      return enviarEliminar(item);
    }
    const envio = urlDe(item, forzar);
    const respuesta = await fetch(envio.url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      credentials: 'same-origin',
      body: JSON.stringify(envio.datos)
    });
    const datos = await leerJson(respuesta);
    if (respuesta.ok && datos && datos.status === 'ok') return datos;
    const mensaje = (datos && datos.msg) ||
      ('El servidor rechazo el registro (' + respuesta.status + ').');
    if (respuesta.status === 400 && /ya existe un registro/i.test(mensaje)) {
      const error = new Error(mensaje);
      error.esConflicto = true;
      throw error;
    }
    const error = new Error(mensaje);
    error.esServidor = true;
    throw error;
  }

  async function marcarEstado(item, estado, mensaje) {
    item.estado = estado;
    item.error = mensaje || null;
    item.intentos = (item.intentos || 0) + 1;
    item.actualizado_en = new Date().toISOString();
    await guardarItem(item);
  }

  async function sincronizar(opciones) {
    const forzar = !!(opciones && opciones.forzar);
    if (!navigator.onLine) {
      return { subidos: 0, fallidos: 0, conflictos: 0, pendientes: await contar() };
    }
    const lista = await pendientes();
    let subidos = 0;
    let fallidos = 0;
    let conflictos = 0;
    for (let i = 0; i < lista.length; i++) {
      const item = lista[i];
      if (item.estado === 'conflicto' && !forzar) {
        conflictos += 1;
        continue;
      }
      try {
        await enviar(item, forzar && item.estado === 'conflicto');
        await transaccion('cola', 'readwrite', function (store) {
          store.delete(item.id_cliente);
        });
        subidos += 1;
      } catch (error) {
        if (error && error.esConflicto) {
          await marcarEstado(item, 'conflicto', error.message);
          conflictos += 1;
        } else {
          await marcarEstado(item, 'error', (error && error.message) || 'Error de red');
          fallidos += 1;
          if (!navigator.onLine) break;
        }
      }
    }
    notificar();
    return {
      subidos: subidos,
      fallidos: fallidos,
      conflictos: conflictos,
      pendientes: await contar()
    };
  }

  async function exportar() {
    const lista = await pendientes();
    const contenido = JSON.stringify({
      modulo: 'gestion_ambiental',
      exportado_en: new Date().toISOString(),
      registros: lista
    }, null, 2);
    const blob = new Blob([contenido], { type: 'application/json' });
    const enlace = document.createElement('a');
    enlace.href = URL.createObjectURL(blob);
    enlace.download = 'respaldo-gestion-ambiental-' +
      new Date().toISOString().slice(0, 10) + '.json';
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(function () { URL.revokeObjectURL(enlace.href); }, 4000);
  }

  window.GAOffline = {
    encolarRegistro: encolarRegistro,
    encolarConsumoAgua: encolarConsumoAgua,
    encolarEliminarRegistro: encolarEliminarRegistro,
    encolarEliminarAgua: encolarEliminarAgua,
    encolarFotoEquipo: encolarFotoEquipo,
    pendientes: pendientes,
    contar: contar,
    eliminar: eliminar,
    sincronizar: sincronizar,
    exportar: exportar,
    etiqueta: etiqueta,
    uuid: uuid,
    notificar: notificar
  };
})();
