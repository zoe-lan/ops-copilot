"""Business glossary – normalises client wording to fund servicing terminology (e.g. 'sell' -> 'redemption').

Clients write "sell", "price", "dividend"; manuals say "redemption", "NAV", "distribution".
Appending the canonical terms to the query lifts both classification and keyword retrieval.
The glossary is a YAML file owned by Operations, so business users can extend it.
"""
from __future__ import annotations

import re
from functools import lru_cache

import yaml

from .config import ROOT


@lru_cache(maxsize=1)
def _terms() -> list[tuple[re.Pattern, str]]:
    cfg = yaml.safe_load((ROOT / "data/taxonomy/glossary.yaml").read_text(encoding="utf-8"))
    return [(re.compile(k, re.I), v) for k, v in cfg["terms"].items()]


def expand(text: str) -> str:
    extra = [v for rx, v in _terms() if rx.search(text)]
    return f"{text} || {' '.join(extra)}" if extra else text


def matched_terms(text: str) -> list[str]:
    return [v for rx, v in _terms() if rx.search(text)]
