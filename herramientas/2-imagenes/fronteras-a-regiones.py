#!/usr/bin/env python3
"""LAS REGIONES DE LOS PAÍSES DE UN MAPA, A PARTIR DE SUS FRONTERAS PINTADAS.

Se le pasa una imagen del mapa (del mismo encuadre que el .cmap, a
cualquier tamaño: 4 veces el del mapa, por ejemplo) con las fronteras y
las costas de cada país pintadas con una raya blanca, y el .cmap; y
rehace los puntos de los países:

  1. Cada trozo de tierra cerrado por rayas blancas es un trozo de país
     (el mar es lo que toca el borde de la imagen; los lagos sin raya van
     con su país). Las rayas de menos de 2 px se cierran solas.
  2. Cada trozo va con el país del .cmap que más tenía de él (por dónde
     caía el país antes). Un país con varios trozos (islas) queda como una
     zona con trozos ("parts").
  3. Las rayas y las motas sueltas se reparten entre lo que tienen al lado:
     sin huecos entre países.
  4. Los bordes se simplifican con la topología (el borde de dos países es
     el mismo, punto por punto): ni huecos ni solapes.
  5. Las regiones grandes (continentes, archipiélagos: las que tienen
     carpeta con países dentro en wiki/Mapamundi) pasan a ser la unión de
     sus países, y si estaban en varios trozos quedan en uno con "parts".

Las zonas (mares, montañas…) no se tocan. Deja una copia del .cmap de
antes al lado (.cmap.antes).

Hace falta: pip install numpy scipy opencv-python rasterio shapely topojson geopandas

Uso:
  python herramientas/2-imagenes/fronteras-a-regiones.py mapa_fronterizo.png "wiki/Mapamundi de Cralëa.cmap"
  (--blanco 235: lo que cuenta como raya blanca; --detalle 0.5: cuánto se
  simplifica, en unidades del mapa)
"""
import argparse, json, os, shutil, sys, unicodedata
from collections import Counter

import cv2
import numpy as np
from scipy import ndimage as ndi
import rasterio.features
from rasterio.transform import Affine
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union
import topojson as tp
import geopandas

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def plano(x):
    return unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower().strip()


def nom(s):
    return s.get("label") or s.get("targetPage") or ""


def geo(s):
    return unary_union([Polygon([(q["x"], q["y"]) for q in p]).buffer(0)
                        for p in [s["points"]] + s.get("parts", []) if len(p) >= 3])


