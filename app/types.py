from typing import TypedDict

class Position(TypedDict):
    ticker: str
    quantity: float


class Holding(TypedDict):
    Symbol: str
    Name: str
    etf_price: float
    sector: str
    etf: str
    quantity: float


# "Holding Percent" tiene un espacio en la key real (viene así de yfinance),
# por eso esta parte no puede declararse con la sintaxis de clase de arriba
# y se define aparte, combinada con Holding, usando sintaxis funcional:
HoldingPercent = TypedDict("HoldingPercent", {"Holding Percent": float})


class ExposureBySymbol(TypedDict):
    symbol: str
    name: str
    sector: str
    total_exposure: float
    exposure_by_etf: dict[str, float]


class SectorExposure(TypedDict):
    sector: str
    total_exposure: float
    percent: float
    exposure_by_etf: dict[str, float]