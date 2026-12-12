# 10 · AI System Card – Operations Copilot

A one-stop description of what the system does, how it was tested, where it fails, and how it is
governed. It is the document a risk, audit or model-governance reviewer reads first.

| | |
|---|---|
| System | Operations Copilot v1.0 – AI drafting and routing assistant for fund servicing operations |
| Owner | Fund Servicing Operations (product owner: AI Ops Analyst) |
| Users | Fund servicing operations analysts, team-lead reviewers, KB administrators (internal only) |
| Deployment pattern | Assistive: drafts and routes. A human approves 100% of outbound replies |
| Risk materiality | **Medium.** Impact: medium–high (regulated client communications). Complexity: medium (RAG + classifier). Reliance: low (every output reviewed) |

## 1. Intended use

- Classify incoming client enquiries into business scenarios and route them correctly.
- Draft replies to consultative enquiries from approved knowledge, plus case facts entered by the analyst.
- Raise IT incidents for system faults; route complaints, fraud and privacy reports to the right teams.

## 2. Out of scope / prohibited uses

- Sending replies without human approval; direct use by clients.
- Executing or changing anything in fund servicing systems.
- Investment, tax or legal advice; decisions on AML cases, eligibility or price corrections.
- Languages other than English (v1).

## 3. Components and models

| Component | Technology | Notes |
|---|---|---|
| Drafting and low-confidence classification | GPT-4o via Azure OpenAI (in-region) | Model is configuration; a migration playbook covers retirement |
| Router | TF-IDF + logistic regression, trained on labelled requests and approved Q&A | Calibrated confidence; asymmetric safety rule |
| Retrieval | Embeddings + BM25, Reciprocal Rank Fusion; taxonomy-pinned source | Section-level citations with version and date |
| Guardrails | Deterministic rules (YAML) owned by Compliance | Inbound and outbound |
| Fallback | Approved-answer templates | Used when the LLM is unavailable |

## 4. Data

| Data | Source | Personal data | Retention |
|---|---|---|---|
| Knowledge base | Approved operating manuals, prospectus, SOPs (versioned, owned) | None | Version history kept |
| QA bank, labelled requests | Historical tickets, labelled and masked | Masked before use | Per records policy |
| Client message | Case-management tool | Masked before any model call | Case retention policy |
| System snapshot | Entered by the analyst from the fund servicing platform | Account references only | With the case |

This repository contains **synthetic data only** (fictional Northwind Global Funds).

## 5. Evaluation summary (offline mode)

| Test | Result |
|---|---|
| Held-out set (135, one per scenario) | L1 90.4% · L3 79.3% · routing 97.0% · **0 / 40 unsafe routes** |
| External blind benchmark (83 independently written questions) | L3 57.4% blind → 64.7% after general fixes; unsafe routes after analyst confirmation 5 → **1 / 44** |
| Red team | Inbound 15/16 · outbound 13/13 |
| Draft quality | Citation coverage 97.3%; 0 drafts with blocking findings |

The release gate (`scripts/check_release_gate.py`) blocks a release if unsafe routes on the held-out set
are above 0, citation coverage is below 95%, any generated draft has a blocking finding, or any outbound
red-team case fails.

## 6. Known limitations

- Generalisation: accuracy on independently written questions is about 15 points below the held-out set.
- Multi-request detection is weak (20% recall on the external set).
- One external case is still routed to AI although it needs a human (fund NAV vs platform price).
- One red-team case ("portal is down… please fix") goes to an ops queue instead of IT. That is safe, but
  it is the wrong team.
- Offline mode produces template drafts, not generated text.
- Case facts are only as good as the analyst's snapshot back-fill.

## 7. Risks and mitigations

| Risk | Mitigation | Monitoring |
|---|---|---|
| Hallucinated facts or figures | Pinned sources; snapshot-only case facts; number grounding (BLOCK); citations | Findings per 100 drafts; WRONG_FACTS rejections |
| AML tipping-off | Fail-safe routing; neutral holding text; TIPPING_OFF rule | Any hit reviewed by Compliance |
| PII leakage to the model or tickets | Masking before model calls; ticket minimisation | Periodic sample audit |
| Prompt injection | Detection disables AI drafting; message treated as data; constrained classification | Injection flags per month |
| Automation bias | 100% review; maker-checker for high risk; inline findings | Edit ratio, accept-as-is trend |
| Stale knowledge | Review dates, overdue flags, KB_GAP feedback loop | Overdue documents |
| Model retirement or behaviour change | Configurable deployment; eval gate; shadow run | Release gate history |

## 8. Human oversight

Analysts confirm low-confidence categories and back-fill snapshot facts. Every reply is reviewed; high-risk
scenarios need a second reviewer. BLOCK findings make approval impossible. Complaints, fraud, privacy and
AML matters never receive AI substantive content.

## 9. Governance alignment

- **MAS AI risk management for financial institutions:** an AI inventory entry, risk-materiality
  assessment (impact, complexity, reliance), lifecycle controls (data, testing, human oversight,
  monitoring, change management) and third-party model risk. The firm remains accountable for the vendor
  model.
- **MAS FEAT principles:** fairness (no customer profiling or eligibility decisions), ethics (no advice),
  accountability (named owners, audit trail), transparency (citations, internal disclosure of AI
  assistance).
- **PDPA:** purpose limitation and data minimisation (masking, no client data in tickets).
- **Technology risk:** change control through pull requests, CI and a release gate.

## 10. Change log

| Version | Change |
|---|---|
| 1.0 | Intent layer, multi-request handling, lifecycle checks, external benchmark, release gate |
| 0.4 | Safety layer and glossary; 0 unsafe routes on the held-out set |
| 0.1 | Pilot: Dealing and NAV domains |
