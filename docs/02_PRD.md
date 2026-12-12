# 02 · Product Requirements Document – Operations Copilot

| | |
|---|---|
| Product | Operations Copilot (internal) |
| Users | Fund servicing analysts, team leads, KB admin, Compliance, IT service desk |
| Status | v1.0 – live in 8 domains (replica) |
| Owner | AI Ops Analyst (product owner) |

## 1. Problem statement

Fund servicing operations answer high volumes of repetitive enquiries from distributors, fund brokers and individual
investors. Replies are drafted from scratch (4.2 min each on average) and quote policy inconsistently
(29.9 inconsistent-reply complaints per 1,000 tickets). Knowledge sits in long manuals and in individual
analysts' heads.

## 2. Goals and non-goals

**Goals**
- G1 Cut the time to produce a compliant first draft for standard enquiries.
- G2 Make replies consistent and traceable to approved sources.
- G3 Route non-answerable requests correctly and quickly (ops queue, specialist, IT).
- G4 Capture knowledge from reviewer edits so the KB improves continuously.

**Non-goals (v1)**
- No integration with fund servicing business systems: no API reads and no automated execution. This is an
  architecture and security constraint.
- No fully automated sending. A human approves every outbound reply.
- No investment, tax or legal advice.
- No direct client-facing chatbot.

## 3. Users and needs

| Persona | Need | Success looks like |
|---|---|---|
| Ops Analyst (maker) | Draft accurate replies fast without searching manuals | Draft in seconds, minimal edits, confidence it is compliant |
| Team Lead (checker) | Review quickly; catch risk | Sees sources, snapshot and findings in one screen |
| KB Admin | Keep knowledge current | Versioned docs, review alerts, a queue of good replies to adopt |
| Compliance | No tipping-off, advice or promises | Guardrails enforced, audit trail, rule ownership |
| IT Service Desk | Well-formed incidents | Correct category, priority and CI; no client PII copied |

## 4. Scope – functional requirements

### 4.1 Question classification (EPIC-1)
- FR-1.1 Classify each enquiry into L1 › L2 › L3 with a confidence score and the top candidates.
- FR-1.2 Show evidence: the most similar approved questions.
- FR-1.3 Apply the capability boundary of the L3 scenario. Route to a human when the probability of a
  human-only scenario is ≥ 30%.
- FR-1.4 Below 30% confidence, the analyst must confirm the category (offline), or GPT-4o adjudicates among
  the top candidates (online).
- FR-1.5 AML-sensitive wording always routes to Compliance.
- FR-1.6 The analyst can correct the classification. Corrections are logged as feedback.
- FR-1.7 Detect override intents in the message: Complain → Complaints & Client Resolution; Report risk
  (fraud, unauthorised transaction, privacy incident) → Fraud, Security & Data Protection with a P1
  incident; Escalate → Team lead. The topic L3 is kept for analytics.
- FR-1.8 Split messages that carry several requests. Classify each, show them to the analyst, and apply
  the most restrictive boundary.
- FR-1.9 Show the primary intent, R0–R5 risk tier and automation level on every case.

### 4.2 Knowledge base operations (EPIC-2)
- FR-2.1 Documents carry ID, version, effective date, review date, owner, approver and classification.
- FR-2.2 KB Admin can edit and publish a new version with a mandatory change note. The index rebuilds
  automatically.
- FR-2.3 Overdue reviews are flagged.
- FR-2.4 Reviewer-approved replies can be proposed as Q&A candidates. KB Admin approves or rejects them;
  approved items join the QA bank and retrain the router.
- FR-2.5 Guardrail rules and the business glossary are configuration files under change control.

### 4.3 AI draft → human review → send (EPIC-3)
- FR-3.1 For `AI_SNAPSHOT` scenarios, show a structured snapshot form for that scenario type (order,
  payment, account, NAV, distribution…) plus identity verification.
