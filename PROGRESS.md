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
