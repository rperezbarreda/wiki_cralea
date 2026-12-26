#!/usr/bin/env python3
# =========================================
# LUGARES DE LOS MAPAS — una página para cada sitio con nombre de un mapa
# =========================================
# Recorre los mapas de los países (los .cmap con «page») y, de cada sitio
# (capital, ciudad, pueblo, puerto, fortaleza…), cada zona (bosque,
# montaña, lago, valle…) y cada río que tenga nombre y aún no tenga página,
# hace su entrada con la plantilla «Lugar», como las del Condado de
# Burcrelle:
#
#   wiki/Lugares/<región>/<país>/<nombre>.md
#   infobox  Asentamiento (ciudades, pueblos, puertos), Capital, Fortaleza,
#            Río, Bosque, Montaña…
#   tipo     lo que es en el mapa (Ciudad, Puerto, Pueblo, Torre…): es lo
#            que reparte los lugares por clases en la página del país
#   ubicación  [[el país]] (un río que pasa por varios: todos)
#
# Un río, una montaña o un bosque pueden estar en varios países: si sale
# en el mapa de varios, su «ubicación» los lleva todos ([[A]], [[B]]), y
# una página que ya existía y sale en el mapa de otro país gana ese país.
#
# Y en el mapa, el sitio pasa a llevar a su página (targetPage). Los
# caminos, los senderos, las fronteras, las rutas y los países vecinos no
# llevan página. Una página que ya existe no se toca, salvo para rellenar
# su «tipo» si lo tiene vacío.
#
# Lo mismo hace la app de worldbuilding al guardar un mapa (pregunta antes).
#
# CÓMO USARLO
# -----------
#     python herramientas/1-publicar/lugares-de-los-mapas.py --probar   (lo que haría)
#     python herramientas/1-publicar/lugares-de-los-mapas.py
#
# Después, generar-mundo.py para verlo en la web.

import importlib.util
import json
import sys
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "0-comun"))
_spec = importlib.util.spec_from_file_location("nueva_pagina_wiki", AQUI / "nueva-pagina-wiki.py")
npw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npw)

VAULT = npw.VAULT
RAIZ = VAULT.parent

# kind del mapa → (infobox, etiqueta, tipo)
SITIOS = {
    "capital": ("Capital", "Capitales", "Capital"),
    "capital-provincial": ("Asentamiento", "Asentamientos", "Capital de provincia"),
    "ciudad": ("Asentamiento", "Asentamientos", "Ciudad"),
    "pueblo": ("Asentamiento", "Asentamientos", "Pueblo"),
    "puerto": ("Asentamiento", "Asentamientos", "Puerto"),
    "campamento": ("Asentamiento", "Asentamientos", "Campamento"),
    "fortaleza": ("Fortaleza", "Fortalezas", "Fortaleza"),
    "torre": ("Fortaleza", "Fortalezas", "Torre"),
    "templo": ("Templo", "Templos y santuarios", "Templo"),
    "ruina": ("Mazmorra o ruina", "Mazmorras y ruinas", "Ruina"),
    "mazmorra": ("Mazmorra o ruina", "Mazmorras y ruinas", "Mazmorra"),
    "cueva": ("Mazmorra o ruina", "Mazmorras y ruinas", "Cueva"),
    "mina": ("Mazmorra o ruina", "Mazmorras y ruinas", "Mina"),
    "batalla": ("Paraje", "Parajes", "Campo de batalla"),
}
ZONAS = {
    "provincia": ("Provincia", "Provincias", "Provincia"),
    "lago": ("Lago", "Lagos", "Lago"),
    "mar": ("Mar", "Mares", "Mar"),
    "bahia": ("Mar", "Mares", "Bahía"),
    "estrecho": ("Mar", "Mares", "Estrecho"),
    "bosque": ("Bosque", "Bosques", "Bosque"),
    "montana": ("Montaña", "Montañas", "Montaña"),
    "desierto": ("Desierto", "Desiertos", "Desierto"),
    "pantano": ("Pantano", "Pantanos", "Pantano"),
    "valle": ("Valle", "Valles", "Valle"),
}
RAYAS = {"rio": ("Río", "Ríos", "Río")}


