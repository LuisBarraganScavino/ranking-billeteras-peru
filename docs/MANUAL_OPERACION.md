# Manual de operación — Ranking de billeteras digitales Perú

Este manual describe qué procesos corren, cuándo, dónde están y qué debe revisar Luis cada vez. Es la referencia operativa del ranking; el README del repositorio describe el código.

**Regla general de horario:** todas las horas están en **hora de Lima (UTC-5, sin horario de verano)**. Todo proceso debe estar listo **a más tardar a las 08:00** de su día. GitHub no es confiable para lanzar procesos a una hora exacta, así que los disparos los hace un **CRON externo** que llama al workflow (ver sección 4).

## 1. Procesos y calendario

| Proceso | Qué hace | Cuándo (Lima) | Cómo se dispara | Dónde queda el resultado |
|---|---|---|---|---|
| Captura mensual | Extrae rating, reseñas, instalaciones, versión, iconos y calidad de servicio (Android y iOS) | Último día de cada mes, 06:00 | CRON externo → `ranking-mensual.yml` con `programado=true` | Raíz del repo: `datos_AAAA-MM.csv`, `datos_AAAA-MM_ios.csv`, `iconos_AAAA-MM.json`, `calidad_servicio_AAAA-MM.csv` |
| Captura diaria de metadatos | Versión, fecha de actualización, novedades, rating e histograma, sin reseñas | Todos los días, 05:00 | CRON externo → `captura-diaria.yml` (en revisión, PR #10) | Carpeta `diaria/` |
| Captura semanal de reseñas | Metadatos completos más muestra de 200 reseñas por app | Lunes, 04:30 | CRON externo → `ranking-semanal.yml` | Carpeta `semanal/` |
| Diagnóstico de Google Play | Consulta fichas con rating o fecha vacíos, para investigar | A demanda | Manual (`diagnostico-play.yml`) | Artefacto descargable en la ejecución |
| Carga mensual al sitio | Carga el mes oculto en la base de datos | Día 1, 10:15 (según manual del sitio) | Sitio (FinPodium-Web) | Base de datos del sitio |
| Carga de capturas semanales al sitio | Carga las capturas semanales para el plan Corporativo | Lunes, hora por confirmar (ver sección 6) | Sitio (FinPodium-Web) | Base de datos del sitio |
| Publicación del mes | Luis revisa y publica el mes en `/admin` | Después de la carga, cuando esté aprobado | Manual | finpodium.com |
| Ranking, artículo y radar | Tablas, hallazgos, artículo, posts y radar de mercado | Día 1 o 2 del mes, después de la extracción | Manual, con el proyecto de Claude "FinPodium" | Proyecto de Claude y borradores para revisión |

**Orden del mes:** captura mensual (último día, 06:00) → carga oculta en el sitio (día 1, 10:15) → revisión y publicación en `/admin` → ranking, artículo y posts en el proyecto de Claude → aprobación de Luis antes de publicar en redes.

## 2. Ubicación de todo

- **Datos y extractor:** repositorio `LuisBarraganScavino/ranking-billeteras-peru` (público). Archivos clave: `extract_ranking.py`, `catalogo_billeteras_peru.csv`, `requirements.txt`, carpetas `semanal/` y `diaria/`.
- **Workflows:** pestaña *Actions* del repositorio de datos, en la carpeta `.github/workflows/`.
- **Sitio:** repositorio `LuisBarraganScavino/FinPodium-Web` (privado), publicado en finpodium.com (Railway), con base de datos en Supabase. La documentación operativa del sitio está en `docs/MANUAL_OPERACION.md` de ese repositorio.
- **Proyecto de Claude:** "FinPodium", con las instrucciones del ranking, el manual de marca y los borradores mensuales.
- **Redes:** LinkedIn de FinPodium, X @FinPodium y Canal de WhatsApp.

## 3. Reglas de operación

1. **Horas en Lima.** Ningún proceso se programa en UTC. Si un workflow tiene un `cron` en UTC, es un respaldo y no define el horario oficial.
2. **Listo a las 08:00.** Si una captura no llega a las 08:00, se revisa antes de la carga.
3. **No sobrescribir por accidente.** Los workflows no reemplazan un archivo que ya existe. Para volver a procesar un día o un mes, hay que marcar la casilla **sobrescribir** al lanzarlo a mano.
4. **El catálogo lo decide Luis.** Altas, bajas y cambios de `app_id` se documentan en `cambios_catalogo.md` del proyecto de Claude.
5. **Nada se publica sin aprobación de Luis.** Los borradores del artículo, los posts y el mensaje a Fintek Club siempre pasan por revisión.
6. **Cifras verificadas.** Antes de publicar, cada cifra se contrasta con el CSV del mes.

## 4. Disparo de procesos (CRON externo)

Los procesos se disparan con un CRON externo que llama a la API de GitHub (`workflow_dispatch`) a la hora de la tabla. Para cada disparo se indica el workflow y, si aplica, el parámetro `programado=true` (mensual) o `sobrescribir=false` (por defecto).

**Pendiente de confirmar por Luis:** nombre del servicio de CRON, cuenta donde está configurado, token de acceso y la lista de disparos activos. Esta sección debe completarse antes de depender del flujo.

## 5. Procedimientos habituales

**Revisar una ejecución**
1. Entrar a *Actions* en el repositorio.
2. Elegir el workflow y la última ejecución.
3. Si está en rojo, abrir el paso que falló y leer el mensaje.
4. Si está en verde, revisar el resumen (en la captura diaria, incluye fallos y cambios de versión).

**Reprocesar un mes**
1. *Actions* → *Ranking mensual de billeteras* → *Run workflow*.
2. Escribir el mes en formato `AAAA-MM`.
3. Marcar **sobrescribir**.
4. Revisar la ejecución y el CSV resultante.

**Pausar un proceso**
1. *Actions* → elegir el workflow → menú de tres puntos → *Disable workflow*.
2. Para reactivarlo, usar *Enable workflow*.

**Agregar o retirar una app**
1. Editar `catalogo_billeteras_peru.csv` (solo con aprobación de Luis).
2. Registrar el cambio en `cambios_catalogo.md` del proyecto de Claude.
3. Confirmar en la siguiente captura que la app aparece o desaparece sin errores.

**Fallos frecuentes**
- *Una app sale con "s/d":* puede ser un `app_id` incorrecto, una app retirada o un fallo temporal de la tienda. Se revisa la columna `error` del CSV antes de reintentar.
- *"Varies with device" como versión:* la tienda no informa la versión. No es un error del extractor.
- *Más de 5 apps con fallo en la captura diaria:* la ejecución termina en rojo. Antes de reintentar, se revisa si hay una caída de la tienda o un bloqueo.
- *Faltan capturas de un día:* revisar si el CRON externo disparó el workflow y el historial de ejecuciones de Actions.

## 6. Discrepancias por resolver

- **Hora de la captura mensual en el README:** decía 9 am; el workflow está configurado para 06:00 (con el CRON externo, la hora oficial es 06:00).
- **Hora de la carga semanal:** el workflow comenta que la carga al sitio corre a las 06:00 del lunes; el manual del sitio dice 10:15. Hay que confirmar cuál aplica.
- **Horarios UTC en los YAML:** los `cron` de `ranking-semanal.yml` y `ranking-mensual.yml` siguen en UTC. Decidir si se eliminan o se mantienen como respaldo.
- **Dos "requirements" en la raíz:** solo queda `requirements.txt` de la raíz, con Pillow incluido (la copia de `.github/workflows/` ya se eliminó).
