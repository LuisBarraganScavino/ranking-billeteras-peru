#!/usr/bin/env python3
"""
Extractor mensual de ratings de billeteras digitales Perú
Big Data S.A.C. — Ranking Mensual de Billeteras Digitales Perú

Lee catalogo_billeteras_peru.csv (nombre, institucion, servicio, app_id_android, app_id_ios)
y genera cuatro archivos con la extracción del mes:
  - datos_YYYY-MM.csv            (Android / Google Play: rating, reseñas, instalaciones,
                                   categoría, desarrollador, versión publicada, fechas de
                                   lanzamiento/actualización, precio)
  - datos_YYYY-MM_ios.csv        (iOS / App Store: mismos campos donde aplica)
  - iconos_YYYY-MM.json          (icono de cada app en base64, listo para incrustar en el
                                   dashboard sin depender de cargar imágenes externas)
  - calidad_servicio_YYYY-MM.csv (Android: de las reseñas de 1★ más recientes, cuántas tienen
                                   respuesta del desarrollador y en cuántos días — insumo para
                                   la sección PRO "Calidad de Servicio")

Fuentes:
  - Android: librería no oficial `google-play-scraper` (lee el HTML público de Play Store),
    tanto para la ficha de la app (`app`) como para las reseñas (`reviews`).
  - iOS: API oficial y gratuita de Apple `itunes.apple.com/lookup`. Apple no expone
    públicamente las respuestas de los desarrolladores a reseñas de apps de terceros (solo el
    propio dueño de la app puede verlas vía App Store Connect), así que "Calidad de Servicio"
    solo existe para Android.

Regla del proyecto: nunca se inventa un dato. Si una app falla (id incorrecto, app
retirada de la tienda, error de red) se marca "s/d" en esa fila y el proceso continúa
con las demás — un solo fallo nunca detiene la corrida completa. Lo mismo aplica al
icono: si no se puede descargar o procesar, esa app simplemente no aparece en el JSON
de iconos y el dashboard usa un avatar de respaldo.

Modo semanal (captura para detectar patrones de comportamiento; lo corre ranking-semanal.yml cada lunes):
  python extract_ranking.py --semanal
  Solo Android e iOS (rating, reseñas, instalaciones, versión). No descarga iconos ni mide calidad de servicio
  (eso sigue siendo mensual). Escribe semanal/datos_AAAA-MM-DD.csv y semanal/datos_AAAA-MM-DD_ios.csv con las
  mismas columnas de los archivos mensuales, más las variables que explican las variaciones de rating:
    Android: distribución de estrellas (hist_1..hist_5) y texto de «novedades» de la versión.
    iOS: versión y texto de «novedades».
  Además escribe semanal/resenas_AAAA-MM-DD.csv con una muestra de las reseñas más recientes de Android (todas las
  estrellas: fecha, estrellas, versión de la app, si el desarrollador respondió). No guarda el nombre de quien reseña.
  Con esa muestra la base detecta campañas de reseñas (muchas reseñas nuevas sin instalaciones nuevas) y reseñas
  que desaparecen entre una semana y otra. Para otro país, ver el README.

Uso:
  python extract_ranking.py                  # usa el mes actual (hora de Lima)
  python extract_ranking.py --month 2026-08   # fuerza un mes (pruebas / backfill)
  python extract_ranking.py --semanal         # captura semanal (carpeta semanal/)
"""
import argparse
import csv
import datetime
from zoneinfo import ZoneInfo
import io
import json
import os
import re
import sys
import time

import requests
from google_play_scraper import app as gplay_app
from google_play_scraper import reviews as gplay_reviews
from google_play_scraper import Sort as gplay_sort
from google_play_scraper.exceptions import NotFoundError

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:  # el script sigue funcionando sin iconos si falta Pillow
    HAS_PIL = False

CATALOG_PATH = "catalogo_billeteras_peru.csv"
COUNTRY = "pe"
LANG = "es"
REQUEST_DELAY_SECONDS = 1.5  # pausa entre llamadas para no saturar las tiendas
ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
ICON_MAX_SIZE = 128  # px — icono reducido para que el JSON no pese demasiado
RESENAS_1ESTRELLA_COUNT = 20  # cuántas reseñas de 1★ más recientes se analizan por app

