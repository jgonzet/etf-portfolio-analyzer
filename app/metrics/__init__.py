"""Auto-registering metrics package.

Adding a new metric means dropping a `.py` file in this package with a
`compute(ctx)` function decorated with `@register_metric("name")` — nothing
else needs to change. This module discovers and imports every submodule
(except `registry`/`context`, which have no metric to register) so each
decorator runs and registers its metric, without a hand-maintained import
list anywhere.
"""

import importlib
import pkgutil

from app.metrics.context import build_context as build_context
from app.metrics.registry import run_all as run_all

_NON_METRIC_MODULES = {"registry", "context"}

for _module_info in pkgutil.iter_modules(__path__):
    if _module_info.name not in _NON_METRIC_MODULES and not _module_info.name.startswith("_"):
        importlib.import_module(f"{__name__}.{_module_info.name}")
