# Hard question set: plain RAG results (AGT-081, 2026-12-09)

Platform: live `enterprise-rag-platform` after ERP-138 (passage labels). Four fictional PDFs from
`hard_docs/` ingested into a throwaway account (deleted afterwards): annual report 467 s, factsheets
131 s, addenda 55 s and 6 s. One run per setting, graded by me against `expected_answer`; **owner check pending**.
Raw answers: `answers_default.json`, `answers_tuned.json`, `ingestion.json`.

Settings: default = top_k 5, no rerank, no section expansion. Tuned = top_k 10, rerank, expand sections.

**Fully correct: default 9/17, tuned 10/17.**

| Q | Type | Default | Tuned | What went wrong |
|---|---|---|---|---|
| 1 | later-page headerless table | wrong | wrong | said not found / returned a different holding (014 instead of 143) |
| 2 | two holdings, sum | wrong | wrong | said not found / summed the wrong second holding (010 instead of 104) |
| 3 | two-table arithmetic | correct | correct | |
| 4 | contents-page trap, sum | correct | wrong | tuned dropped one term: 17.52 instead of 18.00 |
| 5 | contents-page trap, lookup | correct | correct | |
| 6 | near-identical factsheets | wrong | partly | default gave three values to one fund; tuned found Equity only |
| 7 | current ranking | wrong | wrong | default used 31 March figures; tuned used the 30 Nov factsheet for Growth and mis-ordered |
| 8 | superseded exit load | correct | correct | |
| 9 | wrong premise | wrong | wrong | accepted "from 1.81%" and computed 0.12; right answer 0.05 from 1.74% |
| 10 | effective dates | correct | correct | |
| 11 | footnote changes value | correct | correct | |
| 12 | footnote, AUM | partly | correct | default contradicted itself before giving 2,300.0 |
| 13 | not disclosed (period) | correct | correct | |
| 14 | not disclosed (near miss) | correct | correct | |
| 15 | wrong premise, comparison | correct | correct | |
| 16 | percentage across tables | wrong | correct | default stated the formula but never computed 21.13% |
| 17 | superseded lump sum | partly | partly | listed 5,000 and 10,000 without saying which is current |

## Reading

Plain RAG fails in four repeatable ways, which are what an agent with tools could address:

1. **Exact lookup in a long table** (Q1, Q2): similarity search returns neighbouring rows ("Holding 014" for "143").
   An exact-match or SQL-style lookup would fix this.
2. **Several pieces that must all be found** (Q4 tuned, Q2): one missing chunk silently gives a wrong sum.
   Query decomposition plus a completeness check would help.
3. **Date and supersession reasoning** (Q7, Q17, Q12 default): the model lists old and new values without choosing.
4. **Wrong premises and arithmetic** (Q9, Q16 default): it accepts the question's figure, or states a formula without
   computing. A calculator tool and a premise check would help.

Cost note: every question took 2 to 13 seconds; the whole run used well under the free Modal credit.

## Gate (design section 12)

The gate says continue to phase 3 only if plain RAG answers fewer than 12 fully correct. On this set both settings
score below 12 of 17 (and well below the 80% share the first set used as its line, about 13.6 of 17). By the
written rule the gate says **continue**. This is a product decision for the owner; nothing is built on it yet.

Caveats: one run each; graded by me, not independently; Q8, Q11 and Q12 default are borderline (right final value with extra or contradictory text).
