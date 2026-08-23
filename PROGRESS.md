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
- `mypy` no corre sobre `tests/` (el comando de CI es `mypy app/`), así que el tipado de los tests no está verificado estáticamente.

### Location

- Tests: `tests/test_portfolio_parser.py`, `tests/test_market_data.py`
- Config de pytest: `pyproject.toml` (`[tool.pytest.ini_options]`)
- CI: `.github/workflows/ci.yml`

### Tests

- `parse_portfolio`: CSV válido, columnas faltantes, quantity no numérica, normalización de tickers.
- `get_all_holdings`: agrega `sector`/`etf`/`quantity` correctamente; descarta silenciosamente un ETF cuyo `get_etf_holdings` tira excepción.
- `weight_by_exposure`: cálculo de exposición en dólares por holding; holding único sin overlap; overlap real de un símbolo en dos ETFs (suma `total_exposure`, separa `exposure_by_etf`).
- `group_by_sector`: agregación de dos símbolos del mismo sector; `percent` de todos los sectores suma 100.
