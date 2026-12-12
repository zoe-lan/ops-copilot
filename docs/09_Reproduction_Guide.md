# 09 · Build & Run Guide – rebuild Operations Copilot step by step

A practical path to rebuild this project from zero, in the order a product or consulting team would
deliver it. Each stage lists the goal, the steps, the tools, a checkpoint and a time estimate.

Total effort: about 6–8 focused days for a full rebuild, or half a day to run and understand the repo.

---

## Stage 0 – Workstation (1–2 h)

1. Install Python 3.10+ and Git (macOS: `brew install python@3.12 git`).
2. Install VS Code with the Python and *Markdown Preview Mermaid Support* extensions.
3. Optional: an Azure OpenAI deployment or an OpenAI API key. The project runs offline without one.
4. Optional, for delivery practice: Jira and Confluence (free plans) and a whiteboard tool.

**Checkpoint:** `python3 --version` shows 3.10+ and `git --version` works.

## Stage 1 – Run the repository end to end (1 h)

```bash
git clone https://github.com/zoe-lan/ops-copilot.git && cd ops-copilot
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                          # unit and workflow tests
python scripts/run_eval.py         # writes eval_results/eval_report.md
python scripts/check_release_gate.py
streamlit run streamlit_app.py     # http://localhost:8501
```

In the app, open *Insights → Load 36 demo cases*, then try every example on the Workbench.

**Checkpoint:** you can explain each Workbench step: masking, classification, snapshot, draft, checks,
approval.

## Stage 2 – Business research (1 day)

1. Open `research/ticket_analysis.xlsx`. Trace one KPI from the README sheet to its formula and to the
   Tickets sheet.
2. Re-derive the Pareto with a PivotTable (rows = L3, values = count, filter = Baseline).
3. Read `docs/01_Business_Research.md` and redraw the capability-boundary decision tree.
4. Label 20 tickets in `research/annotation_template.xlsx` and compare with the existing labels.

**Tools:** Excel (PivotTables, COUNTIFS), a whiteboard.
**Checkpoint:** you can explain how the taxonomy was built and how the AI/human boundary was decided.

## Stage 3 – Requirements and planning (½ day)

1. Read `docs/02_PRD.md`; restate the goals and non-goals.
2. Import `pm/jira_backlog.csv` into Jira (*Settings → System → External system import → CSV*; map
   Issue Id and Parent Id) and plan two sprints.
3. Write the KPI definitions, then compare with `docs/05_Evaluation_and_Metrics.md` §2.

**Checkpoint:** a Jira board with 9 epics and 40 stories; every KPI has an exact definition.

## Stage 4 – Knowledge base (½ day)

1. Read two documents in `data/kb/` and note the front matter (version, owner, review date).
2. Add a section, then run `python scripts/build_datasets.py` and the evaluation.
3. In the app, as *KB Admin*, publish a new version with a change note.

**Checkpoint:** you can explain section-level chunking and why each scenario pins one section as S1.

## Stage 5 – Classification and intent layer (1 day)

1. Read `copilot/classifier.py` (the docstring explains the layers).
2. Disable the safety layer (`SAFETY_TAU`), rerun the evaluation and watch unsafe routes appear; restore it.
3. Add a glossary term in `data/taxonomy/glossary.yaml` and measure its effect.
4. Write messages that trigger *Complain*, *Report risk* and a multi-request split.

**Checkpoint:** you can explain why unsafe routes, not accuracy, is the primary metric.

## Stage 6 – Retrieval and drafting (1 day)

1. Read `copilot/retriever.py` and `copilot/drafter.py`.
2. Add a key to `.env` and compare an LLM draft with the offline template draft for the same case.
   GPT-4o's OpenAI API shutdown is announced for 14 Jan 2027; set `OPENAI_CHAT_MODEL` to a current model
   after that, or use your Azure deployment name.
3. Change one rule in `copilot/prompts.py`, regenerate and compare.

**Checkpoint:** you can walk through the RAG pipeline and justify hybrid retrieval.

## Stage 7 – Guardrails and workflow (½ day)

1. Add a rule to `data/guardrails/sensitive_terms.yaml` and a test to `tests/test_guardrails.py`.
2. Type "guaranteed" into a draft and confirm that approval is blocked.
3. Approve a high-risk case as the drafter, then as a different reviewer.

**Checkpoint:** you can list the controls against hallucination and against AML tipping-off.

## Stage 8 – Evaluation (½ day)

1. Read `eval_results/eval_report.md`, including the misclassified questions.
2. Write 20 new questions (a fresh blind set), map them to scenarios and run them through
   `CopilotService.classification_detail`.
3. With a key, run the evaluation in LLM mode and compare with offline mode.

**Checkpoint:** you can explain the blind external result and what changed afterwards.

## Stage 9 – Publish and deploy (2 h)

1. Confirm `.env` and `.index/` are ignored by Git.
2. Push to GitHub; the CI workflow runs the tests, the evaluation and the release gate.
3. Deploy on Streamlit Community Cloud (main file `streamlit_app.py`). Add `OPENAI_API_KEY` under the
   app's *Secrets* if wanted; Streamlit exposes root-level secrets as environment variables, which
   `copilot/config.py` reads.

**Checkpoint:** a public demo link that opens the Workbench.

## Stage 10 – Walk a stakeholder through it (½ day)

Prepare a 5-minute walkthrough for a business audience: taxonomy and boundary → one status question with
snapshot → a blocked non-compliant edit → an AML case → an IT incident → before/after outcomes. Lead with
the business decision each screen supports, not with the technology.

## Stage 11 – Outlook add-in (optional, 2 h)

1. Read [ADR-008](adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md) for the options and the
   decision.
2. Install Node.js LTS, then create a trusted localhost certificate once:
   `npx office-addin-dev-certs install --days 365`.
3. Start the add-in server: `python scripts/run_outlook_addin.py` and open
   `https://localhost:3000/taskpane.html` to try preview mode in the browser.
4. Sideload `outlook-addin/manifest.xml` in Outlook on the web with a personal Outlook.com account, send
   yourself a synthetic enquiry, open it and click *Ops Copilot*.

Full steps and troubleshooting: [`outlook-addin/README.md`](../outlook-addin/README.md).
**Checkpoint:** an approved reply opens in Outlook's reply window, and the case appears in the Review Queue.

---

### Where things live

| You want to… | Open |
|---|---|
| Understand the design quickly | `README.md`, `docs/00_Executive_Summary.md`, `docs/03_Solution_Architecture.md` |
| Change what AI may answer | `data/taxonomy/meta.yaml`, `data/source/scenarios_part*.yaml` |
| Change intents and risk tiers | `data/taxonomy/intents.yaml`, `data/source/scenario_intents.yaml` |
| Add knowledge | `data/kb/*.md` (keep `## N. Title` sections) |
| Add compliance rules | `data/guardrails/sensitive_terms.yaml` |
| Run the Outlook add-in | `outlook-addin/README.md`, `api/server.py`, `scripts/run_outlook_addin.py` |
| Rebuild data and check quality | `python scripts/build_datasets.py && pytest -q && python scripts/run_eval.py && python scripts/check_release_gate.py` |
