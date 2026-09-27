"""Auto-registering narration package.

Adding a new insight's narration means dropping a `.py` file in this
package with a `narrate(enriched)` function decorated with
`@register_narrator("name")` — nothing else needs to change. This module
discovers and imports every submodule (except `registry`, which has no
narrator to register) so each decorator runs, without a hand-maintained
import list anywhere. Mirrors `app/metrics/__init__.py`.

Every module in this package follows the same internal shape (see
`sector_exposure.py` as the reference implementation, or `overlap.py` for
a second example — both converged on this independently, which is why
it's written down here explicitly, in code, instead of as a separate doc
that could drift from it):

1. A module docstring naming which `docs/INSIGHTS.md` section the prompt
   was adapted from, and stating that no calculation happens in this
   file — every number already comes from the matching `app/metrics/`
   module.
2. One or more private `_format_*(row) -> str` helpers, each rendering a
   single already-computed data row as one prose-ready line. Exactly how
   many, and what each takes, is insight-specific — the shared part is
   that row-to-line formatting is factored out of `build_prompt`, not
   inlined in it.
3. `build_prompt(enriched: dict) -> str` — pulls this insight's fields out
   of `enriched` (never insight-specific typed params, so every module has
   the same external signature), then concatenates fixed instruction text
   with the formatted rows. No branching on business logic here beyond
   text formatting.
4. `narrate(enriched: dict) -> LLMAnalysis`, decorated with
   `@register_narrator("name")`, returning `registry.NO_DATA_ANALYSIS`
   early when `enriched` is missing the data this insight needs, before
   ever calling Ollama; otherwise delegates to
   `app.services.llm.generate_narration(build_prompt(enriched))`.

This is the default to follow whenever possible, not a menu. If a new
insight genuinely can't fit this shape, that's a question for the user
before writing the code, with the justification stated — not a silent
per-insight variation. See docs/DECISIONS.md, "Narration modules follow
one fixed internal shape."
"""

import importlib
import pkgutil

from app.narration.registry import run_narrations as run_narrations

_NON_NARRATOR_MODULES = {"registry"}

for _module_info in pkgutil.iter_modules(__path__):
    if _module_info.name not in _NON_NARRATOR_MODULES and not _module_info.name.startswith("_"):
        importlib.import_module(f"{__name__}.{_module_info.name}")
