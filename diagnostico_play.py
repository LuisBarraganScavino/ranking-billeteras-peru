#!/usr/bin/env python3
"""Diagnóstico de campos vacíos en Google Play (rating y fecha de actualización).

Toma de un datos_AAAA-MM.csv las apps que salieron con rating o fecha de
actualización en s/d, consulta cada ficha con google-play-scraper y guarda, tal
como los devuelve la librería, los campos relevantes en
diagnostico/diagnostico_play_AAAA-MM-DD.json.

No modifica ningún dato del ranking. Sirve para confirmar por qué la librería
no trae un campo y para comprobar si lastUpdatedOn trae la fecha visible.

Uso:
  python diagnostico_play.py --desde datos_2026-11.csv
"""
import argparse
import csv
import datetime
import json
import os
import time
from zoneinfo import ZoneInfo

from google_play_scraper import app as gplay_app

LIMA = ZoneInfo("America/Lima")
LANG = "es"
COUNTRY = "pe"
PAUSA_SEG = 1.0
CAMPOS = ["score", "ratings", "installs", "realInstalls", "updated",
          "lastUpdatedOn", "version", "released", "free", "histogram"]


def apps_a_revisar(archivo):
    """Apps sin error de extracción que salieron con rating o fecha de actualización en s/d."""
    with open(archivo, newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila.get("error"):
                continue
            rating_vacio = fila["rating"].strip().lower() == "s/d"
            fecha_vacia = fila["fecha_actualizacion"].strip().lower() == "s/d"
            if rating_vacio or fecha_vacia:
                yield fila["nombre"], fila["app_id_android"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--desde", required=True, help="CSV de datos del mes (datos_AAAA-MM.csv)")
    ap.add_argument("--salida", default="diagnostico", help="Carpeta de salida (por defecto: diagnostico/)")
    args = ap.parse_args()

    ahora = datetime.datetime.now(LIMA)
    resultados = []
    for nombre, app_id in apps_a_revisar(args.desde):
        registro = {"nombre": nombre, "app_id": app_id, "consultado_en": ahora.isoformat(timespec="seconds")}
        try:
            datos = gplay_app(app_id, lang=LANG, country=COUNTRY)
            registro.update({campo: datos.get(campo) for campo in CAMPOS})
            registro["error"] = None
        except Exception as e:  # noqa: BLE001 - el diagnóstico registra el fallo y sigue
            registro["error"] = f"{type(e).__name__}: {e}"
        resultados.append(registro)
        print(f"{nombre[:34]:34} score={registro.get('score')} ratings={registro.get('ratings')} "
              f"updated={registro.get('updated')} lastUpdatedOn={registro.get('lastUpdatedOn')!r} "
              f"error={registro['error']}")
        time.sleep(PAUSA_SEG)

    os.makedirs(args.salida, exist_ok=True)
    ruta = os.path.join(args.salida, f"diagnostico_play_{ahora.date().isoformat()}.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2, default=str)
    print(f"Apps revisadas: {len(resultados)}. Resultado: {ruta}")


if __name__ == "__main__":
    main()
