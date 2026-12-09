# Current State

Living summary of what exists in this repository right now. Update it in place as things change.
History belongs in `.ai/sessions/`, not here.

## What Exists

- **Identity is verified with the platform** (AGT-060, live 2026-12-08, revision
  `agentic-ai-00043-9nk`): `app/rag_client/verify.py`; silent renewal is keyed on a hash of the
  issued access token. Older text below about keying by the token's `sub` is superseded.
  In PR #2; `main` is behind what is deployed until that is merged and promoted.
- **Unified Agentic RAG: designed, not built** (2026-12-08). Approved design:
  `docs/superpowers/specs/2026-12-08-unified-agentic-rag-design.md`. Plain-RAG baseline:
  `evals/fund_test/RESULTS.md`. Open items are in `decisions-in-progress.md`. Everything below
  describes the system as built today.
- **Repo scaffolding** (2026-09-28): the `.ai/` operating system (tickets/adr/sessions/memory/templates,
  mirroring `enterprise-rag-platform`'s structure), `CLAUDE.md`, and a `docs/architecture.md` skeleton.
- **Design spec** (2026-09-28): `docs/superpowers/specs/2026-09-28-agentic-rag-orchestration-design.md`.
  **Implementation plan**: `docs/superpowers/plans/2026-09-28-agentic-rag-orchestration.md` (17 tasks).
- **The agentic RAG orchestration system is implemented and merged to `main`** (2026-09-30, PR #1
  at `bankar-ai/agentic-ai`). All 17 plan tasks are done and the final whole-branch review findings
  are fixed. Components:
  - `app/rag_client/`: auth and retrieval clients for `enterprise-rag-platform`.
  - `app/mcp_server/`: MCP stdio server exposing `search_knowledge_base`. It lives in this repo,
    which resolves the earlier open question about where the server should go.
  - `app/agents/`: Gatekeeper (route grading, with a code-level override from an empty KB to
    `web_fallback`), Research (KB evidence built in code from the MCP tool result, and a web
    fallback labeled `web`), Writer, and Verifier (checks drafts against the evidence that was
    actually retrieved and rejects fabricated citations in code). All agents use a local Ollama
    model through PydanticAI.
  - `app/graph/build.py`: the LangGraph state machine, with a bounded verify-and-retry loop
    (`MAX_VERIFICATION_RETRIES`) that ends in a refusal.
  - `app/api/router.py`: `POST /query` returns SSE (the whole trace once the graph finishes, not
    per step), and an outage surfaces as `event: error` or a 5xx.
  - `app/core/tracing.py`: Langfuse tracing that falls back to a no-op when there are no credentials.
  - `app/ui/app.py`: a two-tab Gradio demo (Direct RAG vs. Agentic RAG).
  - `tests/`: unit and integration tests with a fixture KB. None of them need a live Ollama
    instance or RAG platform.
- **Quality gate**: `uv run pytest -q --cov=app` (54 passed, 92% coverage), and
  `uv run ruff check app tests` and `uv run mypy app` are both clean.
- **Real architecture write-up** (2026-10-01, `AGT-003`): `docs/architecture.md` now reflects the
  actual system, including the deployment-blocking discovery below. The README has setup/run
  instructions.
- **Live smoke test done** (2026-09-30), against a local `enterprise-rag-platform` instance — not
  yet against the live GCP deployment (see `AGT-006`). Found and partially fixed real
  Writer/Verifier structured-output reliability issues with small local models (`AGT-010`); found
  and fixed an unrelated issue in `enterprise-rag-platform`'s local Docker setup (its
  Postgres/Redis containers were stopped while its server kept running, hanging every auth call —
  not an `agentic-ai` bug, just worth remembering if that platform's auth seems to hang again).
- **Deployment is scoped but not done** (2026-10-01): deploying this project to the portfolio's
  already-live GCP infra turns out to need real new work first, not just copying credentials — see
  "Known Gaps / Follow-ups" and `AGT-004` through `AGT-007`.
- A live service user (`agentic-ai-service@example.com`) is registered in the **local**
  `enterprise-rag-platform` instance (not the live deployment) with one small synthetic test
  document ingested, for smoke testing. Credentials saved to
  `C:\Users\Pankaj\.credentials\agentic-ai-credentials.md` per this portfolio's credentials policy,
  and to this repo's local (gitignored) `.env`.
- **Secrets hygiene verified and automated** (2026-10-01, `AGT-002`): Gitleaks pre-commit hook +
  CI backstop added (this repo had no CI workflow at all before this). A full 36-commit history
  scan found no leaked secrets ever.
- **Architecture diagram added** (2026-10-01, `AGT-015`): a Mermaid flowchart in
  `docs/architecture.md` (not draw.io — no GUI tool available to produce/verify one reliably;
  Mermaid renders natively on GitHub and is plain-text-reviewable).
- **Multi-tenant auth implemented** (2026-10-01, `AGT-013`/`AGT-014`): by default every query still
  uses the fixed service account (unchanged), but a caller can now supply their own already-issued
  `enterprise-rag-platform` session — via `Authorization: Bearer <token>` + `X-RAG-CSRF-Token` on
  the API, or the Gradio demo's new login accordion — and the whole request (Gatekeeper's
  exploratory search *and* Research's MCP subprocess call) runs as that user, seeing their own
  documents. `agentic-ai` never owns passwords. New `StaticTokenAuth` adapter +
  `RagPlatformAuthProvider` Protocol in `app/rag_client/auth.py`; the MCP subprocess receives the
  active identity per-call via `RAG_PLATFORM_ACCESS_TOKEN`/`RAG_PLATFORM_CSRF_TOKEN` env overrides,
  never baked into its own `.env`. **Live-verified against the real RAG platform deployment**, not
  just mocks: a real user-supplied session retrieved real content; a bad one failed cleanly.
- **ERP-116 auth-contract rewrite** (2026-10-01, discovered and fixed during live Cloud Run
  verification, not planned as its own ticket): the live `enterprise-rag-platform` deployment had
  already shipped `ERP-116` (cookie + CSRF double-submit auth, no `Authorization: Bearer` support
  at all), which the local dev instance this project had been tested against did not reflect. The
  first live query failed with a `pydantic_core.ValidationError` on the old `TokenPair` schema.
  Fixed by rewriting `app/rag_client/schemas.py`/`auth.py`/`retrieval.py`, `app/agents/schemas.py`
  (`UserSession` replaces the old bearer-token field), `app/mcp_server/server.py`, `app/api/router.py`,
  and `app/ui/app.py` to the real contract: login/refresh return `{user_id, csrf_token}`, tokens
  arrive as httpOnly cookies carried automatically by a shared `httpx.AsyncClient` cookie jar, and
  state-changing requests need `X-CSRF-Token` matching the `csrf_token` cookie (401 *and* 403 both
  trigger one retry-with-refresh). All affected tests rewritten to mock realistic `Set-Cookie`
  responses. This is the single most significant correctness finding of the project to date, and it
  was only caught because the team tested against the real live deployment rather than stopping at
  local/mocked verification.
- **OpenRouter LLM provider live** (2026-10-01, `AGT-004`): `get_openrouter_model()` in
  `app/agents/llm.py`, selected via `LLM_PROVIDER=openrouter`. Reuses
  `enterprise-rag-platform`'s existing funded OpenRouter API key (no separate account/Workspace —
  Workspace creation is dashboard-only). Model: `nvidia/nemotron-3-nano-30b-a3b:free` primary +
  `nvidia/nemotron-3.5-lightning:free` fallback via PydanticAI's `FallbackModel`. Live-verified 3/3
  successful on the Writer task that was flaky under local Ollama models — resolves `AGT-010`.
