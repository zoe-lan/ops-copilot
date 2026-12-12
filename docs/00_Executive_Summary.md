# 00 · Executive Summary – Operations Copilot

**Recommendation:** keep the Copilot in production across all 8 fund servicing domains with 100% human approval. Fund
the next phase: read-only system integration for order and payment status, and a controlled
auto-answer pilot for public-knowledge questions.

## Situation

Fund servicing operations answer a high volume of enquiries from distributors, fund brokers and individual
investors. About 80% of the volume is consultative: cut-off times, KYC documents, order and payment status,
NAVs, dividends. Analysts wrote every reply from scratch.

## Complication

- **Slow:** about 4.2 minutes to draft a standard reply.
- **Inconsistent:** different analysts quoted policy differently, which generated complaints.
- **Constrained:** the AI may not connect to the fund servicing platform. There are no API reads and no automated
  actions, and client communications are regulated.

## Resolution

| Business need | Design response | Evidence |
|---|---|---|
| Know what can be automated | 8-domain, 135-scenario taxonomy; every scenario has an AI/human boundary signed off by Compliance | `docs/01_Business_Research.md` |
| Consistent, correct answers | Retrieval from approved, versioned documents; the authoritative section is always cited | `docs/04_Knowledge_Base_Governance.md` |
| Case facts without system access | Analyst copies known facts into a structured snapshot; AI may state case facts only from it | `docs/03_Solution_Architecture.md` |
| No regulatory breaches | PII masking, AML tipping-off fail-safe, sensitive-term rules, number grounding, maker-checker | `docs/10_AI_System_Card.md` |
| Problems reach the right people | Operations, specialist and IT routing; complaints and fraud reports always go to humans | `docs/08_Annotation_Guideline.md` |
| Proof that it works | KPIs agreed before launch; offline evaluation gate on every change | `docs/05_Evaluation_and_Metrics.md` |

## Outcomes (original production deployment)

| KPI | Before | After |
|---|---|---|
| First-draft production time (standard enquiry) | 4.2 min | 8 s |
| Analyst drafting effort per standard enquiry | baseline | −42% |
| Inconsistent-reply complaints per 1,000 tickets | baseline | −35% |
| Coverage | – | 8 domains, 120+ scenarios |
| Standard Q&A captured | – | 280+ |

**Value rule of thumb:** each standard enquiry saves about 1.75 analyst minutes end to end (including
review). That is roughly **290 analyst hours per 10,000 enquiries**, redeployed to exceptions and
client-facing work. Time is not the only benefit: consistency and fewer complaints matter as much in a
regulated service.

## Risks and controls

| Risk | Control | Residual |
|---|---|---|
| Wrong facts (hallucination) | Pinned sources, snapshot-only case facts, number grounding, 100% human review | Low |
| AML tipping-off | Fail-safe routing to Compliance, neutral holding text, outbound BLOCK rule | Low |
| Client data exposure | PII masked before the model; in-region Azure OpenAI; no client data in IT tickets | Low |
| Over-reliance on drafts | Mandatory review, inline findings, edit-ratio monitoring, training | Medium |
| Generalisation to new wording | External blind benchmark, low-confidence confirmation, monitoring of reclassifications | Medium |

## What it is not

It is not a chatbot facing clients. It does not execute transactions, does not give investment or tax
advice, and does not send anything without a person approving it.

## Next decisions

1. **Read-only API for order and payment status.** This removes manual snapshot back-fill, the largest
   remaining effort.
2. **A0 auto-answer pilot.** For public-knowledge scenarios with ≥95% drafts accepted as-is over 3 months,
   subject to Compliance approval.
3. **Fresh blind benchmark each release**, owned by Operations Quality.
