from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.services.market_data import group_by_sector


@register_metric("sectors")
def compute(ctx: MetricContext) -> dict:
    return {"sectors": group_by_sector(ctx["weighted"])}