def main():
    a = argparse.ArgumentParser()
    a.add_argument("imagen")
    a.add_argument("mapa")
    a.add_argument("--blanco", type=int, default=235)
    a.add_argument("--detalle", type=float, default=0.5)
    o = a.parse_args()
    d = json.load(open(o.mapa, encoding="utf-8"))
    im = cv2.imdecode(np.fromfile(o.imagen, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        sys.exit("No puedo abrir la imagen.")
    # Media resolución de la imagen (las rayas, engordadas antes: no se
    # pierden al encoger).
    blanco = (im.min(axis=2) > o.blanco).astype(np.uint8)
    blanco = cv2.dilate(blanco, np.ones((3, 3), np.uint8))
    H, W = blanco.shape
    H2, W2 = H // 2, W // 2
    blanco = blanco[:H2 * 2, :W2 * 2].reshape(H2, 2, W2, 2).max(axis=(1, 3))
    K = W2 / d["width"]
    lab, n = ndi.label(blanco == 0, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
    mar = lab[0, 0]
    tam = np.bincount(lab.ravel())
    sin = [(i, s) for i, s in enumerate(d["shapes"]) if not s.get("kind")]
    G = {i: geo(s) for i, s in sin}
    # Las regiones grandes: su unión tiene dentro a dos o más nombres.
    pornombre = {}
    for i, s in sin:
        pornombre.setdefault(nom(s), []).append(i)
    regiones = set()
    for nombre, ids in pornombre.items():
        if not nombre:
            continue
        u = unary_union([G[i] for i in ids])
        dentro = {nom(s) for j, s in sin if nom(s) != nombre and G[j].area < u.area and u.contains(G[j].representative_point())}
        if len(dentro) >= 2:
            regiones.add(nombre)
    paises = [(i, s) for i, s in sin if nom(s) not in regiones]
    antes = np.zeros((H2, W2), np.int32)
    for i, s in sorted(paises, key=lambda x: -G[x[0]].area):
        for p in [s["points"]] + s.get("parts", []):
            if len(p) >= 3:
                cv2.fillPoly(antes, [np.array([[q["x"] * K, q["y"] * K] for q in p], np.int32)], i + 1)
    # Cada trozo, con el país que más tenía de él.
    pais = np.zeros(n + 1, np.int32)
    for c in range(1, n + 1):
        if c == mar or tam[c] < 20:
            continue
        v = antes[lab == c]
        cuenta = Counter(v[v > 0].tolist())
        if cuenta and (tam[c] >= 50 or cuenta.most_common(1)[0][1] >= 0.5 * tam[c]):
            pais[c] = cuenta.most_common(1)[0][0]
        elif tam[c] >= 50:
            print("Un trozo de tierra sin país (%d px) cerca de (%d, %d): queda como mar."
                  % (tam[c], *[int(x / K) for x in np.argwhere(lab == c)[0][::-1]]))
    lm = pais[lab]
    lm[lab == mar] = -1
    idx = ndi.distance_transform_edt(lm == 0, return_distances=False, return_indices=True)
    lm = lm[idx[0], idx[1]]
    lm[lm < 0] = 0
    sin_trozo = [nom(s) or "(sin nombre)" for i, s in paises if not (lm == i + 1).any()]
    if sin_trozo:
        print("Países sin ningún trozo en la imagen (se quedan como estaban):", ", ".join(sin_trozo))
    trozos = {}
    for g, v in rasterio.features.shapes(lm, mask=lm > 0, connectivity=4, transform=Affine.scale(1 / K, 1 / K)):
        trozos.setdefault(int(v), []).append(shape(g))
    ks = sorted(trozos)
    tabla = geopandas.GeoDataFrame({"k": ks}, geometry=[unary_union(trozos[k]) for k in ks])
    hecho = tp.Topology(tabla, prequantize=False, toposimplify=o.detalle).to_gdf()
    sh = d["shapes"]
    viejo = dict(G)
    nuevo = {}

    def pts(r):
        return [{"x": round(x, 1), "y": round(y, 1)} for x, y in r]

    for _, r in hecho.iterrows():
        i = int(r.k) - 1
        polys = sorted([p for p in (r.geometry.geoms if r.geometry.geom_type == "MultiPolygon" else [r.geometry]) if not p.is_empty],
                       key=lambda p: -p.area)
        anillos = [list(p.exterior.coords)[:-1] for p in polys]
        sh[i]["points"] = pts(anillos[0])
        if len(anillos) > 1:
            sh[i]["parts"] = [pts(x) for x in anillos[1:]]
        else:
            sh[i].pop("parts", None)
        nuevo[i] = unary_union(polys)
    # Las regiones: la unión de los países de su carpeta (y, sin página,
    # de los que caían en ella).
    rutas = {}
    base = os.path.join(RAIZ, "wiki", "Mapamundi")
    for raiz, _, fs in os.walk(base):
        for f in fs:
            if f.endswith(".md"):
                rutas[plano(f[:-3])] = [plano(x) for x in os.path.relpath(os.path.join(raiz, f), base).split(os.sep)[:-1]]
    quitar = set()
    def miembrosDe(nombre):
        ids = [i for i, s in enumerate(sh) if not s.get("kind") and nom(s) == nombre]
        u = unary_union([viejo[i] for i in ids]).buffer(0)
        return [i for i in nuevo if nom(sh[i]) != nombre and (
            plano(nombre) in rutas.get(plano(nom(sh[i])), [])
            or (plano(nom(sh[i])) not in rutas and nuevo[i].intersection(u).area > 0.5 * nuevo[i].area))]
    todos = {nombre: miembrosDe(nombre) for nombre in regiones}
    # Un país que no cae en ninguna (uno nuevo, sin nombre…): con la región
    # con la que comparte más de un tercio de su borde.
    con = {i for v in todos.values() for i in v}
    for i in nuevo:
        if i in con or nom(sh[i]) in regiones:
            continue
        borde = nuevo[i].boundary
        largo = {n: borde.intersection(unary_union([nuevo[j] for j in v]).buffer(0.01)).length for n, v in todos.items() if v}
        mejor = max(largo, key=largo.get) if largo else None
        if mejor and largo[mejor] > borde.length / 3:
            todos[mejor].append(i)
    for nombre in sorted(regiones):
        ids = [i for i, s in enumerate(sh) if not s.get("kind") and nom(s) == nombre]
        miembros = todos[nombre]
        if not miembros:
            continue
        g = unary_union([nuevo[i] for i in miembros])
        polys = sorted(list(g.geoms) if g.geom_type == "MultiPolygon" else [g], key=lambda p: -p.area)
        anillos = [list(p.exterior.coords)[:-1] for p in polys]
        sh[ids[0]]["points"] = pts(anillos[0])
        if len(anillos) > 1:
            sh[ids[0]]["parts"] = [pts(x) for x in anillos[1:]]
        else:
            sh[ids[0]].pop("parts", None)
        quitar.update(ids[1:])
        print("%s: %d países, %d trozos" % (nombre, len(miembros), len(anillos)))
    d["shapes"] = [s for i, s in enumerate(sh) if i not in quitar]
    shutil.copyfile(o.mapa, o.mapa + ".antes")
    with open(o.mapa, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
    print("Hecho: %d países. La copia de antes, en %s.antes" % (len(nuevo), o.mapa))


if __name__ == "__main__":
    main()
