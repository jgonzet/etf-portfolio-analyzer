# Progress Log

## Next

#31 (revisión de simplificación) quedó completa: todos los candidatos están
decididos y los hallazgos se repartieron en issues (ver "Outcome" en
`docs/SLIMMING_REVIEW_PLAN.md`); solo falta cerrarla en GitHub. Sigue #29:
decidir cómo informa `/analyze` los datos degradados (ETFs descartados en
silencio, caché viejo servido sin avisar, 502 genérico) y aplicarlo; ya tiene
varios hallazgos sumados. Después #30 y #32 (Ollama trunca sin avisar el prompt
de concentración, lo que condiciona #20 y #21).

Synced at: 2c8895b

Entries before 2026-09-30 are in [PROGRESS_ARCHIVE.md](PROGRESS_ARCHIVE.md); this file keeps the most recent ones.

## 2026-09-30 — Narrate holding concentration (third Fase 2 insight)

### Purpose

Tercer insight narrado de Fase 2 (después de sector_exposure y overlap): implementar la narración LLM para `concentration`, cerrando el issue #4. La métrica ya estaba calculada desde antes (`app/metrics/concentration.py`); acá se agrega la capa de narración que faltaba, siguiendo la forma que `app/narration/__init__.py` documenta como convención fija.

### Input

`enriched` (el dict fusionado de `app/metrics/registry.py::run_all`) — este insight lee `concentration: ConcentrationResult` (`holdings`, cada uno con `portfolio_overweight_level`/`sector_overweight_level` ya calculados).

### Output

`AnalyzeResponse.narration["concentration"]: LLMAnalysis` — una entrada más en el dict de narración, sumada a `"sector_exposure"` y `"overlap"`.

### Logic

1. `app/narration/concentration.py::build_prompt(enriched)` arma el texto del prompt adaptado del borrador cerrado en `docs/INSIGHTS.md` §3: cada holding con sector, exposición USD, % del portafolio, % del sector, `etf_count` y ambos niveles de sobre-exposición ya calculados.
2. `narrate(enriched)` corta camino devolviendo `registry.NO_DATA_ANALYSIS` si `enriched["concentration"]["holdings"]` está vacío o ausente, misma convención que `sector_exposure.py`/`overlap.py` — sin llamar a Ollama en ese caso.
3. El prompt se validó a mano contra `tests/fixtures/concentration_narration.py`, un fixture congelado con datos reales capturados de una corrida contra `data/Portfolio Thunderhound - Portafolio.csv` (el mismo portafolio ya usado para sector_exposure y overlap) — corriendo `scripts/preview_narration.py concentration` contra el Ollama local.
4. `scripts/smoke_test.py` ahora chequea disponibilidad de narración (`available: True`) para `sector_exposure`, `overlap` y `concentration` en la misma corrida contra `/analyze`.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §3 — no se reescribió el contenido/criterio, solo se formatearon los datos reales en el texto. Es intencional para esta primera ronda (ver `## Next`); el ajuste de wording queda para una segunda vuelta.
- El fixture congelado (`tests/fixtures/concentration_narration.py`) trae 5 holdings reales de Thunderhound, recortados a mano de los 150 que devuelve esa corrida completa, eligiendo filas que ejerciten las tres ramas del prompt: dos `"high"` (NVDA, AAPL) para probar la priorización entre varias, una `"moderate"`/sector `"high"` (AMZN) para el caso "la concentración del sector es en realidad una sola empresa", y dos `"normal"`/`"moderate"` de contraste (2330.TW, RY).
- Todas las filas de Thunderhound tienen `etf_count: 1` (portafolio de ETFs de país único con casi ningún holding compartido, misma propiedad que ya documentó el fixture de `overlap`) — la regla de desempate "priorizar las que aparecen en pocos ETFs" nunca se ejercita con un caso real `etf_count > 1` en este fixture. La rama con `etf_count` mayor a 1 no quedó congelada en ningún fixture del repo (sí aparece en corridas contra `data/sample.csv`, VOO+QQQ, pero esa combinación no tuvo ningún holding `"high"`/`"moderate"` al capturarla el 2026-09-30, así que tampoco sirvió como fixture).

### Location

- `app/narration/concentration.py` (nuevo)
- `tests/fixtures/concentration_narration.py` (nuevo)
- `scripts/smoke_test.py` (chequeo de narración para concentration sumado)

### Tests

- No hay tests automáticos de narración (mismo criterio que sector_exposure y overlap: evaluación manual vía fixture congelado + script de preview).
- `uv run pytest` → 114 verdes; `uv run mypy app/` sin errores; `uv run python scripts/smoke_test.py` OK end-to-end contra `/analyze`.

### Issues

- Cerrados: #4 (Narrate holding concentration).
- Creados: #20 (Segunda vuelta de refinamiento: prompt de concentration, misma metodología que #18/#19 — wording sin ajustar, y la rama `etf_count > 1` para el desempate entre holdings ALTA sin probar contra una respuesta real de Ollama), #21 (Validación end-to-end de los 5 insights narrados en conjunto — bloqueado por #5 y #6, cubre latencia real de las 5 llamadas secuenciales y coherencia entre narraciones que comparten datos).

## 2026-09-30 — Narrate asset class split, headline only (fourth Fase 2 insight)

### Purpose

Cuarto insight narrado de Fase 2 (después de sector_exposure, overlap y concentration): implementar la narración LLM del headline de `asset_class`, cerrando el issue #5. La métrica ya estaba calculada desde antes (`app/metrics/asset_class.py`); acá se agrega solo la mitad "headline" de la narración que `docs/INSIGHTS.md` §4 define para este insight — la otra mitad (el breakdown por categoría) queda explícitamente fuera de esta unidad de trabajo.

### Input

`enriched` (el dict fusionado de `app/metrics/registry.py::run_all`) — este insight lee únicamente `asset_class.portfolio: AssetClassPortfolio` (`stock_pct`, `bond_pct`, `cash_pct`, `preferred_pct`, ya calculados y ponderados a nivel portafolio). `by_etf` y los tres `*_breakdown` no se leen todavía.

### Output

