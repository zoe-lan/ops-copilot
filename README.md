# Operations Copilot

**A governed GenAI copilot for fund operations. AI drafts the reply; people decide.**

![Operations Copilot walkthrough](docs/img/demo.gif)

Operations Copilot helps fund operation analysts answer enquiries from distributors, fund brokers and
individual investors. For every incoming message it decides what the client is asking and whether AI may
answer at all, drafts a reply grounded in approved policy with citations, checks the draft against
compliance rules, and hands it to a person for approval. Requests that need a system action, a specialist
or an IT fix are routed to the right team instead.

This repository is a working replica of an internal copilot I designed and delivered as an **AI Ops
Analyst** at a financial technology firm. For a 5-minute business view, read the
[Executive Summary](docs/00_Executive_Summary.md).

![Challenge, constraint, approach and production outcomes](docs/img/at_a_glance.png)

## The business problem

A fund operations team keeps the register of fund investors and processes their subscriptions,
redemptions, switches and distributions. Around that work sits a steady stream of questions: *Has my
purchase gone through? What is the dealing cut-off? Why haven't my redemption proceeds arrived? Which
documents do you need for my account?* Most arrive by email, from three audiences with different needs:
investors (38%), advisers (36%) and distributors (27%).

Before the copilot, analysts wrote every reply from scratch. A standard reply took about **4.2 minutes**,
and different analysts quoted the same policy in different ways, which led to complaints about
inconsistent answers. The replies are also regulated: an analyst must never give investment or tax
advice, must never hint that an account is under AML review (tipping-off), and must verify identity
before disclosing account details.

Two constraints shaped the solution. **The AI could not connect to the fund ops platform**: no live queries
and no automated actions. And **every reply had to be approved by a checker**, with a full audit trail.

## What the copilot does

- **Understands the request.** A supervised router maps each message to one of 135 business scenarios
  (8 domains › 32 categories › 135 scenarios) and to an intent, such as *query*, *modify*, *complain* or
  *report risk*. Complaints, fraud reports and requests for a human override the topic and go straight
  to the responsible team. A message with several requests is split, and the most restrictive request
  decides the routing.
- **Decides whether AI may answer.** Every scenario carries a signed-off capability boundary. Knowledge
  questions and case-status questions can be AI-drafted; system operations, specialist topics (AML, tax,
  complaints) and IT faults are routed to people with a standard holding reply.
- **Works without system access.** For status questions, the analyst copies the known facts (order
  status, dates, amounts) from the fund ops platform into a short form. The form is pre-filled from the email
  where possible and uses the platform's standard status values, and the draft may state case facts
  only from it.
- **Drafts from approved knowledge.** Hybrid search (vector and keyword) retrieves sections of versioned
  policy manuals, the prospectus and SOPs. The taxonomy always pins the authoritative section as source
  S1, and every paragraph of the draft carries a citation.
- **Checks every draft before review.** Deterministic rules, owned by Compliance, block guarantees,
  investment or tax advice, tipping-off, bank details in free text, ungrounded numbers, missing
  citations and status claims that contradict the system facts. Personal data is masked before any
  model call, and prompt-injection attempts disable AI drafting.
- **Keeps people in control.** An analyst approves every reply; high-risk replies need a second
  reviewer (maker-checker). System faults raise a ServiceNow-format incident with ITIL priority.
- **Learns from use.** Edits and rejection reasons are recorded. Approved replies become candidate Q&A
  for the knowledge base after the KB admin signs them off, and dashboards track drafting time,
  acceptance rate and compliance findings.

## How a request flows

![Request workflow](docs/img/workflow.png)

**Example.** An investor writes: *"I placed a purchase of the Multi-Asset Income Fund on Tuesday. Has it
gone through yet? My account is NWA-0048213."* The account number is masked before any model call. The
router classifies the email as **DL-09 Subscription order status**, a scenario that needs system facts, so
the analyst confirms identity and enters the order status *Dealt – awaiting settlement*, the units and the
settlement date. The copilot drafts a reply citing the order-status section of the dealing manual, the
compliance check passes, and the analyst approves it. Had the investor written *"I want to make a formal
complaint"*, the same pipeline would have routed the email to the Complaints team, drafted only a holding
reply, and required a second reviewer.

## Research behind the scope

![Scenarios by domain and capability boundary](docs/img/scope.png)

