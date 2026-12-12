# 03 · Solution Architecture

## 1. Context and constraints

- The fund servicing platform (system of record) **cannot be called** by the Copilot: no APIs, no real-time queries,
  no automated actions. The Copilot is a drafting and routing assistant beside the existing case flow.
- Client messages contain personal data, so data minimisation and in-region processing are mandatory.
- Every outbound reply is approved by a human, and every step is auditable.

## 2. Logical architecture

```mermaid
flowchart TB
  subgraph Channels
    E[Email / portal message<br/>in case-management tool]
  end
  subgraph Copilot["Operations Copilot (App Service, Entra ID SSO)"]
    UI[Workbench · Review Queue · KB Admin · Insights]
    G1[Inbound guardrails<br/>PII masking · injection · AML]
    R[Router + intent layer<br/>TF-IDF + LR · safety layer · overrides ·<br/>multi-request · GPT-4o adjudication]
    RET[Retriever<br/>vector + BM25 → RRF, taxonomy-pinned S1]
    D[Drafter<br/>GPT-4o · prompt v1.4 · citations]
    G2[Outbound guardrails<br/>rules · grounding · disclaimers]
    WF[Workflow & audit<br/>maker-checker · feedback]
  end
  subgraph Azure["Azure (Southeast Asia)"]
    AOAI[Azure OpenAI<br/>GPT-4o + text-embedding-3-small]
    AIS[Azure AI Search<br/>hybrid index]
    SQL[(Azure SQL<br/>cases · audit · feedback)]
    KV[Key Vault]
    AI[Application Insights]
  end
  subgraph Enterprise
    SP[SharePoint / Confluence<br/>source documents]
    SN[ServiceNow<br/>incidents]
    FSP[(Fund servicing platform<br/>read by analyst only)]
  end
  E --> UI --> G1 --> R --> RET --> D --> G2 --> WF --> UI
  FSP -. analyst copies facts .-> UI
  RET <--> AIS
  D <--> AOAI
  R <--> AOAI
  SP -->|approved docs, nightly ingest| AIS
  WF --> SQL
  R -->|IT_INCIDENT| SN
  Copilot --> AI
  Copilot --> KV
```

## 3. Request sequence (status question with snapshot)

```mermaid
sequenceDiagram
  actor A as Analyst
  participant C as Copilot
  participant L as GPT-4o (Azure OpenAI)
  participant S as AI Search
  actor R as Reviewer
  A->>C: Paste client email
  C->>C: Mask PII, check injection / AML
  C->>C: Router → DL-09 Subscription order status (AI_SNAPSHOT), conf 0.32
  A->>C: Back-fill snapshot from fund servicing platform + identity verified
  C->>S: Hybrid search (glossary-expanded query)
  S-->>C: KB sections (S1 pinned = KB-SVC-04 §8)
  C->>L: System prompt + sources + snapshot + reference answer
  L-->>C: Draft with [S#]/[Snapshot] citations (≈8 s)
  C->>C: Outbound checks (terms, numbers, citations, disclaimers)
  A->>R: Submit (high-risk → second reviewer)
  R->>C: Edit / approve → client version without citations
  C->>C: Log audit, feedback, optional KB candidate
```

## 4. Key design decisions

| # | Decision | Alternatives considered | Why |
|---|---|---|---|
| D1 | **RAG** over approved documents, not fine-tuning | Fine-tune GPT-4o on past replies | Policies change often; RAG updates instantly, gives citations, and avoids learning from inconsistent past replies |
| D2 | **Snapshot back-fill** form for case facts | API integration; free-text paste | APIs were out of scope. Structured fields make grounding checkable and keep the analyst accountable for facts |
| D3 | **Section-level chunking** with contextual headers | Fixed 512-token windows | Manuals are already topic-structured; one section = one clean citation ("KB-SVC-04 §8 v4.0") |
| D4 | **Hybrid retrieval (vector + BM25, RRF)** | Vector only | Exact tokens (ISIN, MT515, W-8BEN, T+3) need keyword match; RRF needs no score calibration; same approach as Azure AI Search hybrid |
| D5 | **Taxonomy-pinned source S1** | Retrieval only | Deterministic: the authoritative section is always present when classification is right (pure retrieval hit@5 was 78%) |
| D6 | **Supervised router + LLM adjudication** | LLM-only classification | The router is fast, free and calibrated; GPT-4o only handles the uncertain third. Cheaper, explainable, works offline |
| D7 | **Asymmetric safety layer + AML fail-safe** | Pure accuracy optimisation | Misrouting a human-only case is the costliest error. Result: 0 unsafe routes on the eval set |
| D8 | **Deterministic guardrails outside the LLM** | Rely on the system prompt only | Prompts can be ignored or injected; rules are testable, versioned and owned by Compliance |
| D9 | **Human approval for 100% of replies; maker-checker for high-risk** | Auto-send low-risk replies | Regulated client communications; trust built gradually. Auto-send is a future option per scenario |
| D10 | **Template fallback** when the LLM is unavailable | Fail hard | Analysts are never blocked; the demo also runs without a key |
| D11 | **Model and prompt versions recorded per draft** | – | Traceability; supports model migration (GPT-4o retirement) with regression eval |
| D12 | **Intent as a second axis with overrides** | A ninth "complaints & security" domain | Complaints and fraud reports occur in every domain. Treating them as intents keeps the topic for analytics and the routing fail-safe |
| D13 | **Most-restrictive-wins for multi-request messages** | Classify the whole message once | A safe question bundled with a cancellation must not be AI-answered |
| D14 | **Standard lifecycle vocabulary in the snapshot** | Free-text status | Prevents "Confirmed" being written as "paid"; makes the LIFECYCLE_MISMATCH check possible |
| D15 | **Outlook web add-in (`ReadItem`) before any mailbox API** ([ADR-008](adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md)) | Microsoft Graph on the shared mailbox; EWS | Removes copy and paste with the same data flow as the MVP; carries message and thread IDs for linking; people still send |

