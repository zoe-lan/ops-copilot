# ADR-001: Retrieval-augmented generation instead of fine-tuning

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Fund servicing policies change several times a year, and every client reply must be traceable to an approved source. Past replies were inconsistent: that was the problem being solved.

## Decision
Use retrieval-augmented generation (RAG) over versioned, owned documents. Do not fine-tune on historical replies.

## Consequences
Knowledge updates take effect when a document is republished; every sentence can be cited; no training pipeline. Answer quality depends on knowledge quality, which requires KB governance (owners, review dates).

## Alternatives considered
Fine-tuning GPT-4o on past replies (would learn the inconsistencies, no citations, retraining for every policy change); prompt-only with pasted manuals (context limits, no versioning).
