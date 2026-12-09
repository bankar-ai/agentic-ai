# Session — Unified Agentic RAG design and plain-RAG baseline

Date: 2026-12-08
Tickets Touched: AGT-061 (baseline). AGT-060, ERP-117 and the other tickets in the design are
proposed, not yet created.

## Decisions

- Combine `agentic-ai` and `enterprise-rag-platform` into one Agentic RAG project; design approved
  by the owner: `docs/superpowers/specs/2026-12-08-unified-agentic-rag-design.md`.
- pgvector and Cloud Run replace FAISS and the VM, after the agent work.

## Implementation Summary

- Wrote and committed the design; a fresh reviewer checked it first.
- Built fictional fund documents and a 15-question baseline against the live platform:
  `evals/fund_test/RESULTS.md` (6/15 default, 9/15 tuned).
- Wrote the phase 0 security fix plan (local only until deployed).
- No product code or deployment changed.

## Blockers

- Google Cloud upgrade awaiting verification; free trial ends 2026-12-10.

## Next Steps

- Owner decision on implementing and deploying the phase 0 fixes.
- Fix chunk context and re-run the baseline before building the agent (recommended, not decided).
- Create tickets and ADRs from the approved design.
