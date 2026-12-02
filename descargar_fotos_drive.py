# Descarga una carpeta publica de Drive con las fotos de AppSheet
import os
import re
import sys
import unicodedata
import urllib.request

CARPETA_ID = sys.argv[1] if len(sys.argv) > 1 else "14FV0cemp2gtRLls8vlX2Ky87nvn_E5Gd"
NOMBRE = sys.argv[2] if len(sys.argv) > 2 else "Linfohematopoyetico_Images"
DESTINO = os.path.join(
    r"C:\Users\Lider sistemas\Documents\Proyecto_Union\respaldos\appsheet_necropsias\fotos",
    NOMBRE,
)

os.makedirs(DESTINO, exist_ok=True)

url_lista = f"https://drive.google.com/embeddedfolderview?id={CARPETA_ID}#list"
html = urllib.request.urlopen(url_lista, timeout=60).read().decode("utf-8", "replace")

ids = re.findall(r'id="entry-([A-Za-z0-9_-]{20,})"', html)
if not ids:
    ids = list(dict.fromkeys(re.findall(r"file/d/([A-Za-z0-9_-]{20,})", html)))
nombres = re.findall(r'flip-entry-title">([^<]+)</div>', html)
nombres = [n.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'") for n in nombres]

print(f"CARPETA: {NOMBRE}")
print(f"IDS: {len(ids)} | NOMBRES: {len(nombres)}")

def limpiar(nombre):
    nombre = unicodedata.normalize("NFC", nombre)
    return re.sub(r'[<>:"/\\|?*]', "_", nombre).strip()

ok = 0
fallos = []
for i, fid in enumerate(ids):
    nombre = limpiar(nombres[i]) if i < len(nombres) else f"{fid}.jpg"
    ruta = os.path.join(DESTINO, nombre)
    if os.path.exists(ruta) and os.path.getsize(ruta) > 0:
        ok += 1
        continue
    url = f"https://drive.google.com/uc?export=download&id={fid}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            datos = r.read()
            tipo = r.headers.get("Content-Type", "")
        if not datos or "text/html" in tipo:
            fallos.append((nombre, f"respuesta {tipo}"))
            continue
        with open(ruta, "wb") as f:
            f.write(datos)
        ok += 1
    except Exception as e:
        fallos.append((nombre, str(e)[:80]))

print(f"DESCARGADOS: {ok} de {len(ids)}")
if fallos:
    print("FALLOS:")
    for n, e in fallos:
        print(f"  - {n}: {e}")
print("DESTINO:", DESTINO)
