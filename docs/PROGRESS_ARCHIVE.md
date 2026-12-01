# Progress Log — Archive

Older entries moved out of `docs/PROGRESS.md` on 2026-10-02 and 2026-10-03 so that file stays short enough to read in full at the start of a session. Same format, same order (newest at the bottom), entries not rewritten: this is the first part of the same log, and new entries keep going into `docs/PROGRESS.md`.

## 2026-08-21 — Tipado del pipeline de /analyze con TypedDicts + CI

### Purpose

Tipar con TypedDicts las estructuras de datos que fluyen por el pipeline del endpoint `/analyze` (portfolio → holdings → exposure → sectores), y agregar `mypy` como chequeo estático en CI. Existe para que los cambios en la forma de los dicts que se pasan entre funciones se detecten en tiempo de desarrollo/CI en vez de en runtime.

### Input

- `parse_portfolio(file)`: un CSV subido (columnas `ticker`, `quantity`).
- El resto de las funciones del pipeline reciben la salida tipada de la función anterior (no hay input externo nuevo).

### Output

- Cada etapa del pipeline ahora declara su tipo de retorno via TypedDict (`Position`, `RawHolding`, `Holding`, `ExposureBySymbol`, `SectorExposure`), definidos en `app/types.py`.
- Un workflow de CI (`.github/workflows/typecheck.yml`) que corre `mypy app/` en cada push/PR a `main`.

### Logic

1. `app/types.py` define los TypedDicts que representan cada forma de dict del pipeline: `Position` → `RawHolding` → `Holding` (extiende `RawHolding`) → `ExposureBySymbol`/`SectorAccumulator` → `SectorExposure`.
2. `parse_portfolio` (en `app/parser/portfolio_parser.py`) castea el resultado de `df.to_dict(orient="records")` a `list[Position]`, ya que pandas no tipa esa salida.
3. `app/services/market_data.py` anota las firmas de `get_etf_holdings`, `get_all_holdings`, `weight_by_exposure` y `group_by_sector` con los TypedDicts correspondientes, siguiendo la forma real del dict en cada paso (documentada con un ejemplo en el docstring de cada función).
4. `get_etf_holdings` castea la respuesta de `yfinance` a `list[RawHolding]` porque la librería no está tipada.
5. `mypy` corre con `ignore_missing_imports = true` y `disallow_untyped_defs = false` (configurado en `pyproject.toml`), es decir: no es tipado estricto en todo el proyecto, solo valida consistencia donde ya hay anotaciones.
6. CI (`typecheck.yml`) instala dependencias con `uv sync` y corre `uv run mypy app/` en cada push/PR a `main`.

### Important assumptions

- El tipado es incremental y no estricto: funciones sin anotar (ej. `get_sector`, `get_ticker_info`) no son chequeadas por mypy (`disallow_untyped_defs = false`).
- Los `cast(...)` en `portfolio_parser.py` y `get_etf_holdings` son de confianza — no hay validación real en runtime de que el dict tenga esa forma; si pandas o yfinance cambian columnas/keys, mypy no lo va a detectar.
- `Holding` extiende `RawHolding` agregando `sector`, `etf`, `quantity` — asume que ese merge (`{**raw_holding, ...}`) siempre incluye todas las keys de `RawHolding`.

### Location

- Tipos: `app/types.py`
- Pipeline: `app/parser/portfolio_parser.py` (`parse_portfolio`), `app/services/market_data.py` (`get_etf_holdings`, `get_all_holdings`, `weight_by_exposure`, `group_by_sector`)
- Endpoint que orquesta el pipeline: `app/main.py` (`/analyze`)
- Config de mypy: `pyproject.toml` (`[tool.mypy]`)
- CI: `.github/workflows/typecheck.yml`
- Diagrama de arquitectura: `docs/Diagrama Arquitectura.dc.html`

### Tests

No hay tests automatizados en el proyecto (no se encontró carpeta `tests/` ni archivos de test propios). La validación de este trabajo es únicamente `uv run mypy app/` corriendo en CI.

## 2026-08-23 — Tests unitarios del pipeline de /analyze

### Purpose

Suite de tests unitarios para las cuatro funciones del pipeline de `/analyze` (`parse_portfolio`, `get_all_holdings`, `weight_by_exposure`, `group_by_sector`), y CI actualizado para correrlos. Existe para detectar roturas en la lógica de parseo/agregación sin depender de probar manualmente contra la API real de yfinance.

### Input

- Los mismos inputs que cada función del pipeline ya recibe en producción (ver nota anterior), pero con CSVs y dicts de ejemplo armados a mano en los tests en vez de datos reales.
- `get_all_holdings` en los tests recibe además `get_etf_holdings` y `get_sector` mockeados (no llama a yfinance).

### Output

- 11 tests (`uv run pytest`), todos pasando.
- `.github/workflows/ci.yml` (renombrado desde `typecheck.yml`) corre `mypy app/` y `pytest` en cada push/PR a `main`.

### Logic

1. `tests/test_portfolio_parser.py` cubre `parse_portfolio`: CSV válido, columnas faltantes → `HTTPException 400`, `quantity` no numérico → `HTTPException 400`, y normalización de tickers (minúsculas/espacios → mayúsculas sin espacios).
2. `tests/test_market_data.py` cubre `get_all_holdings` mockeando `get_etf_holdings` y `get_sector` vía `monkeypatch.setattr` sobre el módulo `app.services.market_data` (necesario porque esas funciones se llaman sin calificar dentro del módulo).
3. `weight_by_exposure` se testea con holdings de dos ETFs (VOO, QQQ) donde el símbolo NVDA se repite en ambos, verificando el cálculo de `dollar_exposure` y que `exposure_by_etf` separe el aporte de cada ETF.
4. `group_by_sector` se testea con un `list[ExposureBySymbol]` armado directamente (no derivado de `weight_by_exposure`), verificando que se agregue por sector y que los `percent` de todos los sectores sumen 100.
5. Los montos en dólares se comparan con `pytest.approx` para evitar falsos negativos por imprecisión de floats.
6. `pyproject.toml` agrega `[tool.pytest.ini_options] pythonpath = ["."]` para que `app` se pueda importar sin importar cómo se invoque `pytest`.

### Important assumptions

- Los mocks de `get_etf_holdings`/`get_sector` asumen que el nombre de esas funciones se resuelve desde el namespace del módulo `market_data` al momento de la llamada — si se refactorizan a imports directos en otro módulo, el `monkeypatch.setattr` actual dejaría de interceptarlas.
- No hay tests de integración contra la API real de yfinance ni del endpoint `/analyze` vía FastAPI `TestClient` — solo las funciones del pipeline en aislamiento.
- `mypy` no corre sobre `tests/` (el comando de CI es `mypy app/`), así que el tipado de los tests no está verificado estáticamente. — *Resuelto 2026-09-03: CI ahora corre `uv run mypy` con `files = ["app", "tests"]` en `pyproject.toml`.*

### Location

- Tests: `tests/test_portfolio_parser.py`, `tests/test_market_data.py`
- Config de pytest: `pyproject.toml` (`[tool.pytest.ini_options]`)
- CI: `.github/workflows/ci.yml`

### Tests

- `parse_portfolio`: CSV válido, columnas faltantes, quantity no numérica, normalización de tickers.
- `get_all_holdings`: agrega `sector`/`etf`/`quantity` correctamente; descarta silenciosamente un ETF cuyo `get_etf_holdings` tira excepción.
- `weight_by_exposure`: cálculo de exposición en dólares por holding; holding único sin overlap; overlap real de un símbolo en dos ETFs (suma `total_exposure`, separa `exposure_by_etf`).
- `group_by_sector`: agregación de dos símbolos del mismo sector; `percent` de todos los sectores suma 100.

## 2026-08-27 — Cierre del MVP: análisis con LLM (Ollama), limpieza, manejo de errores y Dockerfile

### Purpose

Cerrar el MVP: agregar el análisis cualitativo con LLM que faltaba en `/analyze`, sacar las rutas de debug del contrato público, blindar el pipeline contra fallos no manejados, y dejar la app containerizada. Existe para pasar de "el pipeline calcula números pero no hay insight, ni manejo de errores, ni forma de deployarlo" a un MVP demoable y portable.

### Input

- `/analyze` sigue recibiendo lo mismo: un CSV (`ticker`, `quantity`) vía `multipart/form-data`.
- Nuevo: variables de entorno `OLLAMA_HOST` (default `http://localhost:11434`) y `OLLAMA_MODEL` (default `llama3.1`), leídas en el momento de cada llamada al LLM.

### Output

- `/analyze` devuelve `AnalyzeResponse`: `{"sectors": [...], "analysis": {"summary": str, "available": bool}}` en vez de la lista de sectores sola.
- `/upload`, `/ticker/{ticker}` y `/holdings/{ticker}` ya no existen — `/analyze` y el health check (`/`) son las únicas rutas.
- Una imagen Docker de la app (construida y probada localmente, no publicada en ningún registry).

### Logic

