# ADR-004: Supervised router with LLM adjudication and an asymmetric safety rule

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Every message must be classified into 135 scenarios. Sending a human-only case to AI drafting is far more costly than the reverse.

## Decision
A TF-IDF + logistic-regression router trained on labelled requests handles classification. GPT-4o adjudicates between the top candidates only when confidence is below 0.45. If the probability of human-only scenarios is 0.30 or more, the case goes to a human. AML wording always goes to Compliance.

## Consequences
Fast, cheap, explainable and calibrated; works without an LLM. 0 unsafe routes on the held-out set. It needs labelled data and retraining as the taxonomy evolves (automated in the KB feedback loop).

## Alternatives considered
LLM-only classification (cost, latency, harder to test); embedding kNN (26% scenario accuracy in testing).
