"""Hybrid retrieval: dense vectors (ChromaDB) + keyword BM25, fused with Reciprocal Rank Fusion.

Why hybrid: fund servicing questions mix natural language ("when will I get my money") with exact
tokens that pure semantic search handles poorly (ISINs, "MT515", "W-8BEN", "T+3").
BM25 catches exact terms, embeddings catch paraphrases, and RRF combines the two rank lists
without having to calibrate their very different score scales. This mirrors the hybrid
search used in Azure AI Search, which is the production target.

Embeddings
  online  – Azure OpenAI / OpenAI text-embedding-3-small
  offline – LSA (TF-IDF + truncated SVD) fitted on the local corpus, so the demo runs with no key
"""
from __future__ import annotations

import json
import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from .config import Settings
from .kb import Chunk, QAItem, corpus_hash
from .llm import LLMClient

STOP = set("""a an the and or of to in on for is are was were be been do does did i we you my our
your me us it this that with at by from as can could would should will what when where which who how
why please there their them they he she his her its am if so any about into than then just also not
have has had get got""".split())
TOKEN = re.compile(r"[a-z0-9]+(?:[+\-.][a-z0-9]+)*")
RRF_K = 60


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOP]


# ---------------------------------------------------------------------------------- embeddings
class Embedder:
    def __init__(self, settings: Settings, llm: LLMClient):
        self.s, self.llm = settings, llm
        self.vectorizer: TfidfVectorizer | None = None
        self.svd: TruncatedSVD | None = None
        self.path = settings.index_dir / "lsa_embedder.pkl"

    @property
    def online(self) -> bool:
        return self.llm.available

    def fit(self, corpus: list[str]) -> None:
        if self.online:
            return
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1,
                                          tokenizer=tokenize, token_pattern=None, lowercase=False)
        X = self.vectorizer.fit_transform(corpus)
        self.svd = TruncatedSVD(n_components=min(256, X.shape[0] - 1, X.shape[1] - 1),
                                random_state=7).fit(X)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(pickle.dumps((self.vectorizer, self.svd)))

    def load(self) -> bool:
        if self.online:
            return True
        if self.path.exists():
            self.vectorizer, self.svd = pickle.loads(self.path.read_bytes())
            return True
        return False

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.online:
            return self.llm.embed(texts)
        v = self.svd.transform(self.vectorizer.transform(texts)).astype(np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True).clip(min=1e-9)


# ---------------------------------------------------------------------------------- vector store
HNSW_META = {"hnsw:space": "cosine", "hnsw:construction_ef": 200, "hnsw:search_ef": 200, "hnsw:M": 32}


class VectorStore:
    """ChromaDB persistent collection, with a NumPy fallback if chromadb is unavailable.

    search_ef is raised well above the candidate count so that, at this corpus size, the
    approximate HNSW search returns exact and reproducible neighbours.
    """

    def __init__(self, path: Path, name: str):
        self.path, self.name = path, name
        self._col = None
        self._ids: list[str] = []
        self._vecs = np.zeros((0, 1), dtype=np.float32)
        try:
            import chromadb
            self._client = chromadb.PersistentClient(path=str(path / "chroma"))
            self.backend = "chromadb"
        except Exception:  # pragma: no cover - fallback path
            self._client = None
            self.backend = "numpy"

    def reset(self) -> None:
        if self._client:
            try:
                self._client.delete_collection(self.name)
            except Exception:
                pass
            self._col = self._client.create_collection(self.name, metadata=HNSW_META,
                                                       embedding_function=None)
        else:
            self._ids, self._vecs = [], np.zeros((0, 1), dtype=np.float32)

    def open(self) -> None:
        if self._client:
            self._col = self._client.get_or_create_collection(
                self.name, metadata=HNSW_META, embedding_function=None)
        else:
            f = self.path / f"{self.name}.npz"
            if f.exists():
                d = np.load(f, allow_pickle=True)
                self._ids, self._vecs = list(d["ids"]), d["vecs"]

    def add(self, ids: list[str], vecs: np.ndarray, metas: list[dict]) -> None:
        if self._client:
            for i in range(0, len(ids), 500):
                self._col.add(ids=ids[i:i + 500], embeddings=vecs[i:i + 500].tolist(),
                              metadatas=metas[i:i + 500])
        else:
            self._ids, self._vecs = list(ids), vecs
            np.savez(self.path / f"{self.name}.npz", ids=np.array(ids, dtype=object), vecs=vecs)

    def count(self) -> int:
        return self._col.count() if self._client else len(self._ids)

    def query(self, vec: np.ndarray, k: int) -> list[tuple[str, float]]:
        if self._client:
            r = self._col.query(query_embeddings=[vec.tolist()], n_results=min(k, self.count()))
            return [(i, 1.0 - d) for i, d in zip(r["ids"][0], r["distances"][0])]
        sims = self._vecs @ vec
        top = np.argsort(-sims)[:k]
        return [(self._ids[i], float(sims[i])) for i in top]