ANDROID_FIELDS = ["nombre", "institucion", "servicio", "app_id_android",
                   "rating", "num_resenas", "instalaciones", "instalaciones_reales",
                   "categoria", "desarrollador", "version", "es_gratis", "fecha_lanzamiento",
                   "fecha_actualizacion", "fecha_extraccion", "error"]
IOS_FIELDS = ["nombre", "institucion", "servicio", "app_id_ios",
              "rating", "num_resenas", "categoria", "desarrollador", "es_gratis",
              "fecha_lanzamiento", "fecha_actualizacion_version",
              "fecha_extraccion", "error"]
# Solo en la captura semanal (los CSV mensuales no cambian): variables que explican las variaciones de rating
ANDROID_FIELDS_SEMANAL = ANDROID_FIELDS + ["hist_1", "hist_2", "hist_3", "hist_4", "hist_5", "novedades"]
IOS_FIELDS_SEMANAL = IOS_FIELDS + ["version", "novedades"]
RESENAS_FIELDS = ["nombre", "app_id_android", "resena_id", "estrellas", "fecha_resena", "version_app",
                  "util", "respondida", "fecha_respuesta", "texto", "fecha_extraccion"]
RESENAS_MUESTRA_COUNT = 200   # reseñas más recientes por app (todas las estrellas) en la captura semanal
RESENAS_TEXTO_MAX = 300       # caracteres máximos que se guardan del texto de cada reseña
CALIDAD_FIELDS = ["nombre", "institucion", "servicio", "app_id_android",
                   "resenas_1estrella_analizadas", "resenas_1estrella_respondidas",
                   "pct_respondidas", "tiempo_respuesta_promedio_dias",
                   "fecha_extraccion", "error"]


# Todas las fechas del proyecto usan la hora de Lima (UTC-5, sin horario de verano), no la del servidor de GitHub (UTC).
LIMA = ZoneInfo("America/Lima")


def hoy_lima():
    return datetime.datetime.now(LIMA).date()


def load_catalog(path=CATALOG_PATH):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def is_empty(value):
    return not value or value.strip().lower() in ("", "s/d", "sd", "n/a")


