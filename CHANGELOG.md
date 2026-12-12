# Changelog

Product iterations of the replica. Each version was validated with `scripts/run_eval.py`.

## v1.1.0 – Outlook add-in prototype
- Outlook web add-in (`outlook-addin/`): reads the open email with the `ReadItem` permission, shows classification, snapshot form, cited draft and compliance checks, and opens Outlook's reply form with the approved text. Preview mode with synthetic emails outside Outlook.
- Add-in API (`api/server.py`, FastAPI) on the same HTTPS origin, reusing the Copilot service: cases from Outlook appear in the Review Queue and Insights.
- Email linkage: `internetMessageId` reopens the same case instead of duplicating it; `conversationId` links follow-ups in a thread.
- Maker-checker in Outlook: high-risk drafts wait for a second reviewer before insertion.
- ADR-008 (Outlook integration options and decision); 5 API tests (32 in total).

## v1.0.0 – Intent layer and external validation
- Intent dictionary (16 intents), R0–R5 risk tiers and A1–A5 automation levels for all 135 scenarios.
- Override routing: complaints → Complaints & Client Resolution; fraud and privacy reports → Security (P1 incident); escalations → team lead.
- Multi-request splitting with most-restrictive-wins.
- Snapshot lifecycle status vocabulary, entity pre-fill, LIFECYCLE_MISMATCH guardrail.
- External blind benchmark (83 independently written questions): L3 57.4% → 64.7%; unsafe routes after confirmation 5 → 1.
- Annotation guideline and Excel labelling template; AI system card; architecture decision records.
- CI with tests, evaluation and release gate.

## v0.4.0 – Safety layer
- Asymmetric safety rule (P(human-only) ≥ 0.30 → human); action and outage glossary terms.
- Held-out: 0 unsafe routes (from 4).

## v0.3.0 – Labelled requests
- 405 labelled request phrasings from the research step added to router training. L3 accuracy 61.5% → 80.0%.

## v0.2.0 – Supervised router and glossary
- TF-IDF + logistic-regression router; business glossary for query normalisation. L3 accuracy 25.9% → 61.5%.

## v0.1.0 – First end-to-end workflow
- Taxonomy, knowledge base, hybrid retrieval, cited drafts, guardrails, review workflow, IT ticketing.
