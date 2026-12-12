# ADR-003: Hybrid retrieval with Reciprocal Rank Fusion and a taxonomy-pinned source

**Status:** Accepted · **Deciders:** Fund Servicing Operations (product owner), Technology, Compliance

## Context
Client questions mix paraphrase ("when do I get my money") with exact tokens (ISINs, MT515, W-8BEN, T+3). Pure retrieval found the authoritative section in the top 5 only about 78% of the time.

## Decision
Combine vector search and BM25 with Reciprocal Rank Fusion, apply the business glossary to the query, and always pin the knowledge section mapped to the classified scenario as source S1.

## Consequences
The authoritative section is present whenever classification is right; retrieval adds supporting context. The quality of the L3-to-section mapping becomes critical, and it is reviewed with the KB owners.

## Alternatives considered
Vector search only (misses exact tokens); a re-ranking model (more cost and latency for little gain at this corpus size).
