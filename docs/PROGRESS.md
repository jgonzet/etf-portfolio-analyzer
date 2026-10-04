# Progress Log

## Next

1. #29 — Make /analyze report degraded data (omitted per-ETF datasets, stale cache, excluded ETFs in the 502). Primero decidir cómo se informa y después aplicarlo; el issue ya tiene varios hallazgos sumados.
2. #32 — Ollama silently truncates the concentration narration prompt (~10k tokens vs a 4096-token context). Condiciona #20 y #21.
3. #30 — Tell apart a failed sector lookup from a company with no sector ("Unknown")

Synced at: 38a5278

Entries before the 2026-10-03 summary of the slimming review (#31) are in [PROGRESS_ARCHIVE.md](PROGRESS_ARCHIVE.md); this file keeps the most recent ones.

## 2026-10-03 — Revisión de simplificación de la app: mantenimiento, limpieza y refactor (#31)

### Purpose

Recorrer la app y los issues abiertos buscando redundancia y sobre-ingeniería, para dejarla más simple sin perder robustez. Esta entrada resume toda la revisión; el detalle de cada cambio de código (con su verificación) quedó en las entradas del 2026-10-03 y anteriores, ahora en `docs/PROGRESS_ARCHIVE.md`.

### Input

El plan `docs/SLIMMING_REVIEW_PLAN.md`: siete etapas de lectura (mapa general, datos de entrada, métricas, narración, salida, periferia, issues), 18 candidatos de recorte (A a R) y listas de "cosas a verificar".

### Output

**Refactor (la app devuelve lo mismo):**
- Un solo helper de caché, con búsqueda, pedido, copia vieja y guardado, en lugar de cuatro copias (A).
- Un solo helper de nivel de sobre-exposición para sectores y holdings, con los umbrales de holdings como constantes con nombre (F).
- Los scripts `smoke_test.py` y `capture_analyze.py` comparten el arranque del servidor (P).

**Limpieza (se quitó lo que nadie usaba):**
- `valuation` queda solo con P/E: fuera P/B, P/S, P/CF, el detalle por ETF y el spread (C).
- Se eliminó la métrica `expense_ratio` y su dataset (D).
- Se sacó el campo `portfolio` del contexto de métricas (E).
- El log de corridas guarda solo el commit y un indicador `dirty`, sin el `diff` (J).
- Se borraron las plantillas de issues (Q) y el `.gitignore` bajó de 232 a 46 líneas (R).
- Antes, la respuesta de `/analyze` dejó de incluir el prompt de cada narración (I), y `PROGRESS.md` empezó a rotar al archivo (M).

**Herramientas y lenguaje:**
- `scripts/preview_narration.py --capture` arma el prompt desde una captura completa, para verlo al tamaño real (parte de L).
- Los mensajes de error del backend pasaron a inglés; los prompts y las respuestas del modelo siguen en español.

**Mantenido a propósito:** los tipos que parecen repetidos pero tienen otro rol (K), el código común al final de cada narrador (G), los dos registros parecidos (H) y el diagrama de arquitectura viejo, como ejemplo del actualizado (N).

**Cambios que se notan desde afuera:** la respuesta ya no trae `expense_ratio` ni `by_etf`/`spread` de valuation; el P/E ponderado del portfolio local pasó de 21.39 a 21.14 (dos ETFs se descartaban en silencio por un ratio en cero); cambiaron los textos de los mensajes de error; el log de corridas ya no guarda `diff` ni `untracked`.

### Logic

1. Se leyó cada capa y se anotó, por candidato, qué se gana, qué se pierde y qué se verifica.
2. Se decidió de a uno con el usuario; nada se aplicó sin su confirmación.
3. Cada cambio de código se comparó contra el código anterior (corrido en un worktree temporal) sobre el portfolio local de ~150 holdings, con la caché congelada y sin LLM, y se corrió el smoke test contra el servidor real. Esa comparación encontró el cambio de P/E.
4. Los hallazgos que no eran recortes se clasificaron: resueltos en la revisión, sumados a issues existentes (#29, #28, #24, #16), issues nuevos, o a la lista de seguimiento.

### Important assumptions

- Salvo lo señalado arriba, los recortes no cambian lo que devuelve la app.
- Los fixtures de datos reales y el historial de git se resuelven en #24; el truncamiento del prompt de concentración, en #32; los datos degradados, en #29 (otra sesión).
- Excepción de esta rotación: al archivar quedó solo esta entrada (la regla deja 5). Fue decisión del usuario para que el resumen no quede rodeado de entradas parciales.

### Location

- Plan y resultado: `docs/SLIMMING_REVIEW_PLAN.md` (sección "Outcome"). Decisiones: `docs/DECISIONS.md` (entradas del 2026-10-03).
- Commits: de `ece74ca` a `b87e97c` (28 commits, de código y de documentación).

### Tests

- Al final: 149 tests verdes y `uv run mypy` sin errores (eran 140 al empezar). El método de verificación real fue la comparación contra el código anterior y el smoke test contra el servidor real.

### Issues

- Cerrado por esta unidad: #31.
- Creados: #34 (servidor trabado por `build_context` y caché sin candado), #35 (archivos subidos inválidos con un 400 claro) y #36 (lista de seguimiento de hallazgos menores).
