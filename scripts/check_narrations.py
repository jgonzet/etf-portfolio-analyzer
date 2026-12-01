#!/usr/bin/env python3
"""Run every narration N times per language on a saved capture and check each answer against its data.

Reads a full /analyze response saved by capture_analyze.py (no yfinance, no
server), runs `run_narrations` on it --runs times in each language, and checks
every answer for statements its data contradicts (#46):
  - numbers: every "N%" and "$N" in the answer must appear in the prompt it
    was given (same value at the precision the answer uses), so sums or
    recalculated figures are caught;
  - missing sectors: when no sector is missing, sector_exposure must not say any is;
  - valuation labels: a company the prompt labels cheap must not sit next to an
    "expensive" word, and the other way round.
The last two are keyword heuristics: a flagged sentence is a lead to read, not
a verdict. Prints a per-insight tally and the flagged sentences; every answer
is saved to data/captures/check_<timestamp>.jsonl for reading in full.

Usage: uv run python scripts/check_narrations.py [--capture data/captures/sample.json] [--runs 10]
"""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from app.narration import run_narrations  # noqa: E402
from app.narration.valuation import select_named_companies  # noqa: E402
from app.types import Language  # noqa: E402

DEFAULT_CAPTURE = REPO_ROOT / "data" / "captures" / "sample.json"
LANGUAGES: tuple[Language, ...] = ("es", "en")

# The Spanish answers may use a decimal comma ("99,69%"): read it as a point.
PERCENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s?%")
DOLLAR_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")

MISSING_SECTOR_WORDS = {
    "es": ["sin exposición", "sin ninguna exposición", "no tiene nada", "no tenés nada", "faltan", "falta ", "ausente"],
    "en": ["no exposure", "missing", "holds nothing", "have nothing in", "has nothing in", "absent"],
}
CHEAP_WORDS = {
    "es": ["barata", "baratas", "bajo", "baja", "valor"],
    "en": ["cheap", "cheapest", "low", "value"],
}
EXPENSIVE_WORDS = {
    "es": ["cara", "caras", "alto", "alta", "elevado", "elevada", "crecimiento"],
    "en": ["expensive", "high", "pricey", "growth"],
}


@dataclass
class Flag:
    language: Language
    run: int
    insight: str
    check: str
    detail: str


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_RE.split(text) if s.strip()]


def _sentence_of(text: str, start: int) -> str:
    left = max(text.rfind(". ", 0, start), text.rfind("\n", 0, start))
    right_candidates = [i for i in (text.find(". ", start), text.find("\n", start)) if i != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left + 1 : right + 1].strip()


def check_percentages(answer: str, prompt: str) -> list[str]:
    """Return each "N%" of the answer that matches no number of the prompt at the answer's precision."""
    prompt_numbers = [float(n) for n in NUMBER_RE.findall(prompt)]
    bad = []
    for match in PERCENT_RE.finditer(answer):
        raw = match.group(1).replace(",", ".")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        value = float(raw)
        if not any(round(n, decimals) == value for n in prompt_numbers):
            bad.append(f"{raw}% in: {_sentence_of(answer, match.start())}")
    return bad


def check_dollars(answer: str, prompt: str) -> list[str]:
    """Return each "$N" of the answer that matches no dollar amount of the prompt at the answer's precision."""
    prompt_amounts = [float(m.replace(",", "")) for m in DOLLAR_RE.findall(prompt)]
    bad = []
    for match in DOLLAR_RE.finditer(answer):
        raw = match.group(1).rstrip(",").replace(",", "")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        value = float(raw)
        if not any(round(a, decimals) == value for a in prompt_amounts):
            bad.append(f"${raw} in: {_sentence_of(answer, match.start())}")
    return bad


def check_missing_sectors(answer: str, language: Language) -> list[str]:
    """Return the sentences that talk about missing sectors (called only when none is missing)."""
    words = MISSING_SECTOR_WORDS[language]
    return [s for s in _sentences(answer) if any(w in s.lower() for w in words)]


def _word_positions(sentence: str, words: list[str]) -> list[int]:
    lower = sentence.lower()
    return [m.start() for w in words for m in re.finditer(rf"\b{re.escape(w)}\b", lower)]


