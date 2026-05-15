import yfinance as yf
etf = yf.Ticker("SPY")
print(etf.funds_data.top_holdings)