# Ranking de billeteras digitales Perú — extractor de datos

Big Data S.A.C. extrae de Google Play (Android) y App Store (iOS) los datos de las billeteras y apps financieras peruanas del catálogo, para alimentar el ranking mensual de FinPodium.

**El extractor solo obtiene datos crudos.** Los cálculos (rating ponderado, tendencia, score, tercios y hallazgos) se hacen en el proyecto de Claude "FinPodium", a partir de los archivos que produce este repositorio.

**Para operar el ranking, ver [docs/MANUAL_OPERACION.md](docs/MANUAL_OPERACION.md):** procesos, horarios, ubicación de cada pieza y procedimientos.

## Archivos principales

| Archivo o carpeta | Qué es |
|---|---|
| `extract_ranking.py` | Extractor. Modo mensual (por defecto), modo semanal (`--semanal`) y modo sin reseñas (`--semanal --sin-resenas`). |
| `catalogo_billeteras_peru.csv` | Apps a monitorear, con su `app_id` de Android e iOS. |
| `requirements.txt` | Dependencias de Python. |
| `diagnostico_play.py` | Consulta fichas de Google Play con datos vacíos, para investigar. |
| `datos_AAAA-MM.csv`, `datos_AAAA-MM_ios.csv` | Captura mensual de Android e iOS. |
| `iconos_AAAA-MM.json` | Iconos de las apps, en base64 y reducidos a 128 px. |
| `calidad_servicio_AAAA-MM.csv` | Respuesta a las reseñas de 1★ (solo Android, 20 reseñas recientes por app). |
| `semanal/` | Capturas semanales con histograma, novedades y muestra de reseñas. |
| `diaria/` | Captura diaria de metadatos (en revisión). |
| `.github/workflows/` | Workflows de GitHub Actions. |
| `docs/MANUAL_OPERACION.md` | Manual de operación. |

## Puesta en marcha (una sola vez)

1. Verificar en *Settings → Actions → General → Workflow permissions* que esté marcado **Read and write permissions**. Los workflows necesitan esto para guardar sus archivos.
2. Verificar que el catálogo esté al día en `catalogo_billeteras_peru.csv`.
3. Ejecutar una vez el workflow mensual a mano (*Actions → Ranking mensual de billeteras → Run workflow*) y revisar que aparezcan los cuatro archivos del mes.

## Uso local (opcional)

```bash
pip install -r requirements.txt
python extract_ranking.py --month 2026-11           # mensual del mes indicado
python extract_ranking.py --semanal --sin-resenas   # captura diaria de metadatos
python extract_ranking.py --semanal                 # captura semanal con reseñas
```

Las fechas y los meses se calculan en hora de Lima.

## Notas y limitaciones

- **Android** usa `google-play-scraper`, una librería no oficial que lee la página pública de Play Store. Si Google cambia esa página, algunas apps pueden quedar en "s/d" con el motivo en la columna `error`. El script no se detiene por eso.
- **iOS** usa la API pública de Apple (`itunes.apple.com/lookup`), más estable.
- **Instalaciones**: Google publica rangos (por ejemplo, "500.000+"). La cifra exacta (`instalaciones_reales`) es la acumulada desde el lanzamiento, no usuarios activos.
- **Versiones**: la tienda solo muestra la versión vigente en el momento de la consulta. Las versiones intermedias se detectan por las reseñas o por capturas frecuentes.
- **Errores**: una app que falla se marca "s/d" en su fila y el proceso sigue. Revisar la columna `error` de vez en cuando; si una app falla todos los meses, puede haber cambiado de `app_id` o haber sido retirada.