## 5. Production vs demo mapping

| Concern | Production target | This replica |
|---|---|---|
| LLM | Azure OpenAI GPT-4o (in-region, no data used for training) | OpenAI / Azure OpenAI via the same SDK, or offline templates |
| Embeddings | Azure OpenAI text-embedding-3-small | Same online; LSA (TF-IDF + SVD) offline |
| Vector + keyword search | Azure AI Search hybrid (RRF) | ChromaDB + rank-bm25 + RRF |
| Document source | SharePoint / Confluence with approval workflow | Markdown files with front-matter metadata in Git |
| App hosting & auth | Azure App Service / AKS, Entra ID SSO, RBAC | Streamlit, demo role switcher |
| Analyst surface in Outlook | Outlook web add-in, centrally deployed via the Microsoft 365 admin center | Add-in prototype on `https://localhost:3000` (FastAPI + Office.js), sideloaded for testing |
| Data store & audit | Azure SQL / PostgreSQL, immutable audit log | SQLite (same schema) |
| Ticketing | ServiceNow Table API (or Jira Service Management) | ServiceNow-format JSON stored locally |
| Secrets | Azure Key Vault | `.env` (git-ignored) |
| Monitoring | Application Insights + LLM tracing (e.g. Langfuse) | Latency, tokens and findings logged per case |
| PII detection | Microsoft Presidio / Azure AI Language PII | Regex patterns in YAML |

## 6. Security, privacy and AI governance

- **Data minimisation:** NRIC/FIN, account numbers, bank accounts, cards, emails and phones are masked before
  any model call. Tickets reference the case number instead of client data (PDPA purpose limitation).
- **Prompt-injection defence:** the client message is treated as data; known injection patterns disable AI
  drafting; the classifier is constrained to the candidate list.
- **Tipping-off control:** an AML fail-safe in routing plus a TIPPING_OFF rule on outbound drafts.
- **Human oversight:** 100% human approval, maker-checker on high-risk scenarios, BLOCK findings stop approval.
- **Accountability and traceability:** audit trail per case (classification, sources, model, prompt version,
  findings, edits, approver).
- **Lifecycle controls:** offline regression eval (`scripts/run_eval.py`) before every change to prompt,
  model, KB, rules or glossary; red-team cases included.
- **Regulatory alignment (Singapore):** designed around MAS FEAT principles and the MAS *Guidelines on AI
  Risk Management for Financial Institutions* (consulted Nov 2025, issued Oct 2026). Specifically: an AI
  inventory entry, a risk materiality assessment (impact, complexity, reliance), human oversight, testing
  and monitoring, and third-party (LLM provider) risk management. The firm remains accountable for AI it
  sources from third parties. Also designed around the MAS Technology Risk Management Guidelines and PDPA.

## 7. Model lifecycle

GPT-4o snapshots are being retired by providers (Azure lists retirement dates for GPT-4o versions, and
OpenAI has announced the API shutdown of GPT-4o for 14 Jan 2027). Migration playbook:
1. Deploy the candidate model in a non-production deployment.
2. Run `scripts/run_eval.py` and compare classification, routing safety, citation coverage, findings and
   latency against the current baseline.
3. Shadow-run on live traffic (drafts generated, not shown) for one week; compare reviewer edit ratio.
4. Change Advisory Board approval → switch the deployment name in configuration → monitor.
