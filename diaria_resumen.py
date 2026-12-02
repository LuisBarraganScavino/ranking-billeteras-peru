#!/usr/bin/env python3
"""Resumen y control de la captura diaria de metadatos (carpeta diaria/).

Qué hace (solo lee y escribe dentro de la carpeta diaria/):
  1. Compara la captura de hoy con la del día anterior: versiones nuevas,
     cambios de rating y calificaciones de 5★ que bajan.
  2. Actualiza diaria/versiones.csv: por cada app y plataforma, la primera y la
     última fecha en que se vio cada versión. «visto_desde» es la primera
     captura que la mostró, no la fecha real de publicación.
  3. Escribe un resumen en la pestaña del workflow (GITHUB_STEP_SUMMARY).
  4. Con --verificar, termina con error si hubo más fallos que --umbral-fallos.

Uso:
  python diaria_resumen.py --hoy 2026-12-02 --carpeta diaria --umbral-fallos 5
  python diaria_resumen.py --hoy 2026-12-02 --carpeta diaria --umbral-fallos 5 --verificar

Solo usa la biblioteca estándar de Python.
"""
import argparse
import csv
import glob
import os
import sys

VERSIONES = "versiones.csv"
UMBRAL_CAMBIO_RATING = 0.10
# Valores que la tienda devuelve en lugar de una versión real.
NO_ES_VERSION = {"", "s/d", "Varies with device"}


