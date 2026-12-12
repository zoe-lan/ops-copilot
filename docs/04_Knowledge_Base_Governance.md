# 04 · Knowledge Base Governance

The Copilot is only as good, and only as safe, as the knowledge it is allowed to use. KB governance
was treated as an operating process with owners, not as a one-off data load.

## 1. What is in the knowledge base

| Asset | Location | Owner | Count |
|---|---|---|---|
| Operating manuals, policies, prospectus extract, communication standards, routing matrix | `data/kb/*.md` | Document owner per front matter (e.g. Dealing Team) | 11 documents, 108 sections |
| Standard Q&A samples (seed + learned) | `data/qa/qa_bank.jsonl`, `qa_bank_learned.jsonl` | KB Admin | 292 seed |
| Router training requests (labelled during research) | `data/training/labeled_requests.jsonl` | KB Admin | 405 |
| Taxonomy and reference data | `data/taxonomy/` | Ops Product Owner | 135 L3 |
| Financial sensitive-term rules | `data/guardrails/sensitive_terms.yaml` | Compliance | 8 rule families + 2 disclaimers |
| Business glossary | `data/taxonomy/glossary.yaml` | KB Admin | 25 patterns |

## 2. Document metadata (mandatory)

`doc_id · title · doc_type · domain · version · effective_date · review_due · owner · approver ·
classification`. Retrieval returns the version and effective date with every citation, so a reviewer can
see at a glance whether the source is current.

## 3. Lifecycle

```mermaid
stateDiagram-v2
  [*] --> Draft: owner edits
  Draft --> InReview: change note
  InReview --> Approved: approver sign-off
  Approved --> Published: KB Admin publishes (version +1, re-index)
  Published --> ReviewDue: review_due reached
  ReviewDue --> Draft: update needed
  ReviewDue --> Published: re-confirmed
  Published --> Retired: superseded
```

- **Review cycle:** 12 months by default; 6 months for fast-changing guides (e.g. portal support).
  Overdue documents are flagged on the KB page (KB-SVC-08 is deliberately overdue in the demo).
- **Change control:** every publish requires a change note and is logged in `data/kb/CHANGELOG.md` and the
  audit trail. In production, changes go through a Git pull request or the SharePoint approval workflow.
- **Regression:** any KB, rule, glossary or prompt change triggers `scripts/run_eval.py`. A drop in
  routing safety or citation coverage blocks release.

## 4. The feedback loop – how the KB grows

```mermaid
flowchart LR
  A[Reviewer approves reply] -->|"Propose as Q&A sample"| B[KB candidate queue]
  B --> C{KB Admin review}
  C -->|approve, edit if needed| D[QA bank + router retrained + re-index]
  C -->|reject| E[Closed with note]
  F[Rejected drafts: reason codes] --> G[Weekly improvement review]
  H[Analyst reclassifications] --> G
  G --> I[Fix KB gap / glossary / taxonomy / rule]
```

Signals reviewed weekly:
- **KB_GAP** rejections → missing or unclear knowledge → document owner action
- **WRONG_FACTS** → outdated section → version update
- **Reclassifications** → new training examples, or a taxonomy change
- **Guardrail findings by rule** → prompt or rule tuning (e.g. frequent MISSING_DISCLAIMER means the
  disclaimer is auto-appended)

This loop is how the production system grew to 280+ standard Q&A samples.

## 5. Quality standards for a standard answer

1. Answers the L3 scenario fully, in 2–6 sentences.
2. Every fact is traceable to a KB section; case facts use snapshot placeholders, never example values.
3. No prohibited language (KB-OPS-01 §5); includes required disclaimers.
4. Plain English; no internal jargon or system names.
5. Reviewed by the owning team and, for High-risk scenarios, by Compliance.

## 6. Roles (RACI)

| Activity | KB Admin | Doc owner | Compliance | Ops PO | IT |
|---|---|---|---|---|---|
| Create / update document | C | R/A | C (restricted docs) | I | – |
| Publish & re-index | R | A | I | I | – |
| Approve Q&A candidate | R/A | C | C (high risk) | I | – |
| Change guardrail rules | C | – | R/A | C | I |
| Change taxonomy / boundary | C | C | C | R/A | I |
| Run regression eval | R | – | I | A | C |
