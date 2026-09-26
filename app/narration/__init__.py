"""Auto-registering narration package.

Adding a new insight's narration means dropping a `.py` file in this
package with a `narrate(enriched)` function decorated with
`@register_narrator("name")` — nothing else needs to change. This module
discovers and imports every submodule (except `registry`, which has no
narrator to register) so each decorator runs, without a hand-maintained
import list anywhere. Mirrors `app/metrics/__init__.py`.
"""

import importlib
import pkgutil

from app.narration.registry import run_narrations as run_narrations

_NON_NARRATOR_MODULES = {"registry"}

for _module_info in pkgutil.iter_modules(__path__):
    if _module_info.name not in _NON_NARRATOR_MODULES and not _module_info.name.startswith("_"):
        importlib.import_module(f"{__name__}.{_module_info.name}")