1. `app/services/llm.py`: `analyze_with_llm(sectors)` arma un prompt con criterio explícito de diversificación (constante `CONCENTRATION_THRESHOLD_PERCENT = 35.0`) y llama a `ollama.Client(host, timeout=30).chat(model, ...)`; un `except Exception` amplio devuelve `{"available": False, "summary": "..."}` en vez de dejar que el fallo llegue a la ruta.
2. `app/main.py` conecta `get_all_holdings → weight_by_exposure → group_by_sector → analyze_with_llm`, envuelve el paso de datos de mercado en try/except (`HTTPException(502)`), y si `sectors` queda vacío también devuelve `502` en vez de una respuesta vacía silenciosa.
3. `group_by_sector` (`market_data.py`) suma un guard: `percent` da `0.0` en vez de `ZeroDivisionError` cuando la exposición total es cero.
4. Se eliminaron `/upload`, `/ticker/{ticker}`, `/holdings/{ticker}` y la función `get_ticker_info` (quedaba huérfana).
5. Limpieza de archivos sueltos: `app/ejemplo.py`, `data/sample copy.csv`, `main.py` de raíz (boilerplate de `uv init`).
6. `Dockerfile` nuevo (`python:3.12-slim` + `uv sync --frozen --no-dev`) solo para la app — Ollama nunca se bundlea, la conexión es siempre externa vía `OLLAMA_HOST`/`OLLAMA_MODEL` en runtime, porque app y Ollama están pensados para vivir en máquinas separadas.

### Important assumptions

- Ollama tiene que estar accesible en `OLLAMA_HOST` con `OLLAMA_MODEL` ya descargado (`ollama pull llama3.1`); si no está disponible, `/analyze` responde `200` con `analysis.available: false`, nunca rompe por esto.
- La primera llamada a un modelo que no está cargado en memoria de Ollama puede tardar bastante más que el timeout de 30s del cliente (carga en frío) — es esperado, no un bug; las llamadas siguientes son rápidas (~2s).
- El prompt evita a propósito recomendar tickers/ETFs concretos — queda como mejora futura (necesitaría un catálogo de instrumentos por sector), no implementada.
- El destino de deploy de Ollama en la nube sigue sin definir (candidato: Oracle Cloud free tier) — el Dockerfile solo prueba que la app es portable, no despliega nada.
- El frontend queda deliberadamente pospuesto; la forma de `AnalyzeResponse` (`{sectors, analysis}`) está pensada para que un frontend futuro la consuma sin requerir cambios en el backend.
- No se agregaron tests nuevos para este trabajo (por convención del proyecto: no se escriben tests salvo pedido explícito).

### Location

- Análisis LLM: `app/services/llm.py` (`analyze_with_llm`, `_build_prompt`, `CONCENTRATION_THRESHOLD_PERCENT`)
- Tipos de respuesta: `app/types.py` (`LLMAnalysis`, `AnalyzeResponse`)
- Endpoint: `app/main.py` (`/analyze`, únicas rutas: `/` y `/analyze`)
- Guard de división: `app/services/market_data.py` (`group_by_sector`)
- Containerización: `Dockerfile` (raíz del proyecto)

### Tests

No se agregaron tests automatizados nuevos — los 11 tests existentes en `tests/` siguen pasando sin cambios (no tocan las rutas eliminadas ni el código de LLM). La verificación de este trabajo fue manual: `mypy`/`pytest` en cada etapa, smoke tests de `/analyze` vía `curl` con Ollama arriba y abajo, y `docker build` + `docker run` con chequeo del health check. Quedan anotados como casos a cubrir más adelante (no implementados): `analyze_with_llm` con `ollama.Client` mockeado (éxito y excepción), `group_by_sector` con `total_exposure` todo en cero, y un test con `TestClient` para el `502` de `/analyze`.

## 2026-09-01 — LLM en threadpool + frontend estático mínimo

### Purpose

Dos cambios: (1) que la llamada bloqueante al LLM en `/analyze` no congele el event loop de FastAPI mientras Ollama responde; (2) una UI web mínima servida por la misma app, para usar el analizador sin depender de `curl`.

### Input

- Threadpool: sin cambios. `/analyze` sigue recibiendo un CSV (`ticker`, `quantity`) por `multipart/form-data`.
- Frontend: el usuario carga el portfolio desde el navegador, subiendo un CSV o tipeando filas en una tabla de dos columnas.

### Output

- Threadpool: sin cambio de contrato. `/analyze` devuelve el mismo `AnalyzeResponse`.
- Frontend: `GET /` sirve `index.html`, assets en `/static`. El health check se movió de `/` a `GET /health`. La página renderiza la tabla de exposición por sector (ordenada por %) y el bloque de análisis del LLM.

### Logic

1. `analyze_portfolio` es `async` y antes llamaba `analyze_with_llm(sectors)` de forma directa y bloqueante. Ahora usa `await run_in_threadpool(analyze_with_llm, sectors)`: la llamada sync a Ollama corre en un hilo del pool y el event loop queda libre. `llm.py` no cambió.
2. `main.py` define `STATIC_DIR = app/static`, monta `StaticFiles` en `/static`, sirve `index.html` con `FileResponse` en `/`, y expone el health check en `/health`.
3. `index.html` tiene dos modos por radio ("Subir CSV" / "Cargar a mano"); el modo manual usa una `<table>` con filas ticker/quantity (agregar / borrar fila).
4. `app.js`: al enviar arma un `File`. En modo CSV usa el archivo elegido; en modo manual construye el string CSV (`ticker,quantity\n...`) desde la tabla y lo envuelve en un `File`. Siempre hace `POST /analyze` con `FormData` campo `file` — mismo contrato que subir un archivo, sin cambios de backend.
5. La respuesta se renderiza: sectores ordenados por `percent` desc, montos en USD, ETFs = keys de `exposure_by_etf`; `analysis.summary` va a un `<pre>`, con aviso atenuado si `analysis.available` es `false`. Errores 400/502 muestran el `detail` del JSON.

### Important assumptions

- El threadpool de Starlette/AnyIO tiene ~40 hilos: suficiente acá, no pensado para alta concurrencia.
- El frontend asume mismo origen que la API (sin CORS). Los estáticos entran en la imagen Docker porque el `Dockerfile` ya hace `COPY app ./app`.
- Mover el health check a `/health` es un cambio de contrato: un chequeo externo que apuntara a `/` hay que actualizarlo (el `Dockerfile` no tiene `HEALTHCHECK`, CI no lo usa).
- El modo manual arma el CSV sin escapar comas/comillas — los tickers son alfanuméricos simples.
- La primera llamada al LLM con modelo frío puede exceder el timeout de 30s de `llm.py`: esperado.

### Location

- Threadpool: `app/main.py` (`analyze_portfolio`).
- Frontend backend: `app/main.py` (`STATIC_DIR`, `index`, `health`, `app.mount`).
- Estáticos: `app/static/index.html`, `app/static/style.css`, `app/static/app.js`.
- Docs: `README.md` (sección "Frontend", tabla de endpoints).
- Commits: `130b24f` (threadpool), `4e42f78` (frontend).

### Tests

Sin tests automatizados nuevos; los 11 existentes siguen pasando (no tocan `/` ni el código nuevo). Verificación manual: `mypy app/` y `pytest` verdes; `curl` a `/`, `/health`, `/static/*` → 200, `/analyze` con `data/sample.csv` → 200 con sectores + análisis, CSV sin columna → 400; browser headless vía CDP → toggle CSV/manual y carga manual (`VOO 10 / QQQ 5`) + Analizar renderizan tabla y análisis OK (único error de consola: `favicon.ico` 404, inofensivo). Sin cubrir automáticamente: `analyze_with_llm` en threadpool, render del frontend, y el modo "Subir CSV" por clic real (solo probado por `curl`).

## 2026-09-03 — Cache en disco de holdings de ETF y lookups de sector

### Purpose

Evitar re-pegarle a yfinance en cada `/analyze`. Un portfolio de 10–20 ETFs tardaba varios minutos por corrida porque se re-descargaba toda la data de mercado (holdings top-10 por ETF + sector por símbolo, con `time.sleep(0.2)` entre lookups). Duele sobre todo al iterar el prompt del LLM, donde la data no cambia y solo cambia el prompt. Existía solo un `sector_cache` en memoria que se perdía al reiniciar. De paso se aisló todo el código acoplado a yfinance en un módulo aparte para que el cache no dependa del formato de la fuente.

### Input

- `get_etf_holdings(ticker: str)` y `get_sector(symbol: str)` en `app/services/market_data.py` — sin cambio de firma para quien las llama (`get_all_holdings`).
- Config vía env vars, leídas en el import de `market_data.py`: `ETF_CACHE_ENABLED` (default `1`), `ETF_CACHE_DIR` (default `.cache`, relativo al CWD), `ETF_CACHE_TTL_SECONDS` (default `259200` = 3 días; `0` = nunca vence).

### Output

- Sin cambio de contrato: `get_etf_holdings` sigue devolviendo `list[RawHolding]`, `get_sector` devuelve `str`, `/analyze` responde el mismo `AnalyzeResponse`.
- Efecto lateral: dos archivos JSON en `ETF_CACHE_DIR` (`etf_holdings.json`, `sectors.json`), con forma `{clave: {"value": <dato>, "ts": <epoch>}}`, legibles a mano.

### Logic

1. `app/services/cache.py`: `JsonFileCache` implementa la interfaz `CacheBackend` (Protocol: `get` / `get_stale` / `set`). Carga el archivo a memoria una vez; cada `set` reescribe todo el archivo de forma atómica (`tempfile.mkstemp` + `os.replace`). `get` devuelve `None` si la entrada falta o venció; `get_stale` la devuelve ignorando el vencimiento. `ttl_seconds <= 0` → nunca vence. Serialización tolerante a escalares numpy (`_json_safe`).
2. `app/services/market_data_provider.py`: única capa acoplada a yfinance. `fetch_etf_holdings` y `fetch_sector` (esta última carga el `time.sleep(0.2)` de rate-limit). Devuelven las formas normalizadas del proyecto; `market_data.py` ya no importa yfinance.
3. `get_etf_holdings`: si hay valor cacheado no vencido → devolverlo. Si no, `fetch_etf_holdings`; ante excepción, si hay copia vieja → `logger.warning` + servir la vieja; si no → re-lanzar (`get_all_holdings` lo captura con `continue` y saltea ese ETF; si se saltean todos, `main.py` ya devuelve 502). Éxito → cachear.
4. `get_sector`: misma estructura; el fallback sin copia vieja es `"Unknown"` (como antes, sin cachear el fallo).
5. El backend JSON está detrás de `CacheBackend` para poder cambiarlo por SQLite / Redis / DB contenerizada sin tocar `market_data.py`.

