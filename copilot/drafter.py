"""Draft generation with source citations.

Sources are assembled as:
  S1   = the authoritative KB section mapped to the classified scenario in the taxonomy
         ("pinned" – deterministic, so the core policy is always in front of the model)
  S2.. = additional sections from hybrid retrieval (supporting context)
Modes
  llm      – GPT-4o (Azure OpenAI / OpenAI) writes the draft from sources + snapshot
  template – offline: approved reference answer + snapshot values, with citations
  holding  – human-routed cases get the standard holding reply (no substantive AI content)
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .classifier import Classification
from .glossary import expand
from .guardrails import Guardrails
from .kb import Chunk, QAItem
from .llm import LLMClient
from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, TONE, USER_TEMPLATE
from .retriever import HybridIndex
from .taxonomy import Taxonomy

PLACEHOLDER = re.compile(r"\{(\w+)\}")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z'\"(])")
GREETING = "Dear [Name],"
CLOSING = "Kind regards,\nClient Services"
VERIFY_TEXT = ("Before we can share any account-specific information, we need to verify your identity. "
               "Please reply from the email address registered on your account quoting your account "
               "number and date of birth, or send us a secure message through the investor portal.")


@dataclass
class Draft:
    text: str
    mode: str                                   # llm | template | holding | none
    sources: list[Chunk] = field(default_factory=list)
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    prompt_version: str = PROMPT_VERSION
    notes: list[str] = field(default_factory=list)


class Drafter:
    def __init__(self, tax: Taxonomy, kb_index: HybridIndex, chunks: list[Chunk], qa: list[QAItem],
                 llm: LLMClient, guard: Guardrails, top_k: int = 5):
        self.tax, self.kb_index, self.llm, self.guard, self.top_k = tax, kb_index, llm, guard, top_k
        self.chunks = {c.chunk_id: c for c in chunks}
        self.reference = {}
        for q in qa:                              # first approved answer per scenario = reference
            self.reference.setdefault(q.l3, q.answer)

    # ------------------------------------------------------------------ sources
    def secondary_scenarios(self, cls: Classification):
        """Other AI-answerable scenarios found in a multi-request message."""
        seen, out = {cls.l3}, []
        for a in cls.atomic:
            sc = self.tax.get(a["l3"])
            if sc.l3 not in seen and sc.ai_answerable:
                seen.add(sc.l3)
                out.append(sc)
        return out

    def gather_sources(self, query: str, cls: Classification) -> list[Chunk]:
        s = cls.scenario
        pinned = self.chunks.get(s.kb_doc + s.kb_section)
        boost = {cid: 1.25 for cid, c in self.chunks.items() if c.domain in (s.l1, "ALL")}
        hits = self.kb_index.search(expand(f"{s.l3_name}. {query}"), k=self.top_k + 1, boost=boost)
        out = [pinned] if pinned else []
        for sc in self.secondary_scenarios(cls):          # pin each extra request's section too
            c = self.chunks.get(sc.kb_doc + sc.kb_section)
            if c and c.chunk_id not in {x.chunk_id for x in out}:
                out.append(c)
        for h in hits:
            if h.item.chunk_id not in {c.chunk_id for c in out}:
                out.append(h.item)
        return out[: self.top_k]

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _with_closing(body: str) -> str:
        return f"{GREETING}\n\n{body.strip()}\n\n{CLOSING}"

    def _append_disclaimers(self, text: str) -> str:
        missing = self.guard.missing_disclaimers(text)
        if not missing:
            return text
        extra = " ".join(d["text"] for d in missing)
        if CLOSING in text:
            return text.replace(CLOSING, f"{extra}\n\n{CLOSING}")
        return f"{text}\n\n{extra}"

    def _fill(self, template: str, snapshot: dict) -> str:
        return PLACEHOLDER.sub(lambda m: str(snapshot.get(m.group(1)) or "[to be confirmed]"), template)

    # ------------------------------------------------------------------ main
    def draft(self, message: str, requester: str, cls: Classification, snapshot: dict | None = None,
              identity_verified: bool | None = None, ticket: dict | None = None,
              disable_ai: bool = False) -> Draft:
        t0 = time.perf_counter()
        s = cls.scenario
        snapshot = {k: v for k, v in (snapshot or {}).items() if str(v).strip()}

        if disable_ai:
            return Draft(text="", mode="none", notes=["AI drafting disabled for this request (security flag). "
                                                      "Handle manually."])

        if cls.effective_boundary not in ("AI_KB", "AI_SNAPSHOT"):
            body = self.tax.holding_reply_for(cls.effective_boundary, cls.effective_team,
                                              ticket_id=(ticket or {}).get("number", ""),
                                              priority=(ticket or {}).get("priority", ""))
            text = self._with_closing(body)
            team_name = self.tax.team(cls.effective_team)["name"]
            return Draft(text=text, mode="holding", latency_ms=int((time.perf_counter() - t0) * 1000),
                         notes=[f"Routed to {team_name}. Holding reply only – no substantive AI content."])

        sources = self.gather_sources(message, cls)
        must_verify = (s.boundary == "AI_SNAPSHOT" and requester == "INV" and identity_verified is not True)
        if must_verify:
            ops = self.chunks.get("KB-OPS-01§2")
            if ops and ops.chunk_id not in {c.chunk_id for c in sources}:
                sources = (sources[:-1] if len(sources) >= self.top_k else sources) + [ops]

        if self.llm.available:
            try:
                return self._draft_llm(message, requester, cls, snapshot, identity_verified, sources, t0)
            except Exception as e:     # degrade gracefully – never leave the analyst without a draft
                d = self._draft_template(requester, cls, snapshot, sources, must_verify, t0)
                d.notes.append(f"LLM unavailable ({type(e).__name__}); template draft produced.")
                return d
        return self._draft_template(requester, cls, snapshot, sources, must_verify, t0)

    def _draft_llm(self, message, requester, cls, snapshot, identity_verified, sources, t0) -> Draft:
        s = cls.scenario
        snap_txt = "\n".join(f"- {f['label']}: {snapshot.get(f['key'], '(not provided)')}"
                             for f in self.tax.snapshot_fields(s.snapshot_template)) or "(not applicable)"
        src_txt = "\n\n".join(f"[S{i}] {c.citation}\n{c.text}" for i, c in enumerate(sources, start=1))
        msgs = [
            {"role": "system", "content": SYSTEM_PROMPT.format(tone=TONE.get(requester, TONE["INV"]))},
            {"role": "user", "content": USER_TEMPLATE.format(
                requester=self.tax.requester_label(requester), l1=s.l1_name, l2=s.l2_name, l3=s.l3_name,
                boundary=s.boundary, message=message, snapshot=snap_txt,
                verified={True: "Yes", False: "No"}.get(identity_verified, "Not applicable"),
                sources=src_txt, reference=self.reference.get(s.l3, ""))},
        ]
        r = self.llm.chat(msgs, max_tokens=600)
        text = self._append_disclaimers(r.text.strip())
        return Draft(text=text, mode="llm", sources=sources, latency_ms=int((time.perf_counter() - t0) * 1000),
                     prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens, model=r.model)

    def _draft_template(self, requester, cls, snapshot, sources, must_verify, t0) -> Draft:
        s = cls.scenario
        ref = self.reference.get(s.l3, "")
        sents = SENT_SPLIT.split(ref)
        out, notes = [], []
        for sent in sents:
            if PLACEHOLDER.search(sent):
                if must_verify:
                    continue
                out.append(f"{self._fill(sent, snapshot)} [Snapshot]")
            else:
                out.append(f"{sent} [S1]")
        if must_verify:
            idx = next((i for i, c in enumerate(sources, start=1) if c.chunk_id == "KB-OPS-01§2"), 1)
            out.append(f"{VERIFY_TEXT} [S{idx}]")
            notes.append("Requester identity not verified – account-specific facts withheld.")
        missing = [f["label"] for f in self.tax.snapshot_fields(s.snapshot_template)
                   if f["key"] in PLACEHOLDER.findall(ref) and not snapshot.get(f["key"])]
        if missing and not must_verify:
            notes.append("Snapshot fields not provided: " + ", ".join(missing))
        # extra requests in the same message: their approved answers, cited to their pinned sections
        extra = []
        for sc in self.secondary_scenarios(cls):
            idx = next((i for i, c in enumerate(sources, start=1) if c.chunk_id == sc.kb_doc + sc.kb_section), 1)
            ref2 = self.reference.get(sc.l3, "")
            if ref2 and not PLACEHOLDER.search(ref2):
                extra.append(" ".join(f"{x} [S{idx}]" for x in SENT_SPLIT.split(ref2)))
                notes.append(f"Also answered: {sc.l3} {sc.l3_name}.")
        opener = "Thank you for your enquiry."
        body = " ".join(out) + ("\n\n" + "\n\n".join(extra) if extra else "")
        text = self._append_disclaimers(self._with_closing(f"{opener}\n\n{body}"))
        return Draft(text=text, mode="template", sources=sources,
                     latency_ms=int((time.perf_counter() - t0) * 1000), notes=notes)