def llano(texto):
    plano = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    return "".join(c for c in plano if unicodedata.category(c) != "Mn")


def leer(archivo):
    crudo = archivo.read_text(encoding="utf-8")
    return crudo


def escribir_cmap(archivo, datos, original):
    texto = json.dumps(datos, indent=2, ensure_ascii=False) + ("\n" if original.replace("\r\n", "\n").endswith("\n") else "")
    if "\r\n" in original:
        texto = texto.replace("\n", "\r\n")
    archivo.write_bytes(texto.encode("utf-8"))


def carpeta_de_lugares(pais):
    """Mapamundi/Azarasia/Condado de Burcrelle/Condado de Burcrelle.md → Lugares/Azarasia/Condado de Burcrelle"""
    partes = list(pais.relative_to(VAULT).parent.parts)
    if partes and partes[0].lower() == "mapamundi":
        partes = ["Lugares"] + partes[1:]
    if not partes or partes[-1] != pais.stem:
        partes.append(pais.stem)
    return "/".join(partes)


def poner_tipo(texto, tipo):
    """«tipo:» vacío en el frontmatter → «tipo: Ciudad». Lo demás, igual."""
    salto = "\r\n" if "\r\n" in texto else "\n"
    lineas = texto.split(salto)
    if not lineas or lineas[0].strip() != "---":
        return texto
    for i in range(1, len(lineas)):
        if lineas[i].strip() == "---":
            break
        if lineas[i].rstrip() in ("tipo:", 'tipo: ""'):
            lineas[i] = "tipo: " + tipo
            return salto.join(lineas)
    return texto


def _punto(p):
    if isinstance(p, dict):
        return p.get("x"), p.get("y")
    return (p[0], p[1]) if isinstance(p, (list, tuple)) and len(p) >= 2 else (None, None)


def dentro(x, y, puntos):
    si = False
    pts = [_punto(p) for p in puntos]
    pts = [(a, b) for a, b in pts if isinstance(a, (int, float)) and isinstance(b, (int, float))]
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            si = not si
        j = i
    return si


def provincias_de(datos):
    """Las provincias de un mapa: [(nombre, puntos, capital)], una fila por
    trozo (capital: la capital de provincia que cae dentro, o "")."""
    salida = []
    pines = [p for p in datos.get("pins") or [] if isinstance(p.get("x"), (int, float)) and isinstance(p.get("y"), (int, float))]
    for s in datos.get("shapes") or []:
        nombre = str(s.get("targetPage") or s.get("label") or "").strip()
        if s.get("kind") != "provincia" or not nombre or len(s.get("points") or []) < 3:
            continue
        # Con todos sus trozos (una provincia con islas: «parts»), uno por fila.
        trozos = [s["points"]] + [x for x in (s.get("parts") if isinstance(s.get("parts"), list) else [])
                                  if isinstance(x, list) and len(x) >= 3]
        capital = next((str(p.get("targetPage") or p.get("label") or "").strip() for p in pines
                        if p.get("kind") == "capital-provincial" and (p.get("targetPage") or p.get("label"))
                        and any(dentro(p["x"], p["y"], x) for x in trozos)), "")
        salida.extend((nombre, x, capital) for x in trozos)
    return salida


def poner_campo(texto, campo, valor):
    """«campo:» vacío (o que no está) en el frontmatter → «campo: "valor"».
    Si ya tiene algo, no se toca."""
    salto = "\r\n" if "\r\n" in texto else "\n"
    lineas = texto.split(salto)
    if not lineas or lineas[0].strip() != "---":
        return texto
    for i in range(1, len(lineas)):
        if lineas[i].strip() == "---" or lineas[i].startswith("layout:"):
            lineas.insert(i, '%s: "%s"' % (campo, valor))
            return salto.join(lineas)
        clave, dos, resto = lineas[i].partition(":")
        if dos and llano(clave) == llano(campo):
            if resto.strip().strip('"').strip("'").strip():
                return texto
            lineas[i] = '%s: "%s"' % (clave.rstrip(), valor)
            return salto.join(lineas)
    return texto