The scope came from the ticket data, not from the technology. Six months of enquiries were coded bottom-up
into intents, structured along the fund operations value chain, and refined until two subject-matter experts labelling
the same 300 tickets agreed (Cohen's kappa 0.87 at domain level, 0.81 at scenario level). Each scenario
then went through a four-question decision tree, signed off by Compliance and Operations, to set its
capability boundary. The result: **95 of 135 scenarios, about 82% of ticket volume, can be AI-drafted**,
and the top 20 scenarios carry half of all tickets, which set the order of the knowledge-base work. The
method and figures are in [Business Research](docs/01_Business_Research.md) and the
[ticket analysis workbook](research/ticket_analysis.xlsx), reproduced on a synthetic ticket sample.

## In the analyst's inbox: Outlook add-in

![Outlook add-in prototype](docs/img/addin.png)

Enquiries arrive in Outlook, so the next step after the web workbench is an Outlook add-in. The analyst
opens an email and selects **Ops Copilot**: the task pane reads only that message, runs the same
classification, drafting and checks, and opens Outlook's reply window with the approved text. The analyst
sends it. The add-in needs only the *read item* permission, never reads other mail and cannot send.
Each case stores the email's message ID, so reopening the email never creates a duplicate case, and its
thread ID, so follow-up emails link to the earlier case. The options considered, from copy and paste to
Microsoft Graph on the shared mailbox, are compared in
[ADR-008](docs/adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md). The prototype runs
locally with a personal Outlook.com account and synthetic emails: [try it](outlook-addin/README.md).

## Architecture

![Architecture and production equivalents](docs/img/architecture.png)

The design keeps the language model in a narrow role and puts the controls around it:

- **Retrieval-augmented generation, not fine-tuning.** Policies change often; retrieval updates the
  moment a document is approved, provides citations, and avoids learning from inconsistent past replies.
- **Hybrid retrieval with rank fusion.** Exact tokens such as ISINs, SWIFT message types and form
  names need keyword search, and paraphrased questions need vector search. Reciprocal Rank Fusion
  combines both without score calibration, the same approach as Azure AI Search hybrid queries.
- **A supervised router with an asymmetric safety rule.** A fast, explainable classifier handles most
  requests; GPT-4o adjudicates only low-confidence cases. Any request with a 30% or higher probability of
  being human-only is treated as human-only, because sending such a request to AI is the costliest error.
- **Guardrails outside the model.** Compliance rules live in versioned YAML files with tests, so they
  cannot be talked around by a prompt and can be changed without code.
- **Runs offline.** Without an API key the app uses local embeddings, the router and approved-answer
  templates, so every workflow, check and dashboard can be demonstrated anywhere.

Each of these choices, with the alternatives rejected, is recorded in the
[architecture decision records](docs/adr/README.md) and the [Solution Architecture](docs/03_Solution_Architecture.md).

## Technology

| Area | Tools | Used for |
|---|---|---|
| Generative AI | GPT-4o through Azure OpenAI or the OpenAI SDK; `text-embedding-3-small` | Drafting replies, adjudicating low-confidence classifications, embeddings |
| Retrieval | ChromaDB (HNSW, cosine), rank-bm25, Reciprocal Rank Fusion; TF-IDF + SVD embeddings offline | Hybrid search over versioned knowledge documents |
| Classification | scikit-learn (TF-IDF and logistic regression), business glossary, intent rules | Scenario, intent and boundary routing |
| Guardrails and governance | YAML rule packs, regex PII masking, prompt-injection detection, maker-checker workflow, append-only audit trail; AI system card mapped to the MAS Guidelines on AI Risk Management, FEAT principles and PDPA | Compliance checks and AI risk documentation |
| Application | Python 3.10+, Streamlit (analyst workbench), FastAPI and Uvicorn (add-in API), Pydantic, SQLite | User interface, service layer, case store |
| Microsoft 365 integration | Outlook web add-in (Office.js, XML manifest, read-item permission), Microsoft's `office-addin-dev-certs`; Microsoft Graph and Exchange RBAC for Applications as the next phase | Working from the analyst's inbox |
| IT service management | ServiceNow incident format with ITIL impact × urgency priority | Automatic IT tickets for system faults |
| Quality and delivery | pytest (32 tests), evaluation harness (held-out set, external blind benchmark, red team), release gate, GitHub Actions CI | Regression control on every push |
| Business analysis and product | Excel workbooks with live formulas (ticket analysis, labelling template, evaluation sets), Jira-importable backlog (9 epics, 40 stories), Mermaid diagrams, Markdown documentation | Research, requirements, planning and stakeholder material |
| Production target | Azure OpenAI (in-region), Azure AI Search, Azure App Service, Microsoft Entra ID, Key Vault, Application Insights, Azure SQL, ServiceNow API, Microsoft 365 admin center | Mapping from this replica to an enterprise deployment |

## Evaluation and results

![Held-out evaluation results](docs/img/results.png)

**Production outcomes** were measured on live tickets in the original deployment: first drafts in 8
seconds instead of 4.2 minutes, 42% less analyst drafting effort per standard enquiry (people still review
every draft), and 35% fewer inconsistent-reply complaints per 1,000 tickets. The same before-and-after
method is reproduced on synthetic data in the *Insights* page and the
[ticket analysis workbook](research/ticket_analysis.xlsx).

**This replica** is evaluated offline on every push. On a held-out set of 135 questions, no human-only
request was routed to AI (0 of 40), routing between AI and people was 97.0% correct and 97.3% of draft
paragraphs carried citations. On an external benchmark of 83 questions written independently, scenario
accuracy was 57.4% on the first blind run; after analyst confirmation of low-confidence cases, unsafe routes
fell from 9 to 1 of 44. The gap between the two sets is distribution shift, which is why uncertain cases
go to GPT-4o or the analyst and why every reply keeps human review. Known misses are listed in the
[evaluation report](eval_results/eval_report.md), not hidden.

## More screens

**One message, two requests.** Each request is classified on its own, and the most restrictive boundary applies.

![Multi-request handling](docs/img/multi_request.png)

**Review queue.** Every reply is approved by a person; high-risk drafts need a second reviewer.

![Review queue](docs/img/review_queue.png)

## Run it

```bash
git clone https://github.com/zoe-lan/ops-copilot.git && cd ops-copilot
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py                          # http://localhost:8501
```

The app runs offline with no API key. For GPT-4o drafting, copy `.env.example` to `.env` and add an Azure
OpenAI or OpenAI key. Open *Insights → Load 36 demo cases* to fill the queues and dashboards. To try the
Outlook add-in, follow [outlook-addin/README.md](outlook-addin/README.md).

<details>
<summary>Tests, evaluation and data builds</summary>

```bash
pytest -q                               # 32 tests: guardrails, routing, intents, workflow, add-in API, LLM path (mocked)
python scripts/run_eval.py              # held-out set, external benchmark, red team → eval_results/
python scripts/check_release_gate.py    # release criteria, also enforced in CI
python scripts/build_datasets.py        # rebuild taxonomy, QA bank and eval set from data/source
```

OpenAI has announced the API shutdown of GPT-4o for 14 Jan 2027. After that date, set `OPENAI_CHAT_MODEL`
to a current model or to your Azure deployment name.
</details>

## Documentation

| # | Document | # | Document |
|---|---|---|---|
| 00 | [Executive Summary](docs/00_Executive_Summary.md) | 06 | [Delivery Plan, RACI, Risks and UAT](docs/06_Delivery_Plan.md) |
| 01 | [Business Research and Taxonomy](docs/01_Business_Research.md) | 07 | [Tooling Guide](docs/07_Tooling_Guide.md) |
| 02 | [Product Requirements (PRD)](docs/02_PRD.md) | 08 | [Annotation Guideline](docs/08_Annotation_Guideline.md) |
| 03 | [Solution Architecture](docs/03_Solution_Architecture.md) · [ADRs](docs/adr/README.md) | 09 | [Build and Run Guide](docs/09_Reproduction_Guide.md) |
| 04 | [Knowledge Base Governance](docs/04_Knowledge_Base_Governance.md) | 10 | [AI System Card](docs/10_AI_System_Card.md) |
| 05 | [Evaluation and Metrics](docs/05_Evaluation_and_Metrics.md) | | [Changelog](CHANGELOG.md) |

<details>
<summary>Repository map</summary>

| Path | Contents |
|---|---|
| `copilot/` | Engine: orchestration, classifier, intents, retrieval, drafting, guardrails, tickets, store |
| `app/`, `streamlit_app.py` | UI: Workbench, Review Queue, IT Tickets, Knowledge Base, Insights, Taxonomy |
| `outlook-addin/`, `api/` | Outlook add-in (manifest, task pane, sample emails) and its FastAPI backend |
| `data/` | Source scenarios, taxonomy, 11 knowledge documents, QA bank, training and evaluation sets, guardrail rules |
| `research/` | Ticket analysis, labelling template, KB and evaluation workbooks (Excel) |
| `docs/` | Documents 00–10, decision records, images |
| `pm/` | Jira-importable backlog |
| `scripts/`, `tests/`, `.github/` | Data builds, evaluation, release gate, tests, CI |
</details>

## Scope and limitations

- Synthetic data only: fictional funds, policies, people, tickets and emails. Nothing here is investment,
  tax or legal advice.
- No connection to any fund ops platform, bank or payment system; case facts come from the analyst's form.
- Single-user demo with a role switcher and no sign-in. The Outlook add-in prototype runs on `localhost`
  without authentication and must be used only with synthetic emails.
- Offline mode drafts from approved-answer templates; GPT-4o drafting needs your own API key.
- Production outcomes are quoted from the original deployment and cannot be re-measured here; the
  replica's own figures come from offline evaluation sets.

## Roadmap

1. Outlook add-in pilot: central deployment and Entra ID sign-in.
2. Microsoft Graph on the shared mailbox: a pre-triaged queue, reply drafts in the Drafts folder, and capture of the sent version ([ADR-008](docs/adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md)).
3. Read-only API for order and payment status, replacing manual snapshot entry.
4. Auto-answer pilot for public-knowledge scenarios with at least 95% of drafts accepted as-is.
5. Clarifying questions for multi-request messages, Chinese-language drafts for APAC investors, and a fresh blind benchmark every release.

**Zoe Lan** · AI Ops Analyst · Singapore · [LinkedIn](https://www.linkedin.com/in/lanzoe/)
