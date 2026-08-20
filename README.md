# etf-portfolio-analyzer
MVP del thunderhound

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