# Progress Log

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
- Commits: `2143d0e` (threadpool), `550d94d` (frontend).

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
- Commits: `da2e6bc` (cache + tests), `2b424bb` (provider + integración + `.gitignore`), `d7173e2` (README).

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

`pyproject.toml` (`[tool.mypy] files`), `.github/workflows/ci.yml` (step "Run mypy"). Commit `5a9134f`.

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
- Commit: `2250072`.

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
- Commit: `1af2533`.

### Tests

`tests/test_market_data.py` actualizado: los 2 tests de `get_all_holdings` desempaquetan la tupla nueva (`holdings, excluded`) y assertan el `ExcludedETF` generado. No se agregaron tests automatizados nuevos para las métricas en sí (por convención del proyecto). Verificación manual: `uv run mypy` limpio, `uv run pytest` 28 verdes; la clasificación `not_found`/`fetch_error` se probó con 4 casos simulados (timeout sin `response`, `response=None`, HTTP 500, HTTP 404); y un smoke test end-to-end en Chrome headless real (subida de CSV vía `DOM.setFileInputFiles`, submit real) confirmó que `app/static/index.html` sigue renderizando `sectors`/`analysis` sin romperse con la respuesta ampliada.

## 2026-09-15 — Cobertura de tests para app/metrics/ + fix de ticker duplicado en etf_usd_exposure

### Purpose

Cerrar la deuda de tests automatizados del paquete `app/metrics/` (agregado en `1af2533` sin tests, según quedó anotado en la entrada anterior). Son cálculos con plata real, así que se priorizó por riesgo en vez de cobertura pareja. Durante la exploración apareció un bug real no documentado: `_etf_usd_exposure` perdía la cantidad de la primera posición cuando un ticker aparecía dos veces en el portfolio — se arregló como parte de este cierre.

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

- El caso de un ETF con holdings fetcheados pero vacíos (ya documentado como gap conocido en la entrada del `1af2533`) sigue sin resolverse — se agregó un test que fija ese comportamiento actual (el ETF queda ausente de `etf_usd_exposure`), no se arregló.
- `sector_exposure.py` (passthrough trivial a `group_by_sector`, ya cubierto indirectamente) y toda la narración LLM quedaron fuera de alcance a pedido explícito.

### Location

- Fix: `app/metrics/context.py` (`_etf_usd_exposure`).
- Tests nuevos: `tests/test_metrics_context.py`, `tests/test_metrics_overlap.py`, `tests/test_metrics_concentration.py`, `tests/test_metrics_asset_class.py`, `tests/test_metrics_valuation.py`, `tests/test_metrics_expense_ratio.py`, `tests/test_metrics_registry.py`.
- Commits: `3322e2c`..`9fb854f` (7 commits, uno por módulo + uno para el fix).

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
- Commits: `f6ee715` (migración), `160f590` (tests)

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
- Commit: `d939c0f`

### Tests

- Tests de `get_all_holdings`/`weight_by_exposure` movidos de `test_market_data.py` a `test_metrics_context.py`, más tests nuevos para `_fetch_by_etf` (éxito, skip por excepción) y para que `build_context` puebla/omite los 3 campos nuevos por ETF.
- `test_metrics_asset_class.py`/`test_metrics_valuation.py`/`test_metrics_expense_ratio.py` reescritos: ya no mockean fetch, arman el `ctx` directo — misma cobertura de comportamiento (skip por ETF ausente, `ValueError` si no hay ninguno, guard de total cero).
- `uv run pytest` → 83 verdes; `uv run mypy app/` sin errores.
- `scripts/smoke_test.py` corrido contra la app real (yfinance + Ollama en vivo, sin mocks): `/analyze` con `data/sample.csv` devuelve la forma esperada, las 6 métricas disponibles, sectores sumando ~100%, asset class con `stock_pct` dominante.
