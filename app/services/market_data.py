import time
from typing import cast

import yfinance as yf
from yfinance.exceptions import YFDataException

from app.types import (
    Position,
    RawHolding,
    Holding,
    ExposureBySymbol,
    SectorAccumulator,
    SectorExposure,
)

sector_cache: dict[str, str] = {}


def get_sector(symbol):
    if symbol in sector_cache:
        return sector_cache[symbol]

    try:
        asset = yf.Ticker(symbol)
        sector = asset.info.get("sector", "Unknown")
        sector_cache[symbol] = sector

        time.sleep(0.2)

        return sector
    except Exception:
        return "Unknown"


# el problema con get_ticker_info es que devuelve sector:NULL para etfs
def get_ticker_info(ticker):
    asset = yf.Ticker(ticker)
    info = asset.info

    return {
        "ticker": ticker,
        "name": info.get("longName"),
        "sector": info.get("sector"),
        "currency": info.get("currency"),
        "price": info.get("regularMarketPrice") or info.get("previousClose")
    }




def get_etf_holdings(ticker: str) -> list[RawHolding]:
    """ Arma un dict de raw holdings(symbol, name, holding_percent,etf_price) contenidos en un etf

    Example RawHolding:
        {'Symbol': 'NVDA','Name': 'NVIDIA Corp','holding_percent': 0.075486995,'etf_price': 701.825}
    """

    etf = yf.Ticker(ticker)
    price = etf.info.get("regularMarketPrice") or etf.info.get("previousClose")

    try:
        df = etf.funds_data.top_holdings
    except YFDataException as e:
        raise ValueError(f"No se pudo obtener holdings para {ticker}: {e}")

    df = df.reset_index()
    df = df.rename(columns={"Holding Percent": "holding_percent"})
    holdings = df.to_dict(orient="records")

    for holding in holdings:
        holding["etf_price"] = price

    return cast(list[RawHolding], holdings)


def get_all_holdings(portfolio: list[Position]) -> list[Holding]:
    """Arma una list[Holding] a partir de un portfolio. Todavia no junta etfs que se repitan.

    Example:
        {"Symbol": "NVDA", "Name": "NVIDIA Corp", 
         "holding_percent": 0.075486995, "etf_price": 701.65,
         "sector": "Technology", "etf": "VOO", "quantity": 10}
    """

    all_holdings: list[Holding] = []

    for position in portfolio:
        ticker = position["ticker"]
        quantity = position["quantity"]

        try:
            raw_holdings = get_etf_holdings(ticker)

            for raw_holding in raw_holdings:
                symbol = raw_holding.get("Symbol")

                holding: Holding = {
                    **raw_holding,
                    "sector": get_sector(symbol),
                    "etf": ticker,
                    "quantity": quantity,
                }

                all_holdings.append(holding)
        except Exception:
            continue

    return all_holdings


def weight_by_exposure(holdings: list[Holding]) -> list[ExposureBySymbol]:
    """Agrupa holdings por símbolo y registra cuánto aporta cada ETF.

    Example:
        {"symbol": "NVDA", "name": "NVIDIA Corp", "sector": "Technology",
         "total_exposure": 815.5456732675,
         "exposure_by_etf": {"VOO": 529.6545004175, "QQQ": 285.89117285}}
    """

    exposed: dict[str, ExposureBySymbol] = {}

    for holding in holdings:
        symbol = holding["Symbol"]
        etf = holding["etf"]
        dollar_exposure = (
            holding["etf_price"]
            * holding["holding_percent"]
            * holding["quantity"]
        )

        if symbol not in exposed:
            exposed[symbol] = {
                "symbol": symbol,
                "name": holding["Name"],
                "sector": holding["sector"],
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        exposed[symbol]["total_exposure"] += dollar_exposure
        exposed[symbol]["exposure_by_etf"][etf] = (
            exposed[symbol]["exposure_by_etf"].get(etf, 0) + dollar_exposure
        )

    return list(exposed.values())


def group_by_sector(weighted: list[ExposureBySymbol]) -> list[SectorExposure]:
    total = sum(h["total_exposure"] for h in weighted)
    sectors: dict[str, SectorAccumulator] = {}

    for holding in weighted:
        sector = holding["sector"]

        if sector not in sectors:
            sectors[sector] = {
                "sector": sector,
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        sectors[sector]["total_exposure"] += holding["total_exposure"]

        for etf, amount in holding["exposure_by_etf"].items():
            sectors[sector]["exposure_by_etf"][etf] = (
                sectors[sector]["exposure_by_etf"].get(etf, 0) + amount
            )

    return [
        {
            "sector": data["sector"],
            "total_exposure": round(data["total_exposure"], 2),
            "percent": round((data["total_exposure"] / total) * 100, 2),
            "exposure_by_etf": {
                etf: round(amount, 2)
                for etf, amount in data["exposure_by_etf"].items()
            }
        }
        for data in sectors.values()
    ]