`AnalyzeResponse.narration["asset_class"]: LLMAnalysis` — una entrada más en el dict de narración, sumada a `"sector_exposure"`, `"overlap"` y `"concentration"`.

### Logic

1. `app/narration/asset_class.py::build_prompt(enriched)` arma el texto del prompt adaptado del borrador cerrado en `docs/INSIGHTS.md` §4: solo la composición agregada del portafolio (4 porcentajes), sin umbral "alto/moderado/normal" — a diferencia de concentration, acá el criterio cerrado es informar la composición tal cual, sin juzgarla.
2. `narrate(enriched)` corta camino devolviendo `registry.NO_DATA_ANALYSIS` si `enriched["asset_class"]["portfolio"]` está ausente, misma convención que los narrators anteriores — sin llamar a Ollama en ese caso.
3. INSIGHTS.md §4 define este insight con **dos** prompts: el headline (siempre narrado, implementado acá) y un breakdown condicional por categoría (bond/cash/preferred) pensado para responder "¿de qué ETFs viene esto?" solo cuando el usuario pregunta. Investigando esa segunda mitad se encontró que la app no tiene ningún mecanismo para recibir una pregunta de seguimiento después de la respuesta inicial de `/analyze` (no hay endpoint de chat, ni nada similar) — es una pieza de arquitectura nueva, no decidida en ningún lado. Se abrió el issue #22 para esa decisión y el breakdown quedó fuera de esta unidad de trabajo.
4. El prompt se validó a mano contra `tests/fixtures/asset_class_narration.py`, un fixture congelado con datos reales capturados de una corrida contra `data/Portfolio Thunderhound - Portafolio.csv` (mismo portafolio que sector_exposure/overlap/concentration) — corriendo `scripts/preview_narration.py asset_class` contra el Ollama local.
5. `scripts/smoke_test.py` ahora chequea disponibilidad de narración (`available: True`) para `sector_exposure`, `overlap`, `concentration` y `asset_class` en la misma corrida contra `/analyze` — antes de este cambio la lista no incluía `asset_class`, así que un narrator roto no se habría detectado.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §4 — no se reescribió el contenido/criterio, solo se formatearon los datos reales en el texto. Es intencional para esta primera ronda (ver `## Next` anterior); el ajuste de wording queda para una segunda vuelta, igual que los demás insights.
- El fixture congelado trae un caso real donde `bond_pct` y `preferred_pct` son 0.0 y `cash_pct` es 0.27 (Thunderhound es casi 100% equity) — ejercita la rama "colchón defensivo bajo o nulo" del punto 2 de la respuesta, pero no un caso con composición mixta real (bonos/preferentes con peso significativo). No se encontró ese caso en los portafolios de prueba disponibles.

### Location

- `app/narration/asset_class.py` (nuevo)
- `tests/fixtures/asset_class_narration.py` (nuevo)
- `scripts/smoke_test.py` (chequeo de narración para asset_class sumado)
- `README.md` (estado de narración actualizado: 4 de 5 insights narrados)

### Tests

- No hay tests automáticos de narración (mismo criterio que los insights anteriores: evaluación manual vía fixture congelado + script de preview).
- `uv run pytest` → 114 verdes; `uv run mypy app/` sin errores; `uv run python scripts/smoke_test.py` OK end-to-end contra `/analyze` (algunos narrators distintos a asset_class mostraron `ReadTimeout` intermitente contra el Ollama local entre corridas — warning no fatal, atribuible a carga del modelo local, no al código de este insight).

### Issues

- Cerrados: #5 (Narrate asset class split).
- Creados: #22 (Diseñar un mecanismo de follow-up/chat para los breakdowns de insights — bloquea narrar la mitad "backup" de asset_class, y potencialmente otros insights futuros con el mismo patrón de dato de respaldo), #23 (Segunda vuelta de refinamiento: prompt del headline de asset_class, misma metodología que #18/#19/#20 — wording sin ajustar, y el fixture congelado solo ejercita un portafolio casi 100% equity, sin un caso real de composición mixta bonos/preferentes).


## 2026-10-01 — Script de captura del /analyze completo

### Purpose

Guardar la respuesta completa de `POST /analyze` contra un portafolio real como archivo, para armar fixtures de narración recortando de ahí en vez de volver a correr la app cada vez. Hasta ahora cada fixture (`tests/fixtures/*_narration.py`) era un recorte hecho a mano de una corrida puntual, y la corrida entera no quedaba guardada en ningún lado.

### Input

Ruta opcional a un CSV de portafolio (`ticker`, `quantity`). Sin argumento usa `data/Portfolio Thunderhound - Portafolio.csv`.

### Output

`data/captures/<nombre del CSV>.json`: la respuesta de `/analyze` tal cual, sin recortar ni reformatear (solo indentada). Incluye la clave `narration`, o sea las respuestas de Ollama de esa corrida.

### Logic

1. `scripts/capture_analyze.py` levanta uvicorn en el mismo puerto que `scripts/smoke_test.py` y reutiliza de ahí `_wait_for_health` y `_post_analyze`.
2. Sube el CSV, guarda el JSON de respuesta y baja el servidor.
3. A diferencia del cache de `.cache/` (datos crudos de yfinance, pensado para la app real), esto guarda el resultado ya calculado de las métricas.

### Important assumptions

