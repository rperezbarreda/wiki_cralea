#!/usr/bin/env python3
# =========================================
# LAS PROVINCIAS CUBREN SU PAÍS
# =========================================
# En el mapa regional de un país, sus provincias (zonas «provincia») tienen
# que ocupar el país entero y hacer frontera unas con otras: ni huecos sin
# provincia, ni dos provincias una encima de otra, ni una que se salga del
# país (por la frontera o al mar).
#
# Se mira pintando: el país (su forma en el mapamundi, pasada a las medidas
# del mapa regional con su «world») y cada provincia en una imagen pequeña,
# y se cuentan los puntos. Junto a la frontera y a la costa del país queda
# un margen, que las rayas hechas a mano nunca coinciden del todo con las
# del mapamundi. Lo mismo mira la revisión de la app.
#
# CÓMO USARLO
# -----------
#     python herramientas/4-comprobar/provincias-completas.py
#
# Sale con código 1 si algún mapa tiene un problema.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "0-comun"))

from comun import RAIZ
from PIL import Image, ImageChops, ImageDraw

WIKI = RAIZ / "wiki"
LADO = 700          # el lado mayor de la imagen en la que se pinta
HUECO = 0.005       # lo que puede quedar sin provincia (del país)
PISADO = 0.003      # lo que se pueden pisar o salir (del país)


def trozos(forma):
    salen = [forma.get("points")] + list(forma.get("parts") or [])
    return [[(q["x"], q["y"]) for q in t if isinstance(q, dict)] for t in salen if isinstance(t, list) and len(t) > 2]


def pintar(tamano, poligonos, huecos=(), raya=0):
    img = Image.new("L", tamano, 0)
    d = ImageDraw.Draw(img)
    for p in poligonos:
        if raya:
            d.line(p + [p[0]], fill=255, width=raya, joint="curve")
        else:
            d.polygon(p, fill=255)
    for h in huecos:
        if not raya:
            d.polygon(h, fill=0)
    return img


def nombre(forma):
    return forma.get("label") or forma.get("targetPage") or "sin nombre"


def main():
    leidos = {}
    for archivo in WIKI.rglob("*.cmap"):
        try:
            leidos[archivo] = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    por_nombre = {a.name: d for a, d in leidos.items()}
    problemas = 0
    for archivo, datos in sorted(leidos.items()):
        provincias = [s for s in datos.get("shapes") or [] if s.get("kind") == "provincia" and trozos(s)]
        mundo = datos.get("world") or {}
        if not provincias or not datos.get("page") or not mundo.get("w"):
            continue
        grande = por_nombre.get(mundo.get("map") or "")
        pais = next((s for s in (grande or {}).get("shapes") or [] if not s.get("kind")
                     and (s.get("targetPage") or s.get("label") or "").strip().lower() == datos["page"].strip().lower()), None)
        if not pais:
            continue
        ancho, alto = datos.get("width") or 0, datos.get("height") or 0
        if not ancho or not alto:
            continue
        esc = min(1.0, LADO / max(ancho, alto))
        tam = (max(1, round(ancho * esc)), max(1, round(alto * esc)))
        fx, fy = ancho / mundo["w"] * esc, alto / mundo["h"] * esc
        al_mapa = lambda t: [((x - mundo["x"]) * fx, (y - mundo["y"]) * fy) for x, y in t]
        suyo = [al_mapa(t) for t in trozos(pais)]
        sus_huecos = [al_mapa([(q["x"], q["y"]) for q in h]) for h in pais.get("holes") or [] if len(h) > 2]
        en_pais = pintar(tam, suyo, sus_huecos)
        margen = max(3, round(max(tam) / 120))
        borde = pintar(tam, suyo + sus_huecos, raya=margen * 2)
        lejos = ImageChops.invert(borde)
        mascaras = []
        for s in provincias:
            esc_p = lambda t: [(x * esc, y * esc) for x, y in t]
            h = [esc_p([(q["x"], q["y"]) for q in hh]) for hh in s.get("holes") or [] if len(hh) > 2]
            mascaras.append(pintar(tam, [esc_p(t) for t in trozos(s)], h))
        cuenta = lambda img: sum(img.histogram()[1:])
        area = cuenta(ImageChops.multiply(en_pais, lejos)) or 1
        alguna = Image.new("L", tam, 0)
        for m in mascaras:
            alguna = ImageChops.lighter(alguna, m)
        hueco = cuenta(ImageChops.multiply(ImageChops.multiply(en_pais, lejos), ImageChops.invert(alguna)))
        dichos = []
        if hueco > max(4, area * HUECO):
            dichos.append("las provincias no cubren todo el país: queda un %d %% sin provincia"
                          % max(1, round(hueco * 100 / area)))
        limite = max(4, area * PISADO)
        for i in range(len(mascaras)):
            for j in range(i + 1, len(mascaras)):
                if cuenta(ImageChops.multiply(ImageChops.multiply(mascaras[i], mascaras[j]), lejos)) > limite:
                    dichos.append("«%s» y «%s» se pisan" % (nombre(provincias[i]), nombre(provincias[j])))
            fuera = cuenta(ImageChops.multiply(ImageChops.multiply(mascaras[i], ImageChops.invert(en_pais)), lejos))
            if fuera > limite:
                dichos.append("«%s» se sale del país" % nombre(provincias[i]))
        if dichos:
            problemas += 1
            print("  %s:" % archivo.relative_to(RAIZ).as_posix())
            for d in dichos:
                print("    - " + d)
    if problemas:
        print("\n  %d mapa(s) con provincias que no cuadran con su país." % problemas)
        return 1
    print("  ---- las provincias de cada mapa cubren su país ----")
    return 0


if __name__ == "__main__":
    sys.exit(main())
