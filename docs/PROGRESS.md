# Progress Log

## Next

1. #16 — Update the frontend to render the closed insight data and visualizations (in progress: five cards built, uncommitted; the page on GitHub shows an error today)
2. #42 — Generate the narrations in English (decided: configurable language, Spanish/English, frontend included)

Items 1–2 are the `V0` milestone (a demoable version: frontend over the five insights, usable in English); closing it is tagged in git. The order after V0 is not decided yet: candidates are the prompt refinement passes (`phase-2-refinement`) and geographic exposure (#37–#40).

Synced at: 3333ace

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
- Commits: de `37b2d7d` a `281bc2d` (28 commits, de código y de documentación).

### Tests

- Al final: 149 tests verdes y `uv run mypy` sin errores (eran 140 al empezar). El método de verificación real fue la comparación contra el código anterior y el smoke test contra el servidor real.

### Issues

- Cerrado por esta unidad: #31.
- Creados: #34 (servidor trabado por `build_context` y caché sin candado), #35 (archivos subidos inválidos con un 400 claro) y #36 (lista de seguimiento de hallazgos menores).

## 2026-10-04 — `/analyze` informa los datos degradados con `data_status` e `issues` (#29)

### Purpose

Que quien consume la respuesta de `/analyze` sepa cuándo un resultado se calculó con datos incompletos o viejos. Antes, tres situaciones no dejaban rastro: un dataset por ETF descartado en silencio, un caché vencido servido sin aviso, y un 502 genérico que no decía el motivo de cada ETF.

### Input

El portfolio subido (CSV) y las respuestas de Yahoo Finance, o el caché en disco cuando Yahoo falla.

### Output

- La respuesta trae siempre `data_status` (`ok` o `degraded`) e `issues`, una lista vacía cuando todo salió bien. `excluded_etfs` ya no existe: es un tipo más de issue.
- Cada issue nombra el ETF que lo causó y tiene un `code`: `etf_excluded` (con `reason`: `not_found`, `fetch_error` o `no_holdings`), `dataset_omitted` o `stale_cache` (con `age_days`). Hay como máximo uno por `code`, ETF y dataset, aunque el ticker se repita en el portfolio.
- El 502 por falta de holdings trae `{message, data_status, issues}`. El 502 por una excepción inesperada trae solo `message`, genérico; la excepción va al log.

### Logic

1. `build_context` crea una lista `issues` por pedido y la pasa a cada llamada que puede fallar. Los tres getters de `market_data.py` la reciben como parámetro obligatorio, para que un fetch nuevo no pueda olvidarse de reportar.
2. `_build_holdings` agrega `etf_excluded` cuando un ETF falla o no entrega holdings; `_fetch_by_etf` agrega `dataset_omitted` cuando falla `asset_classes` o `equity_holdings` de un ETF.
3. `_cached_fetch` (y `get_company_profile`, que tiene su propio flujo por el "Unknown") agrega `stale_cache` cuando sirve la copia vencida porque el refetch falló; para los perfiles de empresa el `dataset` es `company_profiles` y el `etf` es el ETF cuyos holdings los usaron. La antigüedad sale de `JsonFileCache.age_seconds`, que lee el `ts` que el caché ya guardaba.
4. `main.py` calcula `data_status` (`degraded` si hay al menos un issue) y lo arma junto con la lista en la respuesta o en el cuerpo del 502.
5. `build_context` deja una sola copia por `code`/ETF/dataset: un ticker repetido se pide una vez por posición y repetiría el mismo issue.
6. Ningún issue lleva texto de excepciones; ese detalle va solo al log de la app. Lo mismo vale para `metrics_status[...].reason`: una métrica que falla con algo distinto de `MetricUnavailableError` (la excepción de sus mensajes propios) muestra un mensaje genérico.

### Important assumptions

- La forma es el contrato para los consumidores: la narración (#17) y el frontend nuevo (#16) la leerán; ambos issues se actualizaron para eso. Hoy nadie la lee.
- Un mismo ETF puede aparecer en más de un issue (por ejemplo `stale_cache` y después `etf_excluded`).
- No cubierto: una búsqueda de sector que falla sin nada en caché devuelve "Unknown" sin avisar (#30); no se corrió `scripts/smoke_test.py` (necesita Yahoo y Ollama reales).
- Además se cerraron cuatro huecos del camino de fallo: un ETF con holdings vacíos ahora se excluye con `no_holdings`; un archivo de caché corrupto avisa en el log; `fetch_etf_holdings` clasifica un fallo de `.info` y rechaza un ETF sin precio (después de mirar `funds_data`, para no confundir un ticker inexistente con un fallo transitorio).

### Location

- Forma de los datos: `app/types.py` (`DataStatus`, `DataIssue` y sus tres variantes, `AnalyzeError`). Decisión: `docs/DECISIONS.md` (2026-10-04).
- Código: `app/metrics/context.py`, `app/metrics/registry.py`, `app/services/market_data.py`, `app/services/market_data_provider.py`, `app/services/cache.py`, `app/main.py`; `scripts/smoke_test.py` y `README.md` ajustados.
- Commits: ver el log desde `2d28f34`; los de código y tests son los que no llevan el prefijo `docs:`.

### Tests

- 170 tests verdes (eran 149) y `uv run mypy app/` sin errores. Tests nuevos: `age_seconds`; el issue `stale_cache` con su antigüedad (ETF y perfil de empresa) y el caso de caché fresco sin issues; la respuesta `ok`/`degraded` y los dos 502 del endpoint; `no_holdings`; la deduplicación de issues; la razón genérica de `metrics_status`; el caché corrupto con y sin archivo; y `fetch_etf_holdings` (precio, ticker inexistente y `.info` que falla), en `tests/test_market_data_provider.py`.
- Un test existente atrapó un error propio durante el trabajo: la lista de issues se copiaba antes de los fetch de `asset_classes`/`equity_holdings`, y perdía sus issues.
- Los casos reales se corrieron con el proveedor falseado y sin red: portfolio sano, ticker inexistente, dataset que falla, caché de 5 días con Yahoo caído, y ningún ETF disponible.

### Issues

- Cerrado por esta unidad: #29.

## 2026-10-04 — La narración de concentración manda solo las empresas marcadas y el contexto del modelo se ajusta al prompt (#32)

### Purpose

Que el modelo vea el prompt completo. El de concentración llegaba a ~10k tokens contra un contexto de 4096, y Ollama cortaba el medio sin que la respuesta, `available` o el log de corridas lo dijeran.

### Input

Las empresas de `concentration.holdings` con sus niveles de sobre-exposición (en portafolio y en sector), y el texto de cada prompt de narración.

### Output

- El prompt de concentración lista solo las empresas con nivel `ALTA` o `MODERADA` en alguno de los dos ejes. En la captura real (150 empresas) quedan 22: de 27.138 a 5.518 caracteres, unos 2k tokens. La redacción cambió solo para decir que las demás no se listan.
- Si ninguna está marcada, `narrate` responde con un texto fijo (`available: true`, sin `prompt`) y no llama al modelo.
- `generate_narration` manda siempre un `num_ctx` explícito. Si el prompt estimado no entra, pide uno mayor solo para esa llamada. Si no entra ni en el máximo, no llama al modelo y devuelve `available: false` con `error: prompt_too_long` (categoría nueva).
- Variables nuevas: `OLLAMA_NUM_CTX` (default 4096) y `OLLAMA_MAX_NUM_CTX` (default 16384).

### Logic

1. `_is_flagged` decide por empresa; `build_prompt` filtra con él y `narrate` lo usa para el atajo sin modelo. El filtro vive en la narración y no en la métrica porque el gráfico lee la lista completa.
2. `_required_context` estima los tokens (2,0 caracteres por token, más 1024 de reserva para la respuesta) y redondea hacia arriba en pasos de 2048. El contexto de la llamada es el mayor entre la base y ese número.
3. Después de la llamada, si `prompt_eval_count` es igual al contexto pedido, se loguea un warning de truncado. Solo se loguea: la respuesta se devuelve igual.
4. Un valor inválido en las variables de entorno (no numérico, cero o negativo) cae al default con un warning; un máximo menor que la base nunca baja la base.

### Important assumptions

- Las filas `normal` no aportan a ninguna parte de la respuesta (decisión de `docs/INSIGHTS.md` §3), por eso se pueden sacar.
- 2,0 caracteres por token es conservador: lo medido con llama3.1 en español fue ~2,5. Con otro modelo o idioma la proporción puede cambiar; el aviso de truncado existe por si la estimación falla.
- Cambiar el contexto entre llamadas hace que Ollama recargue el modelo (~2-3 s medidos), así que solo se agranda cuando hace falta.
- Con la lista vacía el modelo inventaba empresas marcadas (1 de 4 corridas) o divagaba, por eso ese caso se responde desde Python.
- No cubierto: las filas del sector `Unknown` (acciones sin sector) se tratan como un sector más y quedan marcadas `ALTA` en sector; anotado en #30. La regla "MODERADA solo si no hay ALTA" de INSIGHTS §3 sigue sin estar en el prompt (#20).

### Location

- `app/narration/concentration.py` (filtro y atajo), `app/services/llm.py` (contexto), `app/types.py` (`prompt_too_long` en `NarrationError`). Decisión: `docs/DECISIONS.md` (2026-10-04).
- Commits: `cf72bab` (filtro), `a5f74ce` (contexto), `a200980` (tests).

### Tests

- 193 tests verdes (eran 170) y `uv run mypy app/` sin errores. Tests nuevos en `tests/test_narration.py` (pasos y límites del `num_ctx`, `prompt_too_long`, variables de entorno y sus valores inválidos, aviso de truncado) y `tests/test_narration_concentration.py` (filtro por eje, orden, entrada sin modificar, atajo sin modelo, sin datos, y un portafolio grande que entra en el contexto base).
- Tres roturas provocadas a propósito (sacar el filtro, sacar `num_ctx`, desactivar el aviso) fueron detectadas por los tests.
- Con Ollama real: la captura del portafolio local, el fixture chico, el peor caso con las 150 empresas marcadas (26.554 caracteres, ~10,5k tokens: narró completo en ~7 s con contexto de 16384, 100% en GPU) y `scripts/smoke_test.py` de punta a punta, sin narraciones caídas.

### Issues

- Cerrado por esta unidad: #32.

## 2026-10-04 — Una búsqueda de sector fallida se distingue de "sin sector" y ninguna de las dos cuenta como sector (#30)

### Purpose

Que `"Unknown"` deje de significar dos cosas. Una búsqueda de sector que fallaba sin nada en caché quedaba como `"Unknown"` sin avisar, igual que una empresa que yfinance no clasifica. Además, `concentration` agrupaba esas empresas como si fueran un sector: `000660.KQ` y `005930.KQ` salían con sobre-exposición `high` en sector solo porque compartían el grupo.

### Input

El sector y el P/E de cada holding (`get_company_profile`) y las filas ponderadas de `weighted` que leen `concentration` y `sector_exposure`.

### Output

- Una búsqueda fallida sin copia en caché devuelve sector `"Unavailable"` y P/E vacío, y la respuesta suma un `dataset_omitted` con `dataset: "company_profiles"` para el ETF (uno por ETF). Esa respuesta no se cachea, así que la próxima corrida reintenta.
- `"Unknown"` queda solo para el caso en que yfinance contesta sin sector; sigue cacheándose como antes.
- Las filas con cualquiera de los dos placeholders tienen `sector_overweight_level: "normal"` en `concentration`; en `sector_exposure` no ocupan lugar en el reparto "justo" y su `concentration_level` es siempre `normal`. Siguen apareciendo en `sectors` con su `percent`.
- Si un símbolo viene de varios ETFs, su sector (y el P/E que vino con él) es el primero real; antes era el del primer holding aunque fuera un placeholder.
- Constantes nuevas en `app/types.py`: `UNKNOWN_SECTOR`, `UNAVAILABLE_SECTOR` y `NO_SECTOR` (las dos juntas).

### Logic

1. `get_company_profile` ante un fallo sin caché (ni vieja) loguea una línea con el motivo, agrega el issue y devuelve `Unavailable`. Los otros caminos (hit, copia vieja) no cambian.
2. `_unique_issues` ya deja un solo issue por (código, ETF, dataset), así que no hizo falta lógica de deduplicación.
3. `concentration` sigue calculando `pct_of_sector` sobre el grupo del placeholder; solo se fuerza el nivel a `normal`.
4. `sector_exposure` cuenta solo los sectores reales para el reparto justo (`total / sectores reales`); el total sigue incluyendo lo desconocido.
5. `_weight_by_exposure` reemplaza el sector y el P/E de un símbolo cuando el guardado es un placeholder y el nuevo holding trae uno real.

### Important assumptions

- El reparto justo de `sector_exposure` usa el total completo (con lo desconocido) y no solo lo clasificado: cambia menos el comportamiento actual. Detalle en `docs/DECISIONS.md` (2026-10-04).
- Una fila con placeholder que igual queda marcada por su peso en el portafolio muestra un `pct_of_sector` calculado sobre el grupo del placeholder; es engañoso y se acepta por ahora. Cómo narrar la parte sin sector queda para el refinamiento del prompt (#20, comentario del 2026-10-04).
- En la captura del portafolio local el único cambio real es el de las dos filas coreanas (`high` → `normal`); en `sectors` ningún nivel cambió (`Unknown` era 10,55% y ya salía `normal`; solo ocupaba un lugar en el reparto).
- No cubierto: un `.info` de yfinance que responde con datos raros en vez de fallar cae en `Unknown`, no en `Unavailable`. `sector_exposure` y `concentration` no avisan en su salida cuánto del portafolio no tiene sector; eso lo ve el prompt (#18, #20).

### Location

- `app/services/market_data.py` (fallback y aviso), `app/types.py` (constantes y docstrings), `app/services/market_data_provider.py` (usa `UNKNOWN_SECTOR`), `app/metrics/concentration.py`, `app/metrics/sector_exposure.py`, `app/metrics/context.py` (`_weight_by_exposure`).
- Commits: `7b045b0` (aviso y `Unavailable`), `c3e1105` (placeholders fuera de los niveles), `c946da8` (sector real entre ETFs).

### Tests

- 202 tests verdes (eran 193) y `uv run mypy app/` sin errores. Cambiados dos de `tests/test_market_data.py` que asumían `Unknown` y sin aviso; nuevos: aviso por ETF, el fallo no se cachea, `Unknown` sí se cachea, nivel `normal` para ambos placeholders en `concentration` y `sector_exposure`, sector real entre ETFs (en los dos órdenes) y un aviso único por ETF en `_build_holdings`.
- Los tests de `concentration`, `sector_exposure` y `_weight_by_exposure` fallan si se saca el cambio.
- Con yfinance real y la red cortada (proxy muerto, datos de los ETFs simulados): dos empresas con `Unavailable`, un solo `dataset_omitted` y nada escrito en la caché. Una línea de log por empresa, sin traceback.
- Comparación contra la captura real del portafolio local, antes y después, para `concentration` y `sectors`. No se corrió `scripts/smoke_test.py` (necesita Yahoo y Ollama reales).

### Issues

- Cerrado por esta unidad: #30.

## 2026-10-04 — Subidas de portafolio inválidas devuelven un 400 claro (#35)

### Purpose

Que un CSV mal armado diga qué le pasa, en lugar de caer en un 500 o en un 502 que habla de datos de mercado.

### Input

El archivo subido a `POST /analyze`, leído por `parse_portfolio`.

### Output

`parse_portfolio` levanta un 400 con motivo para: archivo vacío, binario o no UTF-8 / CSV ilegible, solo encabezado (`The portfolio has no positions.`), `quantity` en blanco, en cero o negativa (estas tres con el número de línea del CSV). Lo que ya daba 400 (faltan columnas, ticker en blanco, cantidad no numérica) sigue igual, con su mensaje.

### Logic

1. La lectura del CSV se envuelve: `EmptyDataError` → "empty file"; `UnicodeDecodeError` y `ParserError` → "not a valid UTF-8 CSV".
2. Después de validar columnas y normalizar tickers, un DataFrame vacío → "no positions".
3. Se recorren las cantidades; la primera en blanco (NaN) o `<= 0` corta con su línea (`índice + 2`: encabezado y base 0).

### Important assumptions

- Una cantidad negativa se rechaza, no se convierte: podría ser una posición corta y el análisis no la modela. Detalle en `docs/DECISIONS.md` (2026-10-04).
- Un ticker duplicado sigue aceptándose; se maneja más adelante.
- No probado de punta a punta contra `/analyze` con un archivo real; el 400 sale de `parse_portfolio`, antes de `build_context`.

### Location

`app/parser/portfolio_parser.py`, `tests/test_portfolio_parser.py`. Commit `cfda295`.

### Tests

- 208 tests verdes (eran 202) y `uv run mypy app/` sin errores. Nuevo: un test parametrizado con un caso por motivo (verifica el 400 y el mensaje exacto).
- Los 9 casos (los 6 nuevos, ticker en blanco, cantidad con texto y un CSV válido) corridos a mano contra `parse_portfolio` antes de escribir los tests.

### Issues

- Cerrado por esta unidad: #35.

## 2026-10-04 — `build_context` sale del event loop y la caché de mercado escribe con lock (#34)

### Purpose

Que mientras `/analyze` busca datos de mercado (minutos con la caché fría) el servidor siga atendiendo `/health` y los estáticos, sin que la caché se corrompa con varios threads.

### Input

Una subida a `POST /analyze` (sin cambios de formato).

### Output

La misma respuesta de `/analyze` que antes. Cambia el comportamiento del servidor: otros pedidos ya no esperan a que termine el análisis.

### Logic

1. `analyze_portfolio` llama a `build_context` con `run_in_threadpool`, igual que ya se hacía con las narraciones y `log_run`.
2. `JsonFileCache.set` toma un `threading.Lock` por instancia mientras actualiza el diccionario y reescribe el archivo; cada archivo de caché tiene su propio lock.
3. Las lecturas (`get`, `get_stale`, `age_seconds`) no toman el lock: buscar una sola clave es atómico en CPython y solo `set` recorre el diccionario.

### Important assumptions

- Dos pedidos que piden a la vez el mismo ETF frío lo buscan los dos en Yahoo (trabajo duplicado, nada se corrompe). Aceptado; ver `docs/DECISIONS.md` (2026-10-04).
- El umbral de 0.25 s del smoke test detecta el bloqueo con la caché tibia (el código viejo daba 0.43 s). No se probó con dos `/analyze` simultáneos contra el servidor real.
- La seguridad de las lecturas sin lock depende de CPython (GIL); no se verificó en otro intérprete.

### Location

`app/main.py`, `app/services/cache.py`, `tests/test_cache.py`, `scripts/smoke_test.py`. Commits `e1321fb` (código y test) y `b97e21a` (smoke test).

### Tests

- 209 tests verdes (eran 208) y `uv run mypy app/` sin errores. Nuevo: 40 threads escribiendo claves distintas en una misma caché; verifica que no hubo errores y que todas las entradas quedaron en memoria y en el archivo (releído con una instancia nueva).
- Sacando el lock, ese test falla 5 de 5 veces; con el lock pasa 5 de 5.
- `scripts/smoke_test.py` ahora consulta `/health` cada 0.2 s mientras corre `/analyze` y falla si alguna respuesta tarda más de 0.25 s. Con el cambio: 3 corridas, la consulta más lenta entre 4 y 6 ms (44 a 71 consultas). Sacando el `run_in_threadpool`: falló con 0.43 s.

### Issues

- Cerrado por esta unidad: #34.

## 2026-11-27 — Repo listo para ser público: historial sin datos reales, portafolio de ejemplo y README reescrito (#24)

### Purpose

Dejar el repo en condiciones de que lo evalúe alguien de afuera (quedó público y linkeado desde un CV): sin montos reales en el historial de git, con un portafolio que cualquiera pueda correr después de clonar, y con un README que cuente todo lo que hace la app.

### Input

El checklist de la revisión de publicación del 2026-11-27 y el repo recién pasado a público.

### Output

- Historial de git reescrito sin los cuatro fixtures `tests/fixtures/*_narration.py` (recortes con montos reales), y `main` subido con push forzado. Cambiaron todos los hashes; los citados en los docs (87) y en los issues (22) se reemplazaron por los nuevos.
- `data/sample.csv` nuevo: unos 1000 USD en 16 ETFs (un ETF del S&P 500, QQQ y 14 ETFs de un solo país). Reemplaza al anterior (VOO + QQQ).
- El portafolio local se llama `data/local_portfolio.csv` (su captura, `data/captures/local_portfolio.json`) y los scripts apuntan ahí. Las notas de docs e issues ya no usan el nombre de archivo anterior.
- README reescrito: qué problema resuelve, los cinco análisis, un ejemplo real corrido con `data/sample.csv`, cómo funciona (con diagrama), cómo correrlo, limitaciones con números, desarrollo, documentación y licencia ("All rights reserved").
- `.gitignore` suma `app/static/dev/` (copia de una captura real que usa el modo dev del frontend) y `.env.secrets`.

### Logic

1. Respaldo completo de la carpeta; `git filter-repo --invert-paths` sobre los cuatro fixtures; verificación contra el respaldo; push con `--force-with-lease` sobre el hash que tenía GitHub.
2. Los hashes viejos se tradujeron con la tabla que deja `git filter-repo` (`.git/filter-repo/commit-map`), por script, en los docs y en los textos de los issues.
3. Los montos del portafolio de ejemplo se calcularon con precios de yfinance del 2026-11-27 y se corrió con `scripts/capture_analyze.py`; esa captura es la fuente de los números del ejemplo del README.

### Important assumptions

- La reescritura y lo que implica para los hashes: `docs/DECISIONS.md`, "Real-portfolio fixtures removed from git history, which changed every commit hash".
- Cambió toda la cadena de hashes, no solo desde el primer fixture: el commit inicial lo creó GitHub firmado, y `git filter-repo` descarta las firmas.
- QQQ está en `data/sample.csv` para que haya superposición con el ETF del S&P 500: los ETFs de un solo país casi no comparten empresas.
- Las citas de narraciones del README son traducciones del español y lo dicen (#42).
- En la corrida de ejemplo, las 10 principales holdings de cada ETF cubren el 47% del dinero. Los porcentajes por sector se calculan sobre esa parte cubierta; la superposición y el peso de cada empresa, sobre el total.
- Errores del modelo vistos en esa corrida, citados en el README: la narración de concentración le atribuye a Tecnología el 21,95% que es el peso de Apple dentro del sector, y la de valuación llama a Tesla (0,94%) "el peso principal del portafolio".
- La página web commiteada lee `analysis`, campo que la API ya no devuelve, y muestra un error en lugar de los resultados. El README lo dice (#16); no se tocó.
- `docs/INSIGHTS.md` todavía documenta `expense_ratio`, eliminado el 2026-10-03.

### Location

- `data/sample.csv`, `scripts/capture_analyze.py`, `scripts/smoke_test.py`, `README.md`, `.gitignore`, `docs/DECISIONS.md`.
- Commits: `cd58912` (scripts) y `532b2e3` (portafolio de ejemplo); los de documentación, de `d25d0fb` a `08a21f9`.

### Tests

- Reescritura verificada contra el respaldo: de los 166 commits, 152 tienen exactamente el mismo contenido y 14 difieren solo en que les faltan los fixtures. Autores, fechas y mensajes coinciden, salvo los hashes citados. Los archivos locales (datos reales y trabajo sin commitear) coinciden por checksum.
- 209 tests verdes y `uv run mypy` sin errores, también con la red cortada y Ollama apagado.
- `scripts/smoke_test.py` de punta a punta con el portafolio local, después de la reescritura: OK.
- Comandos del README probados tal como están escritos: `curl` con `data/sample.csv` (`data_status: ok`, las 5 narraciones disponibles) y un CSV con cantidad negativa (400 con el número de línea).

### Issues

- Cerrado por esta unidad: #24.
- Creados: #41 (portafolio de ejemplo y fixtures sintéticos; el portafolio ya quedó, faltan los fixtures) y #42 (narraciones en inglés).

## 2026-11-28 — `capture_analyze.py` captura por defecto el portafolio de ejemplo, y `pyproject.toml` tiene descripción

### Purpose

Dos ajustes posteriores a #24: que el script de captura funcione en un clon recién bajado, donde no existe el portafolio local, y que el proyecto tenga una descripción real en lugar del texto por defecto de `uv init`.

### Input

`scripts/capture_analyze.py` apuntaba por defecto a `data/local_portfolio.csv`, que está ignorado por git; `pyproject.toml` decía `description = "Add your description here"`.

### Output

- Sin argumentos, `scripts/capture_analyze.py` usa `data/sample.csv` y escribe `data/captures/sample.json`. El portafolio local se sigue pudiendo capturar pasando la ruta.
- `pyproject.toml` describe el proyecto: "Analyzes the real exposure of an ETF portfolio by looking inside each ETF, with LLM-written narrations".

### Logic

Cambio de la constante `DEFAULT_CSV` y de la línea de uso del docstring; cambio del campo `description`.

### Important assumptions

- La entrada del 2026-11-27 dice que los scripts apuntan al portafolio local: desde este cambio, eso vale solo para `scripts/smoke_test.py` (`STRESS_CSV`, la prueba de carga), que sigue usando `data/local_portfolio.csv`. — Resolved 2026-11-30: `scripts/smoke_test.py` usa siempre `data/sample.csv` (pasó de punta a punta con Yahoo y Ollama reales); después se recapturó `data/captures/sample.json` y se regeneraron, desde esa captura, la copia del modo dev y los fixtures locales.

### Location

- `scripts/capture_analyze.py` (`0af2317`), `pyproject.toml` (`40a3049`).

### Tests

- Registrado el 2026-11-30, después del hecho: `DEFAULT_CSV` resuelve a `data/sample.csv`, que existe. No se volvió a correr la captura (pisaría `data/captures/sample.json` y llama al LLM).