### Important assumptions

- Refresh **a pedido** (lazy): la primera corrida con un ETF nuevo/vencido paga el costo de yfinance; no hay proceso que precaliente el cache. Un cron de warming queda en el backlog para deploy multiusuario.
- Las env vars se leen en el import → cambiarlas requiere reiniciar el proceso. Testear el camino `CACHE_ENABLED=False` limpio probablemente pida mover esa lectura a un factory.
- Se cachea `"Unknown"` cuando yfinance responde pero no clasifica el símbolo (se mantiene el comportamiento previo); solo NO se cachea cuando la llamada tira excepción.
- El dir del cache dentro del contenedor Docker es efímero (hay que montar un volumen para persistirlo). `.cache/` está en `.gitignore`.
- `RawHolding` (en `app/types.py`) es el contrato de datos normalizado, pero la salida de `fetch_etf_holdings` sigue siendo un `cast` sin validación real en runtime.

### Location

- Cache genérico: `app/services/cache.py` (`CacheBackend`, `_Entry`, `JsonFileCache`, `_json_safe`).
- Capa yfinance: `app/services/market_data_provider.py` (`fetch_etf_holdings`, `fetch_sector`).
- Orquestación cache + provider: `app/services/market_data.py` (`get_etf_holdings`, `get_sector`, constantes `CACHE_*`, singletons `_holdings_cache` / `_sector_cache`).
- Docs: `README.md` (sección "Caching", tabla de env vars; 3 bullets nuevos en "Known pending items").
- Commits: `afe66c3` (cache + tests), `d8f5d3c` (provider + integración + `.gitignore`), `ed4ec07` (README).

### Tests

- Nuevos: `tests/test_cache.py` (8 tests de `JsonFileCache`): roundtrip `set`/`get`; `get` → `None` en clave faltante y en entrada vencida (monkeypatch de `time.time`); `ttl=0` nunca vence; `get_stale` devuelve lo vencido y `None` si nunca se cacheó; JSON corrupto → cache vacío; persistencia entre instancias sobre el mismo path; `numpy.float64` sobrevive el roundtrip vía `_json_safe`.
- Los 11 tests previos siguen verdes sin tocarlos (monkeypatchean `market_data.get_etf_holdings` / `get_sector`, que siguen existiendo).
- Verificación manual: `uv run mypy` + `pytest` verdes (19); smoke con provider stubbeado → 2da llamada no re-fetchea, se crea el JSON, fallback a dato viejo con `ttl` vencido, `raise` sin copia previa.
- La orquestación de `market_data.py` (`get_etf_holdings` / `get_sector` con cache) todavía no tiene tests de integración automatizados — anotado en "Known pending items" del `README.md`.

## 2026-09-03 — CI: mypy sobre app + tests (antes solo app)

### Purpose

CI corría `uv run mypy app/`, así que el tipado de `tests/` (que también usa los TypedDicts del proyecto) no se verificaba. Se extiende el chequeo a todo el código versionado. No había sido una decisión deliberada — la entrada del 2026-08-23 lo anotaba como limitación.

### Input / Output

Solo config de tooling; sin cambios de runtime.

### Logic

1. `pyproject.toml` `[tool.mypy]` → `files = ["app", "tests"]` (única fuente de verdad del alcance).
2. `.github/workflows/ci.yml`: el step pasa de `uv run mypy app/` a `uv run mypy` (sin path, toma el alcance de `pyproject.toml`). Correr `uv run mypy` local = lo mismo que CI.

### Important assumptions

- Sigue siendo tipado incremental (`disallow_untyped_defs = false`): funciones sin anotar no se chequean.
- Código Python nuevo fuera de `app/` y `tests/` (ej. `scripts/`) hay que sumarlo a `files`.

### Location

`pyproject.toml` (`[tool.mypy] files`), `.github/workflows/ci.yml` (step "Run mypy"). Commit `23d53cb`.

### Tests

`uv run mypy` → 13 archivos sin errores; `pytest` 19 verdes.

## 2026-09-08 — Tests de integración de la orquestación de cache en market_data.py

### Purpose

Cerrar el gap anotado en la entrada del 2026-09-03: `get_etf_holdings` y `get_sector` (la capa que envuelve el cache en disco + el `market_data_provider`) no tenían tests automatizados, solo un smoke manual descartable. Existen para fijar el comportamiento de cada rama de la orquestación (hit, miss, vencido, fallo del provider, cache apagado) sin pegarle a yfinance.

### Input

Ninguno nuevo de runtime. Los tests reciben, vía fixtures de pytest: `tmp_path` (carpeta temporal por test) y `monkeypatch` (para reemplazar los singletons `_holdings_cache` / `_sector_cache` y la constante `CACHE_ENABLED` de `market_data`, y para stubbear `market_data_provider.fetch_etf_holdings` / `fetch_sector`).

### Output

Solo tests. `tests/test_market_data.py` pasa de 8 a 17 tests (1 fixture nueva + 9 casos). Sin cambios en código de producción.

### Logic

1. Fixture `isolated_cache`: apunta los dos singletons de cache a archivos JSON en `tmp_path` (nunca el `.cache/` real) y fuerza `CACHE_ENABLED=True`. `monkeypatch` revierte todo al terminar cada test.
2. Cada test stubbea el provider con una función que cuenta llamadas o que tira excepción (`_raise_value_error`), y verifica el resultado + los efectos (archivo de cache en disco, `caplog` para el warning).
3. Vencimiento forzado con `monkeypatch.setattr("app.services.cache.time.time", ...)`: se sella la entrada en `t=1000` y se adelanta el reloj más allá del TTL.
4. `CACHE_ENABLED=False` se prueba con `monkeypatch.setattr` directo sobre la constante del módulo — funciona sin `importlib.reload` porque las funciones releen la global en cada llamada. El factory de config que se preveía en la entrada del 2026-09-03 terminó **no siendo necesario**.

### Important assumptions

- Los tests dependen de que `market_data.py` lea `CACHE_ENABLED` como global en cada llamada (no capturada en una local). Si eso cambia, el test `test_cache_disabled_refetches_even_with_a_cache_file` deja de ser válido.
- Se monkeypatchea `app.services.cache.time.time` (no `time.time` global) para forzar vencimiento; asume que `cache.py` importa `time` como módulo.
- `get_sector` en la rama stale **no loguea** warning (solo `get_etf_holdings` lo hace); el test de stale de sector no verifica `caplog`, es intencional.
- La aserción de que `ts` es `float` asume que `time.time()` no devuelve un entero exacto (JSON lo cargaría como `int`); en la práctica nunca pasa.

### Location

- Tests: `tests/test_market_data.py`, sección "cache orchestration: get_etf_holdings / get_sector" (fixture `isolated_cache`, constante `HOLDINGS_VOO`, helper `_raise_value_error`, 9 `test_*`).
- Código bajo test (sin cambios): `app/services/market_data.py` (`get_etf_holdings`, `get_sector`).
- Docs: `README.md` "Known pending items" — el bullet de "Test coverage gaps" ya no lista la orquestación de cache.
- Commit: `a3a567d`.

### Tests

Casos cubiertos (todos con provider stubbeado):

- **holdings**: cache hit no re-fetchea (cuenta de llamadas); un `set` exitoso persiste `{ticker: {"value": [...], "ts": <float>}}` en el JSON; entrada vencida + fetch falla → sirve la vieja + `logger.warning` (verificado con `caplog`); nada cacheado + fetch falla → re-lanza `ValueError`; `get_all_holdings` con ese ticker lo saltea (`continue`) y devuelve `[]`; `CACHE_ENABLED=False` re-fetchea siempre aunque haya archivo, y no escribe el cache.
- **sector**: cache hit no re-fetchea; sin copia vieja + fetch falla → `"Unknown"`; con copia vieja + fetch falla → devuelve la vieja.

`uv run mypy` → sin errores; `uv run pytest` → 28 verdes.

No cubierto (sigue en "Known pending items"): `analyze_with_llm` con `ollama.Client` mockeado, `group_by_sector` con exposure en cero, `TestClient` para el 502 de `/analyze`.

## 2026-09-14 — Paquete de métricas auto-registrables + 4 métricas nuevas (overlap, concentración, asset class, valuation)

### Purpose

Reemplazar el pipeline hardcodeado de sector exposure (`main.py` llamando a mano a `group_by_sector`) por un mecanismo de métricas auto-registradas por decorador, y calcular (sin narración LLM) los 4 insights nuevos definidos en `docs/insights.md`: overlap entre ETFs, concentración de holdings, asset class split, y perfil de valuación, más `expense_ratio` como dato de soporte. Existe para poder agregar futuras métricas sin tocar `main.py`, y para que las métricas que ponderan por plata invertida (`asset_class`, `valuation`, `expense_ratio`) usen la inversión real por ETF y no una aproximación subestimada.

### Input