- **Deployed to Cloud Run** (2026-10-01, `AGT-005`/`AGT-007`): live at
  `https://agentic-ai-167676028188.us-central1.run.app` (512Mi/1cpu, scale-to-zero, free tier).
  Secrets (`agentic-ai-rag-platform-password`, `agentic-ai-openrouter-api-key`) in GCP Secret
  Manager, reusing existing credential values. `POST /query` verified end-to-end against the live
  RAG platform. Recorded in `D:\github-projects\gcp-deployment-tracker.md`.
- **Branch workflow established** (2026-10-01): `develop` for ongoing work, `main` reserved for
  what's actually deployed — mirrors `enterprise-rag-platform`'s existing convention.
- **Anonymous/service-account fallback removed** (2026-10-01, `AGT-006`, superseding its original
  "ingest demo content" plan): the project owner decided there is no shared demo account — every
  caller must bring their own `enterprise-rag-platform` login. `POST /query` now returns 401
  without a valid `Authorization` + `X-RAG-CSRF-Token` session; `get_graph()` and
  `_get_retrieval_client()` require a real `UserSession` (no more `| None` fallback to the fixed
  service account); both Gradio tabs refuse to query until logged in. `RAG_PLATFORM_EMAIL`/
  `PASSWORD` remain only as a local-dev convenience for running the MCP server standalone.