def check_valuation_labels(answer: str, labels: dict[str, str], language: Language) -> list[str]:
    """Return sentences where the label word closest to a company contradicts its label."""
    bad = []
    for sentence in _sentences(answer):
        cheap = _word_positions(sentence, CHEAP_WORDS[language])
        expensive = _word_positions(sentence, EXPENSIVE_WORDS[language])
        if not cheap and not expensive:
            continue
        for symbol, side in labels.items():
            pos = sentence.find(symbol)
            if pos == -1:
                continue
            nearest_cheap = min((abs(p - pos) for p in cheap), default=None)
            nearest_exp = min((abs(p - pos) for p in expensive), default=None)
            if side == "cheapest" and nearest_exp is not None and (nearest_cheap is None or nearest_exp < nearest_cheap):
                bad.append(f"{symbol} (cheap) in: {sentence}")
            if side == "most_expensive" and nearest_cheap is not None and (nearest_exp is None or nearest_cheap < nearest_exp):
                bad.append(f"{symbol} (expensive) in: {sentence}")
    return bad


def main() -> int:
    parser = argparse.ArgumentParser(description="Check narrations against their data over repeated runs.")
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE)
    parser.add_argument("--runs", type=int, default=10)
    args = parser.parse_args()

    if not args.capture.exists():
        print(f"Capture not found: {args.capture}", file=sys.stderr)
        return 1
    enriched = json.loads(args.capture.read_text(encoding="utf-8"))
    nothing_missing = not enriched.get("missing_sectors")
    valuation_labels = (
        {n["company"]["symbol"]: n["side"] for n in select_named_companies(enriched["valuation"])}
        if enriched.get("valuation")
        else {}
    )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = REPO_ROOT / "data" / "captures" / f"check_{stamp}.jsonl"
    flags: list[Flag] = []
    answered: Counter[tuple[Language, str]] = Counter()
    unavailable: Counter[tuple[Language, str]] = Counter()

    with out_path.open("w", encoding="utf-8") as out:
        for language in LANGUAGES:
            for run in range(1, args.runs + 1):
                print(f"{language} run {run}/{args.runs} ...", flush=True)
                for insight, result in run_narrations(enriched, language).items():
                    out.write(json.dumps({"language": language, "run": run, "insight": insight, **result}, ensure_ascii=False) + "\n")
                    if not result["available"] or "prompt" not in result:
                        unavailable[(language, insight)] += 1
                        continue
                    answered[(language, insight)] += 1
                    answer, prompt = result["summary"], result["prompt"]
                    found = [("percent", d) for d in check_percentages(answer, prompt)]
                    found += [("dollar", d) for d in check_dollars(answer, prompt)]
                    if insight == "sector_exposure" and nothing_missing:
                        found += [("missing_sector", d) for d in check_missing_sectors(answer, language)]
                    if insight == "valuation":
                        found += [("pe_label", d) for d in check_valuation_labels(answer, valuation_labels, language)]
                    flags += [Flag(language, run, insight, check, detail) for check, detail in found]

    print("\n=== Summary (answers with at least one flag / answered; unavailable) ===")
    flagged_answers = Counter((lang, ins) for lang, _, ins in {(f.language, f.run, f.insight) for f in flags})
    for key in sorted(set(answered) | set(unavailable)):
        language, insight = key
        per_check = Counter(f.check for f in flags if (f.language, f.insight) == key)
        checks = ", ".join(f"{c}: {n}" for c, n in sorted(per_check.items())) or "clean"
        print(f"{language} {insight:16} flags {flagged_answers[key]:>2} | answered {answered[key]:>2} | unavailable {unavailable[key]} | {checks}")

    if flags:
        print("\n=== Flagged (deduplicated) ===")
        seen: set[tuple[str, str, str, str]] = set()
        for f in flags:
            key4 = (f.language, f.insight, f.check, f.detail)
            if key4 in seen:
                continue
            seen.add(key4)
            print(f"[{f.language} {f.insight} {f.check}] {f.detail}")

    print(f"\nAll answers saved to {out_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
