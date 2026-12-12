"""Intent layer – WHAT the requester wants, independent of the topic (L3 scenario).

Two jobs:
  1. Override detection: complaints, risk reports (fraud, unauthorised transactions, privacy
     incidents) and requests for a human ALWAYS go to a human team, whatever the topic.
     Priority: REPORT_RISK > COMPLAIN > ESCALATE.
  2. Request splitting: one message can carry several requests ("What is the cut-off? Also please
     cancel my redemption."). Each clause that is itself a request is classified separately and
     the most restrictive boundary wins.
"""
from __future__ import annotations

import re
from functools import lru_cache

import yaml

from .config import ROOT

OVERRIDE_PRIORITY = ["REPORT_RISK", "COMPLAIN", "ESCALATE"]
OVERRIDE_TIER = {"REPORT_RISK": "R5", "COMPLAIN": "R4", "ESCALATE": "R3"}
REQUEST_MARKERS = re.compile(
    r"\?|\b(please|pls|kindly|can you|could you|would you|i want|i would like|i'd like|we need|i need|"
    r"tell me|let me know|confirm|check|advise|send|cancel|change|update|amend|resend|explain)\b", re.I)
ACTION_VERBS = (r"cancel|resend|re-send|reissue|re-issue|list|confirm|tell|put|freeze|change|investigate|provide|give|"
                r"send|compare|decide|update|amend|correct|reverse|release|pay|process")
CLAUSE_SPLIT = re.compile(r"(?<=[.?!])\s+|;\s+|\s+(?:also|and also|additionally|separately)[, ]+|"
                          rf",?\s+and\s+(?:then\s+)?(?:please\s+)?(?=(?:{ACTION_VERBS})\b)", re.I)


@lru_cache(maxsize=1)
def _cfg() -> dict:
    return yaml.safe_load((ROOT / "data/taxonomy/intents.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _override_patterns() -> dict[str, list[re.Pattern]]:
    cfg = _cfg()["intents"]
    return {k: [re.compile(p, re.I) for p in cfg[k].get("patterns", [])] for k in OVERRIDE_PRIORITY}


def detect_override(text: str) -> tuple[str, str] | None:
    """Return (intent, team code) if the message carries an override intent."""
    pats = _override_patterns()
    for intent in OVERRIDE_PRIORITY:
        if any(p.search(text) for p in pats[intent]):
            return intent, _cfg()["intents"][intent]["override_team"]
    return None


def split_requests(text: str, min_words: int = 4) -> list[str]:
    """Split a message into clauses that look like separate requests."""
    parts = [p.strip(" ,") for p in CLAUSE_SPLIT.split(text) if p and p.strip()]
    keep = []
    for p in parts:
        # a clause that starts with an action verb is a request in its own right ("…and cancel the extra one")
        starts_with_action = re.match(rf"(?:{ACTION_VERBS})\b", p, re.I)
        if (len(p.split()) >= min_words and REQUEST_MARKERS.search(p)) or \
                (starts_with_action and len(p.split()) >= min_words - 1):
            keep.append(p)
    return keep