def anadir_ubicacion(texto, pais, delante=False):
    """«ubicación: "[[A]]"» → «ubicación: "[[A]], [[B]]"» (si B no estaba).
    Con delante, «[[B]], [[A]]» (la provincia: lo primero es lo que miran
    las migas de la web)."""
    salto = "\r\n" if "\r\n" in texto else "\n"
    lineas = texto.split(salto)
    if not lineas or lineas[0].strip() != "---":
        return texto
    for i in range(1, len(lineas)):
        if lineas[i].strip() == "---":
            break
        clave, dos, valor = lineas[i].partition(":")
        if dos and llano(clave) == "ubicacion":
            valor = valor.strip().strip('"').strip("'").strip()
            # Su propio nombre sin enlazar («ubicación: "Lélac"» en Lélac)
            # es un descuido: se cambia por el país.
            titulo = next((l.partition(":")[2].strip().strip('"') for l in lineas[1:i] if l.startswith("title:")), "")
            if "[[" not in valor and titulo and llano(valor) == llano(titulo):
                valor = ""
            if llano("[[%s]]" % pais) in llano(valor):
                return texto
            if delante:
                nuevo = "[[%s]]" % pais + (", " + valor if valor else "")
            else:
                nuevo = (valor + ", " if valor else "") + "[[%s]]" % pais
            lineas[i] = '%s: "%s"' % (clave.rstrip(), nuevo)
            return salto.join(lineas)
    return texto


