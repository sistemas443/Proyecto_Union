/* Respaldo local y sincronizacion offline de Clasificacion (operarios).
   Base: IndexedDB por dispositivo.
   - cola: capturas pendientes o con conflicto.
   - historial: capturas ya sincronizadas (se conservan 30 dias).
   - estado: copia del Registro principal activo para alinear el kiosco. */
(function () {
  const DB_NOMBRE = 'clasificacion_offline_v1';
  const DB_VERSION = 1;
  const RETENCION_MS = 30 * 24 * 60 * 60 * 1000;
  const CACHE_NOMBRE = 'clasif-v2'; // Debe coincidir con VERSION en sw.js
  const URL_SYNC = '/clasificacion/registro/offline/sincronizar';
  const URL_SNAPSHOT = '/clasificacion/registro/offline/snapshot';

  let dbPromise = null;

  function abrir() {
    if (dbPromise) return dbPromise;
    dbPromise = new Promise(function (resolve, reject) {
      const solicitud = indexedDB.open(DB_NOMBRE, DB_VERSION);
      solicitud.onupgradeneeded = function () {
        const db = solicitud.result;
        if (!db.objectStoreNames.contains('cola')) {
          db.createObjectStore('cola', { keyPath: 'id_cliente' });
        }
        if (!db.objectStoreNames.contains('historial')) {
          db.createObjectStore('historial', { keyPath: 'id_cliente' });
        }
        if (!db.objectStoreNames.contains('estado')) {
          db.createObjectStore('estado', { keyPath: 'clave' });
        }
      };
      solicitud.onsuccess = function () { resolve(solicitud.result); };
      solicitud.onerror = function () { reject(solicitud.error); };
    });
    return dbPromise;
  }

  function pedir(store, metodo, arg) {
    return new Promise(function (resolve, reject) {
      const peticion = store[metodo](arg);
      peticion.onsuccess = function () { resolve(peticion.result); };
      peticion.onerror = function () { reject(peticion.error); };
    });
  }

  async function transaccion(almacen, modo, accion) {
    const db = await abrir();
    return new Promise(function (resolve, reject) {
      const tx = db.transaction(almacen, modo);
      const store = tx.objectStore(almacen);
      let resultado;
      try { resultado = accion(store); } catch (e) { reject(e); return; }
      tx.oncomplete = function () { resolve(resultado); };
      tx.onerror = function () { reject(tx.error); };
      tx.onabort = function () { reject(tx.error); };
    });
  }

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'c-' + Date.now() + '-' + Math.random().toString(36).slice(2, 12);
  }

  function fetchConTimeout(url, opciones, ms) {
    return new Promise(function (resolve, reject) {
      const opts = Object.assign({}, opciones || {});
      let timer = null;
      let ctrl = null;
      if (typeof AbortController !== 'undefined') {
        ctrl = new AbortController();
        opts.signal = ctrl.signal;
        timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, ms || 15000);
      }
      fetch(url, opts).then(function (resp) {
        if (timer) clearTimeout(timer);
        resolve(resp);
      }, function (err) {
        if (timer) clearTimeout(timer);
        reject(err);
      });
    });
  }

  async function guardarEstado(snapshot) {
    if (!snapshot) return;
    await transaccion('estado', 'readwrite', function (store) {
      store.put({ clave: 'activo', snapshot: snapshot, guardado_en: Date.now() });
    });
  }

  async function leerEstado() {
    const fila = await transaccion('estado', 'readonly', function (store) {
      return pedir(store, 'get', 'activo');
    });
    return fila ? fila.snapshot : null;
  }

  async function encolar(item) {
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
  }

  async function actualizarItem(item) {
    await transaccion('cola', 'readwrite', function (store) { store.put(item); });
  }

  async function eliminarDeCola(id) {
    await transaccion('cola', 'readwrite', function (store) { store.delete(id); });
  }

  async function listarCola() {
    const lista = await transaccion('cola', 'readonly', function (store) {
      return pedir(store, 'getAll');
    });
    return (lista || []).sort(function (a, b) { return (a.creado_en || 0) - (b.creado_en || 0); });
  }

  async function listarHistorial() {
    const lista = await transaccion('historial', 'readonly', function (store) {
      return pedir(store, 'getAll');
    });
    return (lista || []).sort(function (a, b) { return (b.sincronizado_en || 0) - (a.sincronizado_en || 0); });
  }

  async function limpiarHistorial() {
    const limite = Date.now() - RETENCION_MS;
    const lista = await listarHistorial();
    const viejos = lista.filter(function (x) { return (x.sincronizado_en || 0) < limite; });
    if (!viejos.length) return 0;
    await transaccion('historial', 'readwrite', function (store) {
      viejos.forEach(function (x) { store.delete(x.id_cliente); });
    });
    return viejos.length;
  }

  async function obtenerItemActivo(registroId, modulo) {
    const cola = await listarCola();
    return cola.find(function (x) {
      return Number(x.registro_id) === Number(registroId) && x.modulo === modulo;
    }) || null;
  }

  async function sincronizarItem(item) {
    if (!navigator.onLine) return { ok: false, offline: true };
    item.intentos = (item.intentos || 0) + 1;
    item.ultimo_intento = Date.now();
    try {
      const respuesta = await fetchConTimeout(URL_SYNC, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({
          id_cliente: item.id_cliente,
          registro_id: item.registro_id,
          modulo: item.modulo,
          datos: item.datos,
          foto_data: item.foto_data || null,
        }),
      }, 25000);
      const tipo = respuesta.headers.get('content-type') || '';
      if (tipo.indexOf('application/json') < 0) {
        // Redirección al login o página de error: la captura local se conserva.
        const sinSesion = {
          ok: false,
          pendiente: true,
          error: 'La sesión expiró o el servidor no respondió. Inicie sesión y vuelva a sincronizar.',
        };
        await actualizarItem(Object.assign({}, item, {
          estado: 'pendiente', error: sinSesion.error, actualizado_en: Date.now(),
        }));
        return sinSesion;
      }
      let data = {};
      try { data = await respuesta.json(); } catch (e) { data = {}; }
      if (respuesta.ok && data.ok) {
        const sincronizado = Object.assign({}, item, {
          estado: 'sincronizado',
          sincronizado_en: Date.now(),
          error: null,
        });
        await transaccion('historial', 'readwrite', function (store) { store.put(sincronizado); });
        await eliminarDeCola(item.id_cliente);
        return { ok: true, duplicado: !!data.duplicado };
      }
      if (respuesta.status === 409 || respuesta.status === 400 || respuesta.status === 403 || data.conflicto) {
        const conflicto = Object.assign({}, item, {
          estado: 'conflicto',
          error: data.motivo || data.error || 'El registro cambió y requiere revisión.',
          actualizado_en: Date.now(),
        });
        await actualizarItem(conflicto);
        return { ok: false, conflicto: true, motivo: conflicto.error };
      }
      const error = Object.assign({}, item, {
        estado: 'pendiente',
        error: data.error || 'No se pudo sincronizar. Se reintentará automáticamente.',
        actualizado_en: Date.now(),
      });
      await actualizarItem(error);
      return { ok: false, error: error.error };
    } catch (e) {
      item.error = null;
      await actualizarItem(item);
      return { ok: false, offline: true };
    }
  }

  async function sincronizarPendientes(opciones) {
    const forzar = !!(opciones && opciones.forzar);
    if (!navigator.onLine) return { offline: true, subidos: 0, conflictos: 0 };
    const cola = await listarCola();
    let subidos = 0;
    let conflictos = 0;
    for (const item of cola) {
      const reintentar = item.estado === 'pendiente' || (forzar && item.estado === 'conflicto');
      if (!reintentar) continue;
      const res = await sincronizarItem(item);
      if (res.ok) subidos += 1;
      else if (res.conflicto) conflictos += 1;
      else if (res.offline) break;
    }
    await limpiarHistorial();
    return { offline: false, subidos: subidos, conflictos: conflictos };
  }

  async function refrescarSnapshot() {
    if (!navigator.onLine) return null;
    try {
      const r = await fetchConTimeout(URL_SNAPSHOT, {
        headers: { 'Accept': 'application/json' }, cache: 'no-store',
      }, 10000);
      if (!r.ok) return null;
      const data = await r.json();
      if (!data || typeof data.activo_id === 'undefined') return null;
      await guardarEstado(data);
      return data;
    } catch (e) { return null; }
  }

  function sha256HexFallback(texto) {
    function rotr(x, n) { return (x >>> n) | (x << (32 - n)); }
    var str = String(texto);
    var bytes;
    if (window.TextEncoder) {
      bytes = new TextEncoder().encode(str);
    } else {
      var s = unescape(encodeURIComponent(str));
      bytes = new Uint8Array(s.length);
      for (var bi = 0; bi < s.length; bi++) bytes[bi] = s.charCodeAt(bi);
    }
    var K = [
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
    ];
    var H = [
      0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
      0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    ];
    var l = bytes.length;
    var total = (((l + 8) >> 6) + 1) << 6;
    var msg = new Uint8Array(total);
    msg.set(bytes);
    msg[l] = 0x80;
    var bits = l * 8;
    var hi = Math.floor(bits / 0x100000000);
    var lo = bits >>> 0;
    msg[total - 8] = (hi >>> 24) & 0xff;
    msg[total - 7] = (hi >>> 16) & 0xff;
    msg[total - 6] = (hi >>> 8) & 0xff;
    msg[total - 5] = hi & 0xff;
    msg[total - 4] = (lo >>> 24) & 0xff;
    msg[total - 3] = (lo >>> 16) & 0xff;
    msg[total - 2] = (lo >>> 8) & 0xff;
    msg[total - 1] = lo & 0xff;
    var w = new Uint32Array(64);
    for (var i = 0; i < total; i += 64) {
      for (var j = 0; j < 16; j++) {
        w[j] = (msg[i + j * 4] << 24) | (msg[i + j * 4 + 1] << 16) |
               (msg[i + j * 4 + 2] << 8) | msg[i + j * 4 + 3];
      }
      for (var jj = 16; jj < 64; jj++) {
        var s0 = rotr(w[jj - 15], 7) ^ rotr(w[jj - 15], 18) ^ (w[jj - 15] >>> 3);
        var s1 = rotr(w[jj - 2], 17) ^ rotr(w[jj - 2], 19) ^ (w[jj - 2] >>> 10);
        w[jj] = (w[jj - 16] + s0 + w[jj - 7] + s1) >>> 0;
      }
      var a = H[0], b = H[1], c = H[2], d = H[3];
      var e = H[4], f = H[5], g = H[6], h = H[7];
      for (var k = 0; k < 64; k++) {
        var S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var temp1 = (h + S1 + ch + K[k] + w[k]) >>> 0;
        var S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        var maj = (a & b) ^ (a & c) ^ (b & c);
        var temp2 = (S0 + maj) >>> 0;
        h = g; g = f; f = e; e = (d + temp1) >>> 0;
        d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
      }
      H[0] = (H[0] + a) >>> 0; H[1] = (H[1] + b) >>> 0;
      H[2] = (H[2] + c) >>> 0; H[3] = (H[3] + d) >>> 0;
      H[4] = (H[4] + e) >>> 0; H[5] = (H[5] + f) >>> 0;
      H[6] = (H[6] + g) >>> 0; H[7] = (H[7] + h) >>> 0;
    }
    return H.map(function (x) {
      return ('00000000' + (x >>> 0).toString(16)).slice(-8);
    }).join('');
  }

  function sha256Hex(texto) {
    try {
      if (window.crypto && crypto.subtle && window.TextEncoder) {
        return crypto.subtle.digest('SHA-256', new TextEncoder().encode(String(texto))).then(function (buf) {
          return Array.from(new Uint8Array(buf)).map(function (b) {
            return b.toString(16).padStart(2, '0');
          }).join('');
        }).catch(function () { return sha256HexFallback(texto); });
      }
    } catch (e) { /* contexto sin SubtleCrypto: se usa el respaldo local */ }
    return Promise.resolve(sha256HexFallback(texto));
  }

  function comprimirImagen(file, maxAncho) {
    return new Promise(function (resolve) {
      if (!file) { resolve(null); return; }
      const lector = new FileReader();
      lector.onload = function () {
        const img = new Image();
        img.onload = function () {
          try {
            const escala = Math.min(1, (maxAncho || 1600) / (img.width || maxAncho || 1600));
            const canvas = document.createElement('canvas');
            canvas.width = Math.round(img.width * escala);
            canvas.height = Math.round(img.height * escala);
            canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
            resolve(canvas.toDataURL('image/jpeg', 0.82));
          } catch (e) { resolve(lector.result); }
        };
        img.onerror = function () { resolve(lector.result); };
        img.src = lector.result;
      };
      lector.onerror = function () { resolve(null); };
      lector.readAsDataURL(file);
    });
  }

  async function precachearPaginas(urls) {
    if (!('caches' in window) || !navigator.onLine || !urls || !urls.length) return 0;
    let guardadas = 0;
    try {
      const cache = await caches.open(CACHE_NOMBRE);
      for (const url of urls) {
        try {
          const resp = await fetchConTimeout(url, {
            credentials: 'same-origin',
            cache: 'no-store',
            headers: { 'X-Requested-With': 'precache', 'Accept': 'text/html' },
          }, 12000);
          if (resp && resp.ok) {
            const destino = new URL(resp.url || url, window.location.href);
            const esperado = new URL(url, window.location.href);
            if (destino.origin === esperado.origin && destino.pathname === esperado.pathname) {
              const html = await resp.clone().text();
              if (html.indexOf('name="clasif-offline"') >= 0) {
                await cache.put(url, resp.clone());
                guardadas += 1;
              }
            }
          }
        } catch (e) { /* una vista puede fallar sin afectar las demás */ }
      }
    } catch (e) { /* sin Cache API */ }
    return guardadas;
  }

  async function listarRespaldo() {
    const cola = await listarCola();
    const historial = await listarHistorial();
    return {
      pendientes: cola.filter(function (x) { return x.estado !== 'conflicto'; }),
      conflictos: cola.filter(function (x) { return x.estado === 'conflicto'; }),
      historial: historial,
    };
  }

  async function exportarJSON() {
    const respaldo = await listarRespaldo();
    const estado = await leerEstado();
    return {
      generado_en: new Date().toISOString(),
      dispositivo: navigator.userAgent,
      retencion_dias: 30,
      estado_activo: estado,
      pendientes: respaldo.pendientes,
      conflictos: respaldo.conflictos,
      historial: respaldo.historial,
    };
  }

  function descargar(nombre, contenido, tipo) {
    const blob = new Blob([contenido], { type: tipo || 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      URL.revokeObjectURL(url);
      if (a.parentNode) a.parentNode.removeChild(a);
    }, 500);
  }

  async function registrarServiceWorker() {
    if (!('serviceWorker' in navigator)) return null;
    try {
      return await navigator.serviceWorker.register('/clasificacion/sw.js', {
        scope: '/clasificacion/',
        updateViaCache: 'none',
      });
    } catch (e) { return null; }
  }

  window.ClasifOffline = {
    uuid: uuid,
    guardarEstado: guardarEstado,
    leerEstado: leerEstado,
    encolar: encolar,
    actualizarItem: actualizarItem,
    listarCola: listarCola,
    listarHistorial: listarHistorial,
    limpiarHistorial: limpiarHistorial,
    obtenerItemActivo: obtenerItemActivo,
    sincronizarItem: sincronizarItem,
    sincronizarPendientes: sincronizarPendientes,
    refrescarSnapshot: refrescarSnapshot,
    sha256Hex: sha256Hex,
    comprimirImagen: comprimirImagen,
    precachearPaginas: precachearPaginas,
    listarRespaldo: listarRespaldo,
    exportarJSON: exportarJSON,
    descargar: descargar,
    registrarServiceWorker: registrarServiceWorker,
    CACHE_NOMBRE: CACHE_NOMBRE,
    RETENCION_MS: RETENCION_MS,
  };
})();
