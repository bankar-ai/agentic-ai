# Unified Agentic RAG: design

Date: 2026-12-08
Status: Approved by the owner on 2026-12-08. Nothing here is built yet.

Markers: **[owner]** = decided by the project owner. **[proposed]** = the author's call, open to veto.

## 1. Intent

Combine `enterprise-rag-platform` and `agentic-ai` into one Agentic RAG project. **[owner]**

> An assistant that investigates a question across your documents, and tells you only what it can
> back with evidence. **[proposed]**

Why: to build and demonstrate real agentic behaviour and real MCP usage, not a fixed pipeline
with agent labels. It must work as a demo now and be able to serve about 20 people later.
**[owner]** Build time is weekends.

Demo use case **[proposed, unproven]**: comparing and checking mutual fund documents, for example
"If I redeem from each of these three funds after 8 months, what exit load applies, and are there
any exceptions?" A single-search question should stay on the cheap path.

### Goals
- The model chooses tools and arguments, changes course based on results, and decides when to stop,
  within hard limits.
- MCP is a real boundary, demonstrated with a second client such as Claude Code.
- Measured comparison of three modes on the same questions: quick answer (plain RAG), the current
  fixed workflow, and the agent.
- Accepted work survives restarts; uploads are idempotent. **[owner]**
- Telemetry visible in a UI tab. **[owner]**

### Non-goals
Kubernetes, Kafka, a separate vector database, multiple regions, long-term memory, non-PDF input,
investment advice, actions that change anything outside the system.

### Anti-goals (failure even if it "works")
- An "agent" whose trace is the same for every question.
- Answers from the model's own knowledge presented as document facts.
- Mixing two versions of a document in one answer without saying so.
- Paying for 20-user capacity before it is needed. **[owner]**

## 2. Constraints
- PDF only, several documents per user, 25 MiB per file. **[owner]** Page limit 100. **[proposed]**
- Progress visible; complex answers in about 30 s. **[owner]** Targets: simple under 10 s,
  95% of complex under 30 s, hard stop 45 s, errors under 2%. **[proposed]**
- **Cold starts are outside these targets. [proposed]** The Modal embedding service has a recorded
  cold start of 52-59 s (AGT-054). The UI warms the services when it opens and shows "warming up";
  the run clock and 45 s stop start once they are ready; the 90 s embedding timeout stays. No paid
  warm instance for now.
- Scale to zero to save money. **[owner]**
- No secrets in git; `uv` only; Conventional Commits; follow both repos' `CLAUDE.md`.

## 3. Architecture

```
Web UI (Vercel)
 └─ Agent service (Cloud Run)
     └─ MCP server (Cloud Run, Streamable HTTP; stdio kept for local development)
         └─ Document service (Cloud Run)
             ├─ Neon Postgres + pgvector: text, vectors, documents, versions, jobs, runs, history
             ├─ Cloud Storage: original PDFs and extracted images
             ├─ Cloud Tasks -> ingestion worker (Cloud Run) -> parsing service (Cloud Run, Docling)
             └─ Embeddings (existing Modal-hosted nomic-embed-text), Redis cache
```

- pgvector and Cloud Run replace FAISS and the VM. **[owner]**
- One project, separate services: documents, agent, MCP. **[proposed]** The agent reaches document
  content only through MCP, never the database. Plain screens (lists, uploads, history) may call
  service APIs directly.
