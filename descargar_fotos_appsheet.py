# Descarga y verificacion de TODAS las fotos de necropsias desde Drive
import math
import os
import re
import sys
import unicodedata
import urllib.request

sys.path.insert(0, r"C:\Users\Lider sistemas\Documents\Proyecto_Union")
import pandas as pd

XLSX = r"C:\Users\Lider sistemas\AppData\Local\Temp\opencode\appsheet_equipos.xlsx"
BASE = r"C:\Users\Lider sistemas\Documents\Proyecto_Union\respaldos\appsheet_necropsias\fotos"

# hoja del libro -> (carpeta de Drive, id de carpeta)
CARPETAS = {
    "Linfohematopoyetico":              ("Linfohematopoyetico_Images", "14FV0cemp2gtRLls8vlX2Ky87nvn_E5Gd"),
    "Adicionales_relacionadas_hígado":  ("Adicionales_relacionadas_hígado_Images", "1fawQTc8-t-jCGN3r-ih8UQbipeiVZcNF"),
    "Metabolicas":                      ("Metabolicas_Images", "1d_FfsMuJdMXkI4xdolV7g_xFksyAvs3Y"),
    "Lesiones_asociadas_manejo_locat":  ("Lesiones_asociadas_manejo_locativas_Images", "1sUXvdwDfOgydmSjzEi4dBEbRP2buIJjI"),
    "Asociadas_sistema_urogenital":     ("Asociadas_sistema_urogenital_Images", "1-M4xHf9rynaul2KwN4BBj3JQ77Y8Z6Sq"),
    "Asociado_sistema_respiratorio":    ("Asociado_sistema_respiratorio_Images", "1VowJ7j4dwovLmixl0SwP9HuPhiuROmTK"),
    "Asociado_sistema_digestivo":       ("Asociado_sistema_digestivo_Images", "1Zwfaytu0FVMBoK-h6nLyMIkqDin3d6lR"),
    "Alteraciones_serosas":             ("Alteraciones_serosas_Images", "1bKjE5LMg1NxIX72gLJtG1Bsm9uhUWIbL"),
    "Musculoesqueletico":               ("Musculoesqueletico_Images", "1vQX7VfLggL7fzIamFCBh-j0wNDwbvux-"),
}

def limpiar(nombre):
    nombre = unicodedata.normalize("NFC", nombre)
    return re.sub(r'[<>:"/\\|?*]', "_", nombre).strip()

def listar_carpeta(fid):
    url = f"https://drive.google.com/embeddedfolderview?id={fid}#list"
    html = urllib.request.urlopen(url, timeout=60).read().decode("utf-8", "replace")
    ids = re.findall(r'id="entry-([A-Za-z0-9_-]{20,})"', html)
    if not ids:
        ids = list(dict.fromkeys(re.findall(r"file/d/([A-Za-z0-9_-]{20,})", html)))
    nombres = re.findall(r'flip-entry-title">([^<]+)</div>', html)
    nombres = [n.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'") for n in nombres]
    return ids, nombres

def descargar(fid, nombre, destino):
    ruta = os.path.join(destino, nombre)
    if os.path.exists(ruta) and os.path.getsize(ruta) > 0:
        return "ya"
    url = f"https://drive.google.com/uc?export=download&id={fid}"
    with urllib.request.urlopen(url, timeout=60) as r:
        datos = r.read()
        tipo = r.headers.get("Content-Type", "")
    if not datos or "text/html" in tipo:
        raise ValueError(f"respuesta {tipo}")
    with open(ruta, "wb") as f:
        f.write(datos)
    return "ok"

libro = pd.read_excel(XLSX, sheet_name=None, header=0, dtype=str, keep_default_na=False)

print("=" * 78)
print("DESCARGA DE FOTOS DE NECROPSIAS")
print("=" * 78)

total_refs = total_arch = total_bytes = 0
resumen = []

for hoja, (carpeta, fid) in CARPETAS.items():
    df = libro.get(hoja)
    if df is None:
        resumen.append((carpeta, "HOJA NO ENCONTRADA", 0, 0, 0))
        continue

    cols = [c for c in df.columns if str(c).strip().lower().startswith("imagen")]
    refs = []
    for c in cols:
        for v in df[c]:
            v = str(v).strip()
            if v:
                refs.append(os.path.basename(v.replace("/", os.sep)))
    refs = list(dict.fromkeys(refs))

    destino = os.path.join(BASE, carpeta)
    os.makedirs(destino, exist_ok=True)

    try:
        ids, nombres = listar_carpeta(fid)
    except Exception as e:
        print(f"\n{carpeta}")
        print(f"   ERROR LISTANDO: {str(e)[:70]}")
        resumen.append((carpeta, f"ERROR LISTANDO: {str(e)[:40]}", len(refs), 0, 0))
        continue

    ok = ya = fallos = 0
    for i, fid_arch in enumerate(ids):
        nombre = limpiar(nombres[i]) if i < len(nombres) else f"{fid_arch}.jpg"
        try:
            estado = descargar(fid_arch, nombre, destino)
            if estado == "ok":
                ok += 1
            else:
                ya += 1
        except Exception as e:
            fallos += 1
            print(f"   fallo {nombre}: {str(e)[:60]}")

    archivos = os.listdir(destino)
    faltan = [r for r in refs if r not in archivos]
    sobra = [a for a in archivos if a not in refs]
    peso = sum(os.path.getsize(os.path.join(destino, a)) for a in archivos)

    total_refs += len(refs)
    total_arch += len(archivos)
    total_bytes += peso
    resumen.append((carpeta, "OK" if not faltan else "FALTAN", len(refs), len(archivos), peso))

    print(f"\n{carpeta}")
    print(f"   referencias={len(refs):3d}  descargados={ok:3d}  ya_existian={ya:3d}  fallos={fallos:2d}")
    print(f"   en disco={len(archivos):3d}  faltan={len(faltan):2d}  sobran={len(sobra):2d}  peso={peso/1024/1024:.2f} MB")
    for f in faltan[:5]:
        print(f"      falta: {f}")
    for s in sobra[:5]:
        print(f"      sobra: {s}")

print("\n" + "=" * 78)
print(f"TOTAL: referencias={total_refs}  archivos={total_arch}  peso={total_bytes/1024/1024:.2f} MB")
print("=" * 78)
