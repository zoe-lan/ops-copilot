"""Taxonomy, capability boundary and reference data (teams, snapshot templates, holding replies)."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

from .config import ROOT

AI_BOUNDARIES = {"AI_KB", "AI_SNAPSHOT"}
# most-restrictive-wins ordering, used for multi-request messages and intent overrides
RESTRICTIVENESS = {"AI_KB": 0, "AI_SNAPSHOT": 1, "IT_INCIDENT": 2, "HUMAN_OPS": 3, "HUMAN_SPECIALIST": 4}
TIER_ORDER = ["R0", "R1", "R2", "R3", "R4", "R5"]


@dataclass(frozen=True)
class Scenario:
    l1: str
    l1_name: str
    l2: str
    l2_name: str
    l3: str
    l3_name: str
    boundary: str
    risk: str
    team: str
    team_name: str
    snapshot_template: str
    kb_ref: str
    primary_intent: str = ""
    risk_tier: str = ""
    automation_level: str = ""

    @property
    def ai_answerable(self) -> bool:
        return self.boundary in AI_BOUNDARIES

    @property
    def kb_doc(self) -> str:
        return self.kb_ref.split(" ")[0]

    @property
    def kb_section(self) -> str:
        return self.kb_ref.split(" ")[1] if " " in self.kb_ref else ""


class Taxonomy:
    def __init__(self, root: Path = ROOT):
        self.meta = yaml.safe_load((root / "data/taxonomy/meta.yaml").read_text(encoding="utf-8"))
        self.intents = yaml.safe_load((root / "data/taxonomy/intents.yaml").read_text(encoding="utf-8"))
        df = pd.read_csv(root / "data/taxonomy/taxonomy.csv").fillna("")
        self.df = df
        self.scenarios: dict[str, Scenario] = {
            r.l3: Scenario(r.l1, r.l1_name, r.l2, r.l2_name, r.l3, r.l3_name, r.boundary, r.risk,
                           r.team, r.team_name, r.snapshot_template, r.kb_ref, r.primary_intent,
                           r.risk_tier, r.automation_level)
            for r in df.itertuples(index=False)
        }

    def get(self, l3: str) -> Scenario:
        return self.scenarios[l3]

    @property
    def domains(self) -> dict[str, str]:
        return dict(self.df.drop_duplicates("l1")[["l1", "l1_name"]].values.tolist())

    def boundary_label(self, b: str) -> str:
        return self.meta["boundaries"][b]["label"]

    def team(self, code: str) -> dict:
        return self.meta["teams"][code]

    def snapshot_fields(self, template: str) -> list[dict]:
        return self.meta["snapshot_templates"].get(template, []) if template else []

    def holding_reply(self, s: Scenario, ticket_id: str = "", priority: str = "") -> str:
        return self.holding_reply_for(s.boundary, s.team, ticket_id, priority)

    def holding_reply_for(self, boundary: str, team: str, ticket_id: str = "", priority: str = "") -> str:
        tpl = self.meta["holding_templates"][boundary]
        if isinstance(tpl, dict):
            tpl = tpl.get(team, tpl["default"])
        t = self.team(team)
        return tpl.format(team=t["name"], sla=t["sla_days"], ticket_id=ticket_id or "[ticket]",
                          priority=priority or "[priority]")

    def intent_label(self, code: str) -> str:
        return self.intents["intents"].get(code, {}).get("label", code)

    def automation_label(self, code: str) -> str:
        return self.intents["automation_levels"].get(code, {}).get("label", code)

    def requester_label(self, code: str) -> str:
        return self.meta["requesters"].get(code, code)


@lru_cache(maxsize=1)
def get_taxonomy() -> Taxonomy:
    return Taxonomy()
