#!/usr/bin/env python3
"""Cópia da camada oficial de remanescentes de Campos de Murundus de Goiás (SEMAD/LAPIG-UFG, SIGA-GO),
versão de convalidação (já sem as áreas descaracterizadas por processo na SEMAD).
Grava em murundus/ em blocos de 0,5°; o app lê só os blocos do imóvel."""
import collections, json, math, os, sys, time, urllib.request
from datetime import date
from shapely.geometry import mapping, shape
from shapely.validation import make_valid
from shapely.ops import unary_union

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
CAMADA = "geonode:murundus_final_2020_convalidacao"
B = ("https://siga.meioambiente.go.gov.br/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature"
     f"&typeNames={CAMADA}&srsName=EPSG:4326&outputFormat=application/json&sortBy=ogc_fid&count=2000&startIndex=")
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "murundus")
PASSO = 0.5


def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 6), round(c[1], 6)]


feats, i = [], 0
while True:
    for t in range(6):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(B + str(i), headers={"User-Agent": UA}), timeout=180))
            break
        except Exception as e:
            print("nova tentativa", i, e, file=sys.stderr)
            time.sleep(10 * (t + 1))
    else:
        sys.exit("SIGA-GO não respondeu")
    fs = d.get("features", [])
    feats += fs
    print(i, len(fs), len(feats), file=sys.stderr)
    if len(fs) < 2000:
        break
    i += 2000
if len(feats) < 1000:
    sys.exit(f"camada veio incompleta ({len(feats)}); mantida a cópia anterior")

blocos = collections.defaultdict(list)
for f in feats:
    if not f.get("geometry"):
        continue
    g = make_valid(shape(f["geometry"]))
    if g.geom_type == "GeometryCollection":  # fica só a parte em polígono
        polis = [x for x in g.geoms if x.geom_type in ("Polygon", "MultiPolygon")]
        g = unary_union(polis) if polis else None
    if g is None or g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon"):
        continue
    p = f.get("properties") or {}
    props = {"id": p.get("id_murundu") or p.get("id"), "municipio": p.get("municipio"),
             "area_ha": round(float(p.get("area_ha") or 0), 2)}
    m = mapping(g)
    feat = {"type": "Feature", "properties": props, "geometry": {"type": m["type"], "coordinates": rnd(m["coordinates"])}}
    b = g.bounds
    for tx in range(math.floor(b[0] / PASSO), math.floor(b[2] / PASSO) + 1):
        for ty in range(math.floor(b[1] / PASSO), math.floor(b[3] / PASSO) + 1):
            blocos[f"{tx}_{ty}"].append(feat)

novo = {k: {"type": "FeatureCollection", "features": v} for k, v in blocos.items()}
os.makedirs(RAIZ, exist_ok=True)
antigos = {f[:-5] for f in os.listdir(RAIZ) if f.endswith(".json") and f != "index.json"}
mudou = False
for k, fc in novo.items():
    txt = json.dumps(fc, separators=(",", ":"), ensure_ascii=False)
    caminho = os.path.join(RAIZ, f"{k}.json")
    if not os.path.exists(caminho) or open(caminho, encoding="utf-8").read() != txt:
        open(caminho, "w", encoding="utf-8").write(txt)
        mudou = True
for k in antigos - set(novo):
    os.remove(os.path.join(RAIZ, f"{k}.json"))
    mudou = True
idx_path = os.path.join(RAIZ, "index.json")
if mudou or not os.path.exists(idx_path):
    json.dump({"camada": CAMADA, "fonte": "SEMAD-GO / LAPIG-UFG (SIGA-GO)", "atualizado": date.today().isoformat(),
               "poligonos": len(feats), "grade": PASSO, "tiles": sorted(novo)}, open(idx_path, "w"), ensure_ascii=False)
print(f"{len(feats)} polígonos em {len(novo)} blocos; {'atualizado' if mudou else 'sem mudanças'}")