- **Standalone frontend with a real login page, deployed to Vercel** (2026-10-02, `AGT-016`/
  `AGT-017`): `app/api/auth.py`'s `POST /auth/login` proxies a login against
  `enterprise-rag-platform` and returns `{access_token, csrf_token}` as plain JSON (needed because
  that platform's own tokens arrive as httpOnly cookies no browser JS can read). `frontend/`
  (Vite + React + TS) has a login page and a query page, live at
  `https://agentic-ai-psi-mauve.vercel.app`. `app/main.py` gained `CORSMiddleware`
  (`app/core/cors.py`), and the Cloud Run deployment's `CORS_ALLOWED_ORIGINS` was set to that
  origin. The Gradio UI is unchanged and still exists for its original Direct-vs-Agentic
  comparison purpose.
- **Fixed a real multi-tenant auth bug found integration-testing the above** (2026-10-02):
  `StaticTokenAuth` (since `AGT-013`) only ever set the `access_token` cookie, never the matching
  `csrf_token` cookie the live platform's CSRF double-submit check compares the `X-CSRF-Token`
  header against — every forwarded per-user session (API header path, Gradio login, and the new
  frontend) was failing every retrieval call with `403 Missing or invalid CSRF token`. Fixed in
  `app/rag_client/auth.py`; live-verified end-to-end afterward (login -> `/query` ->
  `web_fallback` -> grounded answer) from the actual deployed Vercel origin.
- **Per-node/MCP/LLM latency instrumentation added (`AGT-021`, 2026-10-04):** OTel spans around
  each graph node (`app/graph/build.py`) and the MCP tool call (`app/agents/research.py`), plus a
  new `llm_generation_duration_seconds` histogram (`app/core/llm_metrics.py`) around each
  PydanticAI `agent.run()` call. Deployed as `agentic-ai-00014-n5c`. Live verification found and
  fixed a real bug along the way: `OPENROUTER_MODEL` had drifted to an invalid slug
  (`nvidia/nemotron-3-nano-30b-a3b:free`, 404 on every call) -- corrected to
  `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, redeployed as `agentic-ai-00015-bfs`.
  Verification is **partial**: `gatekeeper_node`s span and the new metric are confirmed live
  (including recording correctly on failure), but `research_node`/`writer_node`/`verifier_node`/
  the MCP span could not be exercised this session -- the shared OpenRouter key's *daily*
  free-model quota was already exhausted by the time of the last attempt (confirmed directly
  against OpenRouter's own `/api/v1/auth/key`, not inferred). See `AGT-021`s Resolution notes.
- **Grafana dashboards split into one per project, for real this time (`AGT-021`, 2026-10-04):**
  after trying (and reverting) a shared single-dashboard picker and a `conditionalRendering`
  per-panel approach earlier the same day, the project owner asked directly whether fully separate
  project-specific dashboards were possible -- yes, and simpler. `pav87rr` repurposed into
  `self-hosted-rag-platform -- Service Observability` (same uid/URL, hardcoded, no picker); a new
  `agentic-ai -- Service Observability` (`uid arxchd`) created with the cross-project panels plus
  AGT-021's new per-node/MCP/LLM-duration panels. Both live-verified via the render API (actual
  screenshots showing real data, not just that the dashboard JSON was accepted).
- **Service-status probe + query outcome/retry metrics added (`AGT-022`, 2026-10-04):** closed two
  gaps found comparing `agentic-ai`'s dashboard against `enterprise-rag-platform`'s and researching
  what a multi-agent system should track -- new `GET /health` (no auth/LLM calls), a Grafana Cloud
  Synthetic Monitoring check against it (`agentic-ai-health`, 5-min frequency), a query-outcome
  counter (`agentic_ai_query_outcome_total`, labeled completed/refused/error), and a
  verifier-retry histogram (`agentic_ai_verifier_retry_count`). Deployed as
  `agentic-ai-00020-9d6`. Found and fixed a real deployment-config bug along the way (unrelated to
  this ticket's own code): an earlier redeploy had left the service's env-var template pointing
  `OTEL_EXPORTER_OTLP_HEADERS` at a nonexistent secret and dropped the `LANGFUSE_*` vars entirely
  -- fixed via `gcloud run services update`, verified clean before redeploying; the live-serving
  revision was never actually affected, since every broken attempt failed before creating a new
  revision. Live-verified: the new probe is green, the error-outcome counter has a real sample,
  the retry histogram is correctly empty (no query has completed end-to-end yet), and all three
  new dashboard panels confirmed via the render API.
- **Frontend UX improvements added (`AGT-024`/`025`/`026`/`027`, 2026-10-04):** came from the
  project owner reviewing the live demo directly and asking five pointed questions. New
  `GET /documents` (proxies `enterprise-rag-platform`'s own `GET /documents`/ERP-103) lets a
  user see what's in their knowledge base before asking. Frontend gained an `/about` page, a
  documents panel, client-side-only `localStorage` query history (no new backend dependency --
  deliberate scope call, `agentic-ai` had no database of its own at the time; superseded by
  `AGT-041`, see below), and a session-expiry warning
  + draft-query preservation on forced logout. Deployed as `agentic-ai-00021-pmn`. **Real
  limitation found investigating true silent session refresh (`AGT-026`)**: can't be done without
  a real architecture change -- `StaticTokenAuth` deliberately has no password and can't refresh
  (`AGT-013`), so `agentic-ai`'s backend would have to start holding per-user refresh-token state
  it doesn't have today. Scoped down to UX-only (warning + draft preservation) instead of
  defaulting into that trust-model change.
- **Readable Vercel URL shipped (`AGT-023`, 2026-10-04)**: a CLI `vercel alias set` attempt hit
  Vercel's SSO deployment protection (root cause not fully pinned down); resolved instead by the
  project owner connecting the GitHub repo and adding
  `bankar-ai-agentic-rag-orchestrator.vercel.app` as a real project Domain marked Production, which
  is exempted from SSO protection automatically. GitHub is now connected for auto-deploy on push
  to `main`, confirmed live (a push produced a real successful build). Caught along the way:
  connecting GitHub left the project's Root Directory setting blank (repo root) — fixed to
  `frontend` before any Git-triggered build could fail on it. **The original
  `agentic-ai-psi-mauve.vercel.app` URL is now dead (404)** — connecting GitHub reassigned the
  project's auto-generated default domain out from under it; `agentic-ai-bankar-ai.vercel.app`
  (the new default) is itself SSO-gated same as before. **`bankar-ai-agentic-rag-orchestrator.vercel.app`
  is the one working public URL now** — `CORS_ALLOWED_ORIGINS` cleaned up to just that one,
  verified via a real CORS preflight check.
- **Verification gap, named honestly**: `AGT-026`/`027`'s frontend features (session-expiry
  warning, draft preservation, history panel) were verified by code review, a clean build, and
  confirming the deployed JS bundle contains the feature strings -- not by an actual browser
  click-through, since no browser tool was available this session. Worth a real click-through next
  time one is.
- **CSP and security headers added (`AGT-028`, 2026-10-04)**: `frontend/vercel.json` now sets a
  strict `Content-Security-Policy` plus `X-Content-Type-Options`/`X-Frame-Options`/
  `Referrer-Policy`, defense-in-depth for the session-token-in-memory constraint `AGT-026`
  documented. Live-verified via `curl -sI` and a real cross-origin API call still working.
- **`AGT-021`/`022`'s remaining live-verification gap closed for real, same day**: switched
  `agentic-ai` off the free-tier-only model pair -- primary is now `google/gemma-3-27b-it` (cheap
  paid, same model `enterprise-rag-platform` runs in production), fallback is the free nemotron
  model (now a genuine fallback, not sharing the primary's exhausted daily quota). A real query
  then completed end-to-end for the first time this project's life: all four node spans, the
  `completed` outcome, and the verifier-retry metric all confirmed live with real data, and the
  answer itself was correctly grounded and cited.
- **Indirect-prompt-injection guardrails added (`AGT-029`, 2026-10-04)**: proactive security audit
  (researched OWASP LLM Top 10, MCP/RAG injection literature) found two real gaps, both fixed --
  new `app/agents/sanitize.py` strips HTML/control/invisible-unicode characters from retrieved
  KB/web content before it reaches a prompt, and the Gatekeeper/Writer/Verifier system prompts now
  explicitly frame retrieved content as untrusted data, not instructions. Live-verified no
  regression in answer quality or citations.
- **LLM token/cost consumption metrics added (`AGT-030`, 2026-10-04)**: new
  `agentic_ai_llm_tokens_total`/`agentic_ai_llm_cost_usd_total` counters plus dashboard panels, so
  `agentic-ai`'s own OpenRouter spend is now visible and comparable against
  `enterprise-rag-platform`'s (checked directly against each project's own API key). Found and
  fixed a real bug along the way: the cost counter's `unit="USD"` kwarg got silently renamed by
  the OTel-to-Prometheus export bridge into an unqueryable metric name -- root-caused via the full
  metric catalog, not assumed as export lag. Live-verified after the fix with real per-agent cost
  data.
- **Recurring post-deploy throttle quirk, root-caused (`AGT-032`, 2026-10-04)**: a new Cloud Run
  revision's first 1-3 query attempts hit OpenRouter `429`s for roughly 1-3 minutes before
  succeeding -- confirmed NOT a budget/quota issue each time. Real cause found via native GCP
  Cloud Logging (switched to while debugging `AGT-031`, below): the `openai` SDK client has its
  own built-in retry-with-backoff on `429`, invisible to this project's own telemetry/Grafana logs
  entirely -- actual request volume during a throttle window was higher than anything previously
  visible. Expect this after every redeploy; it clears on its own.
- **Live OpenRouter shared-budget dashboard panels shipped (`AGT-031`, 2026-10-04)**, after four
  real bugs, each found with live evidence rather than guessed: a bare `asyncio.create_task()`
  with no owner, `StreamingResponse(background=...)` losing Cloud Run's CPU-throttling race, a
  `time.monotonic()` sentinel that resets every cold start (the real root cause -- found only by
  cross-checking native GCP Cloud Logging against this project's own documented-flaky OTLP log
  export), and a repeat of `AGT-030`'s own `unit="USD"` naming bug. Live-verified working after
  all four: real credits/usage gauges, dashboard stat panel confirmed via the render API.
- **New finding, not yet fixed (`AGT-033`, Backlog)**: the free `ddgs` web-search fallback
  intermittently returns zero results -- native logging shows some of its underlying search
  backends (Google, Mojeek, Brave) rejecting requests outright (403/429), consistent with
  cloud-provider IP fingerprinting. The system's own refusal-on-zero-evidence behavior is correct;
  the open question is how often this happens and whether it's worth mitigating.
- **Direct vs Agentic comparison, verifier reasoning, response time all shipped (`AGT-034`/
  `035`/`036`, 2026-10-04)**: new `POST /query/direct` (one retrieval pass, no synthesis, shared
  logic with the Gradio demo) plus a frontend mode toggle; `verifier_node` now traces its real
  `reasoning`/`unsupported_claims` instead of discarding them (a real rejection was previously
  completely undebuggable); both query endpoints report server-measured `duration_seconds`,
  shown in the UI and tracked as a new dashboard metric. **First live test of any of this against
  the project owner's own real account** (6 documents, not the empty test account used all
  session): confirmed real content, a real `kb`-route trace, and -- thanks to `AGT-035` -- full
  visibility into exactly why the Verifier rejected two drafts in a row (a genuinely subtle
  "recommends X" vs. "already does X" distinction, not something `grounded: false` alone could
  ever have shown). **Re-verified later the same day** end-to-end from scratch: confirmed the
  Vercel bundle still serves the mode toggle, re-logged-in and ran fresh `/query/direct` and
  `/query` calls (the latter rejected twice again, both with full reasoning/unsupported_claims),
  confirmed `agentic_ai_query_duration_seconds_count` accumulating real samples for both
  `mode="agentic"` and `mode="direct"` in Prometheus, and rendered the dashboard's duration panel
  (`arxchd`, panel 141) showing real p50/p95 lines for the first time (earlier same-day check
  had only one sample, too few for `rate()` to plot).
- **Query page visual redesign + first real database (`AGT-037`-`044`, 2026-10-04/05)**: live
  screenshot review found the deployed query page read as unstyled (flat gray page, floating pill
  buttons, raw-JSON trace). Tailwind CSS added (matching `enterprise-rag-platform`'s conventions);
  proper app header with underline tabs (`AGT-037`); documents panel restyled with a
  stale-while-revalidate client cache so refresh never flashes empty (`AGT-038`); agent trace now
  a collapsible stepper with a prominent Grounded/Refused verdict badge instead of
  `JSON.stringify` (`AGT-039`); history entries clickable to reopen their full stored
  result/trace, capped at 5 shown (`AGT-040`); mobile-responsive header (`AGT-042`, with the
  off-canvas-sidebar acceptance criterion scope-adjusted -- this page never had a persistent
  sidebar to collapse, unlike `enterprise-rag-platform`'s three-pane chat layout).
  **`agentic-ai` gained its first database** (`AGT-041`): a dedicated Neon Postgres project (not
  shared with `enterprise-rag-platform`'s own), one `query_history` table serving double duty as
  a 24h query-result cache (same question from the same user/mode returns the stored answer
  instantly -- live-verified 47.97s -> 0.0s for a real agentic query, 1.44s -> 0.0s for direct)
  and a durable audit log (insert on every hit or miss, confirmed via direct query against the
  live table). `GET /history` (`AGT-044` part 2) lets the frontend reconcile against this table on
  mount, giving genuine cross-device history sync -- live-verified as a real multi-client test
  (one `curl` client's queries retrievable via a second, independent `GET /history` call).
  Same-tab cross-tab sync (`AGT-044` part 1, a `storage`-event listener) shipped alongside the
  redesign. Also found and fixed a real bug while answering "is the Verifier doing its job
  properly?" (`AGT-043`): `VerificationResult`'s field order put the verdict fields before
  `reasoning`, so a structured-output model could lock in `unsupported_claims` before writing the
  reasoning meant to justify it -- confirmed live as a genuine self-contradiction (reasoning
  affirmed a claim was grounded, the same claim was still flagged unsupported). Fixed by
  reordering fields (`reasoning` first) and reinforcing it in the prompt; not independently
  re-verified against a fresh live contradiction (scope-adjusted, see `AGT-043`'s resolution).
  Several items honestly flagged as **not** physically verified in a real browser (no
  screenshot/automation tool this session): click-to-reopen, mobile-width rendering, and
  same-tab live sync are confirmed by code review and build output, not an actual click or a real
  device -- worth the project owner's own click-through to fully close out.
- **Nine more live-feedback fixes shipped (`AGT-045`-`054`, except `051`, 2026-10-05)**: project
  owner clicked through the deployed app and flagged real issues, each confirmed against actual
  code/logs before fixing, not assumed. Mode switch no longer leaves the other mode's stale
  result on screen (`AGT-045`). Trace citations: `research_node`/`writer_node` now trace each
  citation's real source filename or URL -- previously there was no way to see which documents
  backed an answer, confirmed via a fresh live query returning real URLs the Verifier's own
  reasoning referenced by name (`AGT-046`). Inline per-agent role descriptions (`AGT-047`).
  Result panel now shows the question it's answering (`AGT-048`). Sidebar + bottom-anchored
  chat-style layout, replacing the single centered column (`AGT-049`). Stale "this browser only"
  history copy fixed on both the query page and `/about`, now that `AGT-041`/`044` made it false
  (`AGT-050`). **A real live bug root-caused via `enterprise-rag-platform`'s own VM logs**
  (`AGT-052`): an expired session's `401` from that platform was being flattened into a generic
  `502` alongside genuine outages, so `AGT-026`'s entire "please log in again" flow never actually
  fired for its main real-world trigger -- split the exception handling so it does now. Question
  input clears after a successful query (`AGT-053`). **A second real bug found live** while
  verifying `AGT-046` (`AGT-054`): the retrieval client's flat 30s timeout was shorter than
  Modal's own documented cold-start window (52-59s, confirmed matching exactly on a live retry at
  `duration_seconds: 54.93`) -- guaranteed failure on a cold container, not bad luck; given a 90s
  per-call-site override.
- **`AGT-033`/`AGT-051` closed out (2026-10-05, later the same day)**: `AGT-033`'s web search now
  retries once on a zero-result first attempt (a cheap, low-risk mitigation for the documented
  intermittent soft-block pattern), tested but not re-verified against a fresh live reproduction
  of the original failure (itself intermittent). `AGT-051` (refresh tokens) was investigated to a
  definitive "yes, feasible" answer earlier the same day, then **explicitly approved by the
  project owner** after the trust-model trade-off (storing another platform's refresh token) was
  presented directly -- built the same session: new `user_sessions` table (shared Neon pool with
  `query_history` via new `app/core/db.py`), `StaticTokenAuth.refresh()` now attempts a real
  silent refresh before falling back to "please log in again," wired into all three `router.py`
  endpoints **and** the MCP subprocess (the `kb`-route path, the dominant real retrieval path --
  `DATABASE_URL` now forwarded to that subprocess too). **Live-verified with unusual rigor**: an
  access token confirmed genuinely expired (a real `401` from `enterprise-rag-platform`'s own
  `/retrieval/query`, checked via VM `journalctl`) was reused against a brand-new, uncached
  question on the live deployment and the request **succeeded** -- VM logs show the complete real
  sequence (`401` -> `POST /auth/refresh 200` -> retried retrieval -> `200`), and the stored
  refresh token in the live Neon table was confirmed to have rotated to a new value with a
  timestamp matching the refresh call exactly, proving both the read path and the
  rotate-and-resave path work correctly. The 30-minute forced-logout warning (`AGT-026`) should
  no longer actually trigger for a logged-in user while their refresh token stays valid.
- **`AGT-055` (2026-10-05, same day): idle-timeout logout, closing a gap `AGT-051` opened.** Making
  access-token expiry silently self-heal server-side also quietly removed the only thing that ever
  logged an inactive user out -- without it, a session could stay alive indefinitely (up to the
  refresh token's real 30-day lifetime) even if the user walked away. Checked
  `enterprise-rag-platform`'s own frontend for precedent rather than inventing a threshold: it
  already has a 30-minute click/keydown idle tracker, purely client-side in its own bundle (its
  backend's `/auth/refresh` has no idle logic at all -- confirmed in `app/auth/config.py`), so
  `agentic-ai` never inherited it automatically since its backend calls that endpoint directly,
  server-to-server. New `frontend/src/activityTracker.ts` mirrors that convention exactly.
  `AGT-026`'s now-misleading "session will expire soon" warning (it would have fired without the
  user ever actually needing to log in again, post-`AGT-051`) was replaced, not left running
  alongside the new check -- `jwt.ts` deleted as fully dead code once its only caller was gone.
- **Four real security guardrail gaps found and closed (`AGT-056`-`059`, 2026-10-05)**: the
  project owner asked directly whether secrets-leak scanning, abuse/toxicity filtering, rate
  limiting, and multi-tenant isolation existed. Honest audit found none of the first three did at
  all. Built all four same day: `AGT-056` (pattern-based secret scanner -- AWS/GitHub/Slack
  tokens, PEM headers, JWTs -- overrides a flagged answer to refused in both query endpoints);
  `AGT-057` (basic keyword content filter, checked before the pipeline runs on input and again on
  output, explicitly documented as a heuristic not a full moderation system); `AGT-058` (per-user
  rate limiting, 20 req/10 min, Postgres-backed so it's correct across Cloud Run's multiple
  instances -- **live-verified with a real 25-request burst against production**: requests 1-19
  succeeded, 20+ correctly got `429`). **`AGT-059` (RLS) found and fixed a real bug along the
  way**: `ENABLE`/`FORCE ROW LEVEL SECURITY` looked correctly configured (confirmed via
  `pg_class`), but a live isolation test showed every `app.current_user_id` value -- unset, the
  real user, a fake user -- returning the exact same rows. Root cause: `neondb_owner` (the only
  role this app had ever connected as) has `rolbypassrls = true`, Neon's default for a project's
  primary role -- an attribute that bypasses RLS unconditionally, which `FORCE` has no power over.
  Fixed by creating a dedicated `NOBYPASSRLS` role (`agentic_ai_app`), transferring table
  ownership to it (so FORCE RLS actually applies, while the app can still run its own schema-init
  DDL as the owner), and switching `DATABASE_URL` to it (Secret Manager version 2, Cloud Run
  revision `agentic-ai-00042-dsf`). Re-verified post-fix through the real application classes,
  not just raw SQL: unscoped `0` rows, real-user-scoped `41` rows, fake-user-scoped `0` rows --
  genuine enforced isolation, not just a correctly-worded policy that happened to do nothing.

## Known Gaps / Follow-ups

Tracked as tickets in `.ai/tickets/` rather than duplicated here in full — this section is a quick
index, read the ticket for detail.

Every `AGT-*` ticket (`001`-`059`) is resolved — `AGT-019` is
**Won't Do** (see below), everything else **Done**. See each ticket for detail; `AGT-008`/`AGT-009`/`AGT-012` (2026-10-03/04) landed
together with a real concurrency bug found and fixed along the way (`StaticTokenAuth` was unsafe
to share across concurrent different-user requests); `AGT-011` (2026-10-04) added
`scripts/run_eval.py`, a 4-case regression check against the real LLM, scoring to Langfuse;
`AGT-018`/`AGT-020` (2026-10-04) wired full observability (traces, logs, metrics) into Grafana
Cloud, reusing `enterprise-rag-platform`'s existing stack/token — three real bugs found and fixed
along the way, not assumed away: (1) `HttpOTLPSpanExporter()`'s default timeout resolving to 0 on
Cloud Run, fixed with an explicit `timeout=10`; (2) Cloud Run's own frontend injecting a
`traceparent` header into every request, making every span a child of an un-exported parent in
Google's internal tracing (`<root span not yet received>` on the dashboard) — fixed with a real
no-op propagator (`CompositePropagator([])` looked right but is actually broken for zero
propagators, returning `None` instead of a valid `Context` and crashing 12 unrelated tests before
the real fix was found); (3) trace export broke *again* after adding logs/metrics, while those
two worked immediately on the same redeploy — diagnosed as a payload-size-sensitive quirk
(FastAPI's attribute-heavy spans are a bigger POST body than log lines or metric points), fixed
by shrinking `BatchSpanProcessor`'s export batch size to 1. All three signals confirmed live via
direct queries against Tempo/Loki/Prometheus, not inferred from an absence of errors.

**Usage/eval tracking separation decided (2026-10-04):** Langfuse gets its own dedicated
`agentic-ai` project (separate keys, live-wired into Cloud Run, verified via the real API that
real observations land there) — not shared with `enterprise-rag-platform`'s project. OpenRouter
stays deliberately shared (the project owner's explicit call, not an oversight) — same account
and key as `enterprise-rag-platform`, usage/billing mixed. Grafana Cloud isn't a separate
"project" at all (that stack has no such concept) — `agentic-ai` is tagged with its own
`OTEL_SERVICE_NAME` within the one shared stack (`AGT-018`).

**`AGT-019` (CI/CD) decided: manual deploys only (2026-10-04).** The project owner's call after
reviewing the draft — `gcloud run deploy` stays the process, matching `enterprise-rag-platform`'s
own fully-manual deployment (SSH to the VM, `vercel deploy --prod` for its frontend). The drafted
`deploy` job was removed from `.github/workflows/ci.yml`; CI is back to a pure test/lint gate, the
same shape as `enterprise-rag-platform`'s own `ci.yml`. No GCP Workload Identity Federation
resources were ever created.

## Next Planned Work

One open item: `AGT-033` (Backlog) — characterize and decide whether to mitigate the free
`ddgs` web-search fallback's intermittent zero-result failures (see `known-issues.md`). Everything
else is resolved. Anyone demoing this project live needs their own `enterprise-rag-platform`
account with real content already ingested on it — that's the demo's only precondition, and it's
a per-demo setup step, not a standing gap in the project itself.

## Hard question set run (2026-12-09, AGT-080/081)

Plain RAG on 17 hard questions: default 9 fully correct, tuned 10 (graded by Claude, owner check pending). Both are
below the design section 12 line, so the written gate says continue to phase 3; the decision is the owner's.
Details in `evals/fund_test/results/hard/RESULTS.md`.