`/analyze` sigue recibiendo lo mismo: un CSV (`ticker`, `quantity`). Internamente, cada métrica recibe un `MetricContext` (armado una sola vez por request): holdings, `ExposureBySymbol` ya pesado, `etf_usd_exposure` (nuevo), `total_usd_exposure`, y los ETFs excluidos.

### Output

`AnalyzeResponse` suma, además de `sectors`/`analysis` (sin cambios): `overlap`, `overlap_by_etf`, `concentration`, `top_holdings_chart`, `asset_class`, `valuation`, `expense_ratio`, `excluded_etfs`, `metrics_status`.

### Logic

1. `app/metrics/__init__.py` usa `pkgutil.iter_modules` para importar todos los `.py` del paquete al arrancar, disparando el decorador `@register_metric` de cada uno — no hay lista a mano en ningún lado; agregar una métrica es crear el archivo.
2. `build_context(portfolio)` corre `get_all_holdings` + `weight_by_exposure` una sola vez y arma `etf_usd_exposure = quantity × etf_price` por ETF — deliberadamente no una suma de `exposure_by_etf`, que solo cubre el top-10 de holdings que trae yfinance y subestimaría la inversión real.
3. `run_all(ctx)` corre cada métrica registrada, mergea sus fragments al nivel superior de la respuesta, y aísla fallos por métrica en `metrics_status` (`{"available": bool, "reason": ...}`) en vez de tirar abajo `/analyze` — mismo espíritu que `analysis.available`.
4. `get_all_holdings` distingue ETFs excluidos `not_found` (ticker inválido/delisted, incluye ahora un HTTP 404 plano además de `YFDataException`) de `fetch_error` (red/timeout/5xx), vía un helper de clasificación centralizado en `market_data_provider.py`.
5. `asset_class`, `valuation` y `expense_ratio` hacen un fetch nuevo por ETF (`asset_classes`, `equity_holdings`, `fund_operations`, cacheados en disco igual que holdings/sector) y toleran que un ETF puntual falle sin tirar abajo toda la métrica — solo se marcan `unavailable` si ningún ETF resolvió.

### Important assumptions

- Los 4 insights nuevos no tienen narración LLM todavía — `llm.py` sigue leyendo solo `sectors`, sin cambios; queda para la próxima sesión.
- `equity_holdings` de yfinance viene invertido (guarda `1/PE` en vez de `PE`) — se reinvierte en `fetch_equity_holdings`; confirmado contra `trailingPE` real de VOO/QQQ.
- `expense_ratio` no ocupa uno de los 5 slots de insight (es dato de soporte, no narrado por ahora) pero pasa por el mismo mecanismo de registro, sin caso especial.
- Si un ETF queda con lista de holdings vacía (fetch exitoso pero sin datos), no hay `etf_price` disponible por ese camino y ese ETF queda fuera de `etf_usd_exposure` — no participa en `asset_class`/`valuation`/`expense_ratio`. Caso borde anotado, no resuelto.

### Location

- Paquete de métricas: `app/metrics/` (`registry.py`, `context.py`, `sector_exposure.py`, `overlap.py`, `concentration.py`, `asset_class.py`, `valuation.py`, `expense_ratio.py`, `__init__.py`)
- Excepciones y fetches nuevos: `app/services/market_data_provider.py` (`ETFNotFoundError`, `ETFFetchError`, `_classify_fund_data_error`, `fetch_asset_classes`, `fetch_equity_holdings`, `fetch_fund_operations`)
- Cache wrappers nuevos + `get_all_holdings` actualizado: `app/services/market_data.py`
- Tipos nuevos: `app/types.py`
- Endpoint: `app/main.py` (`/analyze` usa `build_context` + `run_all`)
- Doc de referencia de la forma exacta de cada dato: `docs/insights.md`
- Commit: `2d466a2`.

### Tests

`tests/test_market_data.py` actualizado: los 2 tests de `get_all_holdings` desempaquetan la tupla nueva (`holdings, excluded`) y assertan el `ExcludedETF` generado. No se agregaron tests automatizados nuevos para las métricas en sí (por convención del proyecto). Verificación manual: `uv run mypy` limpio, `uv run pytest` 28 verdes; la clasificación `not_found`/`fetch_error` se probó con 4 casos simulados (timeout sin `response`, `response=None`, HTTP 500, HTTP 404); y un smoke test end-to-end en Chrome headless real (subida de CSV vía `DOM.setFileInputFiles`, submit real) confirmó que `app/static/index.html` sigue renderizando `sectors`/`analysis` sin romperse con la respuesta ampliada.

## 2026-09-15 — Cobertura de tests para app/metrics/ + fix de ticker duplicado en etf_usd_exposure

### Purpose

Cerrar la deuda de tests automatizados del paquete `app/metrics/` (agregado en `2d466a2` sin tests, según quedó anotado en la entrada anterior). Son cálculos con plata real, así que se priorizó por riesgo en vez de cobertura pareja. Durante la exploración apareció un bug real no documentado: `_etf_usd_exposure` perdía la cantidad de la primera posición cuando un ticker aparecía dos veces en el portfolio — se arregló como parte de este cierre.

### Input

Sin cambios en la superficie pública (`/analyze` sigue recibiendo el mismo CSV). Los tests nuevos construyen `MetricContext`/`Position`/`Holding` a mano, sin red real, con el mismo patrón de `monkeypatch` que ya usa `tests/test_market_data.py`.

### Output

Sin cambios en el shape de `AnalyzeResponse`. El fix cambia el *valor* de `etf_usd_exposure[etf]` (y por lo tanto `total_usd_exposure`, `asset_class`, `valuation`, `expense_ratio`) solo en el caso borde de un ticker repetido en el portfolio: antes tomaba la última cantidad vista, ahora las suma.

### Logic

1. En `_etf_usd_exposure` (`context.py`), `quantity_by_etf` pasó de una dict comprehension que pisa (`{ticker: quantity for ...}`) a un loop que acumula (`.get(ticker, 0) + quantity`) — mismo patrón que ya usa `weight_by_exposure` para `exposure_by_etf`.
2. Se confirmó que el bug era puntual y no un patrón repetido: `get_all_holdings` trabaja sobre una lista (no pisa), y `weight_by_exposure`/`group_by_sector` ya acumulaban correctamente — solo `_etf_usd_exposure` tenía el patrón de pisado.
3. Un archivo de test por módulo del paquete, siguiendo la convención de `test_market_data.py`: funciones planas `test_<función>_<comportamiento>`, helpers `make_*` tipados, `monkeypatch.setattr` sobre el namespace del módulo bajo test, `pytest.approx` para floats.
4. Para `asset_class`/`valuation`/`expense_ratio` se mockea el fetch (`get_asset_classes`/`get_equity_holdings`/`get_fund_operations`) en el namespace del propio módulo de la métrica, porque cada uno importa la función directo en vez de re-exportar `market_data`.
5. `registry.py` se testea reasignando `_REGISTRY` a un dict vacío por test (vía `monkeypatch.setattr`), porque es estado global poblado al importar cada metric module — evita chocar con el guard de nombre duplicado entre tests.

### Important assumptions

- El caso de un ETF con holdings fetcheados pero vacíos (ya documentado como gap conocido en la entrada del `2d466a2`) sigue sin resolverse — se agregó un test que fija ese comportamiento actual (el ETF queda ausente de `etf_usd_exposure`), no se arregló.
- `sector_exposure.py` (passthrough trivial a `group_by_sector`, ya cubierto indirectamente) y toda la narración LLM quedaron fuera de alcance a pedido explícito.

### Location

- Fix: `app/metrics/context.py` (`_etf_usd_exposure`).
- Tests nuevos: `tests/test_metrics_context.py`, `tests/test_metrics_overlap.py`, `tests/test_metrics_concentration.py`, `tests/test_metrics_asset_class.py`, `tests/test_metrics_valuation.py`, `tests/test_metrics_expense_ratio.py`, `tests/test_metrics_registry.py`.
- Commits: `cf9c681`..`eefc9f6` (7 commits, uno por módulo + uno para el fix).

### Tests

45 tests nuevos (73 en total con los 28 preexistentes), `uv run pytest` y `uv run mypy app/ tests/` en verde en cada etapa. Por módulo: `context` (6 — incluye el fix de ticker duplicado y el gap de holdings vacíos); `overlap` (9 — filtro `>=2` ETFs, cap `min()` en ambas direcciones, sin doble conteo entre 3 ETFs, guard de exposure cero, orden + estabilidad, redondeo); `concentration` (9 — orden por `total_exposure` crudo no por `etf_count`, boundary `TOP_N=20` en 19/20/21, guard de total cero, empates, input vacío, `threshold_pct`); `asset_class` (8 — los 3 rankings no se mezclan entre sí y ordenan por dólares no por %, tolerancia a fallas por ETF, `ValueError` si fallan todos, guard de total cero); `valuation` (6 — spread independiente por métrica, delta 0 con un solo ETF, empates, tolerancia/all-fail, guard); `expense_ratio` (4 — mismo patrón tolerante/all-fail, fórmula de `annual_cost_usd`, guard); `registry` (3 — nombre duplicado, merge de fragments, aislamiento de una métrica que falla).

## 2026-09-16 — Migración de group_by_sector y umbral de concentración a metrics/sector_exposure

### Purpose

Terminar la migración a `app/metrics/` que quedó pendiente en el cierre del 2026-09-14: esa entrada movió 4 métricas nuevas al paquete pero dejó `sector_exposure.py` llamando a `group_by_sector` en `market_data.py`, la única que no seguía el patrón. De paso, se migró el umbral de concentración sectorial (`CONCENTRATION_THRESHOLD_PERCENT`), que vivía suelto en `llm.py` como texto de prompt, a un cálculo determinístico dentro de la métrica.

