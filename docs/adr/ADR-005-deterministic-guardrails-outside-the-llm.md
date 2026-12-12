# ADR-005: Deterministic guardrails outside the LLM

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Regulated communications: no guarantees, advice, tipping-off, bank details or ungrounded figures. System prompts can be ignored or injected.

## Decision
Implement inbound (PII masking, injection, AML) and outbound (sensitive terms, number grounding, citations, disclaimers, lifecycle consistency, unverified disclosure) checks as versioned YAML rules owned by Compliance. BLOCK findings make approval impossible.

## Consequences
Controls are testable, auditable and changeable without code. Rules need maintenance and can over-trigger (negation handling and a red-team suite keep that in check).

## Alternatives considered
Rely on the system prompt (not a control); a second LLM as judge (non-deterministic; considered as an addition, not a replacement).
