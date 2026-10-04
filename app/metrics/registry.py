"""Registry and orchestration for portfolio metrics.

Each metric module registers a `compute(ctx)` function with
`@register_metric(name)`. `run_all` invokes every registered metric,
isolating failures so one broken metric doesn't take down the rest — the
same spirit as `analysis.available` in `llm.py`.
"""

import logging
from typing import Callable

from app.metrics.context import MetricContext
from app.types import MetricStatus

logger = logging.getLogger(__name__)

MetricFn = Callable[[MetricContext], dict]


class MetricUnavailableError(ValueError):
    """A metric can't be computed from the data it got; the message is meant to be shown.

    `run_all` puts it in `metrics_status[...].reason`. Any other exception
    shows a generic reason instead, with the details only in the log.
    """

_REGISTRY: dict[str, MetricFn] = {}


def register_metric(name: str) -> Callable[[MetricFn], MetricFn]:
    """Decorator that registers a metric's `compute` function under `name`.

    `name` is only used for status tracking (see `run_all`), not as a key in
    the response — a single metric's fragment can populate more than one
    top-level key (e.g. overlap produces `overlap` and `overlap_by_etf`).
    """

    def decorator(fn: MetricFn) -> MetricFn:
        if name in _REGISTRY:
            raise ValueError(f"A metric named {name!r} is already registered")
        _REGISTRY[name] = fn
        return fn

    return decorator


def run_all(ctx: MetricContext) -> tuple[dict, dict[str, MetricStatus]]:
    """Run every registered metric, merging their fragments into one dataset.

    A metric that raises doesn't take down the rest: its fragment is omitted
    from the dataset and `status[name]` records that it's unavailable.
    """
    enriched: dict = {}
    status: dict[str, MetricStatus] = {}

    for name, compute in _REGISTRY.items():
        try:
            fragment = compute(ctx)
        except MetricUnavailableError as e:
            logger.warning("Metric %r failed: %s", name, e)
            status[name] = {"available": False, "reason": str(e)}
            continue
        except Exception:
            logger.exception("Metric %r failed unexpectedly", name)
            status[name] = {"available": False, "reason": "Unexpected error computing this metric."}
            continue

        enriched.update(fragment)
        status[name] = {"available": True}

    return enriched, status
