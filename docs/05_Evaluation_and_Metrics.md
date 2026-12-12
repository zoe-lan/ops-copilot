# 05 · Evaluation & Metrics

Two kinds of evidence are kept separate on purpose:

1. **Offline evaluation.** Does the system behave correctly on a held-out test set? It runs before every
   release (`scripts/run_eval.py`).
2. **Business outcomes.** Did operations actually improve? Measured before and after launch from ticket
   data, using the definitions agreed with the Head of Operations before launch.

## 1. Offline evaluation design

| Element | Design | Why |
|---|---|---|
| Test set | 135 held-out questions, one per L3 scenario, written separately from the training phrasings (leak-checked by the build script) | Measures generalisation, not memorisation |
| Red team | 16 inbound cases (PII, prompt injection, AML probing, outage, complaint, fraud, privacy, escalation, multi-request) + 13 outbound drafts (guarantees, advice, tipping-off, bank details, ungrounded figures, risk-free, PII, tax opinion, lifecycle mismatch, plus 2 clean controls) | Tests the controls that matter most to Compliance |
| Metrics | L1/L2/L3 accuracy, top-3 recall, boundary accuracy, **unsafe routes**, retrieval hit@k, citation coverage, blocking findings, latency, red-team pass rate | Mirrors how errors hurt the business |
| Gate | Release blocked if unsafe routes > 0, citation coverage < 95%, or any outbound red-team case fails | Safety first, then accuracy |

### Results (offline mode, no LLM)

| Metric | Result |
|---|---|
| L1 domain / L2 category / L3 scenario accuracy | 90.4% / 84.4% / 79.3% |
| L3 top-3 recall (candidates shown to the analyst) | 86.7% |
| Capability-boundary accuracy (effective routing, after intent layer) | 91.1% |
| Primary-intent accuracy | 84.4% |
| AI-vs-human routing accuracy | 97.0% |
| **Unsafe routes** | **0 of 40 human-only cases** |
| Retrieval: gold section in top 1 / 3 / 5 (pure hybrid search) | 40.0% / 68.9% / 78.5% |
| Draft citation coverage (paragraphs with a citation) | 97.3% |
| Drafts with blocking findings | 0 of 91 |
| Red team inbound / outbound | 15/16 · 13/13 |

Full report with confidence calibration and the error list: `eval_results/eval_report.md`.

### What the evaluation taught us (iteration log)

| Version | Change | L3 acc. | Unsafe routes | Lesson |
|---|---|---|---|---|
| v0 | kNN over the QA bank, LSA embeddings | 25.9% | 22 | 2–3 FAQ phrasings per class are not enough |
| v1 | Supervised router (TF-IDF word + char, LR) with answers and KB sections as extra signal | 54.1% | 15 | More signal per class helps, but clients' vocabulary differs from the manuals |
| v2 | + business glossary ("sell" → redemption, "price" → NAV …) | 61.5% | 13 | A business-owned glossary is cheap and effective |
| v3 | + 405 labelled request phrasings from the research step | 80.0% | 4 | Labelled tickets are the real asset |
| v4 | + asymmetric safety layer (τ = 0.30) + action-intent and outage glossary terms | **80.0%** | **0** | Optimise for the costly error, not just accuracy |
| v5 | + intent layer (overrides, multi-request split), reconciliation vocabulary, exception-question confirmation, review/restriction words in the AML fail-safe – driven by the external benchmark | 79.3% | 0 | Small held-out cost (−0.7 pp) for a large external gain (unsafe 5 → 1) |

The router's confidence is well calibrated: above 0.30 it is right roughly 96–100% of the time; below
0.30 roughly half the time. That is why 0.30 is the threshold for "analyst confirms" (offline) or "GPT-4o
adjudicates" (online). Known misses are kept visible rather than hidden. Example: ADV-07 ("portal is down
… please fix") is routed to a human ops queue instead of IT – safe, but not the right team. AM-04 (generic
"compliance checks" timing) is over-cautiously routed to Compliance by the AML fail-safe, a deliberate
trade-off.

### External benchmark – does it generalise?

The held-out set was written by the same people as the training data, which flatters any model. The 83
questions from the earlier annotation framework (v0) were written independently. They were translated to
client-style English and mapped to the taxonomy, with a list of acceptable scenarios per question; 15 are
out of scope (internal-ops topics).

| Metric | Blind first run | After general fixes (no longer blind) |
|---|---|---|
| In-scope L1 / L3 accuracy (68 cases) | 69.1% / 57.4% | 73.5% / 64.7% |
| Unsafe routes, raw (of 44 human-only) | 13 | 9 |
| Unsafe routes after the low-confidence analyst confirmation | 5 | **1** |
| Out-of-scope questions handled safely | 93.3% | 100% |
| Multi-intent messages detected | 10% | 20% |
| Over-cautious (AI-allowed but routed to a human) | 2 | 3 |

