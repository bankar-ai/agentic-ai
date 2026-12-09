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

## After ERP-138 (2026-12-09): passages labelled with document and section
Same four documents, 15 questions and two settings; fresh account so every document was re-indexed;
answers by the same model; raw answers in `results/after-erp138/`. One run each, graded by hand by
Claude; the owner has not yet checked the grading.

| Setting | Before | After | Fully correct after |
|---|---|---|---|
| default (top 5, no rerank) | 6 / 15 | **12 / 15** | 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14, 15 |
| tuned (top 10, rerank, section expansion) | 9 / 15 | **11 / 15** | 2, 3, 4, 5, 6, 9, 10, 12, 13, 14, 15 |

Still wrong:
- **Q1** (both): Alpha's load for 8 months given as 2.00% (should be 1.00%, the 91-365 day band). A
  reading error, not a mix-up of funds.
- **Q7** (both): Gamma's and Beta's risk level "not specified". The text is inside a graphic that the
  parser dropped (cause 2 above), so labelling cannot fix it.
- **Q8** (both): the combined question inherits Q7; the default run also misses Beta's expense ratio, and
  the tuned run lists fund managers and inception dates as "not disclosed" although Q15 shows they are.
- **Q11** (tuned only): said Gamma's minimum SIP is Rs 5,000 (it is Rs 1,000); the default run was right.
  The same question flipped between settings, so expect run-to-run variation.

The confident cross-fund mix-ups of the first baseline (Q4, Q8 Gamma's load as Beta's; Q14; Q15) are
gone except Q11 in the tuned run.

**Gate** (spec section 12, "continue only if fewer than 12 of 15 are fully correct"): default scores
exactly 12 and tuned 11, so the result sits on the threshold. Table parsing is unchanged (checked
before). With one run each and the owner's check pending, this is not a clear pass or fail; the questions
are now too easy to show what an agent adds.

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

## After ERP-139 (2026-12-09)

Same 15 questions, throwaway account, after the platform restored text that docling drops from graphics
(self-hosted-rag-platform PR 103, deployed 38b0452). Raw answers: `results/after-erp139/`. Not fully re-graded.

- Q7 (risk level): now Alpha "Very High" and Gamma "Moderately High" on both settings. Beta is reported as not specified, which is accepted (the level is only a graphic).
- Q1 default now gives Alpha 1.00% (was 2.00%); Q1 tuned still gives Alpha 2.00%.
- Q11 tuned still wrong (says Alpha and Gamma both have the highest minimum SIP, Rs 500); default is right.
- Ingestion per file: 42, 18, 36 and 60 s (before: 192, 24, 42 and 72 s). No increase.
- Not measured: VM memory change. One earlier attempt failed on a network timeout and was repeated.
