# migrar_necropsias.py
"""
Migración del AppSheet "HOJA DE VIDA EQUIPOS" — módulo Necropsias y mortalidad.

Modos:
    python migrar_necropsias.py diagnostico   Lee el Excel y reporta incidencias. No escribe.
    python migrar_necropsias.py cargar        Copia las hojas a staging.
    python migrar_necropsias.py validar       Concilia staging contra el modelo.
    python migrar_necropsias.py aplicar       Inserta los datos tipados (transacción).

Este archivo implementa por ahora el modo `diagnostico`.
"""
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime

sys.path.insert(0, r"C:\Users\Lider sistemas\Documents\Proyecto_Union")

import pandas as pd
import psycopg2
from psycopg2.extras import Json, execute_values

from config import Config

BASE = r"C:\Users\Lider sistemas\Documents\Proyecto_Union\respaldos\appsheet_necropsias"
XLSX = os.path.join(BASE, "HOJA_VIDA_EQUIPOS.xlsx")
SALIDA_JSON = os.path.join(BASE, "diagnostico.json")

SISTEMAS = {
    "Linfohematopoyetico": "Linfohematopoyético",
    "Adicionales_relacionadas_hígado": "Adicionales relacionadas con hígado",
    "Metabolicas": "Metabólicas",
    "Lesiones_asociadas_manejo_locat": "Manejo y lesiones asociadas",
    "Asociadas_sistema_urogenital": "Sistema urogenital",
    "Asociado_sistema_respiratorio": "Sistema respiratorio",
    "Asociado_sistema_digestivo": "Sistema digestivo",
    "Alteraciones_serosas": "Alteraciones serosas",
    "Musculoesqueletico": "Musculoesquelético",
}

BASE_COLS = {"ID", "Id_Registro", "Lote", "Fecha_Registro", "Descripcion"}
ALIAS_LOTE = {
    "72-2": "72-11",
    "72-1": "72-13",
    "73-1": "73-7",
    "65-2": "65-10",
}
ALIAS_RESPONSABLE = {"GUSTAVO GOMEZ": "GUSTAVO GOMEZ CALAD"}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def txt(v):
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def a_fecha(v):
    s = txt(v)
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def a_num(v):
    s = txt(v).replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def norm(s):
    s = txt(s).upper()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(s.split())


def es_col_imagen(c):
    return str(c).strip().lower().startswith("imagen")


def es_col_nivel_numerico(c):
    n = str(c).strip().lower()
    return "nivel" in n and ("numerico" in n or "numérico" in n)


def es_col_severidad(c):
    n = str(c).strip().lower()
    return n.startswith("lesion") or n.startswith("lesión") or n.startswith("leisón")


def es_col_hallazgo(c):
    c = str(c)
    return c not in BASE_COLS and not es_col_imagen(c) and not c.startswith("_")


# ---------------------------------------------------------------------------
# Catálogo de incidencias
# ---------------------------------------------------------------------------
class Reporte:
    def __init__(self):
        self.items = {}

    def add(self, codigo, severidad, manejo, hoja, detalle, ejemplos=None):
        it = self.items.setdefault(codigo, {
            "codigo": codigo,
            "severidad": severidad,
            "manejo": manejo,
            "hojas": set(),
            "total": 0,
            "ejemplos": [],
        })
        it["hojas"].add(hoja)
        it["total"] += 1
        ejemplo = ejemplos if ejemplos is not None else detalle
        if ejemplo and len(it["ejemplos"]) < 5:
            it["ejemplos"].append(ejemplo)

    def resumen(self):
        orden = {"BLOQUEANTE": 0, "DECISION": 1, "AUTOMATICO": 2, "INFORMATIVO": 3}
        items = sorted(self.items.values(), key=lambda x: (orden.get(x["severidad"], 9), x["codigo"]))
        for it in items:
            it["hojas"] = sorted(it["hojas"])
        return items


def conectar(autocommit=False):
    conn = psycopg2.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        dbname=Config.DB_NAME,
        connect_timeout=30,
    )
    conn.autocommit = autocommit
    return conn