### Input

Mismo input de siempre: `ctx["weighted"]` (`list[ExposureBySymbol]`), armado una vez por request en `MetricContext`. Sin cambios en la superficie de `/analyze` (sigue recibiendo el CSV `ticker,quantity`).

### Output

`SectorExposure` suma un campo nuevo: `is_concentrated: bool` por sector (el resto de la forma —`sector`, `total_exposure`, `percent`, `exposure_by_etf`— no cambia). `analysis.summary` (texto del LLM) puede variar de fraseo, porque el prompt ya no le pide al modelo que juzgue el umbral él mismo.

### Logic

1. El cuerpo de `group_by_sector` se movió tal cual a un helper privado `_group_by_sector` dentro de `sector_exposure.py`, igual que el patrón que ya usan `asset_class.py`/`valuation.py` (agregación inline en el módulo de la métrica, no delegada a `market_data.py`).
2. `CONCENTRATION_THRESHOLD_PERCENT = 35.0` se movió desde `llm.py` a `sector_exposure.py`, como constante de módulo bien visible (a pedido explícito, para poder tunearla fácil mientras se itera).
3. Cada sector calcula `is_concentrated = percent > CONCENTRATION_THRESHOLD_PERCENT` (con el mismo guard que ya existía para `percent`: `False` si la exposición total es cero).
4. `llm.py` importa la constante desde `sector_exposure.py` (una sola fuente de verdad) y el prompt marca `[CONCENTRADO]` en la línea de cada sector ya flageado — el LLM deja de comparar porcentajes, solo interpreta y redacta sobre un hecho ya calculado.
5. `market_data.py` quedó sin `group_by_sector` ni los imports (`SectorAccumulator`, `SectorExposure`) que ya no usaba.

### Important assumptions

- `is_concentrated` usa `>` estricto, no `>=`: un sector exactamente en el umbral (35.0%) no se marca como concentrado.
- El nuevo fraseo del prompt no se validó contra una corrida real de Ollama en esta sesión — solo se verificó el texto del prompt generado (test), no la calidad de la respuesta del modelo.
- El campo `is_concentrated` todavía no se renderiza en el frontend (`app/static/`), que sigue mostrando solo sector/%/exposición/ETFs.

### Location

- Métrica: `app/metrics/sector_exposure.py` (`compute`, `_group_by_sector`, `CONCENTRATION_THRESHOLD_PERCENT`)
- Prompt: `app/services/llm.py` (`_build_prompt`)
- Tipos: `app/types.py` (`SectorExposure.is_concentrated`)
- Limpieza: `app/services/market_data.py` (sin `group_by_sector`)
- Commits: `4beebe6` (migración), `385a3dc` (tests)

### Tests

- `tests/test_metrics_sector_exposure.py` (nuevo, reemplaza los 2 tests de `group_by_sector` que tenía `test_market_data.py`, ya borrados): agregación por sector y `percent` suma 100 (migrados sin cambios de lógica), más 3 nuevos para `is_concentrated` — por encima del umbral, exactamente en el umbral (no concentrado), y `total_exposure` cero (no concentrado).
- `tests/test_llm.py` (nuevo, no existía antes): `_build_prompt` marca `[CONCENTRADO]` solo en la línea del sector flageado, no en las demás ni en el resto del texto fijo del prompt.
- `uv run pytest` → 79 verdes; `uv run mypy app/ tests/` sin errores.

## 2026-09-16 — Cierre de la migración services/metrics: holdings/exposure a metrics/context.py, fetch por ETF centralizado en build_context

### Purpose

Terminar la migración services/metrics que había quedado pendiente. Surgió de una sesión de evaluación arquitectónica pedida explícitamente por el usuario, sobre si `app/services/market_data.py` y `app/metrics/` debían fusionarse en un solo lugar. Conclusión: la separación en sí es correcta (services = boundary de I/O externo, metrics = cómputo), pero el límite entre fetch y cómputo no se respetaba consistentemente en dos puntos: (1) `get_all_holdings`/`weight_by_exposure` eran cómputo pero vivían en `market_data.py`, y (2) `asset_class`/`valuation`/`expense_ratio` fetcheaban sus propios datos por ETF dentro de `compute()` en vez de recibirlos ya armados en `ctx` como el resto de las métricas.

### Input

Mismo input de siempre: el portfolio (`list[Position]`) parseado del CSV. Sin cambios en la superficie de `/analyze`.

### Output

Mismo `AnalyzeResponse`, sin cambios de forma. `MetricContext` gana 3 campos nuevos: `asset_classes`, `equity_holdings`, `fund_operations` (cada uno `dict[str, ...]` por ETF), que antes no formaban parte del contexto compartido.

### Logic

1. `get_all_holdings` y `weight_by_exposure` se movieron de `market_data.py` a `metrics/context.py` como funciones privadas `_build_holdings`/`_weight_by_exposure` — su único consumidor ya era `build_context`.
2. Se agregó un helper genérico `_fetch_by_etf(etfs, fetch)` en `context.py`, que fetchea por ETF y descarta silenciosamente el que falla (mismo comportamiento de antes, ahora en un solo lugar en vez de triplicado).
3. `build_context` usa ese helper para prefetchear `asset_classes`/`equity_holdings`/`fund_operations` de todos los ETFs del portfolio, una sola vez por request.
4. `asset_class.py`, `valuation.py` y `expense_ratio.py` dejaron de importar `market_data` — leen `ctx["asset_classes"]`/`ctx["equity_holdings"]`/`ctx["fund_operations"]` con `.get(etf)` y saltean el ETF si la clave no está.
5. `market_data.py` quedó como capa fetch-only: las 5 funciones cache-wrapped por ticker/symbol, sin merge ni agregación.

### Important assumptions

- El comportamiento de "ETF que falla queda afuera silenciosamente" no cambió, solo se centralizó.
- No se tocó `llm.py` ni la dependencia inversa hacia `metrics/sector_exposure.py` detectada en la misma evaluación (import de `CONCENTRATION_THRESHOLD_PERCENT`) — queda fuera de alcance a pedido explícito, porque `llm.py` va a reemplazarse por completo más adelante.
- `market_data_provider.py` y `cache.py` no se tocaron, ya estaban bien delimitados.

### Location

- `app/metrics/context.py` (`_build_holdings`, `_weight_by_exposure`, `_fetch_by_etf`, `MetricContext`)
- `app/services/market_data.py` (limpieza, sin `get_all_holdings`/`weight_by_exposure`)
- `app/metrics/asset_class.py`, `app/metrics/valuation.py`, `app/metrics/expense_ratio.py`
- Nuevo: `scripts/smoke_test.py` (end-to-end real contra la app, yfinance y Ollama en vivo)
- Commit: `63ef984`

### Tests

- Tests de `get_all_holdings`/`weight_by_exposure` movidos de `test_market_data.py` a `test_metrics_context.py`, más tests nuevos para `_fetch_by_etf` (éxito, skip por excepción) y para que `build_context` puebla/omite los 3 campos nuevos por ETF.
- `test_metrics_asset_class.py`/`test_metrics_valuation.py`/`test_metrics_expense_ratio.py` reescritos: ya no mockean fetch, arman el `ctx` directo — misma cobertura de comportamiento (skip por ETF ausente, `ValueError` si no hay ninguno, guard de total cero).
- `uv run pytest` → 83 verdes; `uv run mypy app/` sin errores.
- `scripts/smoke_test.py` corrido contra la app real (yfinance y Ollama en vivo, sin mocks): `/analyze` con `data/sample.csv` devuelve la forma esperada, las 6 métricas disponibles, sectores sumando ~100%, asset class con `stock_pct` dominante.

## 2026-09-17 — Concentration: threshold_pct fijo reemplazado por niveles de sobre-exposición dinámicos

### Purpose

Cerrar la brecha de la capa de datos del insight de concentración de holdings, antes de escribir la narración LLM (Fase 2). `threshold_pct` era siempre `null` — un % fijo no tiene sentido comparando portfolios de tamaños muy distintos (50% en un solo holding es normal en un portfolio de 2 empresas a propósito, no una alerta).

### Input

`ctx["weighted"]` (exposición por empresa) y `ctx["total_usd_exposure"]`, ya existentes — sin cambios de entrada.

### Output

Cada holding en `concentration.holdings` gana `pct_of_sector` (su share dentro de su propio sector), `portfolio_overweight_level` y `sector_overweight_level` (`"normal"`/`"moderate"`/`"high"`). `threshold_pct` se elimina de `ConcentrationResult`. `top_holdings_chart` también hereda `portfolio_overweight_level` por barra, para poder colorear el gráfico por riesgo más adelante.

### Logic

1. Se calcula un "reparto parejo" (fair share): el total en dólares dividido la cantidad de holdings distintos (a nivel portafolio), o dividido la cantidad de holdings del mismo sector (a nivel sector).
2. Se compara la exposición real de cada holding contra ese reparto parejo: menos de 2x es `"normal"`, entre 2x y 3x es `"moderate"`, 3x o más es `"high"`.
3. Es relativo, no un % fijo, para que un portfolio concentrado en pocos holdings a propósito no se marque como riesgoso solo por ser chico.
4. `top_holdings_chart` reutiliza el `portfolio_overweight_level` ya calculado por holding, sin recalcular nada.

### Important assumptions

