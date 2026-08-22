# etf-portfolio-analyzer

Analiza un portfolio de ETFs a nivel de exposición real: sube un CSV con tus ETFs y cantidades, trae los holdings reales de cada ETF, y agrega la exposición por sector detectando el overlap entre ETFs (el mismo stock aparece en más de un ETF del portfolio, por ejemplo NVDA en VOO y en QQQ).

## Estado

MVP. El endpoint `/analyze` devuelve la exposición agregada por sector; el paso de análisis con LLM sobre ese resultado todavía no está implementado (ver comentario `analyze_with_llm` en `app/main.py`).

## Cómo correrlo

```bash
uv sync
uv run uvicorn app.main:app --reload
```

## Endpoints

| Método | Path | Qué hace | Uso |
|---|---|---|---|
| `GET` | `/` | Health check. | API |
| `POST` | `/upload` | Parsea un CSV de portfolio (`ticker`, `quantity`) y devuelve las posiciones. | Debug/desarrollo |
| `GET` | `/ticker/{ticker}` | Info básica de un ticker individual. | Debug/desarrollo |
| `GET` | `/holdings/{ticker}` | Holdings reales de un ETF (los ~10 principales, vía yfinance). | Debug/desarrollo |
| `POST` | `/analyze` | Pipeline completo: sube un portfolio y devuelve la exposición agregada por sector. | API |

## Data pipeline

CSV
  → parse_portfolio()
list[Position]: {"ticker": str, "quantity": float}
  → get_all_holdings()
list[Holding]: {"Symbol", "Name", "Holding Percent", "etf_price", "sector", "etf", "quantity"}
  (uno por holding individual, ~10 holdings por cada ETF del portfolio)
  → weight_by_exposure()
list[ExposureBySymbol]: {"symbol", "name", "sector", "total_exposure", "exposure_by_etf"}
  (uno por símbolo único, agregado entre ETFs)
  → group_by_sector()
list[SectorExposure]: {"sector", "total_exposure", "percent", "exposure_by_etf"}
  (uno por sector, agregado final)