def sha256_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Modo cargar: copia fiel de todas las hojas a staging
# ---------------------------------------------------------------------------
def cargar(forzar=False):
    if not os.path.exists(XLSX):
        print(f"ERROR: no existe {XLSX}")
        return 1

    sha = sha256_archivo(XLSX)
    print("=" * 90)
    print("CARGA A STAGING")
    print("=" * 90)
    print(f"Archivo: {XLSX}")
    print(f"SHA-256: {sha}")

    conn = conectar()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT id FROM staging.appsheet_necropsias_corridas
            WHERE sha256 = %s AND estado = 'completada'
            ORDER BY id DESC LIMIT 1
        """, (sha,))
        previa = cur.fetchone()
        if previa and not forzar:
            print(f"Ya existe una corrida completada para este archivo (id={previa[0]}).")
            print("Use --forzar para volver a cargar.")
            return 0

        cur.execute("""
            INSERT INTO staging.appsheet_necropsias_corridas
                (archivo, sha256, modo, filas_leidas, estado)
            VALUES (%s, %s, 'cargar', 0, 'en_curso')
            RETURNING id
        """, (os.path.basename(XLSX), sha))
        corrida = cur.fetchone()[0]
        print(f"Corrida: {corrida}\n")

        libro = pd.read_excel(XLSX, sheet_name=None, header=0, dtype=str, keep_default_na=False)
        total = 0
        for hoja, df in libro.items():
            filas = []
            for i, fila in df.iterrows():
                datos = {str(k): str(v) for k, v in fila.items()}
                h = hashlib.sha256(
                    json.dumps(datos, ensure_ascii=False, sort_keys=True).encode("utf-8")
                ).hexdigest()
                filas.append((corrida, hoja, i + 2, Json(datos), h))

            if filas:
                execute_values(
                    cur,
                    """INSERT INTO staging.appsheet_necropsias_filas
                           (corrida_id, hoja, fila, datos, hash)
                       VALUES %s
                       ON CONFLICT (corrida_id, hoja, fila) DO NOTHING""",
                    filas,
                    page_size=500,
                )
            total += len(filas)
            print(f"  {hoja:40s} {len(filas):6d} filas")

        cur.execute("""
            UPDATE staging.appsheet_necropsias_corridas
               SET filas_leidas = %s, fin = now(), estado = 'completada'
             WHERE id = %s
        """, (total, corrida))
        conn.commit()

        print("\n" + "-" * 90)
        print(f"TOTAL FILAS EN STAGING: {total}")
        print(f"CORRIDA: {corrida}")
        return 0
    except Exception as e:
        conn.rollback()
        print("ERROR: la carga se revirtió completa.")
        print(f"  {type(e).__name__}: {e}")
        try:
            cur.execute("""UPDATE staging.appsheet_necropsias_corridas
                              SET fin = now(), estado = 'fallida'
                            WHERE estado = 'en_curso'""")
            conn.commit()
        except Exception:
            pass
        return 1
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# Diagnóstico
# ---------------------------------------------------------------------------
def diagnostico():
    if not os.path.exists(XLSX):
        print(f"ERROR: no existe {XLSX}")
        return 1

    print("=" * 90)
    print("DIAGNOSTICO — Migración AppSheet necropsias")
    print("=" * 90)
    print(f"Archivo: {XLSX}")
    print()

    libro = pd.read_excel(XLSX, sheet_name=None, header=0, dtype=str, keep_default_na=False)
    print(f"Hojas en el libro: {len(libro)}")

    requeridas = ["INFO_GENERAL", "REGISTRO_AVE", "Causa_Muerte", "Cuidador_Aves",
                  "Responsable_necropsia", "LOTES"] + list(SISTEMAS)
    faltan = [h for h in requeridas if h not in libro]
    if faltan:
        print(f"ERROR: faltan hojas requeridas: {faltan}")
        return 1

    rep = Reporte()

    # --- Conexión de solo lectura -----------------------------------------
    conn = psycopg2.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
                            password=Config.DB_PASSWORD, dbname=Config.DB_NAME,
                            connect_timeout=20)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()

    cur.execute("SELECT lote, fecha_recepcion, fecha_encasetamiento FROM cabecera_lotes")
    lotes_bd = {str(l).strip(): (fr, fe) for l, fr, fe in cur.fetchall()}

    cur.execute("SELECT nombre FROM catalogo_responsables")
    responsables_bd = {norm(n) for (n,) in cur.fetchall()}

    cur.close()
    conn.close()

    # --- 1. INFO_GENERAL ---------------------------------------------------
    info = libro["INFO_GENERAL"]
    info_ids = {}
    for i, fila in info.iterrows():
        if not any(txt(v) for v in fila.values):
            rep.add("FILA_VACIA", "AUTOMATICO",
                    "No genera registro; la fila queda en staging.",
                    "INFO_GENERAL", {"fila": i + 2})
            continue

        rid = txt(fila.get("Id_Registro"))
        if not rid:
            rep.add("NEC_SIN_ID", "BLOQUEANTE",
                    "No se puede migrar sin llave. Se revisa con el área.",
                    "INFO_GENERAL", {"fila": i + 2})
            continue
        if rid in info_ids:
            rep.add("NEC_ID_DUPLICADO", "DECISION",
                    "Se migra la primera. La segunda se guarda con id_origen '-dup' y duplicado_de; "
                    "ambas quedan visibles y en migracion_incidencia.",
                    "INFO_GENERAL", {"fila": i + 2, "id": rid})
        info_ids[rid] = i + 2

        f = a_fecha(fila.get("Fecha"))
        if not f:
            rep.add("NEC_SIN_FECHA", "BLOQUEANTE",
                    "La fecha es obligatoria. Se corrige antes de aplicar.",
                    "INFO_GENERAL", {"fila": i + 2, "id": rid, "fecha": txt(fila.get("Fecha"))})

        lote = txt(fila.get("Lote"))
        if not lote:
            rep.add("NEC_SIN_LOTE_OMITIDA", "AUTOMATICO",
                    "Se omite del modelo (decisión aprobada). Queda completa en staging e incidencia.",
                    "INFO_GENERAL", {"fila": i + 2, "id": rid})
        else:
            destino = ALIAS_LOTE.get(lote, lote)
            if destino != lote:
                rep.add("LOTE_ALIAS", "INFORMATIVO",
                        f"Se enlaza al lote {destino} (misma parvada en producción).",
                        "INFO_GENERAL", {"fila": i + 2, "origen": lote, "destino": destino})
            if destino not in lotes_bd:
                rep.add("LOTE_SIN_MATCH", "DECISION",
                        "Se resuelve con alias o se crea el lote en gestión de lotes.",
                        "INFO_GENERAL", {"fila": i + 2, "lote": destino})

        # Semana y día declarados vs calculados
        if f and lote:
            destino = ALIAS_LOTE.get(lote, lote)
            fr = lotes_bd.get(destino, (None, None))[0]
            if fr:
                calc_sem = (f - fr).days // 7
                calc_dia = (f - fr).days + 1
                sem = a_num(fila.get("Semana"))
                dia = a_num(fila.get("Dia"))
                if sem is not None and int(sem) != calc_sem:
                    rep.add("SEMANA_DISTINTA", "INFORMATIVO",
                            "Se guarda la calculada desde fecha_recepcion; la declarada queda en staging.",
                            "INFO_GENERAL", {"fila": i + 2, "id": rid, "declarada": int(sem), "calculada": calc_sem})
                if dia is not None and int(dia) != calc_dia:
                    rep.add("DIA_DISTINTO", "INFORMATIVO",
                            "Se guarda el calculado; el declarado queda en staging.",
                            "INFO_GENERAL", {"fila": i + 2, "id": rid, "declarado": int(dia), "calculado": calc_dia})

    # --- 2. REGISTRO_AVE ---------------------------------------------------
    aves = libro["REGISTRO_AVE"]
    ave_ids = {}
    aves_por_rela = {}
    aves_por_numero = {}
    for i, fila in aves.iterrows():
        rid = txt(fila.get("Id_Registro"))
        rela = txt(fila.get("Id_Rela"))
        numero = a_num(fila.get("N°Ave"))
        lote = txt(fila.get("Lote"))

        if not rid:
            rep.add("AVE_SIN_ID", "BLOQUEANTE",
                    "Sin llave no se puede migrar.",
                    "REGISTRO_AVE", {"fila": i + 2})
            continue
        if rid in ave_ids:
            rep.add("AVE_ID_DUPLICADO", "DECISION",
                    "Se conserva la primera; la repetida se marca con duplicado_de.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid})
        ave_ids[rid] = i + 2

        if not rela:
            rep.add("AVE_SIN_NECROPSIA", "BLOQUEANTE",
                    "Sin Id_Rela no se puede colgar de una necropsia.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid})
        elif rela not in info_ids:
            rep.add("AVE_SIN_NECROPSIA", "BLOQUEANTE",
                    "Id_Rela no existe en INFO_GENERAL. Se revisa antes de aplicar.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid, "rela": rela})
        else:
            aves_por_rela.setdefault(rela, []).append(rid)

        if numero is None:
            rep.add("AVE_SIN_NUMERO", "DECISION",
                    "Se numera en orden de aparición dentro de la necropsia.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid})
        else:
            clave = (rela, int(numero))
            if clave in aves_por_numero:
                rep.add("AVE_DUPLICADA", "DECISION",
                        "La segunda se conserva con duplicado_de y no compite por el número.",
                        "REGISTRO_AVE", {"fila": i + 2, "id": rid, "necropsia": rela, "numero": int(numero)})
            aves_por_numero[clave] = rid

        if a_num(fila.get("Peso")) is None and txt(fila.get("Peso")):
            rep.add("AVE_PESO_INVALIDO", "AUTOMATICO",
                    "Se guarda NULL y el valor original queda en staging.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid, "peso": txt(fila.get("Peso"))})

        causa = txt(fila.get("Causa_Muerte"))
        if not causa and txt(fila.get("Id_Causa")):
            rep.add("AVE_CAUSA_SIN_TEXTO", "AUTOMATICO",
                    "Se resuelve por Id_Causa contra el catálogo.",
                    "REGISTRO_AVE", {"fila": i + 2, "id": rid, "id_causa": txt(fila.get("Id_Causa"))})

    # --- 3. Hojas por sistema ---------------------------------------------
    for hoja, nombre_sistema in SISTEMAS.items():
        df = libro[hoja]
        vistos = {}
        for i, fila in df.iterrows():
            if not any(txt(v) for v in fila.values):
                rep.add("FILA_VACIA", "AUTOMATICO",
                        "No genera registro; la fila queda en staging.",
                        hoja, {"fila": i + 2})
                continue

            rid = txt(fila.get("Id_Registro"))
            cols_hallazgo = [c for c in df.columns if es_col_hallazgo(c)]
            tiene_hallazgo = any(txt(fila.get(c)) for c in cols_hallazgo)

            if not rid:
                rep.add("LES_SIN_ID", "BLOQUEANTE",
                        "Fila de sistema sin Id_Registro. Se revisa antes de aplicar.",
                        hoja, {"fila": i + 2, "sistema": nombre_sistema})
                continue

            if rid in vistos:
                rep.add("LES_DUPLICADA_EN_AVE", "DECISION",
                        "Se fusionan los hallazgos de las dos filas; si el mismo hallazgo "
                        "tiene niveles distintos se conserva el mayor y se registra la diferencia.",
                        hoja, {"fila": i + 2, "id": rid, "primera_fila": vistos[rid]})
            vistos[rid] = i + 2

            if rid not in ave_ids:
                rep.add("LES_SIN_AVE", "DECISION",
                        "El ave no existe en REGISTRO_AVE. Se guarda el hallazgo con "
                        "id_origen_ave y sin id_ave, para revisión.",
                        hoja, {"fila": i + 2, "id": rid})

            if not tiene_hallazgo:
                rep.add("FILA_SIN_HALLAZGO", "AUTOMATICO",
                        "No genera fila de hallazgo; se cuenta como revisada.",
                        hoja, {"fila": i + 2, "id": rid})
                continue

            for c in cols_hallazgo:
                valor = txt(fila.get(c))
                if not valor:
                    continue
                if es_col_nivel_numerico(c):
                    n = a_num(valor)
                    if n is None or n not in (1, 2, 3):
                        rep.add("LES_NIVEL_INVALIDO", "AUTOMATICO",
                                "Se normaliza a NULL/0; el valor original queda en staging.",
                                hoja, {"fila": i + 2, "columna": c, "valor": valor})
                elif es_col_severidad(c):
                    # Algunas columnas se llaman "Lesión..." pero guardan presencia (SI/NO).
                    if valor.upper() in ("SI", "SÍ", "NO"):
                        continue
                    if valor not in ("+", "++", "+++"):
                        rep.add("LES_SEVERIDAD_INVALIDA", "AUTOMATICO",
                                "Se conserva el texto en staging; el nivel se toma de la columna numérica.",
                                hoja, {"fila": i + 2, "columna": c, "valor": valor})

    # --- 4. Catálogos de personas y causas --------------------------------
    causas = libro["Causa_Muerte"]
    causas_vistas = set()
    for i, fila in causas.iterrows():
        nombre = txt(fila.get("Nombre_Causa"))
        if not nombre:
            rep.add("CAT_CAUSA_VACIA", "AUTOMATICO",
                    "Se omite del catálogo; no hay filas que la usen sin nombre.",
                    "Causa_Muerte", {"fila": i + 2})
            continue
        if norm(nombre) in causas_vistas:
            rep.add("CAT_CAUSA_DUPLICADA", "AUTOMATICO",
                    "Se conserva una sola causa.",
                    "Causa_Muerte", {"fila": i + 2, "nombre": nombre})
        causas_vistas.add(norm(nombre))

    cuidadores = libro["Cuidador_Aves"]
    codigos = set()
    for i, fila in cuidadores.iterrows():
        cod = txt(fila.get("ID_Cuidador_ De_Aves"))
        nom = txt(fila.get("Nombre_Cuidador_De_Aves"))
        if not cod or not nom:
            rep.add("CUIDADOR_INCOMPLETO", "DECISION",
                    "Se completa con lo disponible; el resto queda NULL.",
                    "Cuidador_Aves", {"fila": i + 2, "codigo": cod, "nombre": nom})
            continue
        if cod in codigos:
            rep.add("CUIDADOR_DUPLICADO", "AUTOMATICO",
                    "Se conserva uno.",
                    "Cuidador_Aves", {"fila": i + 2, "codigo": cod})
        codigos.add(cod)

    resp = libro["Responsable_necropsia"]
    for i, fila in resp.iterrows():
        nom = txt(fila.get("Responsable necropsia"))
        clave = ALIAS_RESPONSABLE.get(norm(nom), norm(nom))
        if nom and clave not in responsables_bd:
            rep.add("RESPONSABLE_NUEVO", "AUTOMATICO",
                    "Se agrega a catalogo_responsables con su cargo.",
                    "Responsable_necropsia", {"fila": i + 2, "nombre": nom, "cargo": txt(fila.get("Cargo"))})

    # --- 5. Fotos ----------------------------------------------------------
    manifiesto = os.path.join(BASE, "manifiesto_fotos.csv")
    fotos_disco = {}
    if os.path.exists(manifiesto):
        m = pd.read_csv(manifiesto, dtype=str)
        for _, r in m.iterrows():
            fotos_disco[str(r["ruta"])] = str(r["referenciada"]) == "si"

    refs_fotos = set()
    for hoja in SISTEMAS:
        df = libro[hoja]
        for c in df.columns:
            if es_col_imagen(c):
                for v in df[c]:
                    v = txt(v)
                    if v:
                        refs_fotos.add(v.replace("\\", "/"))

    for ref in refs_fotos:
        if ref not in fotos_disco:
            rep.add("FOTO_FALTANTE", "BLOQUEANTE",
                    "La fila existe pero el archivo no está en el servidor.",
                    "fotos", {"ruta": ref})
    for ruta, referenciada in fotos_disco.items():
        if not referenciada:
            rep.add("FOTO_SIN_REFERENCIA", "INFORMATIVO",
                    "Se conserva como huérfana, sin asociar a un ave.",
                    "fotos", {"ruta": ruta})

    # --- 6. Hojas que no se migran ----------------------------------------
    for hoja in ("Consolidado_Causa_Muerte", "Consolidado_Lesiones",
                 "CONSOLIDADO DE CONDICION", "Semana", "Dias", "Dia"):
        if hoja in libro:
            rep.add("HOJA_NO_MIGRADA", "INFORMATIVO",
                    "Es un reporte calculado o un catálogo numérico; se reemplaza por vistas SQL.",
                    hoja, {"filas": len(libro[hoja])})

    # --- 7. Cuadre de aves declaradas -------------------------------------
    for i, fila in info.iterrows():
        rid = txt(fila.get("Id_Registro"))
        if not rid:
            continue
        declaradas = a_num(fila.get("Numero_Aves"))
        detalle = len(aves_por_rela.get(rid, []))
        if declaradas is not None and int(declaradas) != detalle:
            rep.add("AVES_DECLARADAS_DISTINTAS", "INFORMATIVO",
                    "Se usa el conteo real de aves; la cifra declarada queda en staging.",
                    "INFO_GENERAL", {"id": rid, "declaradas": int(declaradas), "detalle": detalle})

    # --- Salida ------------------------------------------------------------
    items = rep.resumen()
    conteo = {}
    for it in items:
        conteo[it["severidad"]] = conteo.get(it["severidad"], 0) + it["total"]

    print("\nRESUMEN POR SEVERIDAD")
    for sev in ("BLOQUEANTE", "DECISION", "AUTOMATICO", "INFORMATIVO"):
        print(f"  {sev:12s} {conteo.get(sev, 0):5d}")

    print("\n" + "=" * 90)
    for it in items:
        print(f"\n[{it['severidad']}] {it['codigo']}  ({it['total']})")
        print(f"  Manejo: {it['manejo']}")
        print(f"  Hojas : {', '.join(it['hojas'])}")
        for ej in it["ejemplos"][:3]:
            print(f"  Ej.   : {ej}")

    with open(SALIDA_JSON, "w", encoding="utf-8") as f:
        json.dump({
            "archivo": XLSX,
            "hojas": len(libro),
            "resumen": conteo,
            "incidencias": items,
        }, f, ensure_ascii=False, indent=2, default=str)

    print("\n" + "=" * 90)
    print("JSON:", SALIDA_JSON)

    bloqueantes = conteo.get("BLOQUEANTE", 0)
    print(f"BLOQUEANTES: {bloqueantes}")
    return 0 if bloqueantes == 0 else 2


# ===========================================================================
# Catálogo de hallazgos a partir de las columnas del libro
# ===========================================================================
PRESENCIA = {"SI", "SÍ", "NO"}


def slug(s):
    s = norm(s)
    s = re.sub(r"[^A-Z0-9]+", "_", s).strip("_")
    return s[:40] or "SIN_CODIGO"


def es_nivel(nombre):
    return norm(nombre).startswith("NIVEL")


def es_severidad(nombre):
    n = norm(nombre)
    return n.startswith("LESION") or n.startswith("LEISON")


def es_nivel_num(nombre):
    n = norm(nombre)
    return n.startswith("NIVEL") and "NUMERIC" in n


def codigo_desde_columna(col):
    c = re.sub(r"\.\d+$", "", str(col).strip())
    for patron in (
        r"^(?:Lesi[oó]n|Leis[oó]n|LESION|LEISON)[_\s]+(.+)$",
        r"^Nivel_lesion_numerico[_\s]+(.+)$",
        r"^Nivel_de_lesi[oó]n[_\s]+(.+)$",
    ):
        m = re.match(patron, c, re.I)
        if m:
            return slug(m.group(1))
    return None


def grupos_hallazgos(df):
    """Agrupa las columnas en hallazgos: presencia, severidad, nivel(es)."""
    cols = [c for c in df.columns if c not in BASE_COLS and not es_col_imagen(c)]
    salida, actual, estado = [], None, "inicio"

    def nuevo(col):
        g = {"nombre": col, "col_presencia": col, "col_severidad": None,
             "col_nivel_num": None, "col_nivel_txt": None}
        salida.append(g)
        return g

    for c in cols:
        if estado == "inicio":
            actual = nuevo(c)
            estado = "tras_presencia"
        elif estado == "fin":
            if es_nivel(c):
                if es_nivel_num(c):
                    actual["col_nivel_num"] = actual["col_nivel_num"] or c
                else:
                    actual["col_nivel_txt"] = actual["col_nivel_txt"] or c
            else:
                actual = nuevo(c)
                estado = "tras_presencia"
        elif estado == "tras_presencia":
            if es_nivel(c):
                if es_nivel_num(c):
                    actual["col_nivel_num"] = c
                else:
                    actual["col_nivel_txt"] = c
                estado = "fin"
            elif es_severidad(c):
                actual["col_severidad"] = c
                estado = "tras_severidad"
            else:
                actual = nuevo(c)
        else:  # tras_severidad
            if es_nivel(c):
                if es_nivel_num(c):
                    actual["col_nivel_num"] = c
                else:
                    actual["col_nivel_txt"] = c
                estado = "fin"
            else:
                actual = nuevo(c)
                estado = "tras_presencia"

    for g in salida:
        cod = None
        for k in ("col_severidad", "col_nivel_num", "col_nivel_txt"):
            if g[k]:
                cod = codigo_desde_columna(g[k])
                if cod:
                    break
        g["codigo"] = cod or slug(g["nombre"])
        g["nombre_limpio"] = re.sub(r"^Lesi[oó]n[_\s]+", "", g["nombre"], flags=re.I).replace("_", " ").strip()
    return salida


def nivel_de_fila(fila, g):
    """Devuelve (True, nivel 0-3) si hay hallazgo, o None."""
    p = txt(fila.get(g["col_presencia"])) if g["col_presencia"] else ""
    s = txt(fila.get(g["col_severidad"])) if g["col_severidad"] else ""
    n = txt(fila.get(g["col_nivel_num"])) if g["col_nivel_num"] else ""
    t = txt(fila.get(g["col_nivel_txt"])) if g["col_nivel_txt"] else ""

    nivel = None
    if n:
        try:
            nivel = int(float(n))
        except ValueError:
            nivel = None
    if nivel is None and s in ("+", "++", "+++"):
        nivel = {"+": 1, "++": 2, "+++": 3}[s]
    if nivel is None and t in ("+", "++", "+++"):
        nivel = {"+": 1, "++": 2, "+++": 3}[t]

    if nivel is not None:
        return True, max(1, min(3, nivel))
    if p and p.upper() not in ("NO",):
        return True, 0
    return None


# ===========================================================================
# Aplicar y validar
# ===========================================================================
def _corrida_actual(cur):
    sha = sha256_archivo(XLSX)
    cur.execute("""SELECT id FROM staging.appsheet_necropsias_corridas
                   WHERE sha256 = %s AND estado = 'completada'
                   ORDER BY id DESC LIMIT 1""", (sha,))
    r = cur.fetchone()
    return (r[0] if r else None), sha


def _seed_catalogos(cur, libro):
    for orden, (hoja, nombre) in enumerate(SISTEMAS.items(), start=1):
        cur.execute("""INSERT INTO necropsia_sistema (codigo, nombre, orden)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (codigo) DO UPDATE
                       SET nombre = EXCLUDED.nombre, orden = EXCLUDED.orden""",
                    (hoja, nombre, orden))

    causas = []
    for _, f in libro["Causa_Muerte"].iterrows():
        c = txt(f.get("Id_Causa"))
        n = txt(f.get("Nombre_Causa"))
        if n:
            causas.append((c or None, n))
    execute_values(cur, """INSERT INTO necropsia_causa_muerte (codigo_origen, nombre)
                           VALUES %s ON CONFLICT DO NOTHING""", causas)

    cuidadores = []
    for _, f in libro["Cuidador_Aves"].iterrows():
        cod = txt(f.get("ID_Cuidador_ De_Aves"))
        nom = txt(f.get("Nombre_Cuidador_De_Aves"))
        if cod and nom:
            g = a_num(f.get("Numero_De_Galpon"))
            cuidadores.append((cod, nom, int(g) if g is not None else None))
    execute_values(cur, """INSERT INTO cuidador_aves (codigo, nombre, galpon)
                           VALUES %s ON CONFLICT (codigo) DO UPDATE
                           SET nombre = EXCLUDED.nombre, galpon = EXCLUDED.galpon""", cuidadores)

    cur.execute("SELECT id, nombre FROM catalogo_responsables")
    existentes = {norm(n): i for i, n in cur.fetchall()}
    for _, f in libro["Responsable_necropsia"].iterrows():
        nom = txt(f.get("Responsable necropsia"))
        cargo = txt(f.get("Cargo"))
        if not nom:
            continue
        clave = ALIAS_RESPONSABLE.get(norm(nom), norm(nom))
        if clave not in existentes:
            cur.execute("""INSERT INTO catalogo_responsables (nombre, cargo)
                           VALUES (%s, %s) RETURNING id""", (nom, cargo or None))
            existentes[clave] = cur.fetchone()[0]
        elif cargo:
            cur.execute("""UPDATE catalogo_responsables SET cargo = COALESCE(cargo, %s)
                           WHERE id = %s""", (cargo, existentes[clave]))

    ruta_manifiesto = os.path.join(BASE, "manifiesto_fotos.csv")
    m = pd.read_csv(ruta_manifiesto, dtype=str)
    archivos = [(r["sha256"], r["mime"], int(r["bytes"]), r["ruta"]) for _, r in m.iterrows()]
    execute_values(cur, """INSERT INTO archivo (sha256, mime, bytes, ruta_orig)
                           VALUES %s ON CONFLICT (sha256) DO NOTHING""", archivos)


def _mapas(cur):
    cur.execute("SELECT id, lote FROM cabecera_lotes")
    lotes = {str(l).strip(): i for i, l in cur.fetchall()}

    cur.execute("SELECT id, codigo, nombre FROM cuidador_aves")
    filas = cur.fetchall()
    cuid_cod = {c: i for i, c, n in filas if c}
    cuid_nom = {norm(n): i for i, c, n in filas}

    cur.execute("SELECT id, nombre FROM catalogo_responsables")
    resp = {norm(n): i for i, n in cur.fetchall()}

    cur.execute("SELECT id, codigo FROM necropsia_sistema")
    sistemas = {c: i for i, c in cur.fetchall()}

    cur.execute("SELECT id, codigo_origen, nombre FROM necropsia_causa_muerte")
    filas = cur.fetchall()
    causas_cod = {c: i for i, c, n in filas if c}
    causas_nom = {norm(n): i for i, c, n in filas}

    cur.execute("SELECT id, sha256 FROM archivo")
    archivos = {s: i for i, s in cur.fetchall()}

    return lotes, cuid_cod, cuid_nom, resp, sistemas, causas_cod, causas_nom, archivos


def aplicar():
    if not os.path.exists(XLSX):
        print(f"ERROR: no existe {XLSX}")
        return 1

    libro = _leer_libro()
    conn = conectar()
    cur = conn.cursor()
    try:
        corrida, sha = _corrida_actual(cur)
        if not corrida:
            print("No hay corrida en staging para este archivo. Ejecute 'cargar' primero.")
            return 1

        cur.execute("SELECT count(*) FROM necropsia")
        if cur.fetchone()[0]:
            print("La tabla necropsia ya tiene datos. Revise antes de reaplicar.")
            return 1

        print("=" * 90)
        print("APLICAR — Migración al modelo")
        print("=" * 90)
        print(f"Corrida staging: {corrida}")

        _seed_catalogos(cur, libro)
        lotes, cuid_cod, cuid_nom, resp, sistemas, causas_cod, causas_nom, archivos = _mapas(cur)

        # --- Catálogo de hallazgos -------------------------------------
        catalogo = {}
        for hoja, nombre_sistema in SISTEMAS.items():
            id_sistema = sistemas[hoja]
            for g in grupos_hallazgos(libro[hoja]):
                cur.execute("""
                    INSERT INTO necropsia_hallazgo_catalogo
                        (id_sistema, codigo, nombre, nombre_busqueda, col_presencia,
                         col_severidad, col_nivel, orden)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id_sistema, codigo) DO UPDATE
                    SET nombre = EXCLUDED.nombre,
                        nombre_busqueda = EXCLUDED.nombre_busqueda,
                        col_presencia = EXCLUDED.col_presencia,
                        col_severidad = EXCLUDED.col_severidad,
                        col_nivel = EXCLUDED.col_nivel
                    RETURNING id
                """, (id_sistema, g["codigo"], g["nombre_limpio"],
                      norm(g["nombre_limpio"]).lower(),
                      g["col_presencia"], g["col_severidad"],
                      g["col_nivel_num"] or g["col_nivel_txt"], len(catalogo) + 1))
                catalogo[(hoja, g["codigo"])] = cur.fetchone()[0]

        print(f"Catálogo de hallazgos: {len(catalogo)}")

        # --- Necropsias -------------------------------------------------
        info = libro["INFO_GENERAL"]
        resp_id_nombre = {}
        for _, f in libro["Responsable_necropsia"].iterrows():
            resp_id_nombre[txt(f.get("Id_Responsable_necropsia"))] = txt(f.get("Responsable necropsia"))

        necropsias = []
        omitidas = []
        for _, f in info.iterrows():
            if not any(txt(v) for v in f.values):
                continue
            rid = txt(f.get("Id_Registro"))
            lote = txt(f.get("Lote"))
            fecha = a_fecha(f.get("Fecha"))
            if not rid:
                continue
            destino = ALIAS_LOTE.get(lote, lote)
            if not lote or destino not in lotes or not fecha:
                omitidas.append({"id": rid, "lote": lote, "fecha": txt(f.get("Fecha"))})
                continue

            cod_cuidador = txt(f.get("ID_Responsable_Galponero"))
            nom_cuidador = txt(f.get("Responsable_Galponero"))
            id_cuidador = cuid_cod.get(cod_cuidador) or cuid_nom.get(norm(nom_cuidador))

            id_resp = None
            nombre_resp = resp_id_nombre.get(txt(f.get("Responsable_Necropsia")))
            if nombre_resp:
                id_resp = resp.get(ALIAS_RESPONSABLE.get(norm(nombre_resp), norm(nombre_resp)))

            necropsias.append((
                rid, lotes[destino], id_cuidador, id_resp, fecha,
                txt(f.get("Anamnesis")) or None,
                txt(f.get("Toma_Muestras")).upper().startswith("SI"),
                txt(f.get("Descripcion")) or None,
                txt(f.get("Observaciones generales")) or None,
            ))

        filas = execute_values(cur, """
            INSERT INTO necropsia
                (id_origen, id_lote, id_cuidador, id_responsable, fecha, anamnesis,
                 toma_muestras, descripcion, observaciones)
            VALUES %s
            RETURNING id, id_origen
        """, necropsias, fetch=True)
        nec_map = {r[1]: r[0] for r in filas}
        print(f"Necropsias insertadas: {len(nec_map)}  (omitidas: {len(omitidas)})")

        # --- Aves -------------------------------------------------------
        aves = libro["REGISTRO_AVE"]
        primeras, duplicadas, vistas, siguiente = [], [], {}, {}

        for _, f in aves.iterrows():
            rid = txt(f.get("Id_Registro"))
            rela = txt(f.get("Id_Rela"))
            if not rid or rela not in nec_map:
                continue
            numero = a_num(f.get("N°Ave"))
            if numero is None:
                siguiente[rela] = siguiente.get(rela, 0) + 1
                numero = siguiente[rela]
            numero = int(numero)

            cond = txt(f.get("Condicion"))
            calc = txt(f.get("Calificacion_calcio"))
            id_causa = (causas_cod.get(txt(f.get("Id_Causa")))
                        or causas_nom.get(norm(txt(f.get("Causa_Muerte")))))

            registro = (
                rid, nec_map[rela], numero, a_num(f.get("Peso")),
                cond or None, int(cond[0]) if cond[:1].isdigit() else None,
                calc or None, int(calc[0]) if calc[:1].isdigit() else None,
                txt(f.get("Condicion_del_ave")) or None,
                id_causa, txt(f.get("Descripcion")) or None,
            )
            clave = (rela, numero)
            if clave in vistas:
                duplicadas.append((registro, clave))
            else:
                vistas[clave] = rid
                primeras.append(registro)

        filas = execute_values(cur, """
            INSERT INTO necropsia_ave
                (id_origen, id_necropsia, numero_ave, peso, condicion, condicion_nivel,
                 calificacion_calcio, calcio_nivel, condicion_ave, id_causa, descripcion)
            VALUES %s
            RETURNING id, id_origen
        """, primeras, fetch=True)
        ave_map = {r[1]: r[0] for r in filas}

        if duplicadas:
            args = [reg + (ave_map[vistas[clave]],) for reg, clave in duplicadas]
            execute_values(cur, """
                INSERT INTO necropsia_ave
                    (id_origen, id_necropsia, numero_ave, peso, condicion, condicion_nivel,
                     calificacion_calcio, calcio_nivel, condicion_ave, id_causa, descripcion,
                     duplicado_de)
                VALUES %s
            """, args)

        print(f"Aves insertadas: {len(primeras) + len(duplicadas)}  (duplicadas: {len(duplicadas)})")

        # --- Hallazgos --------------------------------------------------
        total_hall = 0
        unicos_hall = 0
        huerfanos = 0
        for hoja, nombre_sistema in SISTEMAS.items():
            df = libro[hoja]
            grupos = grupos_hallazgos(df)
            id_sistema = sistemas[hoja]
            con_ave, sin_ave = {}, {}
            for _, f in df.iterrows():
                if not any(txt(v) for v in f.values):
                    continue
                rid = txt(f.get("Id_Registro"))
                if not rid:
                    continue
                id_ave = ave_map.get(rid)
                for g in grupos:
                    res = nivel_de_fila(f, g)
                    if not res:
                        continue
                    _, nivel = res
                    id_hall = catalogo.get((hoja, g["codigo"]))
                    if not id_hall:
                        continue
                    if id_ave:
                        clave = (id_ave, id_hall)
                        con_ave[clave] = max(con_ave.get(clave, 0), nivel)
                    else:
                        clave = (rid, id_hall)
                        sin_ave[clave] = max(sin_ave.get(clave, 0), nivel)
                    total_hall += 1

            if con_ave:
                execute_values(cur, """
                    INSERT INTO necropsia_hallazgo (id_ave, id_hallazgo, nivel)
                    VALUES %s
                    ON CONFLICT (id_ave, id_hallazgo) DO UPDATE
                    SET nivel = GREATEST(necropsia_hallazgo.nivel, EXCLUDED.nivel)
                """, [(a, h, n) for (a, h), n in con_ave.items()])
            if sin_ave:
                huerfanos += len(sin_ave)
                execute_values(cur, """
                    INSERT INTO necropsia_hallazgo (id_ave, id_hallazgo, nivel, id_origen_ave)
                    VALUES %s
                """, [(None, h, n, rid) for (rid, h), n in sin_ave.items()])
            unicos_hall += len(con_ave) + len(sin_ave)

        print(f"Hallazgos procesados: {total_hall}  (sin ave: {huerfanos})")

        # --- Imágenes ---------------------------------------------------
        rutas_sha = {}
        m = pd.read_csv(os.path.join(BASE, "manifiesto_fotos.csv"), dtype=str)
        for _, r in m.iterrows():
            rutas_sha[r["ruta"]] = r["sha256"]

        imagenes = 0
        sin_ave_img = 0
        claves_img = set()
        for hoja in SISTEMAS:
            df = libro[hoja]
            id_sistema = sistemas[hoja]
            filas_img = []
            for _, f in df.iterrows():
                if not any(txt(v) for v in f.values):
                    continue
                rid = txt(f.get("Id_Registro"))
                id_ave = ave_map.get(rid)
                for orden in (1, 2, 3):
                    ruta = txt(f.get(f"Imagen {orden}")).replace("\\", "/")
                    if not ruta:
                        continue
                    sha = rutas_sha.get(ruta)
                    id_archivo = archivos.get(sha)
                    if not id_archivo:
                        continue
                    if id_ave:
                        filas_img.append((id_ave, id_sistema, orden, id_archivo))
                        claves_img.add((id_ave, id_sistema, orden))
                        imagenes += 1
                    else:
                        sin_ave_img += 1
            if filas_img:
                execute_values(cur, """
                    INSERT INTO necropsia_imagen (id_ave, id_sistema, orden, id_archivo)
                    VALUES %s ON CONFLICT (id_ave, id_sistema, orden) DO NOTHING
                """, filas_img)

        print(f"Imágenes asociadas: {imagenes}  (sin ave: {sin_ave_img})")

        # --- Incidencias ------------------------------------------------
        for om in omitidas:
            cur.execute("""INSERT INTO migracion_incidencia
                           (corrida_id, tipo, tabla, id_origen, detalle)
                           VALUES (%s, 'NEC_SIN_LOTE_OMITIDA', 'INFO_GENERAL', %s, %s)""",
                        (corrida, om["id"], Json(om)))

        # --- Conciliación ----------------------------------------------
        cur.execute("SELECT count(*) FROM necropsia") ; n_nec = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM necropsia_ave"); n_ave = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM necropsia_hallazgo"); n_hall = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM necropsia_imagen"); n_img = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM archivo"); n_arch = cur.fetchone()[0]

        conc = [
            ("INFO_GENERAL", "necropsia", len(necropsias), n_nec, 0, "filas"),
            ("REGISTRO_AVE", "necropsia_ave", len(primeras) + len(duplicadas), n_ave, 0, "filas"),
            ("SISTEMAS", "necropsia_hallazgo", total_hall, n_hall, total_hall - unicos_hall, "fusionadas"),
            ("SISTEMAS", "necropsia_imagen", imagenes, n_img, imagenes - len(claves_img), "duplicadas"),
            ("FOTOS", "archivo", len(m), n_arch, 0, "archivos"),
        ]
        for hoja, tabla, origen, destino, explicadas, tipo in conc:
            ok = (origen - destino == explicadas)
            cur.execute("""INSERT INTO migracion_conciliacion
                           (corrida_id, hoja, tabla_destino, filas_origen, filas_destino,
                            diferencias, detalle, ok)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                        (corrida, hoja, tabla, origen, destino, origen - destino,
                         Json({"explicadas": explicadas, "tipo": tipo}), ok))

        conn.commit()

        print("\n" + "-" * 90)
        for hoja, tabla, origen, destino, explicadas, tipo in conc:
            marca = "OK " if origen - destino == explicadas else "DIF"
            print(f"  {marca} {tabla:22s} origen={origen:5d} destino={destino:5d} "
                  f"({tipo}: {explicadas})")
        print("\nAPLICADO Y CONFIRMADO.")
        return 0
    except Exception as e:
        conn.rollback()
        print("ERROR: la aplicación se revirtió completa.")
        print(f"  {type(e).__name__}: {e}")
        return 1
    finally:
        cur.close()
        conn.close()