MESES = {"jan": 1, "ene": 1, "feb": 2, "mar": 3, "apr": 4, "abr": 4, "may": 5, "jun": 6,
         "jul": 7, "aug": 8, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dec": 12, "dic": 12}


def fecha_desde_texto(texto):
    """Convierte 'Aug 14, 2026' o '14 ago 2026' (texto de la ficha) a AAAA-MM-DD. None si no se reconoce."""
    if not isinstance(texto, str):
        return None
    t = texto.strip().lower()
    m = re.match(r"^([a-z]{3})\.? (\d{1,2}),? (\d{4})$", t)          # inglés: aug 14, 2026
    if m:
        mes, dia, anio = m.group(1), m.group(2), m.group(3)
    else:
        m = re.match(r"^(\d{1,2}) (?:de )?([a-z]{3})\.? (\d{4})$", t)  # español: 14 ago 2026
        if not m:
            return None
        dia, mes, anio = m.group(1), m.group(2), m.group(3)
    num = MESES.get(mes)
    if not num:
        return None
    try:
        return datetime.date(int(anio), num, int(dia)).isoformat()
    except ValueError:
        return None


def fetch_android(app_id):
    """Devuelve un dict con los datos de Android para un app_id, o error si falla."""
    if is_empty(app_id):
        return {"error": "sin app_id"}
    try:
        data = gplay_app(app_id, lang=LANG, country=COUNTRY)
        updated_ts = data.get("updated")
        fecha_actualizacion = None
        if updated_ts:
            try:
                fecha_actualizacion = datetime.datetime.fromtimestamp(updated_ts, LIMA).date().isoformat()
            except (OverflowError, OSError, TypeError, ValueError):
                fecha_actualizacion = None
        if fecha_actualizacion is None:
            # Con algunas apps (versión «Varies with device») el campo numérico llega vacío;
            # la fecha visible de la ficha sí viene en lastUpdatedOn.
            fecha_actualizacion = fecha_desde_texto(data.get("lastUpdatedOn"))
        return {
            "rating": data.get("score"),
            "num_resenas": data.get("ratings"),        # nº total de calificaciones
            "instalaciones": data.get("installs"),      # ej. "500,000+" (rango, no exacto)
            "instalaciones_reales": data.get("realInstalls"),  # cifra exacta que reporta Play Store
            "categoria": data.get("genre"),
            "desarrollador": data.get("developer"),
            "version": data.get("version"),
            "es_gratis": data.get("free"),
            "fecha_lanzamiento": data.get("released"),
            "fecha_actualizacion": fecha_actualizacion,
            "icono_url": data.get("icon"),
            "histograma": data.get("histogram"),        # [nº de 1★, 2★, 3★, 4★, 5★]
            "novedades": data.get("recentChanges"),     # texto de «novedades» de la versión
            "error": None,
        }
    except NotFoundError:
        return {"error": "app no encontrada (retirada de la tienda o app_id incorrecto)"}
    except Exception as e:  # noqa: BLE001 - cualquier fallo se registra y no detiene la corrida
        return {"error": f"error: {e}"}


def fetch_ios(app_id):
    """Devuelve un dict con los datos de iOS para un app_id numérico de iTunes, o error si falla."""
    if is_empty(app_id):
        return {"error": "sin app_id"}
    try:
        resp = requests.get(
            ITUNES_LOOKUP_URL,
            params={"id": app_id, "country": COUNTRY},
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("resultCount"):
            return {"error": "app no encontrada en storefront PE"}
        result = payload["results"][0]

        def fecha(v):
            return v.split("T")[0] if v else None

        return {
            "rating": result.get("averageUserRating"),
            "num_resenas": result.get("userRatingCount"),
            "categoria": result.get("primaryGenreName"),
            "desarrollador": result.get("sellerName"),
            "es_gratis": (result.get("price") == 0),
            "fecha_lanzamiento": fecha(result.get("releaseDate")),
            "fecha_actualizacion_version": fecha(result.get("currentVersionReleaseDate")),
            "icono_url": result.get("artworkUrl512") or result.get("artworkUrl100"),
            "version": result.get("version"),
            "novedades": result.get("releaseNotes"),
            "error": None,
        }
    except Exception as e:  # noqa: BLE001
        return {"error": f"error: {e}"}


def fetch_calidad_servicio(app_id, count=RESENAS_1ESTRELLA_COUNT):
    """Analiza las N reseñas de 1★ más recientes de una app en Google Play y mide qué
    porcentaje tiene respuesta del desarrollador y en cuántos días, en promedio.
    Solo Android: Apple no expone las respuestas de desarrolladores a reseñas de apps
    de terceros vía API pública. Nunca inventa un dato: si falla, se marca "s/d" con
    el motivo en la columna `error`, igual que el resto del extractor."""
    if is_empty(app_id):
        return {"error": "sin app_id"}
    try:
        result, _ = gplay_reviews(
            app_id,
            lang=LANG,
            country=COUNTRY,
            sort=gplay_sort.NEWEST,
            count=count,
            filter_score_with=1,
        )
        analizadas = len(result)
        if analizadas == 0:
            # La app no tiene reseñas de 1★ recientes — es un dato válido (buena señal),
            # no un fallo, así que no se marca "error".
            return {
                "resenas_analizadas": 0,
                "resenas_respondidas": 0,
                "pct_respondidas": None,
                "tiempo_respuesta_promedio_dias": None,
                "error": None,
            }
        respondidas = [r for r in result if r.get("replyContent")]
        tiempos_dias = []
        for r in respondidas:
            fecha_resena = r.get("at")
            fecha_respuesta = r.get("repliedAt")
            if fecha_resena and fecha_respuesta:
                delta_dias = (fecha_respuesta - fecha_resena).total_seconds() / 86400
                if delta_dias >= 0:  # descarta timestamps inconsistentes
                    tiempos_dias.append(delta_dias)
        tiempo_prom = sum(tiempos_dias) / len(tiempos_dias) if tiempos_dias else None
        return {
            "resenas_analizadas": analizadas,
            "resenas_respondidas": len(respondidas),
            "pct_respondidas": round(100 * len(respondidas) / analizadas, 2),
            "tiempo_respuesta_promedio_dias": round(tiempo_prom, 2) if tiempo_prom is not None else None,
            "error": None,
        }
    except NotFoundError:
        return {"error": "app no encontrada (retirada de la tienda o app_id incorrecto)"}
    except Exception as e:  # noqa: BLE001 - un fallo puntual no debe tumbar la corrida
        return {"error": f"error: {e}"}


def _limpiar_texto(v, maximo=None):
    """Texto en una sola línea (para CSV), sin saltos ni espacios repetidos, recortado."""
    if not v:
        return ""
    t = " ".join(str(v).split())
    return t[:maximo] if maximo else t


def _iso(dt):
    return dt.isoformat(timespec="seconds") if dt else ""


def fetch_resenas_muestra(app_id, count=RESENAS_MUESTRA_COUNT):
    """Muestra de las reseñas más recientes de una app de Google Play (todas las estrellas).
    Devuelve (lista_de_filas, error). No guarda el nombre de quien reseña. Si falla, devuelve
    ([], motivo) y la corrida sigue: nunca se inventa un dato."""
    if is_empty(app_id):
        return [], "sin app_id"
    try:
        result, _ = gplay_reviews(app_id, lang=LANG, country=COUNTRY, sort=gplay_sort.NEWEST, count=count)
        filas = []
        for r in result:
            if not r.get("reviewId") or r.get("score") is None:
                continue
            filas.append({
                "resena_id": r["reviewId"],
                "estrellas": r["score"],
                "fecha_resena": _iso(r.get("at")),
                "version_app": r.get("reviewCreatedVersion") or "",
                "util": r.get("thumbsUpCount") if r.get("thumbsUpCount") is not None else "",
                "respondida": "1" if r.get("replyContent") else "0",
                "fecha_respuesta": _iso(r.get("repliedAt")),
                "texto": _limpiar_texto(r.get("content"), RESENAS_TEXTO_MAX),
            })
        return filas, None
    except NotFoundError:
        return [], "app no encontrada (retirada de la tienda o app_id incorrecto)"
    except Exception as e:  # noqa: BLE001 - un fallo puntual no debe tumbar la corrida
        return [], f"error: {e}"


def descargar_icono_b64(url):
    """Descarga un icono, lo reduce a ICON_MAX_SIZE px y lo devuelve como data URI base64.
    Devuelve (b64_o_None, motivo_de_error_o_None) — nunca detiene la corrida ni el resto de
    la extracción, pero ahora sí reporta POR QUÉ falló cada icono (antes fallaba en silencio,
    lo que hacía imposible diagnosticar por qué el JSON de iconos salía vacío)."""
    if not url:
        return None, "sin URL de icono (ni Android ni iOS trajeron una)"
    if not HAS_PIL:
        return None, "Pillow no está disponible en este entorno (revisar 'pip install -r requirements.txt')"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        img.thumbnail((ICON_MAX_SIZE, ICON_MAX_SIZE), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        import base64
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}", None
    except Exception as e:  # noqa: BLE001 - un icono roto nunca debe tumbar la corrida
        return None, f"error: {e}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--month", default=None,
                         help="Mes a extraer en formato YYYY-MM (default: mes actual, hora de Lima).")
    parser.add_argument("--skip-icons", action="store_true",
                         help="No descargar iconos (corre más rápido, útil para pruebas).")
    parser.add_argument("--semanal", action="store_true",
                         help="Captura semanal: solo Android e iOS, sin iconos ni calidad de servicio; escribe en semanal/.")
    parser.add_argument("--sin-resenas", action="store_true",
                         help="Con --semanal: no toma la muestra de reseñas (corre más rápido; útil para pruebas).")
    parser.add_argument("--fecha", default=None,
                         help="Con --semanal: fecha de la captura YYYY-MM-DD (default: hoy, hora de Lima). Para pruebas.")
    args = parser.parse_args()
    semanal = args.semanal

    if args.fecha:
        try:
            datetime.datetime.strptime(args.fecha, "%Y-%m-%d")
        except ValueError:
            sys.exit(f"--fecha debe tener formato YYYY-MM-DD, recibido: {args.fecha}")

    if args.month:
        try:
            datetime.datetime.strptime(args.month, "%Y-%m")
        except ValueError:
            sys.exit(f"--month debe tener formato YYYY-MM, recibido: {args.month}")
        month_str = args.month
    else:
        month_str = hoy_lima().strftime("%Y-%m")

    catalog = load_catalog()
    fecha_extraccion = args.fecha or hoy_lima().isoformat()

    print(f"Pillow disponible (necesario para procesar iconos): {HAS_PIL}", flush=True)
    if not HAS_PIL:
        print("    -> Si esto dice False, revisa el paso 'Instalar dependencias' del workflow: "
              "algo impidió que Pillow se instalara pese a estar en requirements.txt.", flush=True)

    android_rows = []
    ios_rows = []
    calidad_rows = []
    resenas_rows = []
    iconos = {}

    for i, row in enumerate(catalog, start=1):
        nombre = row["nombre"]
        print(f"[{i}/{len(catalog)}] {nombre}", flush=True)

        a = fetch_android(row.get("app_id_android", ""))
        android_rows.append({
            "nombre": nombre,
            "institucion": row.get("institucion", ""),
            "servicio": row.get("servicio", ""),
            "app_id_android": row.get("app_id_android", ""),
            "rating": a.get("rating") if a.get("rating") is not None else "s/d",
            "num_resenas": a.get("num_resenas") if a.get("num_resenas") is not None else "s/d",
            "instalaciones": a.get("instalaciones") if a.get("instalaciones") is not None else "s/d",
            "instalaciones_reales": a.get("instalaciones_reales") if a.get("instalaciones_reales") is not None else "s/d",
            "categoria": a.get("categoria") or "s/d",
            "desarrollador": a.get("desarrollador") or "s/d",
            "version": a.get("version") or "s/d",
            "es_gratis": a.get("es_gratis") if a.get("es_gratis") is not None else "s/d",
            "fecha_lanzamiento": a.get("fecha_lanzamiento") or "s/d",
            "fecha_actualizacion": a.get("fecha_actualizacion") or "s/d",
            "fecha_extraccion": fecha_extraccion,
            "error": a.get("error") or "",
        })
        if semanal:
            h = a.get("histograma") or []
            # google-play-scraper devuelve [0, 0, 0, 0, 0] cuando no logra leer la distribución: eso es «sin dato», no «cero calificaciones»
            hist_valido = len(h) == 5 and all(x is not None for x in h) and sum(h) > 0
            for k in range(5):
                android_rows[-1][f"hist_{k + 1}"] = h[k] if hist_valido else "s/d"
            android_rows[-1]["novedades"] = _limpiar_texto(a.get("novedades"), 500) or "s/d"
        if a.get("error"):
            print(f"    Android: {a['error']}", flush=True)
        time.sleep(REQUEST_DELAY_SECONDS)

        if semanal and not args.sin_resenas and not a.get("error"):
            filas, err = fetch_resenas_muestra(row.get("app_id_android", ""))
            for fila in filas:
                resenas_rows.append({"nombre": nombre, "app_id_android": row.get("app_id_android", ""),
                                     "fecha_extraccion": fecha_extraccion, **fila})
            if err:
                print(f"    Muestra de reseñas: {err}", flush=True)
            time.sleep(REQUEST_DELAY_SECONDS)

        if not semanal:
            c = fetch_calidad_servicio(row.get("app_id_android", ""))
            calidad_rows.append({
                "nombre": nombre,
                "institucion": row.get("institucion", ""),
                "servicio": row.get("servicio", ""),
                "app_id_android": row.get("app_id_android", ""),
                "resenas_1estrella_analizadas": c.get("resenas_analizadas") if c.get("resenas_analizadas") is not None else "s/d",
                "resenas_1estrella_respondidas": c.get("resenas_respondidas") if c.get("resenas_respondidas") is not None else "s/d",
                "pct_respondidas": c.get("pct_respondidas") if c.get("pct_respondidas") is not None else "s/d",
                "tiempo_respuesta_promedio_dias": c.get("tiempo_respuesta_promedio_dias") if c.get("tiempo_respuesta_promedio_dias") is not None else "s/d",
                "fecha_extraccion": fecha_extraccion,
                "error": c.get("error") or "",
            })
            if c.get("error"):
                print(f"    Calidad de servicio: {c['error']}", flush=True)
            time.sleep(REQUEST_DELAY_SECONDS)

        b = fetch_ios(row.get("app_id_ios", ""))
        ios_rows.append({
            "nombre": nombre,
            "institucion": row.get("institucion", ""),
            "servicio": row.get("servicio", ""),
            "app_id_ios": row.get("app_id_ios", ""),
            "rating": b.get("rating") if b.get("rating") is not None else "s/d",
            "num_resenas": b.get("num_resenas") if b.get("num_resenas") is not None else "s/d",
            "categoria": b.get("categoria") or "s/d",
            "desarrollador": b.get("desarrollador") or "s/d",
            "es_gratis": b.get("es_gratis") if b.get("es_gratis") is not None else "s/d",
            "fecha_lanzamiento": b.get("fecha_lanzamiento") or "s/d",
            "fecha_actualizacion_version": b.get("fecha_actualizacion_version") or "s/d",
            "fecha_extraccion": fecha_extraccion,
            "error": b.get("error") or "",
        })
        if semanal:
            ios_rows[-1]["version"] = b.get("version") or "s/d"
            ios_rows[-1]["novedades"] = _limpiar_texto(b.get("novedades"), 500) or "s/d"
        if b.get("error") and not is_empty(row.get("app_id_ios", "")):
            print(f"    iOS: {b['error']}", flush=True)

        if not args.skip_icons and not semanal:
            icono_url = a.get("icono_url") or b.get("icono_url")
            if icono_url:
                b64, icon_err = descargar_icono_b64(icono_url)
                if b64:
                    iconos[nombre] = b64
                else:
                    print(f"    Icono: {icon_err}", flush=True)
                time.sleep(0.5)
            else:
                print("    Icono: sin URL (ni Android ni iOS trajeron un icono este mes)", flush=True)

        time.sleep(REQUEST_DELAY_SECONDS)

    if semanal:
        os.makedirs("semanal", exist_ok=True)
        android_path = os.path.join("semanal", f"datos_{fecha_extraccion}.csv")
        ios_path = os.path.join("semanal", f"datos_{fecha_extraccion}_ios.csv")
        with open(android_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=ANDROID_FIELDS_SEMANAL)
            writer.writeheader()
            writer.writerows(android_rows)
        with open(ios_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=IOS_FIELDS_SEMANAL)
            writer.writeheader()
            writer.writerows(ios_rows)
        if not args.sin_resenas:
            resenas_path = os.path.join("semanal", f"resenas_{fecha_extraccion}.csv")
            with open(resenas_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=RESENAS_FIELDS)
                writer.writeheader()
                writer.writerows(resenas_rows)
            print(f"Listo: {resenas_path} ({len(resenas_rows)} reseñas)")
        fallos_android = sum(1 for r in android_rows if r["error"])
        fallos_ios = sum(1 for r in ios_rows if r["error"] and not is_empty(r["app_id_ios"]))
        print(f"\nListo: {android_path} ({len(android_rows)} apps, {fallos_android} con error/s-d)")
        print(f"Listo: {ios_path} ({len(ios_rows)} apps, {fallos_ios} con error/s-d)")
        return

    android_path = f"datos_{month_str}.csv"
    ios_path = f"datos_{month_str}_ios.csv"
    iconos_path = f"iconos_{month_str}.json"
    calidad_path = f"calidad_servicio_{month_str}.csv"

    with open(android_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ANDROID_FIELDS)
        writer.writeheader()
        writer.writerows(android_rows)

    with open(ios_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=IOS_FIELDS)
        writer.writeheader()
        writer.writerows(ios_rows)

    with open(iconos_path, "w", encoding="utf-8") as f:
        json.dump(iconos, f)

    with open(calidad_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CALIDAD_FIELDS)
        writer.writeheader()
        writer.writerows(calidad_rows)

    fallos_android = sum(1 for r in android_rows if r["error"])
    fallos_ios = sum(1 for r in ios_rows if r["error"] and not is_empty(r["app_id_ios"]))
    fallos_calidad = sum(1 for r in calidad_rows if r["error"])
    print(f"\nListo: {android_path} ({len(android_rows)} apps, {fallos_android} con error/s-d)")
    print(f"Listo: {ios_path} ({len(ios_rows)} apps, {fallos_ios} con error/s-d)")
    print(f"Listo: {iconos_path} ({len(iconos)}/{len(catalog)} iconos descargados)")
    print(f"Listo: {calidad_path} ({len(calidad_rows)} apps, {fallos_calidad} con error/s-d)")


if __name__ == "__main__":
    main()
