from app.types import OverweightLevel


def overweight_level(
    exposure_usd: float,
    fair_share_usd: float,
    moderate_multiplier: float,
    high_multiplier: float,
) -> OverweightLevel:
    """Label an exposure by how many times larger it is than its fair share, in USD (not a % ratio).

    A zero fair share is "normal": there is nothing to compare against.
    """
    if not fair_share_usd:
        return "normal"
    ratio = exposure_usd / fair_share_usd
    if ratio >= high_multiplier:
        return "high"
    if ratio >= moderate_multiplier:
        return "moderate"
    return "normal"
