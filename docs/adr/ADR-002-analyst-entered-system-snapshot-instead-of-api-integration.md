# ADR-002: Analyst-entered system snapshot instead of API integration

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
The Copilot may not call the fund servicing platform: no API reads, no automated actions. Status questions (orders, payments, applications) are about 32% of volume and need case facts.

## Decision
The analyst copies known facts into a structured snapshot form per scenario type (order, payment, account, NAV, distribution…). The model may state case facts only from this form. Status fields use a standard lifecycle vocabulary; entities found in the message pre-fill the form.

## Consequences
Works within the constraint and keeps a human accountable for facts. Structured fields make grounding and lifecycle checks possible. It costs analyst time (about 0.7 min per status case) and can carry copy errors; read-only APIs are the top roadmap item.

## Alternatives considered
Free-text paste (ungroundable); waiting for API access (no delivery in the planning horizon); screen scraping (rejected by Technology Risk).
