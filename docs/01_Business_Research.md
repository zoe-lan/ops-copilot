# 01 · Business Research & Taxonomy

**Goal:** find out *what* the operations team is asked, *how often*, *by whom*, and *which questions AI
may safely answer*, before any technology choice is made.

Evidence base: `research/ticket_analysis.xlsx` (every metric is a live Excel formula) and
`data/tickets/historical_tickets.csv`. The replica uses **synthetic** tickets that reproduce the shape of
the original analysis.

---

## 1. Approach

| Step | What was done | Output | Tool |
|---|---|---|---|
| 1. Scope & data pull | Export 6 months of enquiry tickets (Jan–Jun 2025) from the case-management tool: channel, requester type, subject, body, team, timestamps, complaint flags | 6,388 baseline tickets | Excel / ITSM export |
| 2. Stakeholder interviews | Team leads of Dealing, Onboarding/KYC, Cash, Reporting, Compliance and IT service desk; shadowed 4 analysts drafting replies | Pain points, drafting time observations, "never say" list | Teams, Confluence notes |
| 3. Open coding | Read a random 300-ticket sample and tagged intents bottom-up; grouped them by affinity mapping | Draft list of ~40 intents | Excel, Miro / whiteboard |
| 4. Structure top-down | Aligned the intents to the fund servicing value chain (fund setup → onboarding → AML → dealing → pricing → settlement → distribution/reporting, plus system issues) | 8 L1 domains | Process map (BPMN) |
| 5. Build 3 levels | L1 = business domain, L2 = intent category, L3 = specific scenario that needs one standard answer or one routing rule | 8 / 32 / 135 | Excel |
| 6. MECE & label test | Two SMEs labelled the same 300 tickets independently. Disagreements were reviewed and definitions tightened | Cohen's kappa L1 0.87, L3 0.81 | Excel (sheet *Labelling_QA*) |
| 7. Label everything | Labelled all baseline tickets. These labels later trained the router | Labelled dataset | Excel / Python |
| 8. Set the boundary | Applied a 4-question decision tree to each L3 scenario and had Compliance and Ops leads sign it off | Capability-boundary matrix | Excel, Confluence |
| 9. Size the opportunity | Volume, Pareto, drafting time and complaint rate by domain and boundary | Business case | Excel / Power BI |

**Why three levels?** L1 gives management reporting and ownership. L2 groups similar intents for routing and
training. L3 is the level at which **one standard answer, one KB section, one owner and one boundary
decision** exist. Below L3 you are looking at individual cases, not reusable knowledge.

## 2. Key findings (baseline, Jan–Jun 2025)

| Finding | Figure | So what |
|---|---|---|
| Volume concentrated in a few scenarios | Top 20 of 135 scenarios = **50.1%** of tickets | High-volume scenarios get priority in the KB and pilot |
| Most demand is consultative | **70.4%** of scenarios and **81.6%** of ticket volume are AI-answerable | Large addressable share, even with strict boundaries |
| Case-status questions are a big block | `AI_SNAPSHOT` scenarios = **31.7%** of volume | No API access means a fast "snapshot back-fill" form is essential |
| Drafting time | **4.17 min** average to draft a standard reply (status questions about 5.2 min, policy questions about 3.5 min) | Baseline for the "first-draft time" KPI |
| Inconsistency | **29.9** inconsistent-reply complaints per 1,000 tickets. Highest in Fund Setup, KYC and NAV (policy-heavy domains) | Single approved source + citations target these domains |
| Requester mix | Investors 37.9% · Advisers 35.6% · Distributors 26.5% | Tone templates per requester type |
| Channels | Email 70.4% · Portal 18.1% · Phone log 11.5% | Email drafting is the main use case |

Volume by domain: Dealing 19.9% · Cash Settlement 15.3% · KYC 14.7% · Distributions/Reporting 13.7% ·
Fund Setup 11.1% · System Issues 11.1% · NAV 9.8% · AML 4.5%.

## 3. The taxonomy (8 › 32 › 135)

| L1 domain | L2 categories | L3 | AI_KB | AI_SNAPSHOT | HUMAN_OPS | HUMAN_SPECIALIST | IT_INCIDENT |
|---|---|---|---|---|---|---|---|
| FS Fund Setup & Static Data | Share class info · Dealing calendar & cut-off · Fund lifecycle · Distributor setup | 16 | 12 | 1 | 2 | 1 | 0 |
| AK Account Opening & KYC | Onboarding requirements · Tax self-certification · Application status · Account maintenance | 20 | 13 | 2 | 3 | 2 | 0 |
| AM AML / Sanctions Screening | Screening process · Case-specific status · Ongoing monitoring · Distributor reliance | 14 | 8 | 0 | 0 | 6 | 0 |
| DL Dealing – Sub / Red / Switch | Order rules · Order status · Amendments · Transfers & special dealing | 22 | 12 | 5 | 3 | 2 | 0 |
| NV NAV & Pricing | Publication · Methodology · Pricing errors · Valuations & performance | 16 | 10 | 5 | 0 | 1 | 0 |
| CS Cash Settlement & Reconciliation | Subscription monies · Redemption proceeds · Reconciliation · Commissions | 17 | 6 | 6 | 4 | 1 | 0 |
| DR Distributions & Reporting | Dividends · Statements · Tax & regulatory reports · Distributor reports | 17 | 10 | 2 | 4 | 1 | 0 |
| SI System Issues | Investor portal · E-dealing & file transfer · Data & batch · Service status | 13 | 2 | 1 | 1 | 0 | 9 |
| **Total** | **32** | **135** | **73** | **22** | **17** | **14** | **9** |

