# ADR-007: Human approval for every reply; maker-checker for high risk

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Client communications in fund servicing operations are regulated, and trust in AI drafts had to be earned.

## Decision
Every outbound reply is approved by a person. High-risk scenarios (and any intent override) need a second reviewer who did not generate the draft. Auto-sending is a roadmap level (A0) for public-knowledge scenarios only, after sustained evidence.

## Consequences
Strong accountability and audit trail; benefits come from faster drafting, not from removing review (hence −42% effort, not −97%).

## Alternatives considered
Auto-send low-risk replies from day one (rejected by Compliance); spot-check sampling (insufficient for the pilot).
