import yfinance as yf
import time

sector_cache = {}


def get_sector(symbol):
    if symbol in sector_cache:
        return sector_cache[symbol]

    try:
        asset = yf.Ticker(symbol)
        sector = asset.info.get("sector", "Unknown")
        sector_cache[symbol] = sector

        time.sleep(0.2)

        return sector
    except:
        return "Unknown"


def get_ticker_info(ticker):
    asset = yf.Ticker(ticker)

    info = asset.info

    return {
        "ticker": ticker,
        "name": info.get("longName"),
        "sector": info.get("sector"),
        "currency": info.get("currency"),
        "price": info.get("currentPrice")
    }


def get_etf_holdings(ticker):
    etf = yf.Ticker(ticker)

    price = etf.info.get("regularMarketPrice", 1)

    df = etf.funds_data.top_holdings
    df = df.reset_index()

    holdings = df.to_dict(orient="records")

    for holding in holdings:
        holding["etf_price"] = price

    return holdings


def get_all_holdings(portfolio):
    all_holdings = []

    for position in portfolio:
        ticker = position["ticker"]
        quantity = position["quantity"]

        try:
            
            holdings = get_etf_holdings(ticker)

            for holding in holdings:
                symbol = holding.get("Symbol")

                holding["sector"] = get_sector(symbol)

                holding["etf"] = ticker
                holding["quantity"] = quantity

                holding["unit_dollar_exposure"] = (
                    holding["etf_price"]
                    * holding["Holding Percent"]
                )

                all_holdings.append(holding)

        except:
            continue

    return all_holdings

def weight_by_exposure(holdings):
    exposed = {}

    for holding in holdings:
        symbol = holding["Symbol"]
        dollar_exposure = holding["unit_dollar_exposure"] * holding["quantity"]

        if symbol not in exposed:
            exposed[symbol] = {
                "symbol": symbol,
                "name": holding["Name"],
                "sector": holding["sector"],
                "dollar_exposure": 0
            }

        exposed[symbol]["dollar_exposure"] += dollar_exposure

    return list(exposed.values())

def group_by_sector(weighted):
    total = sum(h["dollar_exposure"] for h in weighted)
    sectors = {}

    for holding in weighted:
        sector = holding["sector"]

        if sector not in sectors:
            sectors[sector] = 0

        sectors[sector] += holding["dollar_exposure"]

    return [
        {
            "sector": sector,
            "dollar_exposure": round(amount, 2),
            "percent": round((amount / total) * 100, 2)
        }
        for sector, amount in sectors.items()
    ]