def main():
    probar = "--probar" in sys.argv
    plantilla = next((p for p in npw.leer_plantillas() if llano(p["nombre"]) == "lugar"), None)
    if not plantilla:
        print("No encuentro la plantilla «Lugar» en wiki/_system/templates.")
        return 1
    paginas = {llano(a.stem): a for a in npw.paginas_de_la_wiki()}

    nuevas = {}      # nombre llano → {nombre, info, paises: [], carpeta}
    tipos = {}       # página que ya existe → tipo
    paises_de = {}   # página que ya existe → países de los mapas en los que sale
    provincia_de = {}  # página que ya existe → su provincia
    capital_de = {}  # provincia → su capital
    mapas = []
    for archivo in sorted(VAULT.rglob("*.cmap")):
        original = leer(archivo)
        datos = json.loads(original)
        pais = paginas.get(llano(datos.get("page")))
        if not pais:
            continue
        mapas.append((archivo, datos, original))
        provincias = provincias_de(datos)
        for nombre_p, _, capital in provincias:
            if capital:
                capital_de.setdefault(llano(nombre_p), capital)
        for lista, tabla in (("pins", SITIOS), ("shapes", ZONAS), ("lines", RAYAS)):
            for cosa in datos.get(lista) or []:
                info = tabla.get(llano(cosa.get("kind")))
                nombre = str(cosa.get("label") or "").strip()
                if not info or not nombre or any(c in nombre for c in npw.PROHIBIDO):
                    continue
                if llano(nombre) == llano(pais.stem):
                    continue
                destino = str(cosa.get("targetPage") or "").strip() or nombre
                # La provincia de un sitio (sólo los sitios: un río pasa de
                # una a otra).
                provincia = ""
                if lista == "pins" and isinstance(cosa.get("x"), (int, float)) and isinstance(cosa.get("y"), (int, float)):
                    provincia = next((n for n, puntos, _ in provincias if dentro(cosa["x"], cosa["y"], puntos)), "")
                if llano(destino) in paginas:
                    if provincia:
                        provincia_de.setdefault(llano(destino), provincia)
                    tipos.setdefault(llano(destino), info[2])
                    paises_de.setdefault(llano(destino), [])
                    if pais.stem not in paises_de[llano(destino)]:
                        paises_de[llano(destino)].append(pais.stem)
                    continue
                una = nuevas.setdefault(llano(nombre), {"nombre": nombre, "info": info, "paises": [],
                                                       "carpeta": carpeta_de_lugares(pais), "provincia": provincia})
                if pais.stem not in una["paises"]:
                    una["paises"].append(pais.stem)

    print("\n  ---- lugares de los mapas ----\n")
    for una in sorted(nuevas.values(), key=lambda u: (u["carpeta"], llano(u["nombre"]))):
        infobox, etiqueta, tipo = una["info"]
        texto = npw.rellenar(plantilla, {"nombre": una["nombre"], "clase": etiqueta, "clase_uno": infobox,
                                         "donde": "]], [[".join(([una["provincia"]] if una.get("provincia") else []) + una["paises"])})
        texto = poner_tipo(texto, tipo)
        if llano(una["nombre"]) in capital_de:
            texto = poner_campo(texto, "capital", "[[%s]]" % capital_de[llano(una["nombre"])])
        print("  nueva: %s/%s.md (%s)" % (una["carpeta"], una["nombre"], tipo))
        if not probar:
            destino = VAULT / una["carpeta"] / (una["nombre"] + ".md")
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(texto.encode("utf-8"))
            paginas[llano(una["nombre"])] = destino

    # El «tipo» de las que ya estaban, si lo tienen vacío.
    for nombre, tipo in sorted(tipos.items()):
        archivo = paginas[nombre]
        texto = archivo.read_text(encoding="utf-8")
        nuevo = poner_tipo(texto, tipo)
        if nuevo != texto and "lugares" in llano(texto.split("tags:", 1)[-1].split("\n", 1)[0]):
            print("  tipo: %s → %s" % (archivo.relative_to(VAULT), tipo))
            if not probar:
                archivo.write_bytes(nuevo.encode("utf-8"))

    # Y su ubicación, con todos los países en cuyo mapa salen (sólo los
    # lugares: un país vecino no).
    for nombre, paises in sorted(paises_de.items()):
        archivo = paginas[nombre]
        texto = archivo.read_text(encoding="utf-8")
        if "lugares" not in llano(texto.split("tags:", 1)[-1].split("\n", 1)[0]):
            continue
        nuevo = texto
        for pais in paises:
            nuevo = anadir_ubicacion(nuevo, pais)
        if nuevo != texto:
            print("  ubicación: %s → también en %s" % (archivo.relative_to(VAULT), ", ".join(
                p for p in paises if llano("[[%s]]" % p) not in llano(texto))))
            if not probar:
                archivo.write_bytes(nuevo.encode("utf-8"))

    # Y LAS PROVINCIAS: los sitios de dentro la llevan en su ubicación
    # (delante del país), y la provincia, su capital.
    for nombre, provincia in sorted(provincia_de.items()):
        archivo = paginas[nombre]
        texto = archivo.read_text(encoding="utf-8")
        if "lugares" not in llano(texto.split("tags:", 1)[-1].split("\n", 1)[0]):
            continue
        nuevo = anadir_ubicacion(texto, provincia, delante=True)
        if nuevo != texto:
            print("  ubicación: %s → en la provincia de %s" % (archivo.relative_to(VAULT), provincia))
            if not probar:
                archivo.write_bytes(nuevo.encode("utf-8"))
    for nombre, capital in sorted(capital_de.items()):
        archivo = paginas.get(nombre)
        if not archivo:
            continue
        texto = archivo.read_text(encoding="utf-8")
        nuevo = poner_campo(texto, "capital", "[[%s]]" % capital)
        if nuevo != texto:
            print("  capital: %s → %s" % (archivo.relative_to(VAULT), capital))
            if not probar:
                archivo.write_bytes(nuevo.encode("utf-8"))

    # En los mapas, cada sitio a su página.
    for archivo, datos, original in mapas:
        cambiados = 0
        for lista, tabla in (("pins", SITIOS), ("shapes", ZONAS), ("lines", RAYAS)):
            for cosa in datos.get(lista) or []:
                nombre = str(cosa.get("label") or "").strip()
                if tabla.get(llano(cosa.get("kind"))) and nombre and not cosa.get("targetPage") \
                        and llano(nombre) in paginas and llano(nombre) != llano(datos.get("page")):
                    cosa["targetPage"] = paginas[llano(nombre)].stem
                    cambiados += 1
        if cambiados:
            print("  mapa: %s → %d sitio(s) llevan ya a su página" % (archivo.relative_to(VAULT), cambiados))
            if not probar:
                escribir_cmap(archivo, datos, original)

    print("\n  %d página(s) nueva(s)%s.\n" % (len(nuevas), " (sin hacer: --probar)" if probar else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
