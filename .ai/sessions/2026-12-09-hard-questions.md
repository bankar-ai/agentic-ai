# Session — Hard questions for plain RAG vs agent

Date: 2026-12-09
Tickets Touched: AGT-080

## Decisions

- Use a new fictional fund house (Kestrel) so the new documents cannot be confused with the first set.
- Questions cite physical PDF pages, so they survive re-chunking.
- "Today" is 9 December 2026 for questions about what currently applies.
- Ticket AGT-080 chosen because the design lists AGT-060 to AGT-079.

## Implementation Summary

- Added `evals/fund_test/make_hard_docs.py` and the generated PDFs in `evals/fund_test/hard_docs/`.
- Added `questions_hard.json` (17 questions) and a README with a grading rubric.
- Checked every expected answer against text extracted from the PDFs with pypdf (all matched, arithmetic
  recomputed). Nothing was run against the live platform and no dependency was added.

## Blockers

- The owner has not yet read the PDFs to confirm the expected answers.

## Next Steps

- Owner checks the answers, then baselines run on the hard set (default and tuned settings, then the agent).
- `.ai/memory/current-state.md` was not updated; it does not yet cover the unified design work.
