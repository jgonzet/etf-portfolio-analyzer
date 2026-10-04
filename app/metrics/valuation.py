"""Whether the portfolio pays a premium (growth) or trades cheap relative to
underlying earnings (value), via P/E only: each company's own P/E
(distribution + cheapest/most expensive) and the ETF-level weighted P/E as a
reference. See docs/DECISIONS.md, 2026-10-03.
"""

from statistics import median
from typing import cast

from app.metrics.context import MetricContext
from app.metrics.registry import MetricUnavailableError, register_metric
from app.types import (
    ExposureBySymbol,
    PECompanyEntry,
    PEDistribution,
    PEDistributionBin,
    PEExtremes,
)

# Fixed-width bins, not relative to portfolio size like concentration's fair-share mechanism,
# because P/E is an absolute measure of how expensive a company is, not
# something that should scale with how many holdings the portfolio has.
# Bins go "< 5", "5-10", ..., up to PE_BIN_MAX, then one open "X+" bucket for
# outliers, so a couple of very expensive companies don't force a long tail
# of near-empty bins for everyone else.
PE_BIN_WIDTH = 5.0
PE_BIN_MAX = 50.0
PE_TOP_N = 5


def _pe_bin_bounds() -> list[tuple[str, float | None, float | None]]:
    edges: list[float] = []
    edge = PE_BIN_WIDTH
    while edge <= PE_BIN_MAX:
        edges.append(edge)
        edge += PE_BIN_WIDTH

    bounds: list[tuple[str, float | None, float | None]] = [(f"< {int(edges[0])}", None, edges[0])]
    bounds += [(f"{int(lo)}-{int(hi)}", lo, hi) for lo, hi in zip(edges, edges[1:])]
    bounds.append((f"{int(edges[-1])}+", edges[-1], None))
    return bounds


def _pe_bins(companies: list[ExposureBySymbol]) -> list[PEDistributionBin]:
    return [
        {
            "label": label,
            "min": lo,
            "max": hi,
            "count": sum(
                1
                for c in companies
                if c["pe"] is not None and (lo is None or c["pe"] >= lo) and (hi is None or c["pe"] < hi)
            ),
        }
        for label, lo, hi in _pe_bin_bounds()
    ]


def _pe_entry(company: ExposureBySymbol, total_usd: float) -> PECompanyEntry:
    pe = company["pe"]
    assert pe is not None
    return {
        "symbol": company["symbol"],
        "sector": company["sector"],
        "pe": round(pe, 2),
        "total_exposure": round(company["total_exposure"], 2),
        "pct_of_portfolio": round((company["total_exposure"] / total_usd * 100) if total_usd else 0.0, 2),
    }


@register_metric("valuation")
def compute(ctx: MetricContext) -> dict:
    # (rounded USD exposure, rounded P/E) per ETF that has equity holdings data
    etf_rows: list[tuple[float, float]] = []
    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        raw = ctx["equity_holdings"].get(etf)
        if raw is None:
            continue
        etf_rows.append((round(usd_exposure, 2), round(raw["pe"], 2)))

    if not etf_rows:
        raise MetricUnavailableError("Could not fetch valuation for any ETF in the portfolio")

    total_usd = sum(usd for usd, _ in etf_rows)
    weighted_pe = round(sum(usd * pe for usd, pe in etf_rows) / total_usd, 2) if total_usd else 0.0

    companies = ctx["weighted"]
    portfolio_total_usd = ctx["total_usd_exposure"]
    with_pe = [c for c in companies if c["pe"] is not None]

    pe_values = [cast(float, c["pe"]) for c in with_pe]
    pe_distribution: PEDistribution = {
        "bins": _pe_bins(companies),
        "median_pe": round(median(pe_values), 2) if pe_values else None,
        "companies_with_pe": len(with_pe),
        "companies_without_pe": len(companies) - len(with_pe),
    }

    ranked = sorted(with_pe, key=lambda c: cast(float, c["pe"]))
    pe_extremes: PEExtremes = {
        "cheapest": [_pe_entry(c, portfolio_total_usd) for c in ranked[:PE_TOP_N]],
        "most_expensive": [_pe_entry(c, portfolio_total_usd) for c in reversed(ranked[-PE_TOP_N:])],
    }

    return {
        "valuation": {
            "portfolio_weighted": {"pe": weighted_pe},
            "pe_distribution": pe_distribution,
            "pe_extremes": pe_extremes,
        }
    }