# ---------------------------------------------------------------------------------- hybrid index
@dataclass
class Hit:
    item: object          # Chunk or QAItem
    score: float          # fused score
    dense_sim: float
    dense_rank: int | None
    bm25_rank: int | None
    pinned: bool = False


class HybridIndex:
    def __init__(self, store: VectorStore, embedder: Embedder, items: list, texts: list[str],
                 ids: list[str]):
        self.store, self.embedder = store, embedder
        self.items = dict(zip(ids, items))
        self.ids = ids
        self.bm25 = BM25Okapi([tokenize(t) for t in texts])

    def search(self, query: str, k: int = 5, n_candidates: int = 25,
               boost: dict[str, float] | None = None, qvec: np.ndarray | None = None) -> list[Hit]:
        qvec = self.embedder.encode([query])[0] if qvec is None else qvec
        dense = self.store.query(qvec, n_candidates)
        dense_rank = {i: r for r, (i, _) in enumerate(dense, start=1)}
        dense_sim = dict(dense)
        bm = self.bm25.get_scores(tokenize(query))
        order = np.argsort(-bm)[:n_candidates]
        bm_rank = {self.ids[j]: r for r, j in enumerate(order, start=1) if bm[j] > 0}
        fused = {}
        for i in sorted(set(dense_rank) | set(bm_rank)):
            s = 0.0
            if i in dense_rank:
                s += 1.0 / (RRF_K + dense_rank[i])
            if i in bm_rank:
                s += 1.0 / (RRF_K + bm_rank[i])
            if boost:
                s *= boost.get(i, 1.0)
            fused[i] = s
        # deterministic tie-break (RRF produces exact ties): fused score, then dense rank, then id
        top = sorted(fused, key=lambda i: (-fused[i], dense_rank.get(i, 10**6), i))[:k]
        return [Hit(self.items[i], fused[i], float(dense_sim.get(i, 0.0)), dense_rank.get(i),
                    bm_rank.get(i)) for i in top]


class IndexManager:
    """Builds (or re-opens) the KB-chunk index and the QA-question index."""

    def __init__(self, settings: Settings, llm: LLMClient):
        self.s = settings
        self.embedder = Embedder(settings, llm)
        self.s.index_dir.mkdir(parents=True, exist_ok=True)
        self.manifest = self.s.index_dir / f"manifest_{settings.backend_tag}.json"

    def build_or_load(self, chunks: list[Chunk], qa: list[QAItem], force: bool = False):
        h = corpus_hash(chunks, qa)
        kb_store = VectorStore(self.s.index_dir, f"kb_chunks_{self.s.backend_tag}")
        qa_store = VectorStore(self.s.index_dir, f"qa_questions_{self.s.backend_tag}")
        current = json.loads(self.manifest.read_text()) if self.manifest.exists() else {}
        fresh = (not force and current.get("hash") == h and self.embedder.load())
        if fresh:
            kb_store.open()
            qa_store.open()
            fresh = kb_store.count() == len(chunks) and qa_store.count() == len(qa)
        if not fresh:
            self.embedder.fit([c.index_text for c in chunks] + [q.question for q in qa])
            kb_store.reset()
            qa_store.reset()
            kb_store.add([c.chunk_id for c in chunks], self.embedder.encode([c.index_text for c in chunks]),
                         [{"doc_id": c.doc_id, "section": c.section, "domain": c.domain} for c in chunks])
            qa_store.add([q.qa_id for q in qa], self.embedder.encode([q.question for q in qa]),
                         [{"l3": q.l3, "l1": q.l1} for q in qa])
            self.manifest.write_text(json.dumps({"hash": h, "chunks": len(chunks), "qa": len(qa),
                                                 "backend": self.s.backend_tag,
                                                 "store": kb_store.backend}))
        kb_index = HybridIndex(kb_store, self.embedder, chunks, [c.index_text for c in chunks],
                               [c.chunk_id for c in chunks])
        qa_index = HybridIndex(qa_store, self.embedder, qa, [q.question for q in qa],
                               [q.qa_id for q in qa])
        return kb_index, qa_index, (not fresh)