- Pega contra el servidor real (yfinance si el cache está frío, y Ollama): una recaptura pisa el archivo y genera un snapshot nuevo, no reproduce el anterior (la narración de Ollama no es determinística).
- `data/captures/` está en `.gitignore`: el JSON es la salida completa para un portafolio real y no se commitea. Los fixtures congelados de `tests/fixtures/`, que son recortes de ese mismo portafolio, sí están en el repo desde antes (ver #24). El CSV de origen sigue ignorado por `data/*.csv`.

### Location

- `scripts/capture_analyze.py` (nuevo)
- `data/captures/Portfolio Thunderhound - Portafolio.json` (generado localmente el 2026-10-01, ignorado por git, no forma parte del repo)
- `.gitignore` (`data/captures/`)

### Tests

- Sin tests automáticos. Se corrió una vez contra el portafolio Thunderhound: el JSON salió con todas las claves esperadas, `metrics_status.valuation.available: true` y `excluded_etfs` vacío.

### Issues

- Creados: #24 (sacar los fixtures con datos de portafolio real del historial de git antes de pasar el repo a público).


## 2026-10-01 — Narrate valuation profile, P/E only (fifth and last Fase 2 insight)

### Purpose

Quinto y último insight narrado de Fase 2 (después de sector_exposure, overlap, concentration y asset_class): implementar la narración LLM de `valuation`, cerrando el issue #6. La métrica ya estaba calculada desde antes (`app/metrics/valuation.py`); acá se agrega solo la narración, con el alcance P/E-only decidido el 2026-09-17 (ver `docs/DECISIONS.md`).

### Input

`enriched` (el dict fusionado de `app/metrics/registry.py::run_all`). Este insight lee de `valuation`: `pe_distribution.median_pe` y `companies_without_pe`, `portfolio_weighted.pe` y `pe_extremes` (`most_expensive` y `cheapest`, hasta 5 empresas cada una, con `pe`, `sector` y `pct_of_portfolio`). No lee `pb`/`ps`/`pcf`, `by_etf`, `spread` ni `pe_distribution.bins` (los bins son para el gráfico, no para la prosa).

### Output

`AnalyzeResponse.narration["valuation"]: LLMAnalysis` — una entrada más en el dict de narración, sumada a las otras cuatro. Con esto `narration` tiene las 5 claves de los insights principales.

### Logic

1. `app/narration/valuation.py` sigue la forma fija definida en `app/narration/__init__.py`: un helper `_format_company_line` (una línea por empresa), `build_prompt(enriched)` y `narrate(enriched)` registrado con `@register_narrator("valuation")`.
2. `build_prompt` adapta el borrador cerrado de `docs/INSIGHTS.md` §5: la mediana de P/E a nivel empresa es la referencia principal, el promedio ponderado a nivel ETF va como dato de contraste (si difieren bastante, el prompt pide mencionarlo), y las listas de más caras/más baratas se pasan ya ordenadas con su peso en el portafolio. La cantidad de empresas sin P/E se declara en el prompt como esperable, para que el modelo no la trate como dato faltante.
3. `narrate` devuelve `registry.NO_DATA_ANALYSIS` sin llamar a Ollama si falta `valuation` o si `median_pe` es `None` (ninguna empresa con P/E válido).
4. El prompt se validó a mano contra `tests/fixtures/valuation_narration.py` (captura real del portafolio Thunderhound, 2026-10-01) con `scripts/preview_narration.py valuation`. `scripts/smoke_test.py` ahora chequea también la disponibilidad de la narración de valuation.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §5, sin ajustar wording — misma primera ronda que los demás insights.
- En la corrida real contra Thunderhound el modelo dijo que el portafolio "paga caro" con una mediana de 19.43 y llamó "peso significativo" a una posición de 0.6%. El prompt no le da ninguna referencia de qué mediana es cara o barata ni de qué peso es relevante, y el modelo lo llena por su cuenta. Queda para la segunda vuelta.
- El fixture solo ejercita un portafolio donde todos los extremos son posiciones chicas (la mayor es 0.6%), así que no cubre el caso "cara y además pesa mucho". Tampoco hay en los portafolios de prueba un caso con brecha grande entre mediana y promedio ponderado (acá 19.43 vs 21.39).
- El fixture está ignorado por git (`tests/fixtures/*_narration.py`), igual que `data/captures/`. Un clon nuevo no lo trae: se regenera con `scripts/capture_analyze.py` y recortando de ahí.

### Location

- `app/narration/valuation.py` (nuevo)
- `tests/fixtures/valuation_narration.py` (nuevo, ignorado por git)
- `scripts/smoke_test.py` (chequeo de narración para valuation sumado)

### Tests

- No hay tests automáticos de narración (mismo criterio que los insights anteriores: evaluación manual vía fixture congelado + script de preview).
- `uv run pytest` → 114 verdes; `uv run mypy app/` sin errores. La corrida de `scripts/capture_analyze.py` contra el portafolio Thunderhound devolvió `narration` con los 5 insights en `available: True`; `scripts/smoke_test.py` no se corrió completo en esta unidad de trabajo.

### Issues

- Cerrados: #6 (Narrate valuation profile).
- Creados: #25 (Segunda vuelta de refinamiento: prompt de valuation — wording sin ajustar, y el fixture solo ejercita posiciones chicas y una brecha chica entre mediana y promedio ponderado).


## 2026-10-01 — Categoría de error y prompt exacto en la narración, y registro de cada corrida en runs.jsonl

### Purpose

Poder (a) distinguir por qué falla cada narración y (b) comparar prompts y respuestas entre corridas, atando cada una a la versión del código que la produjo. Antes, `available: false` mezclaba cuatro causas, el prompt enviado a Ollama no quedaba en ningún lado y una respuesta vacía figuraba como disponible. Lo necesitan la validación end-to-end (#21) y las segundas vueltas de refinamiento de prompts (#18, #19, #20, #23, #25).

### Input

- `generate_narration(prompt)`: sin cambios en la firma.
- `log_run(narration, source, input_name, label)`: el dict de narración, `"analyze"` o `"preview"`, el nombre del CSV o del fixture, y una etiqueta opcional.
- Variable de entorno `RUNS_LOG_PATH` (por defecto `data/captures/runs.jsonl`).

### Output

- `LLMAnalysis` con dos campos opcionales, ambos presentes en la respuesta de `/analyze`: `error` (solo si `available` es False: `no_data`, `llm_error`, `empty_response`, `narrator_error`) y `prompt` (el texto exacto enviado a Ollama; ausente si no se armó).
- Una línea JSON por corrida en `data/captures/runs.jsonl`: timestamp, source, input, versión del código (`commit`, `dirty`, `diff`, `untracked`), modelo, etiqueta y la lista de pares `{insight, prompt, summary, available, error}`. El significado campo por campo está en `RunRecord`, `GitState` y `RunPair` (`app/types.py`).

### Logic

1. `generate_narration` devuelve siempre el prompt; una falla de Ollama da `llm_error` y un texto vacío da `empty_response`. El mensaje real de la excepción va solo al log (consola), nunca a la respuesta.
2. `NO_DATA_ANALYSIS` lleva `no_data`; `run_narrations` marca `narrator_error` si un `narrate()` lanza, y loguea el nombre del insight para todo resultado con `error`. Ningún módulo de narración cambió.
3. Tras narrar, `/analyze` llama a `log_run`: arma el registro, obtiene la versión del código con tres llamadas a git (commit corto, `git diff HEAD`, archivos sin trackear) y agrega la línea bajo un lock. Si escribir falla, solo se loguea un aviso y la respuesta sale igual.
4. Sin git (por ejemplo dentro del contenedor) los cuatro campos de versión quedan en `null`, y el `timestamp` (UTC) es el único ancla al código.
5. `preview_narration.py` escribe al mismo archivo, con `--label` opcional; `smoke_test.py` verifica que la app haya escrito exactamente una línea coherente con la respuesta (usa un archivo temporal).

### Important assumptions

- Los archivos sin trackear se registran por nombre, no por contenido: una corrida con ellos no se puede reproducir completa (ver `docs/DECISIONS.md`).
- Una ruta relativa de `RUNS_LOG_PATH` se resuelve contra la raíz del repo, no contra el directorio de trabajo.
- Si la última línea quedó cortada por un cuelgue, la siguiente corrida empieza en línea nueva.
- Solo dejan línea las corridas que llegan a la narración: un upload rechazado o una falla de datos de mercado no.
- El archivo guarda datos reales del portafolio (los prompts los incluyen) y crece sin límite; en un contenedor es efímero y la imagen no trae git. Pendientes en #26, #27 y #28.
- `llm_error` no distingue timeout, conexión o modelo ausente: el nombre de la clase queda en `summary` y el detalle en el log.
- Escrituras concurrentes: 4 procesos con líneas de ~120 KB no corrompieron nada, pero fue en disco local; no es una garantía general.
- No resuelto, y fuera de esta unidad: ETFs omitidos sin aviso por `_fetch_by_etf`, caché vencida invisible, 502 genérico (#29) y sector "Unknown" ambiguo (#30).

### Location

- `app/types.py` (`NarrationError`, `LLMAnalysis`, `RunPair`, `GitState`, `RunRecord`)
- `app/services/llm.py` (`get_ollama_model`, `generate_narration`)
- `app/narration/registry.py`
- `app/services/runs_log.py` (nuevo)
- `app/main.py` (llamada a `log_run`)
- `scripts/preview_narration.py` (`--label`, escribe el log) y `scripts/smoke_test.py`
- `tests/test_narration.py`, `tests/test_runs_log.py`, `tests/test_analyze_endpoint.py` y `tests/conftest.py` (nuevos)

### Tests

- 114 → 140 verdes; `uv run mypy` completo (app y tests, como el CI) sin errores; cada commit se probó en un checkout aparte.
- Tests nuevos: `generate_narration` y `run_narrations` (éxito, `llm_error`, `empty_response`, `narrator_error`, `no_data`); `runs_log` contra un repo git real temporal; `/analyze` llamado como función con el pipeline simulado; y un `conftest.py` que aísla `RUNS_LOG_PATH` en todo test.
- Se rompió el código a propósito de cuatro formas y los tests detectaron cada una.
- `scripts/smoke_test.py` con Ollama real y con Ollama roto. Prueba manual en Docker (imagen nueva, volumen, dos contenedores): el log persiste y se agrega entre contenedores, y el commit sale `null`.
- Sin cubrir: un `llm_error` por timeout real; el HTTP completo de `/analyze` solo lo cubre el smoke test.

### Issues

- Cerrados: ninguno.
- Creados: #26 (privacidad del log en un deploy multiusuario), #27 (crecimiento y persistencia del log), #28 (contenerizar la app completa), #29 (reportar datos degradados en `/analyze`), #30 (sector "Unknown" ambiguo).


## 2026-10-02 — La respuesta de /analyze deja de incluir el prompt de cada narración; el smoke test usa el portfolio local más rico

### Purpose

El prompt exacto de cada narración viajaba en la respuesta HTTP de `/analyze` (el de `concentration` pesa unos 27 KB), así que el navegador recibía los cinco prompts, que contienen el portfolio subido, sin que nadie los usara. Ese campo se había agregado el 2026-10-01 para poder comparar prompt y respuesta entre corridas, pero ese trabajo ya lo hace el log de corridas. Además, el smoke test subía `data/sample.csv` (VOO y QQQ), muy chico para estresar la app.

### Input

- `/analyze`: sin cambios (un CSV con `ticker` y `quantity`).
- Smoke test: el portfolio local `data/Portfolio Thunderhound - Portafolio.csv` (15 ETFs de un solo país, unos 150 holdings) si existe en la máquina; si no, `data/sample.csv`.

### Output

- `narration.<insight>` de la respuesta ya no trae `prompt`; sigue trayendo `summary`, `available` y, si falló, `error`.
- El log de corridas (`runs.jsonl`) no cambia: sigue guardando el prompt de cada insight.
- `prompt` sigue siendo un campo opcional de `LLMAnalysis` dentro de la app; solo se quita al responder.

### Logic

1. `generate_narration` y los narradores siguen devolviendo el prompt dentro de `LLMAnalysis`, sin cambios.
2. `/analyze` le pasa a `log_run` el diccionario completo, con prompts: el log lee el prompt de la memoria, no de la respuesta HTTP (se verificó antes de tocar nada).
3. Antes de responder, `_without_prompts` arma un diccionario nuevo sin ese campo; el original queda intacto.
4. El smoke test elige el CSV con `_pick_csv`, exige que la respuesta no traiga prompts y que el log tenga un prompt por cada insight disponible, con la misma disponibilidad que la respuesta. Antes comparaba el prompt de la respuesta con el del log.

### Important assumptions

- Nada del frontend actual lee `prompt` (se buscó en `app/static/`).
- `scripts/capture_analyze.py` guarda la respuesta tal cual, así que las capturas nuevas ya no traen prompts; los de esas corridas quedan en `runs.jsonl`. Las capturas viejas no se tocaron.
- El prompt que guarda el log es el que se armó, no necesariamente lo que el modelo vio: el de `concentration` (~10k tokens) supera el contexto de 4096 que Ollama usa por defecto y se trunca sin aviso (#32).
- El smoke test con el portfolio rico se corrió con el caché de yfinance ya lleno (15,8 s). No se probó con el caché frío, que es para lo que se subió el timeout de 120 s a 300 s.
- Ese portfolio tiene 0% de overlap (ETFs de países distintos). `data/sample.csv` es el que ejercita overlap con holdings compartidos y ya no es el que corre por defecto; el script no chequea un valor de overlap, así que no falla.
- El portfolio rico está ignorado por git (`data/*.csv`), así que en un clon nuevo el smoke test cae a `data/sample.csv`.

### Location

- `app/main.py` (`_without_prompts`, llamada en `analyze_portfolio`)
- `app/types.py` (docstring de `LLMAnalysis.prompt`)
- `tests/test_analyze_endpoint.py` (dos tests existentes ajustados a la nueva forma)
- `scripts/smoke_test.py` (`STRESS_CSV`, `_pick_csv`, `REQUEST_TIMEOUT_SECONDS`, `_run_checks`, `_check_runs_log`)
- Commits: `b838dcb` (la respuesta sin prompts), `d00d0cd` (smoke test). La nota en `docs/DECISIONS.md` y el cambio en `README.md` van en `8defc91`.

### Tests

- `uv run pytest` → 140 verdes; `uv run mypy` sin errores. No se agregaron tests: se ajustaron los dos de `test_analyze_endpoint.py` que esperaban el prompt en la respuesta (ahora comprueban que no está, que el log sí lo tiene y que el diccionario compartido no se muta).
- `scripts/smoke_test.py` completo, con Ollama y yfinance reales, con `data/sample.csv` y con el portfolio rico: salió con código 0 las dos veces.

## 2026-10-03 — Un solo helper de caché para cuatro getters de market_data (candidato A de #31)

### Purpose

`app/services/market_data.py` repetía cinco veces la misma secuencia: mirar el caché, pedir al proveedor, servir la copia vieja si el pedido falla y guardar el resultado. Se unificaron los cuatro getters que eran idénticos, para que el aviso de "copia vieja servida" (lo que pide #29) quede en un solo lugar. Es un refactor: no cambia lo que devuelve la app.

### Input

Sin cambios: cada getter recibe un ticker (`get_etf_holdings`, `get_asset_classes`, `get_equity_holdings`, `get_fund_operations`).

### Output

Sin cambios. Las respuestas, los archivos de caché (`etf_holdings.json`, `asset_classes.json`, `equity_holdings.json`, `fund_operations.json`) y los warnings de copia vieja son los mismos que antes.

### Logic

1. `_cached_fetch(cache, key, fetch, label)` hace el recorrido completo: con `CACHE_ENABLED` busca en el caché; si no está, llama a `fetch`; si `fetch` falla y hay copia vieja la devuelve con un warning (`Serving stale cached <label> for <key> (refetch failed)`); si no hay copia, re-lanza el error; si `fetch` funciona, guarda y devuelve.
2. Cada getter es una llamada al helper con su propio caché y su función del proveedor. Cada tipo de dato sigue en su archivo y no se mezclan.
3. El caché y `CACHE_ENABLED` se leen al llamar, no al importar: los tests los reemplazan con `monkeypatch` sobre el módulo.
4. `get_company_profile` no se tocó: se comporta distinto (no avisa copia vieja y devuelve `Unknown`/`None` en vez de re-lanzar), y eso se decide en #30.

### Important assumptions

- El plan decía que `tests/test_market_data.py` ya fijaba el comportamiento de los cinco getters; no era así: solo cubría `get_etf_holdings` y `get_company_profile`. Por eso se agregaron tests antes de dar el refactor por bueno.
- El texto exacto del warning cambió de forma mínima en holdings: antes decía "holdings", ahora usa la etiqueta que le pasa el getter (igual para los demás).

### Location

- `app/services/market_data.py` (`_cached_fetch` y los cuatro getters)
- `tests/test_market_data.py`
- Commit: `ece74ca`.

### Tests

- `uv run pytest` → 161 verdes (eran 140); `uv run mypy app/` sin errores. Los 21 tests nuevos van parametrizados sobre los cuatro getters: un solo fetch y luego caché, cada getter escribe solo su archivo, el mismo ticker en los cuatro no mezcla valores, copia vieja con warning si falla el refetch, re-lanza si no hay nada cacheado, y con el caché apagado no se toca ningún archivo. Se comprobó que detectan un error real cruzando a propósito dos cachés (fallaron 3).
- Comparación contra el código anterior (el commit previo, corrido en un worktree temporal) sobre `parse_portfolio` → `build_context` → `run_all`, sin LLM: salida idéntica byte a byte con el portfolio local de ~150 holdings en cuatro escenarios (caché vigente; caché vencido con red caída simulada, con los mismos 58 warnings; caché vacío con yfinance real, con los cinco archivos de caché iguales; sin caché y sin red). No se comparó la narración del LLM, que varía entre corridas.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`, con los warnings de copia vieja de las cuatro etiquetas en el log.

## 2026-10-03 — Valuation se reduce a P/E: se sacan P/B, P/S, P/CF, el detalle por ETF y el spread (candidato C de #31)

### Purpose

La métrica `valuation` calculaba, cacheaba y tipaba P/B, P/S, P/CF, una lista por ETF y un `spread` entre ETFs, y el prompt le decía al modelo que los ignorara; ningún consumidor los leía. Se decidió con el usuario que el frontend nuevo (#16) no los va a mostrar y se recortaron, para dejar la métrica en lo que realmente se usa.

### Input

Sin cambios en `/analyze`. `fetch_equity_holdings` ahora lee solo `Price/Earnings` de yfinance.

### Output

- `valuation` en la respuesta: `portfolio_weighted` ahora es `{"pe": ...}`; `pe_distribution` y `pe_extremes` igual que antes. Ya no están `by_etf` ni `spread`.
- `EquityHoldingsRaw` (lo que se guarda en `equity_holdings.json`) pasa a `{"pe": ...}`. Las entradas viejas del caché conservan campos de más; no molestan y se pierden al próximo refetch.
- Efecto lateral: con el portfolio local de 15 ETFs, `portfolio_weighted.pe` pasó de 21.39 a 21.14, y el prompt de valuation cambia solo en esa cifra. Antes, Yahoo devolvía `Price/Cashflow = 0.0` para EWI y EWS, `1 / 0.0` hacía fallar el fetch completo y esos dos ETFs quedaban fuera de valuation sin aviso; con solo P/E entran los 15 (antes 13).

### Logic

1. `fetch_equity_holdings` devuelve `{"pe": 1 / Price/Earnings}`.
2. `app/metrics/valuation.py` arma una lista interna de (USD de exposición, P/E) por ETF con datos, redondeados igual que antes, y calcula el P/E ponderado con la misma fórmula. Sigue levantando `ValueError` si ningún ETF tiene datos. La parte de empresas (`pe_distribution`, `pe_extremes`) no se tocó.
3. Se borraron `ValuationByETF`, `ValuationSpreadPoint` y `ValuationSpreadMetric`; `ValuationWeighted` y `EquityHoldingsRaw` quedan solo con `pe`.

### Important assumptions

- El texto del prompt de valuation no se modificó (por la regla de no cambiar un prompt que funciona sin acordar cómo juzgarlo). Su última instrucción todavía dice "No entres en pb/ps/pcf ni en el detalle por ETF"; queda inofensiva pero obsoleta, para limpiar junto con #25. — Resuelto 2026-10-03: la línea se quitó del prompt (commit `1e5d67c`) a pedido del usuario; se compararon a mano dos respuestas del modelo con y sin la línea sobre el fixture y ninguna menciona pb/ps/pcf ni detalle por ETF (el modelo varía entre corridas, así que es una comprobación chica, no una medición).
- Sigue sin protección el caso `1 / P/E` con P/E = 0, que lanzaría `ZeroDivisionError` y dejaría fuera a ese ETF (ver "cosas a verificar" de la etapa 2 del plan). No se vio en los datos reales.
- Los fixtures de narración están ignorados por git; el de valuation se ajustó a la nueva forma solo en esta máquina, y conserva el 21.39 original capturado.
- `docs/INSIGHTS.md` §5 todavía describe los cuatro ratios; se actualiza con el candidato O, después de #16.

### Location

- `app/metrics/valuation.py`, `app/services/market_data_provider.py`, `app/types.py`, `app/narration/valuation.py` (solo el docstring)
- `tests/test_metrics_valuation.py`
- Commit: `fa43d23`. Decisión en `docs/DECISIONS.md`.

### Tests

- `uv run pytest` → 158 verdes (eran 161: salieron los tests que eran solo de `spread`/`by_etf`); `uv run mypy app/` sin errores.
- Comparación antes/después sobre datos reales con caché congelado, sin LLM: con `sample.csv` el bloque `valuation` y el prompt quedan idénticos salvo las claves quitadas. Con el portfolio de ~150 holdings, `pe_distribution` y `pe_extremes` son idénticos y el único cambio del prompt es la cifra de P/E ponderado (21.39 → 21.14), explicada arriba; se confirmó con los datos crudos de yfinance de EWI y EWS.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.
- No hay un test que fije el valor del P/E ponderado (solo el caso de total cero y el de ETF sin datos); se sugiere uno.

## 2026-10-03 — Se elimina la métrica expense_ratio (candidato D de #31)

### Purpose

`expense_ratio` (el costo anual de cada ETF y su promedio ponderado) no se narraba, el frontend actual no la lee y el usuario confirmó que el frontend nuevo (#16) no la va a mostrar. Costaba una métrica, un fetch por ETF, un archivo de caché, tipos y tests. Se eliminó para simplificar.

### Input

Sin cambios en `/analyze`.

### Output

- La respuesta ya no trae la clave `expense_ratio`, y `metrics_status` ya no la lista (quedan cinco métricas: sectors, overlap, concentration, asset_class, valuation).
- `MetricContext` pierde `fund_operations`; el contexto prefetchea dos datasets por ETF (asset_classes y equity_holdings) en vez de tres.
- Ya no se escribe `fund_operations.json`. Un archivo viejo en `.cache/` queda sin uso (está ignorado por git y se puede borrar a mano).

### Logic

Solo se quitó código: `app/metrics/expense_ratio.py`, `fetch_fund_operations` (provider), `get_fund_operations` y su caché (`market_data`), el campo y la llamada en `context.py`, los tipos `FundOperationsRaw`/`ExpenseRatio*`, y las menciones en el README y el smoke test (que ahora espera cinco métricas). Nada más leía esos datos (se buscó en `app/`, `tests/`, `scripts/` y el README).

### Important assumptions

- Si más adelante hace falta el costo anual, se reconstruye desde `Annual Report Expense Ratio` de `funds_data.fund_operations` en yfinance.
- `docs/INSIGHTS.md` y las entradas viejas de este log todavía hablan de expense ratio; son historia, no se tocaron (INSIGHTS se revisa con el candidato O, después de #16).

### Location

- Borrados: `app/metrics/expense_ratio.py`, `tests/test_metrics_expense_ratio.py`.
- Editados: `app/types.py`, `app/metrics/context.py`, `app/services/market_data.py`, `app/services/market_data_provider.py`, `scripts/smoke_test.py`, `README.md` y los tests que armaban un contexto con `fund_operations`.
- Commit: `2a1983d`. Decisión en `docs/DECISIONS.md`.

### Tests

- `uv run pytest` → 149 verdes (eran 158: salieron los de expense_ratio y el del getter de fund operations); `uv run mypy app/` sin errores.
- Comparación contra el código anterior sobre el portfolio local de ~150 holdings, caché congelado, sin LLM: la respuesta de las métricas es idéntica salvo la clave `expense_ratio`, que ya no está; `metrics_status` y los ETFs excluidos también son idénticos.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.

## 2026-10-03 — Se saca el campo `portfolio` de MetricContext (candidato E de #31)

### Purpose

`build_context` guardaba la lista de posiciones subida en `ctx["portfolio"]`, pero ninguna métrica ni el endpoint la leían. Se quitó para dejar el contexto con lo que realmente se usa.

### Input

Sin cambios: `build_context` sigue recibiendo la lista de posiciones y la usa para armar el resto del contexto.

### Output

`MetricContext` ya no tiene `portfolio`. La respuesta de `/analyze` no cambia: el `portfolio` de `asset_class` es el resultado ponderado de esa métrica, otra cosa.

### Logic

Se borró el campo del tipo y la línea en `build_context`; se ajustaron los tests que armaban un contexto con esa clave (seis archivos de tests de métricas) y el assert de `tests/test_metrics_context.py` que lo comprobaba.

### Important assumptions

- Se buscó en `app/`, `tests/` y `scripts/` cualquier lectura de `ctx["portfolio"]`; no hay ninguna.

### Location

- `app/metrics/context.py` y los tests `tests/test_metrics_*.py`.
- Commit: `4d56a9b`.

### Tests

- `uv run pytest` → 149 verdes (sin cambios de cantidad); `uv run mypy app/ tests/` sin errores.
- Comparación contra el código anterior sobre el portfolio local de ~150 holdings, caché congelado, sin LLM: salida idéntica byte a byte.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.

## 2026-10-03 — Un solo helper de nivel de sobre-exposición para sectores y holdings (candidato F de #31)

### Purpose

`sector_exposure` y `concentration` tenían cada uno su copia de la misma función (comparar una exposición con su "parte justa" y devolver `normal`/`moderate`/`high`), con umbrales distintos. Los de sectores eran constantes con nombre; los de holdings (2 y 3) estaban escritos a mano en el código, lo que dificulta retocarlos (#15).

### Input

Sin cambios.

### Output

Sin cambios en la respuesta de `/analyze`: mismos niveles para cada sector y cada holding.

### Logic

1. `overweight_level(exposure_usd, fair_share_usd, moderate_multiplier, high_multiplier)` en `app/metrics/levels.py`: devuelve `normal` si la parte justa es cero; `high` si la razón llega al múltiplo alto; `moderate` si llega al medio; `normal` si no.
2. `sector_exposure` la llama con `SECTOR_MODERATE_MULTIPLIER`/`SECTOR_HIGH_MULTIPLIER` (1.5 y 2.0, sin cambios); `concentration` con las nuevas `HOLDING_MODERATE_MULTIPLIER`/`HOLDING_HIGH_MULTIPLIER` (2.0 y 3.0).
3. Las dos funciones viejas se borraron. La explicación de qué es la "parte justa" de cada caso quedó como comentario donde se calcula.

### Important assumptions

- El helper vive en un archivo nuevo porque ningún módulo existente le correspondía (`context.py` es de entrada de datos y las métricas deben seguir independientes entre sí). El registro de métricas lo importa sin problema: no registra nada.
- El ahorro de líneas es casi nulo; el beneficio es una sola definición y umbrales con nombre para #15.

### Location

- `app/metrics/levels.py` (nuevo), `app/metrics/sector_exposure.py`, `app/metrics/concentration.py`.
- Commit: `bdf22a1`.

### Tests

- `uv run pytest` → 149 verdes, `uv run mypy` sin errores; los tests existentes de ambas métricas cubren los umbrales exactos (1.5x, 2x, 3x) y los casos de cero.
- Comparación contra el código anterior: una grilla de 96 casos de borde (razones justo debajo y justo en cada umbral, parte justa cero, muy chica y grande) da resultados idénticos con los dos juegos de umbrales; y la salida real del portfolio local de ~150 holdings (con niveles normal, moderate y high presentes) es idéntica byte a byte.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.

## 2026-10-03 — preview_narration puede armar el prompt desde una captura completa (parte de L, #31)

### Purpose

Los fixtures de `tests/fixtures/` son recortes chicos elegidos a mano; el de concentración arma un prompt de ~900 tokens mientras que `/analyze` manda ~10 mil, así que previsualizar el prompt solo con el fixture ocultó el truncamiento de Ollama (#32). Faltaba poder ver el prompt al tamaño real.

### Input

`uv run python scripts/preview_narration.py <insight> [--capture ruta.json]`: la ruta es una respuesta completa de `/analyze` guardada por `scripts/capture_analyze.py`. Sin `--capture`, se usa el fixture como siempre.

### Output

Imprime el prompt, ahora con su largo en caracteres y de dónde salió, y la respuesta del modelo. La corrida se agrega al log de corridas con esa ruta como origen.

### Logic

Con `--capture`, la respuesta guardada se usa como `enriched` (trae la salida de cada métrica junto a la narración; los narradores leen solo sus propias claves). Si el archivo no existe, avisa y sale con código 1. Todo lo demás (llamada a Ollama, log) es igual que antes.

### Important assumptions

- Esta es solo la mitad de L: sigue pendiente reemplazar los fixtures de datos reales por sintéticos (relacionado con #24) — Resuelto 2026-10-03: se decidió no hacerlo en #31; ese reemplazo y la elección de un portfolio de juguete para el repo quedaron anotados en #24. Los recortes elegidos a mano se conservan porque cada fila ejercita una rama del prompt.
- El script no avisa si el prompt supera el contexto del modelo; eso es parte de #32.

### Location

- `scripts/preview_narration.py`. Commit: `6f785cd`. Decisión en `docs/DECISIONS.md`.

### Tests

- Sin tests automáticos (es un script manual, como el resto de `scripts/`). Se corrió de verdad con Ollama en los tres caminos: fixture de valuation (1988 caracteres), captura de concentración (27138 caracteres, igual al valor medido para #32) y captura inexistente (mensaje y código 1). `uv run mypy` sin errores.

## 2026-10-03 — smoke_test y capture_analyze comparten el arranque del servidor (candidato P de #31)

### Purpose

`capture_analyze.py` importaba funciones "privadas" de `smoke_test.py` (`_post_analyze`, `_wait_for_health`) y repetía el bloque que levanta el servidor y lo apaga al terminar (unas 20 líneas).

### Input

Sin cambios: los dos scripts se usan igual que antes.

### Output

Sin cambios visibles. Cada script conserva su comportamiento: el smoke test usa un log de corridas aparte, y la captura no.

### Logic

En `scripts/smoke_test.py`, `wait_for_health` y `post_analyze` pasan a ser públicas, y un `running_server()` (administrador de contexto) arranca uvicorn, lo apaga al salir del bloque aunque haya un error, y deja su salida en `.output`. Ambos scripts lo usan; no se creó ningún archivo nuevo.

### Important assumptions

- `capture_analyze.py` sigue dependiendo de `smoke_test.py` (ya lo hacía); ahora usa su interfaz pública.
- Una captura sigue agregando su corrida al log de corridas real (`data/captures/runs.jsonl`), como antes; no se cambió.

### Location

- `scripts/smoke_test.py`, `scripts/capture_analyze.py`. Commit: `47cc36d`.

### Tests

- Sin tests automáticos (son scripts manuales). Se corrieron de verdad: el smoke test completo (`OK`), y la captura de `data/sample.csv` (guardó el JSON con las claves esperadas; el archivo de prueba se borró después). En el camino de fallo (se forzó un tiempo de espera mínimo) ambos terminan con código 1, apagan el servidor y dejan el puerto libre. `uv run mypy scripts/` sin errores.

## 2026-10-03 — El log de corridas guarda solo el commit y un indicador `dirty` (candidato J de #31)

### Purpose

Cada línea del log de corridas (`runs.jsonl`) guardaba el estado del código: commit, `dirty`, el `diff` de los archivos trackeados y los nombres de los archivos nuevos sin trackear. El prompt exacto ya está en cada línea, así que el `diff` repetía casi lo mismo, y además copiaba en texto plano cambios de archivos trackeados (una clave pegada ahí para probar habría quedado en el log).

### Input

Sin cambios.

### Output

`RunRecord` conserva `commit` y `dirty` (verdadero si hay cambios en archivos trackeados o archivos nuevos sin ignorar); se quitaron `diff` y `untracked`. Las líneas ya escritas en un `runs.jsonl` viejo conservan esos campos; nada las lee.

### Logic

`_git_state` hace ahora dos llamadas a git por pedido (`rev-parse --short HEAD` y `status --porcelain`) en vez de tres, y `dirty` es si `status` devolvió algo. Si git no está disponible, ambos campos son `None`, igual que antes.

### Important assumptions

- Una corrida hecha con cambios sin commitear ya no se puede reproducir exactamente desde el log (el prompt sí queda guardado). Si el cambio fue en código que no es el prompt (por ejemplo las métricas), solo se sabe que existió.
- Ninguna corrida real había usado el log todavía, así que no se perdió nada que se esté usando.

### Location

- `app/services/runs_log.py`, `app/types.py` (`GitState`, `RunRecord`), `tests/test_runs_log.py`, `README.md` (sección "Runs log"). Commit: `c03ac84`. Decisión en `docs/DECISIONS.md`.

### Tests

- `uv run pytest` → 149 verdes (mismos que antes: se ajustaron los de estado de git, y uno nuevo comprueba que no se guardan nombres ni contenidos de archivos); `uv run mypy` sin errores.
- `dirty` comparado con la lógica anterior en 11 situaciones de git reales en repos temporales (limpio, modificado, en subcarpeta, borrado, archivo nuevo, carpeta nueva, archivo staged nuevo y modificado, archivo ignorado, nombre con caracteres no ASCII, carpeta vacía): idéntico en todas.
- `scripts/smoke_test.py` completo contra el servidor real (chequea el log de corridas): `OK`.

## 2026-10-03 — Mensajes de error del backend en inglés y referencias de documentación corregidas (hallazgos de #31)

### Purpose

El backend mezclaba mensajes de error en español con el resto del código en inglés. El usuario decidió que los mensajes de error van en inglés. De paso se corrigieron referencias viejas a `docs/insights.md` y el docstring desactualizado de `market_data_provider.py`.

### Input

Sin cambios.

### Output

Cambia el texto de diez mensajes, en la respuesta de `/analyze` o en los campos que ella trae:
- `detail` del 502 en `main.py` (dos) y `reason` de `metrics_status` (dos `ValueError` de `asset_class` y `valuation`).
- `detail` de `excluded_etfs` (tres mensajes del proveedor: dos de "Could not fetch ..." y "Ticker not found").
- El `summary` de una narración sin datos ("Not enough data to generate an analysis.") o cuya llamada al LLM falló ("LLM analysis unavailable (...)", tres lugares).

Los prompts y el texto que escribe el modelo siguen en español. El frontend actual (`app/static/`) sigue con su texto en español: se reconstruye en #16.

### Logic

Solo cambió el texto de los mensajes; ni los códigos de error (`error`, `reason`, `available`) ni la lógica. Se buscaron con un recorrido de todos los textos del código (la primera búsqueda por palabras se había salteado dos).

### Important assumptions

- Los mensajes no se usan como clave en ningún lado (se buscó en `app/`, `tests/`, `scripts/`); solo dos tests comparaban texto y se ajustaron.
- Un narrador sin datos mostrará en inglés su texto de reemplazo mientras los análisis reales salen en español; es lo pedido y queda anotado en la lista de seguimiento (#36).

### Location

- `app/main.py`, `app/metrics/asset_class.py`, `app/metrics/valuation.py`, `app/services/llm.py`, `app/services/market_data_provider.py`, `app/narration/registry.py`, `app/metrics/sector_exposure.py` (un comentario), `tests/test_metrics_asset_class.py`, `tests/test_metrics_valuation.py`.
- Commit: `2c8895b`. Decisión en `docs/DECISIONS.md`.

### Tests

- `uv run pytest` → 149 verdes, `uv run mypy` sin errores.
- Cada mensaje se provocó por su camino real: Ollama inalcanzable, respuesta vacía, narrador sin datos, narrador que lanza error, métricas sin ETFs, fallo de datos de mercado (502), sin holdings (502) y el clasificador del proveedor en sus dos ramas. Se vio el texto nuevo en cada uno.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.

### Issues

- Abrió: #34, #35 y #36 (hallazgos de la revisión). Se agregaron comentarios a #29, #28, #24 y #16.
