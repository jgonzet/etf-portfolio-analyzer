import yfinance as yf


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