- Los cortes 2x/3x son un punto de partida documentado, no un valor validado contra portfolios reales — quedaron como constantes fáciles de tunear.
- `sector_overweight_level` solo compara contra otras empresas del mismo sector, no depende del insight de `sector_exposure`.

### Location

- `app/metrics/concentration.py` (`_overweight_level`)
- `app/types.py` (`ConcentrationHolding`, `OverweightLevel`)
- `tests/test_metrics_concentration.py`
- Commits: `270b44a`, `b9f327e`

### Tests

- 17 tests en `test_metrics_concentration.py`: bordes exactos en 2x y 3x, caso de un solo holding (N=1), aislamiento entre sectores, guard de exposición total cero.
- `uv run pytest` → 90 verdes; `uv run mypy app/` sin errores.

## 2026-09-17 — Asset class: rankings planos reemplazados por breakdowns top-5+resto

### Purpose

Cerrar la brecha de datos de asset class. `bond_ranking`/`cash_ranking`/`preferred_ranking` daban una lista de ETFs ordenada sin ningún número al lado — la narración hubiera tenido que cruzar contra `by_etf` para poder explicar "¿por qué tengo tanto en bonos?".

### Input

`ctx["asset_classes"]` (ya centralizado en `build_context` desde una sesión anterior) — sin cambios de entrada.

### Output

`bond_breakdown`/`cash_breakdown`/`preferred_breakdown` reemplazan por completo a los 3 rankings — cada uno con el top 5 de ETFs por dólar aportado a esa categoría, más un `rest` agregado con el resto, ambos ya con su monto en USD y su % de esa categoría calculado. También se documentó (sin tocar código) la dirección de visualización: una torta con `portfolio` y una barra apilada por ETF sin filtrar.

### Logic

1. Por categoría (bond/cash/preferred), se ordenan los ETFs de mayor a menor por el monto en dólares que aportan a esa categoría puntual.
2. Se toman los primeros 5 como `top`; el resto se agrupa en un único `rest` con su propio monto y %.
3. Se evaluó y se descartó filtrar la barra apilada a solo ETFs con contenido "significativo" de bonos/cash — reintroduciría el mismo tipo de umbral fijo que este insight decidió explícitamente no necesitar.

### Important assumptions

- A diferencia de concentration, no se agregó ningún nivel de sobre-exposición acá — la composición del portafolio se informa tal cual es, sin juzgarla como mucha o poca.

### Location

- `app/metrics/asset_class.py` (`_category_breakdown`, `CATEGORY_TOP_N = 5`)
- `app/types.py` (`AssetClassCategoryBreakdown`, `AssetClassCategoryEntry`, `AssetClassCategoryRest`)
- `tests/test_metrics_asset_class.py`
- Commits: `df06e17`, `af53e60`

### Tests

- 10 tests en `test_metrics_asset_class.py`: breakdowns independientes entre sí, orden por dólares (no por %), borde top-5/resto.
- `uv run pytest` → 92 verdes; `uv run mypy app/` sin errores.

## 2026-09-17 — Valuation: P/E a nivel empresa (distribución + extremos), con fetch nuevo de P/E por símbolo

### Purpose

Cerrar valuation. La idea original era detectar "ETF atípico" vía `spread.delta`, pero ese P/E es un promedio que yfinance calcula a nivel fondo — no permite responder qué empresa puntual, dentro de los ETFs, es cara o barata. Eso requería un dato que no existía en ningún lado del proyecto: P/E por empresa individual.

### Input

Nuevo: `ctx["weighted"]` gana un campo `pe` por empresa. Se obtiene fusionando el fetch de P/E dentro de `get_company_profile`, la misma llamada a `yf.Ticker(symbol).info` que ya se usaba para traer `sector` — sin costo extra de red.

### Output

`valuation` gana `pe_distribution` (11 franjas fijas de 5 puntos, de 0 a 50 más un `"50+"` abierto, con `median_pe`/`companies_with_pe`/`companies_without_pe`) y `pe_extremes` (las 5 empresas más caras y las 5 más baratas por P/E, cada una con su exposición y % del portafolio). `portfolio_weighted` y `spread` (las 4 métricas, a nivel ETF) quedan intactos — disponibles, no narrados por ahora.

### Logic

1. `get_company_profile`/`fetch_company_profile` reemplazan a `get_sector`/`fetch_sector`: la misma llamada a `Ticker.info` ahora también lee `trailingPE`.
2. `Holding`/`ExposureBySymbol` ganan `pe: float | None` — `None` cuando la empresa no tiene un P/E válido (común en empresas no rentables); se excluye del análisis en vez de inventarle un valor.
3. Se cuentan las empresas con P/E válido en franjas fijas (ancho configurable) para armar el histograma, y se calcula la mediana a nivel empresa (distinta de `portfolio_weighted.pe`, que es a nivel ETF — la diferencia entre ambas es informativa, no un error).
4. Se ordenan las empresas con P/E válido y se toman las 5 más caras y las 5 más baratas, cada una con su peso real en dólares y % del portafolio.
5. Se evaluó y descartó un boxplot para visualizar la distribución (requiere que el usuario entienda cuartiles) a favor de un histograma de barras simple.

### Important assumptions

- El caché en disco de `get_sector` se renombró de `sectors.json` a `company_profiles.json` — un caché viejo con el nombre anterior queda huérfano en `.cache/`, no se migra automáticamente.

### Location

- `app/services/market_data_provider.py` (`fetch_company_profile`)
- `app/services/market_data.py` (`get_company_profile`, caché `company_profiles.json`)
- `app/metrics/context.py` (`_build_holdings`, `_weight_by_exposure`)
- `app/metrics/valuation.py` (`_pe_bins`, `_pe_entry`, `PE_BIN_WIDTH`, `PE_BIN_MAX`, `PE_TOP_N`)
- `app/types.py` (`CompanyProfile`, `PEDistribution`, `PEDistributionBin`, `PEExtremes`, `PECompanyEntry`)
- `tests/test_market_data.py`, `tests/test_metrics_context.py`, `tests/test_metrics_valuation.py`
- Commits: `d765102`, `dfe9485`

### Tests

- 16 tests en `test_metrics_valuation.py` (bordes de bins, mediana con cantidad par/impar, exclusión de empresas sin P/E, tope de 5, `pct_of_portfolio` en las entradas), más los tests de plomería actualizados en `test_market_data.py`/`test_metrics_context.py`.
- `uv run pytest` → 105 verdes; `uv run mypy app/` sin errores.

## 2026-09-18 — Overlap: headline de superposición del portafolio, flag de "por encima del promedio"

### Purpose

Cerrar overlap. `overlap_by_etf` ya respondía "si vendo este ETF, cuánto quedaría cubierto por el resto", pero no había un número único a nivel portafolio, ni una marca explícita de qué ETFs son inusualmente redundantes — la narración hubiera tenido que inferirlo del orden de una lista.

### Input

Sin cambios de entrada — sigue usando `ctx["weighted"]` y `ctx["etf_usd_exposure"]`.

### Output

`overlap.overall_overlap_pct` (headline: % del portafolio en empresas compartidas por 2+ ETFs), `overlap_by_etf[].above_portfolio_average` (booleano por ETF), y `SharedHolding.exposure_pct_by_etf` (desglose porcentual por empresa compartida, pensado para una torta por holding).

### Logic

1. Se evaluó y descartó comparar ETFs de a pares (o promediar esas comparaciones) para medir redundancia: no detecta el caso de un ETF con mucho overlap repartido fino entre varios otros ETFs, sin que ninguno individual llegue a un % alto.
2. `retained_if_removed_pct` (ya existente) sí evita ese problema, porque suma la cobertura de todos los demás ETFs juntos por holding, no de a pares — se mantiene como métrica base, no se reemplaza.
3. `overall_overlap_pct` se calcula aparte y más simple: dólares en holdings compartidos por 2 o más ETFs, sobre el total del portafolio.
4. `above_portfolio_average` compara cada ETF contra ese número general (no contra un valor fijo) — puede marcar a más de un ETF a la vez.
5. `exposure_pct_by_etf` convierte cada `exposure_by_etf` compartido a % del total de esa empresa puntual.

### Important assumptions

- La decisión de no usar comparación de a pares quedó documentada explícitamente (no fue un descuido), porque es la opción más intuitiva y puede volver a proponerse si no se recuerda el motivo por el que se descartó.

### Location

- `app/metrics/overlap.py`
- `app/types.py` (`SharedHolding`, `OverlapByETF`, `OverlapResult`)
- `tests/test_metrics_overlap.py`
- Commit: `2cbcaae`

### Tests

- 14 tests en `test_metrics_overlap.py`.
- `uv run pytest` → 110 verdes; `uv run mypy app/` sin errores.

## 2026-09-18 — Sector exposure: is_concentrated fijo reemplazado por nivel dinámico + detección de sectores sin exposición

### Purpose

Cerrar el último de los 5 insights. `is_concentrated` (un 35% fijo del portafolio total) no distinguía dos problemas distintos: "tengo demasiado en un sector" de "no tengo nada en un sector entero" (ej. cero exposición a Healthcare) — un portfolio puede verse bien si solo se evalúa lo que sí tiene.

### Input

Sin cambios de entrada — `ctx["weighted"]`.

### Output

`sectors` gana `concentration_level` (reemplaza por completo a `is_concentrated`/`CONCENTRATION_THRESHOLD_PERCENT`) y `exposure_pct_by_etf`; se agrega `missing_sectors` como campo hermano nuevo (sectores con exposición cero, comparado contra los 11 sectores reales de yfinance). `sectors` ahora viene ordenado por `percent` desde Python (antes lo ordenaba el frontend en JS).

