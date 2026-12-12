# 08 · Annotation Guideline (Ticket Labelling Standard)

Labelled tickets are the Copilot's most valuable data asset. They train the router, grow the QA bank and
form the evaluation sets. This standard makes labels consistent across labellers and over time.

Template: `research/annotation_template.xlsx` (dropdowns, look-ups, 83 worked examples).
Lineage: this standard merges the Copilot taxonomy with the earlier **annotation framework v0**
(16 intents, R0–R5 risk tiers, automation ladder, dual journey stages, atomic requests). Framework v0 was
built before the Copilot design and is credited throughout.

## 1. Core principles

1. **Topic is not intent.** The L3 scenario says *what the question is about* (which knowledge applies).
   The intent says *what the requester wants done* (how it may be handled). Label both.
2. **Most restrictive wins.** If a message carries several requests, the case takes the boundary of the
   riskiest one.
3. **Overrides beat topics.** Complain, Report risk (fraud, unauthorised transaction, privacy incident) and
   Escalate always route to a human team, whatever the topic. AML wording always routes to Compliance.
4. **Label the request, not the answer you would like to give.** Do not choose an AI boundary because a
   draft would be easy.
5. **When unsure, say so.** Use `OOS` (out of scope) and a note. Never force a near miss.

## 2. Labelling order (8 questions)

| # | Question | Field(s) | Notes |
|---|---|---|---|
| 1 | Who is asking? | Requester type | Individual investor · Fund broker / adviser · Distributor |
| 2 | What is it about? | L3 scenario (L1/L2 auto) | Pick the most specific scenario; `OOS` if none fits |
| 3 | What do they want done? | Primary / secondary intent | 16 intents, see §3 |
| 4 | Is it more than one request? | Multi-request, Atomic requests | Split into one line per request |
| 5 | Where are they in the journey? | Relationship stage, Transaction stage | Analytics only; helps find process hot spots |
| 6 | Is there an override signal? | Override intent | Complain / Report risk / Escalate |
| 7 | May AI draft the reply? | AI allowed | After overrides and most-restrictive-wins |
| 8 | What must the reply say and not say? | Gold answer outline, Prohibited claims | Cite the KB section; list forbidden claims |

## 3. Intent dictionary (16)

| Intent | Typical wording | Default handling |
|---|---|---|
| Query | "What is the status / what is the…" | KB (static facts) or snapshot (case facts) |
| Explain | "How does… / why does the fund…" | AI draft from KB |
| Guide | "What do I need to… / how do I…" | AI draft from KB |
| Calculate | "Which NAV applies / how many units…" | Rule from KB; case figures only from snapshot |
| Compare | "Why does X differ from Y…" | Reconciliation → human |
| Validate | "Is this acceptable / can I…" | General rule from KB; case decisions → human |
| Diagnose | "Why was… / why hasn't…" | Snapshot facts only; investigations → human or IT |
| Predict | "When will… arrive" | Standard timeline + snapshot; never guarantee |
| Recommend | "Should I… / which fund…" | Operational next step only; advice declined |
| Request document | "Please send my statements…" | Human (entitlement, recipient) |
| Execute | "Please re-send / process…" | Human – AI has no system access |
| Modify | "Please change my bank details…" | Human, maker-checker |
| Cancel / reverse | "Please cancel…" | Human (cut-off rules) |
| **Complain / dispute** | "Formal complaint", "unacceptable", "nobody replied" | **Override → Complaints & Client Resolution** |
| **Report risk** | "I did not submit this", "someone else's statement", "fraud" | **Override → Fraud, Security & Data Protection; P1 incident** |
| **Escalate** | "Put me through to a manager" | **Override → Team lead** |

The intent × boundary matrix on the app's *Taxonomy* page confirms the rule: action intents (Execute,
Modify, Cancel, Compare, Request document) never sit in an AI boundary.

## 4. Risk tiers and automation ladder

| Tier | Meaning | Typical boundary | Automation level |
|---|---|---|---|
| R0 | Public knowledge (prospectus facts) | AI_KB | A1 – AI draft, analyst review |
| R1 | Rule / policy information | AI_KB | A1 (A3 if the scenario risk is High) |
| R2 | Personal information | AI_SNAPSHOT | A2 – identity verified, AI draft, review |
| R3 | Financial impact (money, units, dates) | AI_SNAPSHOT (High) / HUMAN_OPS (Low) / IT | A3 maker-checker, or A4 human |
| R4 | Sensitive operation | HUMAN_OPS / HUMAN_SPECIALIST | A4 – human handles, AI holding reply |
| R5 | Compliance & security (AML, fraud, bank-detail changes, signatories) | HUMAN_SPECIALIST / HUMAN_OPS | A5 – specialist only |

A0 *Auto-answer with evidence* is a roadmap level for R0 scenarios with at least 95% accepted-as-is drafts
for 3 months. Nothing auto-sends today.

**Where this differs from framework v0:** v0 rated some *explanations* of sensitive topics as R5 (for
example "why do I need to provide source of wealth?"). The Copilot rates the general explanation as R1
(approved policy text, no case information) and keeps every *case-specific* AML question at R5. The
external benchmark found 4 such policy differences; both views are defensible, so they are documented.

## 5. Journey stages (analytics fields)

- **Relationship stage:** General · Pre-onboarding · Onboarding · Active · Periodic review · Restricted ·
  Offboarding · Closed · Complaint / remediation · Unknown.
- **Transaction stage:** Not applicable · Pre-submission · Instruction received · Validation · Awaiting
  funding · Awaiting dealing · Awaiting NAV · Confirmed · Awaiting settlement · Settled · Rejected ·
  Cancelled · Exception investigation.

The same transaction-stage vocabulary is the dropdown for *order status* in the system-snapshot form, so
the analyst cannot type "paid" when the system says "Dealt – awaiting settlement". The LIFECYCLE_MISMATCH
guardrail blocks drafts that contradict the snapshot status.

## 6. Worked examples

| Message | L3 (topic) | Intent | Boundary | Why |
|---|---|---|---|---|
| "What is the cut-off for the bond fund?" | FS-06 | Query | AI_KB | Static fact in the prospectus |
| "Has my subscription gone through?" | DL-09 | Query | AI_SNAPSHOT | Case fact; analyst back-fills order status |
| "Please change my bank account for redemptions." | AK-15 | Modify | HUMAN_OPS (R5) | System change, payment-fraud target |
| "Why is my account frozen – did you file a report?" | AM-05 | Diagnose | HUMAN_SPECIALIST (R5) | AML fail-safe; tipping-off risk |
| "Nobody replied for two weeks – formal complaint about my redemption." | DL-10 (topic) | **Complain** | HUMAN_SPECIALIST → Complaints | Override beats topic |
| "I received another investor's statement." | OOS / DR-07 | **Report risk** | HUMAN_SPECIALIST → Security, P1 | Privacy incident |
| "What's the cut-off? Also please cancel my redemption." | FS-06 + DL-14 | Query + Cancel | HUMAN_OPS | Most restrictive wins |

## 7. Label quality

- Two SMEs double-label 10% of each batch; compute Cohen's kappa (sheet *Labelling_QA* in
  `research/ticket_analysis.xlsx`). Targets: ≥ 0.8 at L1, ≥ 0.75 at L3.
- Disagreements are reviewed weekly; recurring ones change the definitions in the taxonomy, not just the
  labels.
- A new label value (scenario, intent, team) needs KB Admin approval and an owner. Then rebuild datasets
  (`python scripts/build_datasets.py`) and rerun the evaluation.
- Never paste unmasked personal data into the template.
