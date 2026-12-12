# 07 · Tooling Guide

The tools a product manager or IT consultant would actually use on this kind of project in a Singapore
financial-services firm, with what they are for and what this replica uses instead where the enterprise
tool is not available to an individual.

## 1. Delivery & collaboration

| Tool | Used for in this project | Notes / personal alternative |
|---|---|---|
| **Jira Software** | Epics, user stories, sprint board, defects. `pm/jira_backlog.csv` imports directly (*Jira → Settings → System → External system import → CSV*) | Free plan for up to 10 users |
| **Confluence** | PRD, decision log, meeting notes, KB governance pages. The `docs/*.md` files paste in cleanly | Free plan; Notion as alternative |
| **Microsoft Teams / Outlook** | Stakeholder interviews, UAT war room. Outlook / Teams add-in is the production surface on the roadmap | – |
| **Miro / FigJam / Whiteboard** | Affinity mapping during open coding; journey and process maps | Free tiers |
| **draw.io (diagrams.net) / Visio / Lucidchart** | Architecture and BPMN process diagrams. In this repo diagrams are written in **Mermaid** so they render on GitHub and live with the code | draw.io is free |
| **Figma** | UI mock-ups before build | Free tier |

## 2. Analysis

| Tool | Used for | Notes |
|---|---|---|
| **Excel** | Ticket analysis, Pareto, boundary sizing, labelling QA (Cohen's kappa), before/after metrics. `research/ticket_analysis.xlsx` uses live formulas only (COUNTIFS, AVERAGEIFS, SUMPRODUCT), so every number can be audited | The universal language of Ops stakeholders |
| **Power BI** | Production KPI dashboard on top of the case database | Power BI Desktop is free (Windows); the replica uses Streamlit charts |
| **Python (pandas, scikit-learn)** | Data generation, router training, evaluation | Jupyter / VS Code |
| **SQL** | Case and audit queries | SQLite here; Azure SQL in production |

## 3. AI & data platform

| Tool | Role | Why this choice |
|---|---|---|
| **Azure OpenAI Service (GPT-4o, text-embedding-3-small)** | Drafting, low-confidence classification, embeddings | Enterprise default in Singapore FS: Microsoft enterprise agreement, in-region deployment, customer data not used for training, Entra ID and private networking. For an individual, the **OpenAI API** uses the same SDK |
| **Azure AI Search** | Production hybrid (vector + keyword) index with RRF and security trimming | Managed; same hybrid approach as the replica |
| **ChromaDB + rank-bm25** | Local vector store and BM25 in the replica | Free, embedded, no server |
| **OpenAI Python SDK** | One client for Azure OpenAI and OpenAI | Switching provider = configuration only |
| **LangChain / LlamaIndex** | Not used | Deliberately avoided for transparency and auditability; the engine is ~1,700 readable, documented lines. Worth considering when adding agents, many connectors or complex orchestration |
| **Microsoft Presidio / Azure AI Language PII** | Production-grade PII detection | The replica uses YAML regex patterns |
| **Langfuse / Application Insights** | LLM tracing, latency, token cost, prompt versions | Langfuse is open-source |
| **Ragas / Azure AI Foundry evaluation** | Additional RAG metrics (faithfulness, answer relevance) when an LLM judge is available | The replica's harness is deterministic and runs offline |

## 4. Enterprise integration & operations

| Tool | Role |
|---|---|
| **ServiceNow** (or Jira Service Management) | IT incidents via the Table API (`POST /api/now/table/incident`); ITIL impact × urgency priority |
| **Microsoft Entra ID** | SSO and role-based access (analyst, reviewer, KB admin) |
| **Azure Key Vault** | API keys and connection strings |
| **SharePoint / Confluence** | Source of approved documents, with an approval workflow before ingest |
| **GitHub / Azure DevOps** | Version control, pull requests for prompts, rules and glossary, CI running `pytest` and the eval gate |
| **Azure App Service / AKS** | Hosting |

## 5. This replica's stack

Python 3.10+ · Streamlit · OpenAI SDK · ChromaDB · rank-bm25 · scikit-learn · pandas · SQLite · PyYAML ·
openpyxl · pytest. Everything installs with `pip install -r requirements.txt` and runs without an API key.
