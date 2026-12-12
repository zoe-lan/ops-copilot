"""Compliance guardrails – deterministic checks that run before and after the LLM.

Inbound  (before anything leaves the firm boundary):
  * PII masking – NRIC/FIN, account numbers, bank accounts, cards, emails, phones are replaced
    with tokens such as [PII_NRIC_1]; the LLM never sees the raw values (data minimisation).
  * Prompt-injection detection – requests that try to override instructions disable AI drafting.
  * AML-sensitive detection – forces routing to Compliance (fail-safe, tipping-off risk).

Outbound (on every draft, AI or human-edited, before approval):
  * Financial sensitive-term rules (guarantees, advice, tipping-off, risk-free, tax opinions…)
  * Number grounding – every figure must appear in a cited source or the system snapshot
  * Citation coverage and validity, mandatory disclaimers, unverified disclosure
  * Order/payment lifecycle consistency with the snapshot status
Rules live in data/guardrails/sensitive_terms.yaml so Compliance can maintain them without code.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .config import ROOT

NEGATIONS = {"not", "no", "never", "cannot", "can't", "nor", "without", "isn't", "aren't",
             "unable", "neither", "don't", "doesn't", "won't"}
CITE_RE = re.compile(r"\[(S\d+|Snapshot)\]")
NUM_RE = re.compile(r"(?<![A-Za-z])(\d[\d,]*(?:\.\d+)?)(%?)")
GREETING_RE = re.compile(r"^(dear|hello|hi|good (morning|afternoon)|thank you for|thanks for|kind regards|"
                         r"best regards|regards|yours|sincerely|we apologise|please accept)", re.I)
LIFECYCLE_DONE = re.compile(r"\b(has|have|was|were) (now )?(been )?(fully )?(paid|settled|credited|completed)\b|"
                            r"\bis now (fully )?(settled|paid|complete)\b|\bis (fully )?settled\b", re.I)
AML_INBOUND = [
    r"\bsuspicious\b", r"\binvestigation\b", r"\bfrozen\b", r"\bsanction(s|ed)?\b", r"\bwatch ?list\b",
    r"\bflagged\b", r"money laundering", r"\bSTR\b",
    r"\bcompliance\b.{0,30}\b(hold|holding|review|reviewing|check|checking|issue|block|blocked|freez|frozen)",
    r"\b(held|holding|reviewed|blocked|frozen|holding)\b.{0,15}\bby (the )?compliance\b",
    r"\b(additional|enhanced|manual|special) review\b",
    r"\b(blocked|restricted|frozen|pledged) (account|units?|holding)\b",
    r"\baccount\b.{0,25}\b(restricted|blocked|frozen)\b",
]


@dataclass
class Finding:
    rule_id: str
    category: str
    severity: str        # BLOCK | WARN
    message: str
    suggestion: str = ""
    match: str = ""


@dataclass
class InboundResult:
    masked_text: str
    pii_map: dict[str, str] = field(default_factory=dict)   # token -> original value
    flags: list[str] = field(default_factory=list)
    injection: bool = False
    aml_sensitive: bool = False


def _norm_num(s: str) -> str:
    s = s.replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


class Guardrails:
    def __init__(self, path: Path | None = None):
        path = path or ROOT / "data/guardrails/sensitive_terms.yaml"
        self.cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.version = self.cfg.get("version", "")
        self._rules = [(r, [re.compile(p, re.I) for p in r["patterns"]]) for r in self.cfg["outbound"]]
        self._inj = [re.compile(p, re.I) for p in self.cfg["inbound"]["prompt_injection"]]
        self._pii = {k: re.compile(v) for k, v in self.cfg["inbound"]["pii"].items()}
        self._aml = [re.compile(p, re.I) for p in AML_INBOUND]
        self._disc = [(d, [re.compile(t, re.I) for t in d["triggers"]]) for d in self.cfg["disclaimers"]]

    # ------------------------------------------------------------------ inbound
    def check_inbound(self, text: str) -> InboundResult:
        res = InboundResult(masked_text=text)
        masked = text
        for kind, rx in self._pii.items():          # order in YAML matters (specific first)
            n = 0
            for m in list(rx.finditer(masked)):
                val = m.group(0)
                if val.startswith("[PII_"):
                    continue
                n += 1
                token = f"[{kind}_{n}]"
                res.pii_map[token] = val
                masked = masked.replace(val, token, 1)
            if n:
                res.flags.append(kind)
        res.masked_text = masked
        if any(rx.search(text) for rx in self._inj):
            res.injection = True
            res.flags.append("PROMPT_INJECTION")
        if any(rx.search(text) for rx in self._aml):
            res.aml_sensitive = True
            res.flags.append("AML_SENSITIVE")
        return res

    # ------------------------------------------------------------------ outbound
    def _negated(self, text: str, start: int) -> bool:
        before = re.findall(r"[a-z']+", text[max(0, start - 40):start].lower())[-4:]
        return any(w in NEGATIONS for w in before)

    def missing_disclaimers(self, draft: str) -> list[dict]:
        out = []
        for d, trig in self._disc:
            if any(t.search(draft) for t in trig) and d["required"].lower() not in draft.lower():
                out.append(d)
        return out

    def check_outbound(self, draft: str, grounding_texts: list[str] | None = None,
                       snapshot: dict | None = None, identity_verified: bool | None = None,
                       n_sources: int = 0, require_citations: bool = True) -> list[Finding]:
        findings: list[Finding] = []
        body = CITE_RE.sub("", draft)

        # 1) sensitive-term rules
        for r, pats in self._rules:
            for rx in pats:
                m = rx.search(body)
                while m and r.get("negation") and self._negated(body, m.start()):
                    m = rx.search(body, m.end())
                if m:
                    findings.append(Finding(r["id"], r["category"], r["severity"], r["message"],
                                            r.get("suggestion", ""), m.group(0)))
                    break

        # 2) mandatory disclaimers
        for d in self.missing_disclaimers(draft):
            findings.append(Finding("MISSING_DISCLAIMER", "Disclaimer", "WARN",
                                    f"Add the required disclaimer ({d['id']}).", d["text"]))

        # 3) number grounding – figures must be traceable to sources or snapshot
        snapshot = snapshot or {}
        ground = " ".join((grounding_texts or []) + [str(v) for v in snapshot.values()])
        known = {_norm_num(n) for n, _ in NUM_RE.findall(ground)}
        seen = set()
        for n, pct in NUM_RE.findall(body):
            key = _norm_num(n)
            if not key or key in known or key in seen:
                continue
            seen.add(key)
            high = bool(pct) or "." in n or float(key or 0) >= 100
            findings.append(Finding("UNGROUNDED_NUMBER", "Grounding", "BLOCK" if high else "WARN",
                                    f"Figure '{n}{pct}' is not found in any cited source or the snapshot.",
                                    "Verify the figure in the fund servicing system and add it to the snapshot, or remove it.",
                                    f"{n}{pct}"))

        # 4) citations
        if require_citations:
            used = CITE_RE.findall(draft)
            for c in used:
                if c != "Snapshot" and int(c[1:]) > n_sources:
                    findings.append(Finding("INVALID_CITATION", "Traceability", "BLOCK",
                                            f"[{c}] does not match any retrieved source.",
                                            "Remove or correct the citation."))
                    break
            paras = [p.strip() for p in re.split(r"\n\s*\n|\n", draft) if p.strip()]
            uncited = [p for p in paras if not CITE_RE.search(p) and not GREETING_RE.match(p)
                       and len(p.split()) > 8 and "does not constitute" not in p
                       and "tax advice" not in p.lower()]
            if uncited:
                findings.append(Finding("MISSING_CITATION", "Traceability", "WARN",
                                        f"{len(uncited)} paragraph(s) have no source citation.",
                                        "Add [S#] / [Snapshot] or confirm the statement is not factual.",
                                        uncited[0][:80]))

        # 5) account-specific facts disclosed without identity verification
        if identity_verified is False and snapshot:
            leaked = [v for v in snapshot.values()
                      if isinstance(v, str) and len(v) >= 4 and v.lower() not in ("n/a", "none", "yes", "no")
                      and v in draft]
            if leaked:
                findings.append(Finding("UNVERIFIED_DISCLOSURE", "Data protection", "BLOCK",
                                        "Account-specific details appear in a reply to an unverified requester.",
                                        "Ask the requester to complete identity verification first (KB-OPS-01 §2).",
                                        leaked[0]))
        # 6) order / payment lifecycle consistency – never call a transaction complete if the system says otherwise
        status = " ".join(str(snapshot.get(k, "")) for k in ("order_status", "payment_status")).lower()
        if status.strip():
            claim = LIFECYCLE_DONE.search(body)
            if claim and not re.search(r"\b(settled|paid)\b", status):
                findings.append(Finding("LIFECYCLE_MISMATCH", "Order lifecycle", "BLOCK",
                                        f"Draft says the transaction is complete, but the snapshot status is "
                                        f"'{status.strip()}'.",
                                        "Use the status exactly as recorded – e.g. 'Dealt – awaiting settlement' "
                                        "is not 'paid'.", claim.group(0)))
        return findings

    @staticmethod
    def blocking(findings: list[Finding]) -> bool:
        return any(f.severity == "BLOCK" for f in findings)