### Logic

1. Se calcula el reparto parejo entre los sectores presentes en el portafolio (no los 11 posibles) — mismo mecanismo que `concentration.py`, con umbrales más estrictos (1.5x/2x en vez de 2x/3x) porque hay como mucho 11 sectores posibles, no cientos de holdings.
2. Se compara cada sector contra ese reparto parejo para asignarle `"normal"`/`"moderate"`/`"high"`.
3. Aparte, se compara el conjunto de sectores presentes contra una lista de referencia hardcodeada de los 11 sectores de yfinance (copiada, no importada en vivo desde `yfinance.const`) para armar `missing_sectors` — sin ningún % calculado, un sector faltante es 0% por definición.
4. Como `is_concentrated` ya estaba en uso en un prompt real de `llm.py` (no un borrador), se actualizó `_build_prompt` para leer `concentration_level` en vez de `is_concentrated` — única excepción de esta sesión a la regla de no tocar `llm.py`.

### Important assumptions

- Los umbrales 1.5x/2x son un punto de partida, igual que en concentration — no un valor validado contra portfolios reales.
- La lista de 11 sectores está copiada de `yfinance.const`, no importada en vivo, para no depender de un módulo interno de la librería que puede cambiar sin aviso en una actualización.

### Location

- `app/metrics/sector_exposure.py` (`_concentration_level`, `KNOWN_SECTORS`, `SECTOR_MODERATE_MULTIPLIER`, `SECTOR_HIGH_MULTIPLIER`)
- `app/types.py` (`SectorExposure`, `OverweightLevel`)
- `app/services/llm.py` (`_build_prompt`)
- `tests/test_metrics_sector_exposure.py`, `tests/test_llm.py`
- Commit: `72686dd`

### Tests

- 12 tests en `test_metrics_sector_exposure.py` + 4 en `test_llm.py`.
- `uv run pytest` → 118 verdes; `uv run mypy app/` sin errores.

## 2026-09-26 — Narración por LLM reconstruida desde cero como paquete auto-registrado, primer insight (sector_exposure) implementado

### Purpose

Arrancar la Fase 2 del proyecto (implementar la narración de cada insight, definida en `docs/INSIGHTS.md`). `app/services/llm.py` era código legado de un intento anterior con una forma de dataset distinta — solo narraba `sectors`, ignoraba `missing_sectors` y no tenía forma de sumar más insights sin reescribir la función entera. Esta sesión lo reemplaza por completo y deja funcionando el primero de los 5 insights (sector_exposure) de punta a punta.

### Input

`enriched` (el dict fusionado que devuelve `app/metrics/registry.py::run_all`) — hoy solo se leen `sectors: list[SectorExposure]` y `missing_sectors: list[str]`.

### Output

`AnalyzeResponse.narration: dict[str, LLMAnalysis]` — reemplaza al campo singular `AnalyzeResponse.analysis: LLMAnalysis`. Hoy trae una sola clave (`"sector_exposure"`), pero la forma ya soporta una por cada insight que se sume después.

### Logic

1. `app/services/llm.py` se redujo a una sola función genérica, `generate_narration(prompt) -> LLMAnalysis`, sin ningún conocimiento de insights — solo llama a Ollama y aísla fallas (timeout, conexión, error de modelo) detrás de `available: False`.
2. Cada insight vive en su propio archivo bajo `app/narration/` (hoy solo `sector_exposure.py`), con dos funciones de firma uniforme — `build_prompt(enriched) -> str` (arma el texto del prompt, sin calcular nada) y `narrate(enriched) -> LLMAnalysis` (corta camino si no hay nada que narrar, si no delega en `generate_narration`) — registradas con `@register_narrator(name)`.
3. `app/narration/__init__.py` descubre cada archivo del paquete solo (mismo truco de `pkgutil` que ya usa `app/metrics/__init__.py`) — sumar el insight 2 es poner un archivo nuevo, sin tocar el resto.
4. `app/narration/registry.py::run_narrations(enriched)` corre cada narrador registrado, uno por vez (secuencial, ver `docs/DECISIONS.md`) — si uno tira una excepción no capturada por `generate_narration`, esa entrada queda con `available: False` sin tumbar a los demás.
5. `app/main.py` llama a `run_narrations(enriched)` una sola vez en vez de un narrador puntual.
6. El prompt de `sector_exposure` (adaptado del borrador cerrado en `docs/INSIGHTS.md` §1) se validó a mano contra un fixture congelado armado con datos reales (`tests/fixtures/sector_exposure_narration.py`, capturado de una corrida real contra `data/local_portfolio.csv`), usando un script de preview genérico y reusable para cualquier insight (`scripts/preview_narration.py <insight>`) que nunca pasa por el orquestador — así probar un insight no espera a que corran los demás.

### Important assumptions

- `app/static/app.js` quedó sin tocar a propósito — sigue leyendo el campo `analysis` que ya no existe en la respuesta. El frontend está encarado para una reescritura completa, no un parche de nombre de campo.
- `tests/test_llm.py` se borró (testeaba `_build_prompt`, que dejó de existir) sin reemplazo automático — la evaluación del prompt es manual por ahora (script de preview + fixture congelado), a la espera de definir testing de LLMs.
- `run_narrations` corre los narradores secuencial, no en paralelo — decisión explícita (ver `docs/DECISIONS.md`), no revisada todavía con más de un insight narrado.
- El modelo default en código sigue siendo `llama3.1` (`DEFAULT_OLLAMA_MODEL` en `app/services/llm.py`) — no se cambió pese a que en pruebas manuales de esta sesión `qwen2.5:14b` narró sin alucinar y más rápido, una vez resuelto un problema de GPU no detectada en la máquina de desarrollo (driver de NVIDIA desactualizado tras un update de kernel — arreglo de infra local, no del repo). Queda para una segunda vuelta de refinamiento.

### Location

- `app/narration/__init__.py`, `app/narration/registry.py`, `app/narration/sector_exposure.py` (nuevos)
- `app/services/llm.py` (reescrito)
- `app/main.py`, `app/types.py` (`AnalyzeResponse.narration`)
- `scripts/preview_narration.py` (nuevo), `scripts/smoke_test.py` (clave `narration` en vez de `analysis`)
- `tests/fixtures/sector_exposure_narration.py` (nuevo), `tests/test_llm.py` (borrado)
- Commit: `8b35700`

### Tests

- No hay tests automáticos nuevos de narración (evaluación manual, ver "Important assumptions").
- `uv run pytest` → 114 verdes (118 antes, menos los 4 de `test_llm.py` borrado); `uv run mypy` sin errores.

### Issues

- Cerrados: #1 (Design the Fase 2 LLM narration layer), #2 (Narrate sector exposure — Fase 2 rewrite).
- Creados: #17 (Narración previa a los insights: comunicar problemas de retrieval), #18 (Segunda vuelta de refinamiento: prompt y modelo de sector_exposure).

## 2026-09-27 — Narrate ETF overlap (second Fase 2 insight)

### Purpose

Segundo insight narrado de Fase 2 (después de sector_exposure): implementar la narración LLM para `overlap`/`overlap_by_etf`, cerrando el issue #3. La métrica ya estaba calculada desde antes (`app/metrics/overlap.py`); acá se agrega la capa de narración que faltaba, siguiendo la forma que `app/narration/__init__.py` documenta como convención fija para todo módulo del paquete.

### Input

`enriched` (el dict fusionado de `app/metrics/registry.py::run_all`) — este insight lee `overlap: OverlapResult` (`shared_holdings`, `overall_overlap_pct`) y `overlap_by_etf: list[OverlapByETF]`.

### Output

`AnalyzeResponse.narration["overlap"]: LLMAnalysis` — una entrada más en el dict de narración, sumada a `"sector_exposure"`.

### Logic

1. `app/narration/overlap.py::build_prompt(enriched)` arma el texto del prompt adaptado del borrador cerrado en `docs/INSIGHTS.md` §2: el % general de superposición del portafolio, más la lista de ETFs marcados `above_portfolio_average: true` (ya viene ordenada de mayor a menor desde `app/metrics/overlap.py`).
2. `shared_holdings` (el detalle holding-por-holding) queda fuera del prompt a propósito — es el dato que alimenta el gráfico, no la narración (dirección ya cerrada en INSIGHTS.md §2).
3. `narrate(enriched)` corta camino devolviendo `registry.NO_DATA_ANALYSIS` si `enriched["overlap"]` no está, siguiendo la misma convención que `sector_exposure.py` — sin llamar a Ollama en ese caso.
4. El prompt se validó a mano contra `tests/fixtures/overlap_narration.py`, un fixture congelado con datos reales capturados de una corrida contra `data/local_portfolio.csv` (el mismo portafolio de testing que ya se usaba para sector_exposure) — corriendo `scripts/preview_narration.py overlap` contra el Ollama local.
5. `scripts/smoke_test.py` ahora chequea disponibilidad de narración (`available: True`) para `sector_exposure` y `overlap` en la misma corrida contra `/analyze`.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §2 — no se reescribió el contenido/criterio, solo se formatearon los datos reales en el texto. Es intencional para esta primera ronda (ver `## Next`); el ajuste de wording queda para una segunda vuelta.
- El fixture congelado (`tests/fixtures/overlap_narration.py`) da 0% de superposición porque el portafolio local de testing son puros ETFs de país único que no comparten holdings entre sí — un resultado real, no inventado, pero que solo ejercita la rama del prompt sin ningún ETF marcado por encima del promedio. La rama con un ETF sí marcado (ej. un portafolio VOO+QQQ) no quedó congelada en ningún fixture del repo.
- `SPYM` (uno de los 15 tickers del CSV del portafolio local) queda excluido upstream por `market_data_provider` (yfinance no tiene datos de holdings para ese ticker) — no llega nunca a esta métrica ni a la narración.