- FR-3.2 Generate a draft citing every factual sentence ([S#] sources, [Snapshot] facts).
- FR-3.3 Run outbound compliance checks: sensitive terms, number grounding, citations, disclaimers,
  unverified disclosure. BLOCK findings prevent approval.
- FR-3.4 High-risk scenarios need a reviewer other than the drafter (maker-checker).
- FR-3.5 Citations are stripped from the client version and kept in the audit trail.
- FR-3.6 Reject with a reason code (wrong classification, wrong facts, missing info, tone, compliance, KB gap).
- FR-3.7 Pre-fill snapshot fields from the message (order ref, fund/share class, amount, account) for the
  analyst to verify.
- FR-3.8 Status fields use the standard lifecycle vocabulary (dropdowns). A draft that contradicts the
  status (e.g. "paid" while "Dealt – awaiting settlement") is blocked.

### 4.4 IT incident routing (EPIC-4)
- FR-4.1 `IT_INCIDENT` scenarios create an incident (ServiceNow table format) with category, CI, impact,
  urgency, priority and the source case number.
- FR-4.2 The holding reply quotes the incident number and priority.
- FR-4.3 Ticket descriptions contain the PII-masked message only.

### 4.5 Insights (EPIC-5)
- FR-5.1 Dashboard: volume by domain and boundary, generation time, review outcomes, findings by rule,
  rejection reasons, tickets.
- FR-5.2 Before/after outcome analysis using the agreed metric definitions.

## 5. Non-functional requirements

| Area | Requirement |
|---|---|
| Security | SSO via Microsoft Entra ID; role-based access (analyst, reviewer, KB admin); secrets in Key Vault |
| Data protection | PII masked before any LLM call; Azure OpenAI in-region, with no training on customer data; minimal retention |
| Auditability | Every classification, draft, edit, approval, rejection and KB change is logged with user and timestamp |
| Performance | Draft generation P50 ≤ 10 s, P95 ≤ 20 s (achieved 8 s mean in production) |
| Availability | Business hours SGT 08:00–20:00; the template fallback means the analyst is never blocked if the LLM fails |
| Model governance | Prompt and model versions recorded per draft; regression eval before any prompt, model, KB or rule change |
| Accessibility | Keyboard-navigable UI; plain-English drafts for investors |

## 6. Success metrics

| KPI | Baseline | Target | Achieved (production) |
|---|---|---|---|
| First-draft production time (standard enquiries) | 4.2 min | < 15 s | **8 s** |
| Analyst drafting effort per standard enquiry | 4.2 min | −30% | **−42%** |
| Inconsistent-reply complaints per 1,000 tickets | 29.9 | −25% | **−35%** |
| Coverage | – | 8 domains | **8 domains, 120+ scenarios** |
| Standard Q&A samples in the KB | – | 200 | **280+** |
| Guardrail metrics (counter-metrics) | – | 0 unsafe routes; 0 sent replies with BLOCK findings | Monitored weekly |

Counter-metrics guard against "faster but worse": AI draft rejection rate, edit ratio, reclassification
rate, compliance findings per 100 drafts, complaint rate.

## 7. Assumptions, constraints and dependencies
- No API access to the fund servicing platform (security/architecture constraint). Hence the snapshot back-fill design.
- Azure OpenAI GPT-4o deployment approved by Technology Risk; data stays in region.
- Compliance owns the sensitive-term rules; Ops owns the KB; IT owns ticket categories and CIs.
- Model lifecycle: GPT-4o versions are being retired by providers, so the model must be swappable via
  configuration and re-certified with the eval suite.

## 8. Release plan
1. **MVP / pilot (4 weeks):** two domains with the highest volume and lowest risk (Dealing, NAV), 12
   analysts. Exit criteria: ≥ 70% drafts accepted or lightly edited; 0 compliance incidents.
2. **Wave 2:** KYC, Cash Settlement, Distributions & Reporting.
3. **Wave 3:** Fund Setup, AML (routing and holding replies only), System Issues (ticketing).
4. **Next (roadmap):** read-only API integration for order and payment status (removes manual
   back-fill), Teams/Outlook add-in, multilingual drafts (Chinese) for APAC investors.
