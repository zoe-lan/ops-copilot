# ADR-006: Intent as a second axis with override routing

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Complaints, fraud reports and requests for a human appear in every business domain. A 9th "complaints & security" domain would mix topic and handling.

## Decision
Keep the L3 scenario as the topic. Detect intent separately; Complain, Report risk and Escalate override the boundary and route to Complaints, Fraud/Security (with a P1 incident) or a team lead. Messages with several requests are split, and the most restrictive request wins.

## Consequences
Clean analytics by topic plus safe handling by intent. Override detection relies on wording patterns and needs monitoring; multi-request recall is still low.

## Alternatives considered
A separate complaints domain (loses the topic); LLM-only intent detection (non-deterministic for a safety control).
