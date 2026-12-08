# Plain-RAG baseline on fictional fund documents (AGT-061)

Date: 2026-12-08. Target: the live `enterprise-rag-platform` chat (`POST /generation/query`),
answers by `google/gemma-3-27b-it`. Four fictional PDFs (`make_docs.py`), 15 questions
(`questions.json`), one run per setting, graded by hand by Claude against the expected answers. The
owner has not yet checked the grading.

| Setting | Fully correct | Wrong or incomplete |
|---|---|---|
| default (top 5, no rerank) | 6 / 15 (5, 6, 9, 10, 12, 13) | 1, 2, 3, 4, 7, 8, 11, 14, 15 |
| tuned (top 10, rerank, section expansion) | 9 / 15 (1, 2, 3, 5, 6, 9, 10, 12, 13) | 4, 7, 8, 11, 14, 15 |

**Gate** (spec section 12): fewer than 12 of 15 correct, and at least 90% of checked table cells
parsed correctly. Both met: every table value checked in the stored chunks matched the source.

## Confident wrong answers (tuned)
- Q4, Q8: Gamma's exit load (0.50% within 270 days) reported as Beta's.
- Q11: invented a Rs 500 minimum SIP for Gamma (actual Rs 1,000).
- Q14: applied Alpha's 10% free-units exception to all funds.
- Q15: gave Beta's inception date as Alpha's.

## Causes seen in the stored chunks
1. **Chunks do not say which fund they belong to.** Section paths are one level deep ("Fund
   overview", "Load structure") with no document title, and the text rarely names the fund. This is
   the likely cause of the cross-fund mix-ups.
2. **Parser lost content.** Gamma's "Risk level: Moderately High", drawn inside the graphic, is
   absent from every chunk. Beta's graphic-only riskometer left nothing.
3. **Sentences taken as headings:** "Entry load: Nil." and the addendum's "replaces the earlier exit
   load" sentence.
4. **Long table cut** into pieces; later pieces have no header row.

## Timing
Ingestion: 16 to 182 s per file. Answers mostly 2 to 14 s; four default-run answers took 42 to 63 s
(cause not investigated).

## Limits
Synthetic documents are cleaner than real factsheets, the corpus is tiny (24 chunks) and each
setting ran once, so scores will vary.

## Next
Cause 1 is a cheap chunking fix, not an agent problem. Fix it, re-run this baseline, then judge what
the agent adds. If plain RAG then reaches 12 of 15, harder questions are needed before phase 3.

## Re-run
```
uv run --no-project --with reportlab python make_docs.py
# set RAG_BASE_URL, RAG_TEST_EMAIL, RAG_TEST_PASSWORD
uv run --no-project --with httpx python run_baseline.py
```
