# Captura diaria de metadatos (prueba de 2 semanas)

**Qué es:** cada día, a las 05:00 hora de Lima, se consulta Google Play y App Store para las apps del catálogo y se guardan: versión, fecha de actualización, notas de la versión, rating, número de calificaciones e histograma de 1 a 5 estrellas. **No incluye reseñas** (esas siguen en la captura semanal).

**Qué NO es:** no alimenta el ranking mensual, los artículos ni el dashboard. Es una prueba para entender cómo reacciona Google Play y para detectar versiones que duran menos de una semana.

## Archivos

- `datos_AAAA-MM-DD.csv` (Android) y `datos_AAAA-MM-DD_ios.csv` (iOS): captura de cada día.
- `versiones.csv`: historial de versiones. Por cada app y plataforma, `visto_desde` es la primera captura que mostró esa versión y `visto_hasta` la última. **No es la fecha real de publicación**: si una versión salió y se reemplazó entre dos días, no aparece.

## Cómo revisar el resultado

En la pestaña **Actions** → **Captura diaria de metadatos** → última ejecución, el resumen muestra:

- Apps que no se pudieron capturar.
- Versiones nuevas detectadas.
- Cambios de versión y de rating frente al día anterior.
- Calificaciones de 5★ que bajaron.

Si la ejecución falla, es porque más de 5 apps de Android no se pudieron capturar ese día. GitHub envía un correo automático.

## Criterios para dar por buena la prueba (2 semanas)

1. Al menos 95 % de las apps de Android capturadas cada día.
2. Sin bloqueos ni errores repetidos de Google Play.
3. Las versiones detectadas coinciden con las que aparecen en las reseñas de la captura semanal.
4. Revisar los casos de "Varies with device" y de versiones que parecen de otra plataforma antes de usarlos.

## Cómo pausar

En **Actions** → **Captura diaria de metadatos** → menú de tres puntos → **Disable workflow**. Para reactivarla, la misma opción de **Enable workflow**.
