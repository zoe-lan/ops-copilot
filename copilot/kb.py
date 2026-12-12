"""Knowledge base loading and chunking.

Design choice: chunk by document section ("## 3. Title") rather than fixed token windows.
Operating manuals are already structured by topic, sections are short (60–200 words), and a
section-level chunk gives a clean, auditable citation such as "KB-SVC-04 §3 v4.0".
Each chunk is prefixed with its document title and heading ("contextual header") so that
retrieval sees the context the section sits in.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import yaml

from .config import ROOT

SECTION_RE = re.compile(r"^## (\d+)\. (.+)$", re.M)


@dataclass
class KBDoc:
    doc_id: str
    title: str
    doc_type: str
    domain: str
    version: str
    effective_date: str
    review_due: str
    owner: str
    approver: str
    classification: str
    body: str
    path: str

    @property
    def is_stale(self) -> bool:
        try:
            return date.fromisoformat(str(self.review_due)) < date.today()
        except ValueError:
            return False


@dataclass
class Chunk:
    chunk_id: str        # e.g. KB-SVC-04§3
    doc_id: str
    title: str
    section: str         # e.g. §3
    heading: str
    text: str            # section body (what is shown to reviewers)
    domain: str
    version: str
    effective_date: str

    @property
    def citation(self) -> str:
        return f"{self.doc_id} {self.section} – {self.heading} (v{self.version}, eff. {self.effective_date})"

    @property
    def index_text(self) -> str:
        """Text used for retrieval: contextual header + body."""
        return f"{self.title} | {self.heading}\n{self.text}"


@dataclass
class QAItem:
    qa_id: str
    l3: str
    l2: str
    l1: str
    boundary: str
    requester: str
    question: str
    answer: str
    answer_type: str
    kb_ref: str
    status: str = "approved"
    source: str = "seed"
    version: int = 1


def parse_doc(path: Path) -> KBDoc:
    raw = path.read_text(encoding="utf-8")
    _, fm, body = raw.split("---", 2)
    meta = yaml.safe_load(fm)
    return KBDoc(body=body.strip(), path=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                 **{k: str(meta[k]) for k in ("doc_id", "title", "doc_type", "domain", "version",
                                               "effective_date", "review_due", "owner", "approver",
                                               "classification")})


def chunk_doc(doc: KBDoc) -> list[Chunk]:
    chunks = []
    matches = list(SECTION_RE.finditer(doc.body))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc.body)
        text = doc.body[m.end():end].strip()
        sec = f"§{m.group(1)}"
        chunks.append(Chunk(chunk_id=f"{doc.doc_id}{sec}", doc_id=doc.doc_id, title=doc.title,
                            section=sec, heading=m.group(2).strip(), text=text, domain=doc.domain,
                            version=doc.version, effective_date=doc.effective_date))
    return chunks


def load_kb(kb_dir: Path | None = None) -> tuple[list[KBDoc], list[Chunk]]:
    kb_dir = kb_dir or ROOT / "data" / "kb"
    docs = [parse_doc(p) for p in sorted(kb_dir.glob("*.md"))]
    chunks = [c for d in docs for c in chunk_doc(d)]
    return docs, chunks


QA_FILES = ("qa_bank.jsonl", "qa_bank_learned.jsonl")


def load_qa(qa_dir: Path | None = None) -> list[QAItem]:
    qa_dir = qa_dir or ROOT / "data" / "qa"
    items = []
    for name in QA_FILES:
        p = qa_dir / name
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                items.append(QAItem(**{k: d[k] for k in QAItem.__dataclass_fields__ if k in d}))
    return [q for q in items if q.status == "approved"]


def append_learned_qa(item: QAItem, qa_dir: Path | None = None) -> None:
    qa_dir = qa_dir or ROOT / "data" / "qa"
    with (qa_dir / "qa_bank_learned.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")


def corpus_hash(chunks: list[Chunk], qa: list[QAItem]) -> str:
    h = hashlib.sha256()
    for c in chunks:
        h.update(c.index_text.encode())
    for q in qa:
        h.update(q.question.encode())
    return h.hexdigest()[:16]