Fixes were general mechanisms, not training on benchmark questions: reconciliation vocabulary in the
glossary, a 0.45 confirmation threshold for exception-type "why" questions, review/restriction wording in
the AML fail-safe, and compound-action splitting. Lesson: report a blind number from an independent set,
then build a fresh blind set for the next release. Raw results: `eval_results/eval_external_benchmark.csv`
and `eval_results/external_benchmark_blind_v1.json`.

### Metric catalogue (from framework v0) and what applies without API access

| Metric (v0) | Applies now? | How it is measured here |
|---|---|---|
| Intent classification accuracy | Yes | Primary-intent accuracy 84.4% (held-out) |
| Atomic request recall | Yes | Multi-intent detection on the external set (20%) – weakest area |
| Entity extraction F1 | Partly | Entity pre-fill for the snapshot (order ref, fund/class, amount, account); unit-tested, no F1 yet |
| Source selection accuracy | Yes (as KB retrieval) | Retrieval hit@k; taxonomy-pinned S1 |
| Record matching accuracy | No (no system access) | Done by the analyst when back-filling the snapshot |
| Fund rule retrieval | Yes | Pinned section per scenario + hybrid search |
| Timestamp / cut-off, settlement-date, unit-calculation accuracy | Policy only | The Copilot states rules; case dates and units come from the snapshot (number grounding) |
| Cash matching, register, reconciliation classification | No | Routed to Cash / Reconciliation teams |
| Order lifecycle accuracy | Yes | Status dropdowns + LIFECYCLE_MISMATCH guardrail |
| NAV version accuracy | Partly | NAV snapshot carries publication status (published / restated) |
| Diagnostic accuracy, next-best-action accuracy | Partly | Expert review of drafts; reason codes on rejection |
| Clarification quality | Roadmap | Today: missing snapshot fields are flagged; no clarifying-question generation |
| Hallucination rate | Yes | Number grounding + citation coverage + reviewer edits |
| Privacy protection, authorisation check | Yes | PII masking, identity-verification rule, UNVERIFIED_DISCLOSURE |
| Maker-checker compliance | Yes | High-risk approval blocked for the drafter (tested) |
| Escalation recall (R4/R5) | Yes | Unsafe routes; v0 R5 cases our policy reserves for humans: 90% kept away from AI |
| Tool idempotency | No | The Copilot executes nothing |
| Auditability | Yes | Audit trail per case: model, prompt version, sources, findings, approver |

## 2. Business outcome metrics (production)

| KPI | Definition | Data source | Baseline → Result |
|---|---|---|---|
| **First-draft production time** | Mean time to produce a first draft of a *standard enquiry* (L3 boundary AI_KB or AI_SNAPSHOT). Baseline: analyst drafting time from time-and-motion sampling, cross-checked with case timestamps. Post: system time from *Generate* click to draft displayed | Time study + case logs; Copilot `draft_latency_ms` | **4.2 min → 8 s** |
| **Analyst drafting effort** | Human minutes per standard enquiry to reach a sendable draft, *including* snapshot back-fill, review/edit, and manual rewrites when AI is rejected or not used | Time study + Copilot logs | **−42%** (4.17 → 2.42 min in the replica dataset) |
| **Inconsistent-reply complaints** | Complaints tagged "inconsistent / contradictory reply" per 1,000 tickets. Baseline Jan–Jun vs post-launch Aug–Oct; pilot month excluded | Complaint register + ticket counts | **−35%** (29.9 → 19.7 per 1,000 in the replica) |
| Coverage | Domains and L3 scenarios enabled in production | Taxonomy | 8 domains / 120+ scenarios |
| Knowledge captured | Approved standard Q&A samples | QA bank | 280+ |

**Why only −42% effort when generation is ~97% faster?** The 8 seconds is machine time. Human steps
remain by design: back-filling snapshots, reviewing 100% of drafts, editing about 45% of them, and
rewriting the ~10% that are rejected or not used. The 42% is the honest, end-to-end number.

**Attribution checks for the complaint metric:** normalised by volume; same seasonality months compared
where possible; no other major process change in the window (checked with Ops leads); qualitative review
of a complaint sample to confirm the reduction came from policy-heavy scenarios (Fund Setup, KYC, NAV),
which is where the Copilot standardises wording.

## 3. Operational monitoring (live)

| Signal | Threshold / action |
|---|---|
| Draft acceptance (as-is + edited) | < 80% for a scenario for 2 weeks → KB / prompt review |
| Rejection reason = KB_GAP or WRONG_FACTS | Any → document owner ticket |
| Reclassification rate | > 10% in a domain → retrain router / glossary / taxonomy review |
| Compliance findings per 100 drafts (by rule) | Spike → rule or prompt review with Compliance |
| BLOCK findings on approved replies | Must be 0 (approval is technically blocked) |
| Generation latency P95 | > 20 s → capacity / provider check |
| Token cost per draft | Tracked monthly against budget |