- New combined repository starting from a fresh history: current files only, with links to the
  two old repositories, which keep the history. Old repositories and live services stay until the
  new one works. **[proposed, decided 2026-12-08 at the owner's request]**

```
agentic-rag/  services/{documents,agent,mcp,parsing}  web/  evals/  deploy/  docs/  .ai/
```

## 4. Answering a question

1. **Guard:** authentication, quota, length limit, content filter.
2. **Scope check** against the selected documents: their profiles plus one quick search. Unrelated
   questions are refused. **[owner]** "Related" means about an entity, topic or claim in them; a
   small model returns related, unrelated or unsure; unsure proceeds on documents only. **[proposed]**
3. **Route:** obvious multi-part questions go to the agent; others get one search, then escalate
   when parts are unanswered or references are unresolved. **[proposed]**
4. **Agent loop:** plan, call a tool, read the result, decide. Limits: 8 tool calls, 45 s, one
   verification retry, identical calls blocked. **[proposed]**
5. **Write**, then **verify** each claim against retrieved evidence. Unsupported claims trigger a
   targeted search for that claim, not a repeat of the first one.
6. **Outcome:** answered, partial, not found, refused, or error. A system failure is never reported
   as "not found". At the hard stop, return verified parts and list what is unchecked.

**Tools.** Over MCP, read-only, per-user: `list_documents`, `search_documents`, `read_section`.
Local to the agent: `calculate`, `web_search`. **[proposed]**

**Web search:** only to fill a gap in a related question, only after the user agrees, labelled as
web with links, treated as untrusted. The run does not pause for consent: it ends as partial and
offers a follow-up run that may use the web. Provider: Tavily, with the current `ddgs` as backup,
because `ddgs` intermittently returns nothing from Cloud Run (AGT-033); the free allowance and
account need checking before AGT-068. **[proposed]**

**Runs and disconnects [proposed]:** no background execution. If the browser disconnects or an
instance dies, the run resumes from its last completed step when the UI reconnects with its run ID.

**Auth to MCP [proposed]:** the document service issues read-only, revocable, per-user tokens (long
lived for external clients, short lived for the agent's own runs) and validates them. OAuth later.

**Login and data [proposed]:** the UI signs in through the agent service, as today. The
server-side refresh token for silent renewal stays (approved in AGT-051). Tokens are never written
into run state, checkpoints, logs or traces. Agent data (runs, history, checkpoints, quotas) and
document data stay separately owned databases or schemas; neither service reads the other's.

**Memory:** run state checkpointed in Neon; conversation keeps recent turns plus a summary. The
answer cache is keyed on question, selected document versions and
conversation context.

## 5. Documents

**Upload flow:** validate (type, size, pages, not encrypted or damaged; sanitised filename) ->
hash -> save original to a private bucket -> create job row -> enqueue -> respond.

**Idempotency [owner]:** unique (user, content hash); an idempotency key covers client retries;
deterministic document-version ID so a retried job replaces its own partial rows; text and vectors
commit in one transaction; search sees only ready versions.

**Queue:** job table in Postgres plus Cloud Tasks; at most 2 concurrent ingestions; 3 attempts,
then visibly failed. A task that is lost is re-enqueued from the job table. **[proposed]**

**Parsing:** PyMuPDF4LLM fast path, Docling for tables and scans. Tables exported as HTML.
**[owner]** Search indexes plain text; the model receives the HTML; the UI sanitises it.

**Chunking:** Markdown header splitter then recursive character splitter **[owner]** (already in
use; 1500/200). Changes: tables kept whole or split by rows with the header repeated; page numbers
tracked per chunk; heading path included in the embedded text.

**Images:** first release detects meaningful images, stores them with page numbers, reads any text
in them, and tells the user which pages hold figures it could not interpret. Vision descriptions
come next; image embeddings later. **[owner]**

**Versions:**
- The user confirms which document an upload replaces. **[owner]**
- It replaces the current version only if the content changed. **[owner]** "Content" means
  normalised text, tables and image fingerprints; identical content keeps the existing version.
  **[proposed]**
- Each version has an "as of" date, confirmed by the user. One dated earlier than the current
  version is stored as history and does not become current. **[proposed]**
- Search uses current versions unless history or comparison is requested; citations show the
  version and date; a new version becomes current only when ready; a run stays on the versions it
  started with; caches are invalidated on change.
- Deleting a document removes its versions, chunks, vectors, files, images and cached answers.

**Retrieval:** exact vector search in pgvector filtered by user and version, plus Postgres full
text, fused by RRF, optional rerank. The migration ships only if retrieval scores are no worse than
the FAISS baseline, recorded before any change.

Existing documents are dummy data and are re-uploaded, not migrated.

## 6. Interface
One new web UI: upload and versions, document selection, chat with threads, live tool steps,
clickable sources (page and passage), quick-answer mode, MCP token management, and an observability
tab (summary figures, recent runs, per-run timeline with tools, tokens, cost and verifier result;
users see only their own). It replaces both current UIs; the old RAG UI stays live until the new
one covers upload and chat. **[proposed]** Account administration screens are not in this release.

## 7. Security and misuse
- Fix first, in the live services: upload filename handling (ERP-117) and session verification
  before returning stored data (AGT-060). Details stay out of public documents until fixed.
- Per-user checks on every tool and query; document, web and image text treated as untrusted.
- Invite-only registration once the new UI takes over. **[proposed]**
- Quotas **[proposed]**: 50 questions and 5 web searches per user per day; a global daily model
  spend cap (USD 2) and an off switch. Refused questions count.

## 8. Reliability basics (apply to every ticket)
Input validation; timeouts; bounded retries with backoff on safe operations only; idempotency;
access checks; graceful shutdown; reversible migrations; deploy rollback; tests; traces; updated
docs. Telemetry is flushed before a request or task ends, because instances scale to zero.

## 9. Models **[proposed, chosen by test]**
Router, scope check and agent loop: one of `deepseek/deepseek-v4.1-flash`, `openai/gpt-6-luna`,
`anthropic/claude-haiku-5.5`, `qwen/qwen3.8-flash`, tested for tool choice, valid output, latency
and cost. Writer: same at first. Verifier: a different family. Fallback: another provider.
Reranker: FlashRank TinyBERT. Listing and prices were checked 2026-12-05; re-check before use.

## 10. Observability and evals
- Structured logs with trace and run IDs, no document text or tokens. One trace UI -> agent -> MCP
  -> documents. Keep existing metric names.
- Metrics: time per step, parse time per page, queue wait, search time, tool calls and errors,
  escalations, limit hits, refusals, outcomes, tokens, cost. Alerts on errors, slowness, spend and
  stuck uploads.
- Offline evals, about 20 questions first and 50 later: retrieval, answers, table accuracy, agent
  paths, scope check, planted instructions, restart and idempotency tests.
- Online in this release: code checks on every run (citations resolve, limits, repeats).
  Model judging and user feedback later.
- **Store for a later single dashboard [owner]:** every eval run (with model, prompt, parser and
  chunking versions), every question and upload (timings, tokens, cost) in Neon; enable Google
  billing export early.

## 11. Cost (estimates, before about 20% tax and fees)
| Monthly | Demo | 20 people |
|---|---|---|
| Hosting and storage | INR 0-200 | INR 0-600 |
| Database | INR 0 | INR 0-1,400 |
| Models and evals | INR 300-500 | INR 2,200-7,400 |
| Web search | INR 0 | INR 0-900 |
| Total | INR 300-700 | INR 2,200-10,300 |

20 people assumes 4,400 questions a month, half complex. Free-tier limits must be re-checked.

## 12. Delivery order **[proposed]**
The agent comes before the platform migration, so there is something to demonstrate sooner;
the agent depends only on the document service's API.

**Precondition:** the Google Cloud account is upgraded before 2026-12-10, or hosting is revisited
before any other phase.

**The three compared modes:** *quick answer* is the document service's single-search generation
(`/generation/query`), not the current top-chunk "direct" mode; *fixed workflow* is today's
four-step graph with web fallback off; *agent* is the new loop. All three use the same model for the
comparison. Today's setup is also recorded once, unchanged.

**Gate measure:** 15 hard questions with owner-checked answers. Continue to phase 3 only if the
current RAG chat answers fewer than 12 fully and correctly (so there is room to improve) **and** at
least 90% of the checked table cells parse correctly. Baselines score expected document and page,
not chunk IDs, so they survive re-chunking.

**Dependencies handled early:**
- Per-chunk page tracking (part of ERP-129) moves to the start of phase 3, for accurate citations.
- The document-version ID is added in phase 3 (one version per document); version features and
  their UI arrive in phase 6. The phase 4 UI offers upload without versions.
- ERP-125 (container image) moves to phase 2, so the test environment can run the document service.
- ERP-124 (invite-only) moves to phase 4, before the demo is shared.
- AGT-061 includes a small harness for the model tests in AGT-069.
- From phase 2, document service changes are made in the new repository and the VM is pointed at it.
- CI tests every change; deploys stay manually triggered (AGT-019), with a one-command rollback.

| Phase | Tickets | Rough weekends |
|---|---|---|
| 0. Live fixes | ERP-117, AGT-060 | under 1 |
| 1. Prove the use case, record baselines | AGT-061 | 1 |
| 2. One repository, CI, test environment | AGT-078, AGT-079, ERP-125 | 1 |
| 3. Agent and MCP (on the existing platform) | ERP-129 (pages only), ERP-122, ERP-123, AGT-062 to AGT-070 | 3-4 |
| 4. New UI, observability tab, evals: **demo ready** | ERP-124, AGT-071, AGT-072, AGT-075 | 2 |
| 5. Platform migration | ERP-118, 119, 120, 127, 132, 133 | 2-3 |
| 6. Tables, chunking, images, versions | ERP-128 to ERP-131 | 2-3 |

Total: roughly 11-15 weekends.

| Ticket | Scope |
|---|---|
| ERP-117 | Harden upload filename handling |
| ERP-118 | Original PDFs in a private bucket |
| ERP-119 | Durable ingestion queue (job table, Cloud Tasks) |
| ERP-120 | Idempotent ingestion and ready status |
| ERP-122 | Section-read endpoint and document profiles |
| ERP-123 | Read-only revocable access tokens |
| ERP-124 | Invite-only registration |
| ERP-125 | Container image for the document service |
| ERP-127 | 25 MiB and page limits, rejection of encrypted or damaged files |
| ERP-128 | Tables as HTML |
| ERP-129 | Chunking: atomic tables, per-chunk pages, heading path |
| ERP-130 | Image detection, storage, text reading, warnings |
| ERP-131 | Document versions |
| ERP-132 | FAISS to pgvector |
| ERP-133 | Move document service and worker to Cloud Run |
| AGT-060 | Verify the session before returning stored data |
| AGT-061 | Factsheet test, question set, baselines |
| AGT-062 | MCP over Streamable HTTP, three tools, contract tests |
| AGT-063 | Scope check and router |
| AGT-064 | Agent loop, limits, page citations |
| AGT-065 | Targeted verification and outcomes |
| AGT-066 | Checkpoints, resume, no duplicate runs, conversation memory |
| AGT-067 | Quotas, spend cap, off switch |
| AGT-068 | Web search with consent |
| AGT-069 | Model selection and fallback |
| AGT-070 | End-to-end tracing |
| AGT-071 | New web UI |
| AGT-072 | Eval suite and mode comparison |
| AGT-075 | Metrics, dashboards, alerts, run records |
| AGT-078 | Create the combined repository from current files; secret scan |
| AGT-079 | CI tests, manually triggered deploy with rollback, test environment |

Later releases: ERP-134 vision descriptions, ERP-135 image embeddings, ERP-126 load test for 20
users, AGT-073 online judging and feedback, AGT-074 OAuth for MCP, AGT-076 unified evals,
performance and cost dashboard, AGT-077 backup and restore drill, account and data deletion,
retention rules, incident guide (required before real users).

ERP-121 (index rebuild script) is dropped: pgvector removes the need.

**Gate after phase 1:** if the current RAG chat already answers the hard questions fully and
correctly, or tables parse too badly to use, stop and revisit the use case before phase 3.
If tables are the blocker, bring ERP-128 forward.

## 13. Working method
- This spec is the single design source. Tickets link to it instead of repeating it.
- After approval: one implementation plan per phase (`docs/superpowers/plans/`), test first.
- Accepted decisions become ADRs; each checkpoint writes a session log and updates
  `.ai/memory/current-state.md`.
- The combined repository gets one `CLAUDE.md` and one `.ai/`, keeping old tickets as history.
  Tickets created after this release use one new prefix, `ARAG-`. **[proposed]**
- Branch per ticket; nothing is pushed or deployed without the owner's go-ahead.

## 14. Left to the builder
Schemas and API shapes, library choices within the stack above (new dependencies need approval),
prompt wording, UI layout within section 6, dashboard layout.

## 15. Risks
- The use case is unproven (phase 1 gate).
- Table and image quality may limit accuracy more than the agent does.
- Scope is large for weekend work; phase 4 is the cut line for a usable demo.
- Cold starts may miss latency targets after idle periods.
- PyMuPDF is AGPL or commercial; review before any commercial use.
- Google Cloud free trial ends 2026-12-10; without an upgrade the live services stop.
