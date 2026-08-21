from typing import TypedDict


class Position(TypedDict):
    ticker: str
    quantity: float


RawHolding = TypedDict("RawHolding", {
    "Symbol": str,
    "Name": str,
    "Holding Percent": float,
    "etf_price": float,
})


class Holding(RawHolding):
    sector: str
    etf: str
    quantity: float


class ExposureBySymbol(TypedDict):
    symbol: str
    name: str
    sector: str
    total_exposure: float
    exposure_by_etf: dict[str, float]


class SectorAccumulator(TypedDict):
    sector: str
    total_exposure: float
    exposure_by_etf: dict[str, float]


class SectorExposure(TypedDict):
    sector: str
    total_exposure: float
    percent: float
    exposure_by_etf: dict[str, float]