def leer(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def fallo(fila):
    """Una app falla si trae error o si su rating quedó en s/d."""
    return bool(fila.get("error")) or num(fila.get("rating")) is None


def dia_anterior(carpeta, hoy):
    """Devuelve la fecha del archivo android más reciente anterior a hoy, o None."""
    fechas = []
    for p in glob.glob(os.path.join(carpeta, "datos_*.csv")):
        nombre = os.path.basename(p)
        if nombre.endswith("_ios.csv"):
            continue
        f = nombre[len("datos_"):-len(".csv")]
        if f < hoy:
            fechas.append(f)
    return max(fechas) if fechas else None


def actualizar_versiones(carpeta, hoy, plataforma, filas, version_de):
    """Registra cada versión vista por primera y última vez. Devuelve las filas nuevas."""
    path = os.path.join(carpeta, VERSIONES)
    historial = leer(path)
    ultima = {}
    for r in historial:
        ultima[(r["plataforma"], r["nombre"])] = r
    nuevas = []
    primer_registro = not historial
    for f in filas:
        if fallo(f):
            continue
        v = version_de(f)
        if v in NO_ES_VERSION:
            continue
        clave = (plataforma, f["nombre"])
        previa = ultima.get(clave)
        if previa and previa["version"] == v:
            previa["visto_hasta"] = hoy
        else:
            nueva = {"plataforma": plataforma, "nombre": f["nombre"], "version": v,
                     "visto_desde": hoy, "visto_hasta": hoy}
            historial.append(nueva)
            ultima[clave] = nueva
            if not primer_registro:
                nuevas.append((f["nombre"], v))
    campos = ["plataforma", "nombre", "version", "visto_desde", "visto_hasta"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(historial)
    return nuevas


def comparar(hoy_filas, ayer_filas):
    cambios_version, cambios_rating, bajan_5 = [], [], []
    ayer = {r["nombre"]: r for r in ayer_filas}
    for f in hoy_filas:
        p = ayer.get(f["nombre"])
        if not p:
            continue
        if f.get("version") not in NO_ES_VERSION and p.get("version") not in NO_ES_VERSION \
                and f["version"] != p["version"]:
            cambios_version.append((f["nombre"], p["version"], f["version"]))
        r1, r0 = num(f.get("rating")), num(p.get("rating"))
        if r1 is not None and r0 is not None and abs(r1 - r0) >= UMBRAL_CAMBIO_RATING:
            cambios_rating.append((f["nombre"], r0, r1))
        h1, h0 = num(f.get("hist_5")), num(p.get("hist_5"))
        if h1 is not None and h0 is not None and h1 < h0:
            bajan_5.append((f["nombre"], int(h0 - h1)))
    return cambios_version, cambios_rating, bajan_5


def tabla(titulo, filas, cabecera):
    if not filas:
        return f"### {titulo}\nSin cambios.\n\n"
    out = [f"### {titulo}", "| " + " | ".join(cabecera) + " |", "|" + "---|" * len(cabecera)]
    out += ["| " + " | ".join(str(x) for x in fila) + " |" for fila in filas]
    return "\n".join(out) + "\n\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hoy", required=True)
    ap.add_argument("--carpeta", default="diaria")
    ap.add_argument("--umbral-fallos", type=int, default=5)
    ap.add_argument("--verificar", action="store_true")
    args = ap.parse_args()

    hoy_android = leer(os.path.join(args.carpeta, f"datos_{args.hoy}.csv"))
    hoy_ios = leer(os.path.join(args.carpeta, f"datos_{args.hoy}_ios.csv"))
    if not hoy_android:
        print(f"::error::No existe la captura de {args.hoy} en {args.carpeta}/")
        sys.exit(1)

    fallos_android = [f["nombre"] for f in hoy_android if fallo(f)]
    fallos_ios = [f["nombre"] for f in hoy_ios if f.get("error") and f.get("error") != ""]
    n_fallos = len(fallos_android)

    if args.verificar:
        print(f"Apps con fallo en Android: {n_fallos} (umbral {args.umbral_fallos})")
        if n_fallos > args.umbral_fallos:
            print(f"::error::Demasiados fallos en la captura diaria: {n_fallos}")
            sys.exit(1)
        return

    anterior = dia_anterior(args.carpeta, args.hoy)
    ayer_android = leer(os.path.join(args.carpeta, f"datos_{anterior}.csv")) if anterior else []
    ayer_ios = leer(os.path.join(args.carpeta, f"datos_{anterior}_ios.csv")) if anterior else []

    cv_a, cr_a, b5_a = comparar(hoy_android, ayer_android)
    cv_i, cr_i, _ = comparar(hoy_ios, ayer_ios)

    nuevas_a = actualizar_versiones(args.carpeta, args.hoy, "android", hoy_android, lambda f: f.get("version"))
    nuevas_i = actualizar_versiones(args.carpeta, args.hoy, "ios", hoy_ios, lambda f: f.get("version"))

    texto = [f"# Captura diaria {args.hoy}",
             f"Comparada con: {anterior or 'sin captura previa'}",
             f"Apps capturadas (Android): {len(hoy_android) - n_fallos} de {len(hoy_android)}",
             f"Apps capturadas (iOS): {len(hoy_ios) - len(fallos_ios)} de {len(hoy_ios)}",
             ""]
    texto.append(tabla("Fallos en Android", [(n,) for n in fallos_android], ["App"]))
    if not anterior:
        texto.append("Primer día de captura: se registran las versiones actuales, sin comparación.\n\n")
    texto.append(tabla("Versiones nuevas detectadas (Android)",
                       [(n, v) for n, v in nuevas_a], ["App", "Versión"]))
    texto.append(tabla("Versiones nuevas detectadas (iOS)",
                       [(n, v) for n, v in nuevas_i], ["App", "Versión"]))
    texto.append(tabla("Cambios de versión frente al día anterior (Android)",
                       cv_a, ["App", "Antes", "Ahora"]))
    texto.append(tabla(f"Cambios de rating de {UMBRAL_CAMBIO_RATING} o más (Android)",
                       cr_a, ["App", "Antes", "Ahora"]))
    texto.append(tabla("Calificaciones de 5★ que bajaron (Android)",
                       b5_a, ["App", "Calificaciones que bajaron"]))
    resumen = "\n".join(texto)

    destino = os.environ.get("GITHUB_STEP_SUMMARY")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write(resumen + "\n")
    print(resumen)


if __name__ == "__main__":
    main()