### Location

- `app/narration/overlap.py` (nuevo)
- `tests/fixtures/overlap_narration.py` (nuevo)
- `scripts/smoke_test.py` (chequeo de narración para overlap sumado)
- Commit: `dd1acb7`

### Tests

- No hay tests automáticos de narración (mismo criterio que sector_exposure: evaluación manual vía fixture congelado + script de preview).
- `uv run pytest` → 114 verdes; `uv run mypy app/` sin errores; `uv run python scripts/smoke_test.py` OK end-to-end contra `/analyze`.

### Issues

- Cerrados: #3 (Narrate ETF overlap).
- Creados: #19 (Segunda vuelta de refinamiento: prompt de overlap).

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
3. El prompt se validó a mano contra `tests/fixtures/concentration_narration.py`, un fixture congelado con datos reales capturados de una corrida contra `data/local_portfolio.csv` (el mismo portafolio ya usado para sector_exposure y overlap) — corriendo `scripts/preview_narration.py concentration` contra el Ollama local.
4. `scripts/smoke_test.py` ahora chequea disponibilidad de narración (`available: True`) para `sector_exposure`, `overlap` y `concentration` en la misma corrida contra `/analyze`.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §3 — no se reescribió el contenido/criterio, solo se formatearon los datos reales en el texto. Es intencional para esta primera ronda (ver `## Next`); el ajuste de wording queda para una segunda vuelta.
- El fixture congelado (`tests/fixtures/concentration_narration.py`) trae 5 holdings reales del portafolio local, recortados a mano de los 150 que devuelve esa corrida completa, eligiendo filas que ejerciten las tres ramas del prompt: dos `"high"` (NVDA, AAPL) para probar la priorización entre varias, una `"moderate"`/sector `"high"` (AMZN) para el caso "la concentración del sector es en realidad una sola empresa", y dos `"normal"`/`"moderate"` de contraste (2330.TW, RY).
- Todas las filas del portafolio local tienen `etf_count: 1` (portafolio de ETFs de país único con casi ningún holding compartido, misma propiedad que ya documentó el fixture de `overlap`) — la regla de desempate "priorizar las que aparecen en pocos ETFs" nunca se ejercita con un caso real `etf_count > 1` en este fixture. La rama con `etf_count` mayor a 1 no quedó congelada en ningún fixture del repo (sí aparece en corridas contra `data/sample.csv`, VOO+QQQ, pero esa combinación no tuvo ningún holding `"high"`/`"moderate"` al capturarla el 2026-09-30, así que tampoco sirvió como fixture).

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
4. El prompt se validó a mano contra `tests/fixtures/asset_class_narration.py`, un fixture congelado con datos reales capturados de una corrida contra `data/local_portfolio.csv` (mismo portafolio que sector_exposure/overlap/concentration) — corriendo `scripts/preview_narration.py asset_class` contra el Ollama local.
5. `scripts/smoke_test.py` ahora chequea disponibilidad de narración (`available: True`) para `sector_exposure`, `overlap`, `concentration` y `asset_class` en la misma corrida contra `/analyze` — antes de este cambio la lista no incluía `asset_class`, así que un narrator roto no se habría detectado.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §4 — no se reescribió el contenido/criterio, solo se formatearon los datos reales en el texto. Es intencional para esta primera ronda (ver `## Next` anterior); el ajuste de wording queda para una segunda vuelta, igual que los demás insights.
- El fixture congelado trae un caso real donde `bond_pct` y `preferred_pct` son 0.0 y `cash_pct` es 0.27 (el portafolio local es casi 100% equity) — ejercita la rama "colchón defensivo bajo o nulo" del punto 2 de la respuesta, pero no un caso con composición mixta real (bonos/preferentes con peso significativo). No se encontró ese caso en los portafolios de prueba disponibles.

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

Ruta opcional a un CSV de portafolio (`ticker`, `quantity`). Sin argumento usa `data/local_portfolio.csv`.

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
- `data/captures/local_portfolio.json` (generado localmente el 2026-10-01, ignorado por git, no forma parte del repo)
- `.gitignore` (`data/captures/`)

### Tests

- Sin tests automáticos. Se corrió una vez contra el portafolio local: el JSON salió con todas las claves esperadas, `metrics_status.valuation.available: true` y `excluded_etfs` vacío.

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
4. El prompt se validó a mano contra `tests/fixtures/valuation_narration.py` (captura real del portafolio local, 2026-10-01) con `scripts/preview_narration.py valuation`. `scripts/smoke_test.py` ahora chequea también la disponibilidad de la narración de valuation.

### Important assumptions

- El prompt es una transcripción casi literal del borrador cerrado en INSIGHTS.md §5, sin ajustar wording — misma primera ronda que los demás insights.
- En la corrida real contra el portafolio local el modelo dijo que el portafolio "paga caro" con una mediana de 19.43 y llamó "peso significativo" a una posición de 0.6%. El prompt no le da ninguna referencia de qué mediana es cara o barata ni de qué peso es relevante, y el modelo lo llena por su cuenta. Queda para la segunda vuelta.
- El fixture solo ejercita un portafolio donde todos los extremos son posiciones chicas (la mayor es 0.6%), así que no cubre el caso "cara y además pesa mucho". Tampoco hay en los portafolios de prueba un caso con brecha grande entre mediana y promedio ponderado (acá 19.43 vs 21.39).
- El fixture está ignorado por git (`tests/fixtures/*_narration.py`), igual que `data/captures/`. Un clon nuevo no lo trae: se regenera con `scripts/capture_analyze.py` y recortando de ahí.

### Location

- `app/narration/valuation.py` (nuevo)
- `tests/fixtures/valuation_narration.py` (nuevo, ignorado por git)
- `scripts/smoke_test.py` (chequeo de narración para valuation sumado)

### Tests

- No hay tests automáticos de narración (mismo criterio que los insights anteriores: evaluación manual vía fixture congelado + script de preview).
- `uv run pytest` → 114 verdes; `uv run mypy app/` sin errores. La corrida de `scripts/capture_analyze.py` contra el portafolio local devolvió `narration` con los 5 insights en `available: True`; `scripts/smoke_test.py` no se corrió completo en esta unidad de trabajo.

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
- Smoke test: el portfolio local `data/local_portfolio.csv` (15 ETFs de un solo país, unos 150 holdings) si existe en la máquina; si no, `data/sample.csv`.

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
- Commits: `4102279` (la respuesta sin prompts), `5743d21` (smoke test). La nota en `docs/DECISIONS.md` y el cambio en `README.md` van en `6ff9a8f`.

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
- Commit: `37b2d7d`.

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

- El texto del prompt de valuation no se modificó (por la regla de no cambiar un prompt que funciona sin acordar cómo juzgarlo). Su última instrucción todavía dice "No entres en pb/ps/pcf ni en el detalle por ETF"; queda inofensiva pero obsoleta, para limpiar junto con #25. — Resuelto 2026-10-03: la línea se quitó del prompt (commit `bb24063`) a pedido del usuario; se compararon a mano dos respuestas del modelo con y sin la línea sobre el fixture y ninguna menciona pb/ps/pcf ni detalle por ETF (el modelo varía entre corridas, así que es una comprobación chica, no una medición).
- Sigue sin protección el caso `1 / P/E` con P/E = 0, que lanzaría `ZeroDivisionError` y dejaría fuera a ese ETF (ver "cosas a verificar" de la etapa 2 del plan). No se vio en los datos reales.
- Los fixtures de narración están ignorados por git; el de valuation se ajustó a la nueva forma solo en esta máquina, y conserva el 21.39 original capturado.
- `docs/INSIGHTS.md` §5 todavía describe los cuatro ratios; se actualiza con el candidato O, después de #16.

### Location

- `app/metrics/valuation.py`, `app/services/market_data_provider.py`, `app/types.py`, `app/narration/valuation.py` (solo el docstring)
- `tests/test_metrics_valuation.py`
- Commit: `2fd6848`. Decisión en `docs/DECISIONS.md`.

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
- Commit: `a666b57`. Decisión en `docs/DECISIONS.md`.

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
- Commit: `d3f42c3`.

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
- Commit: `16db15f`.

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

- `scripts/preview_narration.py`. Commit: `1d4f0c7`. Decisión en `docs/DECISIONS.md`.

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

- `scripts/smoke_test.py`, `scripts/capture_analyze.py`. Commit: `807eb88`.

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

- `app/services/runs_log.py`, `app/types.py` (`GitState`, `RunRecord`), `tests/test_runs_log.py`, `README.md` (sección "Runs log"). Commit: `100c071`. Decisión en `docs/DECISIONS.md`.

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
- Commit: `5601011`. Decisión en `docs/DECISIONS.md`.

### Tests

- `uv run pytest` → 149 verdes, `uv run mypy` sin errores.
- Cada mensaje se provocó por su camino real: Ollama inalcanzable, respuesta vacía, narrador sin datos, narrador que lanza error, métricas sin ETFs, fallo de datos de mercado (502), sin holdings (502) y el clasificador del proveedor en sus dos ramas. Se vio el texto nuevo en cada uno.
- `scripts/smoke_test.py` completo contra el servidor real: `OK`.

### Issues

- Abrió: #34, #35 y #36 (hallazgos de la revisión). Se agregaron comentarios a #29, #28, #24 y #16.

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