The full list (owner, risk, snapshot template, KB reference, volume band) is in
`data/taxonomy/taxonomy.csv` and on the app's *Taxonomy* page.

## 4. Capability boundary – the decision tree

Applied to each L3 scenario, **highest risk first**:

```mermaid
flowchart LR
  Q1{Compliance-sensitive,<br/>advisory or needs approval?} -->|yes| S[HUMAN_SPECIALIST]
  Q1 -->|no| Q2{System fault?}
  Q2 -->|yes| IT[IT_INCIDENT]
  Q2 -->|no| Q3{Needs an action<br/>in the fund servicing system?}
  Q3 -->|yes| OPS[HUMAN_OPS]
  Q3 -->|no| Q4{Depends on<br/>case-specific data?}
  Q4 -->|yes| SNAP[AI_SNAPSHOT]
  Q4 -->|no| KB[AI_KB]
```

| Boundary | Meaning | Examples | What the Copilot does |
|---|---|---|---|
| `AI_KB` | Policy or process question fully answered by approved knowledge | cut-off times, KYC document list, swing pricing | Drafts with citations; human reviews |
| `AI_SNAPSHOT` | Case-status question | order status, payment received, dividend rate | Analyst back-fills facts → AI drafts using only those facts |
| `HUMAN_OPS` | Requires a system action | change of bank details, cancel order, allocate payment | Routes to the team queue; drafts a holding reply only |
| `HUMAN_SPECIALIST` | Compliance, advice, approval or commercial | why an account is on hold (AML), tax residence, backdating, trailer-fee terms | Routes to the specialist; no substantive AI draft. AML holding text is neutral |
| `IT_INCIDENT` | System fault | portal login failure, SWIFT rejections, missing SFTP files | Raises a ServiceNow incident; drafts an acknowledgement with the ticket number |

**Design principles agreed with Compliance**

1. *Asymmetric risk.* Wrongly sending a human-only case to AI is far worse than the reverse. The router
   therefore routes to a human when it is uncertain.
2. *AML fail-safe.* Any AML-sensitive wording goes to Compliance regardless of the model's output
   (tipping-off is a criminal offence).
3. *No silent actions.* The Copilot never says that something "has been done".
4. *Facts from systems, not from the model.* Case facts come only from the analyst's snapshot.

## 5. A second axis: intent (from annotation framework v0)

An earlier annotation framework (v0: 15 fund servicing domains, 73 categories, 16 intents, R0–R5 risk tiers, 83 labelled
cases) contributed one key idea: **topic is not intent**. Each L3 scenario now carries a primary intent,
a risk tier and an automation level (`data/taxonomy/intents.yaml`).

| Intent group | Scenarios | Boundary pattern |
|---|---|---|
| Query (36), Explain (32), Guide (19) | 87 | Almost all AI_KB / AI_SNAPSHOT |
| Diagnose (17) | 17 | Snapshot facts (4) or human / IT (13) |
| Modify (9), Execute (5), Cancel (2), Compare (2), Request document (3) | 21 | **Never** an AI boundary |
| Validate (4), Recommend (3), Calculate (1), Predict (1), Complain (1) | 10 | Policy from KB; advice and decisions to humans |

Complain, Report risk and Escalate are also detected in each message and override the topic's boundary.
That covers complaints and security incidents without adding a ninth domain. Risk tiers: R0 42 · R1 31 ·
R2 18 · R3 16 · R4 18 · R5 10 scenarios. The v0 cases became an independent evaluation set (see
05_Evaluation_and_Metrics.md), and v0's field dictionary became the labelling standard
(08_Annotation_Guideline.md).

## 6. From research to product

| Research output | Product component |
|---|---|
| L3 taxonomy + labelled tickets | Router training data, analytics dimensions |
| Boundary matrix | Routing rules, holding-reply templates, team queues |
| L3 → KB section mapping | Pinned source S1 in retrieval (deterministic grounding) |
| "Never say" list from Compliance | `sensitive_terms.yaml` guardrail rules |
| Intent dictionary, risk tiers, journey stages (framework v0) | Intent layer, R0–R5 per scenario, snapshot status dropdowns, annotation template |
| Drafting time and complaint baselines | Success metrics in the PRD (see 05_Evaluation_and_Metrics.md) |
| Vocabulary gap (clients say "sell", manuals say "redemption") | Business glossary for query normalisation |