def validar():
    conn = conectar()
    cur = conn.cursor()
    try:
        corrida, sha = _corrida_actual(cur)
        print("=" * 90)
        print("VALIDAR — Conciliación origen vs destino")
        print("=" * 90)
        print(f"Corrida staging: {corrida}")

        cur.execute("""SELECT hoja, tabla_destino, filas_origen, filas_destino, diferencias, ok
                       FROM migracion_conciliacion
                       WHERE corrida_id = %s ORDER BY id""", (corrida,))
        filas = cur.fetchall()
        if not filas:
            print("No hay conciliación registrada. Ejecute 'aplicar' primero.")
            return 1

        malas = 0
        for hoja, tabla, origen, destino, dif, ok in filas:
            print(f"  {'OK ' if ok else 'DIF'} {tabla:22s} origen={origen:5d} destino={destino:5d} dif={dif:+d}")
            if not ok:
                malas += 1

        print(f"\nTablas con diferencia: {malas}")
        return 0 if malas == 0 else 2
    finally:
        cur.close()
        conn.close()


def _leer_libro():
    return pd.read_excel(XLSX, sheet_name=None, header=0, dtype=str, keep_default_na=False)


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "diagnostico"
    if modo == "diagnostico":
        raise SystemExit(diagnostico())
    if modo == "cargar":
        raise SystemExit(cargar(forzar="--forzar" in sys.argv[2:]))
    if modo == "aplicar":
        raise SystemExit(aplicar())
    if modo == "validar":
        raise SystemExit(validar())
    print(f"Modo '{modo}' no existe. Disponibles: diagnostico, cargar, aplicar, validar.")
    raise SystemExit(1)
