# etf-portfolio-analyzer

Analiza un portfolio de ETFs a nivel de exposición real: sube un CSV con tus ETFs y cantidades, trae los holdings reales de cada ETF, y agrega la exposición por sector detectando el overlap entre ETFs (el mismo stock aparece en más de un ETF del portfolio, por ejemplo NVDA en VOO y en QQQ).

## Estado

MVP. El endpoint `/analyze` devuelve la exposición agregada por sector junto con un análisis cualitativo generado por un LLM local (vía Ollama) sobre concentración/diversificación sectorial.

Pendientes conocidos:
- `get_etf_holdings` trae solo el top-10 de holdings por ETF (límite de la fuente de datos, yfinance) — la exposición real puede ser mayor a la calculada si el ETF tiene más posiciones relevantes fuera del top-10.
- El análisis del LLM da dirección cualitativa (qué sector reducir/aumentar) pero no sugiere tickers o ETFs concretos. Una mejora futura es mantener un catálogo/caché de instrumentos por sector para poder sugerir alternativas concretas de rebalanceo.
- El deploy de Ollama en un servidor productivo (candidato: Oracle Cloud free tier) todavía no está definido.

## Cómo correrlo

```bash
uv sync
uv run uvicorn app.main:app --reload
```

### Configuración del LLM (Ollama)

El endpoint `/analyze` llama a una instancia de [Ollama](https://ollama.com) para generar el análisis cualitativo. Variables de entorno:

| Variable | Default | Descripción |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | URL del servidor Ollama. |
| `OLLAMA_MODEL` | `llama3.1` | Modelo a usar para el análisis. |

Para desarrollo local: instalar Ollama, correr `ollama serve` (o el servicio systemd) y `ollama pull llama3.1`. Si Ollama no está disponible, `/analyze` sigue funcionando y devuelve `analysis.available: false` con un mensaje de fallback en vez de fallar.

## Endpoints

| Método | Path | Qué hace | Uso |
|---|---|---|---|
| `GET` | `/` | Health check. | API |
| `POST` | `/upload` | Parsea un CSV de portfolio (`ticker`, `quantity`) y devuelve las posiciones. | Debug/desarrollo |
| `GET` | `/ticker/{ticker}` | Info básica de un ticker individual. | Debug/desarrollo |
| `GET` | `/holdings/{ticker}` | Holdings reales de un ETF (los ~10 principales, vía yfinance). | Debug/desarrollo |
| `POST` | `/analyze` | Pipeline completo: sube un portfolio, devuelve la exposición agregada por sector y un análisis cualitativo generado por LLM. | API |

## Data pipeline

CSV
  → parse_portfolio()
list[Position]: {"ticker": str, "quantity": float}
  → get_all_holdings()
list[Holding]: {"Symbol", "Name", "holding_percent", "etf_price", "sector", "etf", "quantity"}
  (uno por holding individual, ~10 holdings por cada ETF del portfolio)
  → weight_by_exposure()
list[ExposureBySymbol]: {"symbol", "name", "sector", "total_exposure", "exposure_by_etf"}
  (uno por símbolo único, agregado entre ETFs)
  → group_by_sector()
list[SectorExposure]: {"sector", "total_exposure", "percent", "exposure_by_etf"}
  (uno por sector, agregado final)
  → analyze_with_llm()
AnalyzeResponse: {"sectors": list[SectorExposure], "analysis": {"summary": str, "available": bool}}
  (respuesta final de /analyze)
