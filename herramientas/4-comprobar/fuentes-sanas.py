#!/usr/bin/env python3
# =========================================
# FUENTES SANAS — ¿las páginas y los mapas piden cosas que existen?
# =========================================
# enlaces-rotos.py mira la web ya generada; esto mira las FUENTES (wiki/),
# antes de generar nada:
#
#   - imágenes que se piden y no están en wiki/_imagenes/ (en la ficha,
#     en el texto con ![[…]] y en los mapas .cmap);
#   - claves de la ficha que la web solo entiende en minúscula: con
#     «Bandera:» la bandera salía como una fila de texto;
#   - (aviso) la capital de un mapa con otra bandera que la ficha de su
#     página: lo que pasa al subir una bandera nueva con otro nombre;
#   - (aviso) imágenes de wiki/_imagenes/ que no pide nadie.
#
# CÓMO USARLO
# -----------
#     python herramientas/4-comprobar/fuentes-sanas.py
#
# No toca nada. Sale con error si hay algo roto. Con --solo y una lista de
# archivos, solo cuenta como error lo roto en esos archivos; lo demás sale
# como «ya estaba». Con --git, esos archivos son los que van en el commit
# (es lo que hace el gancho de git, herramientas/git/pre-commit), y avisa
# también si cambian las fuentes pero no la web (¿se te ha olvidado
# generar-mundo.py?).

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "0-comun"))
from mundo_formato import leer_frontmatter, RE_FRONTMATTER  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent.parent
WIKI = RAIZ / "wiki"
IMAGENES = WIKI / "_imagenes"
EXT = re.compile(r"\.(webp|png|jpe?g|gif|svg|avif)$", re.I)
FIJAS = {"title", "subtitle", "infobox", "image", "layout", "tags", "aliases",
         "bandera", "blasón", "blason", "escudo", "región", "region", "subraza de", "palabras"}
EMBLEMAS = ("bandera", "escudo", "blasón", "blason")
# Las que faltan aposta: «Cómo se escribe esto» enseña qué pasa si no está.
ADREDE = {"esta-imagen-no-existe.webp"}


def clave(texto):
    return unicodedata.normalize("NFC", str(texto)).strip().lower()


def nombre(texto):
    return str(texto).replace("\\", "/").split("/")[-1].strip()


def cadenas(dato):
    if isinstance(dato, dict):
        for v in dato.values():
            yield from cadenas(v)
    elif isinstance(dato, list):
        for v in dato:
            yield from cadenas(v)
    elif isinstance(dato, str):
        yield dato


def es_imagen(texto):
    t = str(texto).strip()
    return bool(EXT.search(t)) and "://" not in t and "\n" not in t and not t.startswith("data:")


def leer(archivo):
    return archivo.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def main():
    args = sys.argv[1:]
    solo = None
    if args and args[0] == "--solo":
        solo = {clave(Path(a).as_posix()) for a in args[1:]}
    sin_generar = False
    if args and args[0] == "--git":
        salida = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
                                cwd=RAIZ, capture_output=True, check=False).stdout.decode("utf-8", "replace")
        en_commit = [x for x in salida.split("\0") if x]
        solo = {clave(x) for x in en_commit}
        fuentes = [x for x in en_commit if x.startswith("wiki/") and x.endswith((".md", ".cmap"))]
        sin_generar = bool(fuentes) and not any(x.startswith("sitio/") for x in en_commit)

    hay = {clave(nombre(f.name)): f for f in IMAGENES.rglob("*") if f.is_file() and EXT.search(f.name)}
    pedidas = set()
    errores = []  # (archivo relativo, texto)
    avisos = []
    paginas = {}

    def pide(texto, donde):
        n = clave(nombre(texto))
        pedidas.add(n)
        if n not in hay and n not in ADREDE:
            errores.append((donde, "pide «%s», que no está en wiki/_imagenes/" % nombre(texto)))

    for md in sorted(WIKI.rglob("*.md")):
        if "_system" in md.parts:
            continue
        rel = md.relative_to(RAIZ).as_posix()
        texto = leer(md)
        m = RE_FRONTMATTER.match(texto)
        datos = leer_frontmatter(m.group(1)) if m else {}
        cuerpo = texto[m.end():] if m else texto
        paginas[clave(datos.get("title") or md.stem)] = (rel, datos)
        paginas.setdefault(clave(md.stem), (rel, datos))
        for k, v in datos.items():
            if k != k.lower() and k.lower() in FIJAS:
                errores.append((rel, "«%s:» con mayúscula: la web solo entiende «%s:»" % (k, k.lower())))
            for s in cadenas(v):
                # (En la ficha, un nombre sin extensión también es una imagen,
                # pero no el pie de [[foto.webp, "pie"]].)
                if es_imagen(s) or (k.lower() in ("image",) + EMBLEMAS and isinstance(v, str) and s.strip() and "[[" not in s):
                    pide(s, rel)
        cuerpo = re.sub(r"^(```|~~~).*?^\1", "", cuerpo, flags=re.S | re.M)
        cuerpo = re.sub(r"`[^`\n]*`", "", cuerpo)
        for mm in re.finditer(r"!\[\[([^\]|#\n]+?)(?:[|#][^\]\n]*)?\]\]", cuerpo):
            if es_imagen(mm.group(1)):
                pide(mm.group(1), rel)

    for cmap in sorted(WIKI.rglob("*.cmap")):
        rel = cmap.relative_to(RAIZ).as_posix()
        try:
            datos = json.loads(leer(cmap))
        except ValueError as e:
            errores.append((rel, "el JSON está roto (%s)" % e))
            continue
        for s in cadenas(datos):
            if es_imagen(s):
                pide(s, rel)
        pagina = paginas.get(clave(datos.get("page") or ""))
        if pagina:
            suya = next((pagina[1].get(k) for k in EMBLEMAS if isinstance(pagina[1].get(k), str) and pagina[1].get(k).strip()), None)
            for pin in datos.get("pins") or []:
                img = pin.get("image") if isinstance(pin, dict) and pin.get("kind") == "capital" else None
                if suya and isinstance(img, str) and img.strip() and clave(nombre(img)) != clave(nombre(suya)):
                    avisos.append((rel, "la capital (%s) lleva «%s» y la página «%s»" % (pin.get("label") or "?", nombre(img), nombre(suya))))

    for n, f in sorted(hay.items()):
        if n not in pedidas:
            avisos.append((f.relative_to(RAIZ).as_posix(), "no la pide ninguna página ni ningún mapa"))

    nuevos = [e for e in errores if solo is None or clave(e[0]) in solo]
    viejos = [e for e in errores if e not in nuevos]

    print("\n  ---- fuentes de la wiki ----")
    if nuevos:
        print("\n  ROTO%s:" % (" en lo que vas a guardar" if solo is not None else ""))
        for donde, que in nuevos:
            print("    %s: %s" % (donde, que))
    if viejos:
        print("\n  Ya estaba roto antes (no es de este cambio):")
        for donde, que in viejos:
            print("    %s: %s" % (donde, que))
    if avisos:
        print("\n  Para mirar (no impide nada):")
        for donde, que in avisos:
            print("    %s: %s" % (donde, que))
    if sin_generar:
        print("\n  OJO: cambian páginas o mapas, pero no la web (sitio/). ¿Has pasado")
        print("  generar-mundo.py? Si no, lo publicado sigue con lo de antes.")
    if not (nuevos or viejos or avisos):
        print("\n  Todo lo que se pide está, y bien escrito.")
    print()
    return 1 if nuevos else 0


if __name__ == "__main__":
    sys.exit(main())
