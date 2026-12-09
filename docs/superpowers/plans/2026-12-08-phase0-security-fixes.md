# Phase 0 Security Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or
> superpowers:subagent-driven-development) to implement this plan task-by-task. Steps use checkbox
> (`- [ ]`) syntax for tracking.

**Goal:** Close two access-control flaws before any other work (AGT-060, ERP-117).

**Architecture:** The agent never trusts an identity it has not had confirmed by the document
platform, and binds silent renewal to the exact token it issued. The platform never uses a
client-supplied filename as a path.

**Tech Stack:** Python 3.12, FastAPI, httpx, asyncpg, pytest, `uv`.

**Spec:** `docs/superpowers/specs/2026-12-08-unified-agentic-rag-design.md` section 7.

## Global Constraints
- `uv` only; no new dependencies; never log or commit tokens or secrets.
- Test first. One Conventional Commit per task, on branches `agt-060` and `erp-117` from `develop`.
- Leave the owner's uncommitted `.env.example` and `app/core/config.py` changes out of commits.
- No push or deploy without the owner's go-ahead.
- Ticket text stays free of exploit detail until the fix is deployed.

## Review Focus
- An expired but genuine session still renews silently (AGT-051 behaviour is kept).
- Platform unreachable during verification: 502, never stored data and never a 401.
- A token the agent did not issue (client logged in at the platform directly) gets no silent renewal.
- Rows already in `user_sessions` are unusable after the change: users simply log in again.
- Non-ASCII, very long and dot-only filenames upload without a server error.

---

### Task 1: Bind silent renewal to the issued token (AGT-060)

**Files:** modify `app/core/session_store.py`, `app/rag_client/auth.py`, the `/auth/login` handler in
`app/api/router.py`; tests `tests/core/test_session_store.py`, `tests/rag_client/test_auth.py`,
`tests/api/test_auth.py`.

**Interfaces:**
- Produces: `session_key(access_token: str) -> str` in `app/core/session_store.py`, the SHA-256 hex
  of the whole token. `save_refresh_token`, `get_refresh_token` and `delete` take this key where they
  took a user ID. Existing table and row-level security keep working with the key as the value.

- [ ] Write `test_forged_token_with_another_users_sub_cannot_refresh`: store a refresh token for
      token A; build `StaticTokenAuth` with token B carrying the same `sub`; assert `refresh()` raises
      `RagPlatformAuthError`, the platform's `/auth/refresh` is never called, and A's row remains.
- [ ] Write `test_issued_token_still_refreshes`: same store, token A; assert new tokens returned.
- [ ] Run `uv run pytest tests/rag_client/test_auth.py -v`; the first test fails.
- [ ] Implement: key by `session_key(self._access_token)`, remembering the original key so rotation
      writes back to it; login saves under the same key.
- [ ] Run `uv run pytest -q`; all pass. Commit `fix: bind silent session renewal to the issued token`.

### Task 2: Verify the session before returning stored data (AGT-060)

**Files:** create `app/rag_client/verify.py`; modify `app/api/router.py` (`/history`, `/query`,
`/query/direct`); tests `tests/rag_client/test_verify.py`, `tests/api/test_router.py`.

**Interfaces:**
- Consumes: `StaticTokenAuth` from Task 1.
- Produces: `async def verified_user_id(auth: StaticTokenAuth, http: httpx.AsyncClient) -> str`.
  Calls `GET /auth/me` with the access-token cookie; on 401 calls `auth.refresh()` once and retries;
  returns the `id` from the response. Raises `RagPlatformAuthError` (rejected) or
  `RagPlatformRetrievalError` (unreachable or other status).

- [ ] Tests: forged token gets 401 from `/history`, `/query` and `/query/direct` and
      `list_recent`/`lookup` are never called; platform down gives 502; a valid token gets its own
      history; the ID used is the one from `/auth/me`, not the token's `sub`.
- [ ] Run them; they fail. Implement; use the verified ID for cache, history and rate limiting.
- [ ] `/history` limit becomes `Query(5, ge=1, le=50)`, with a test that 1000 gives 422.
- [ ] `uv run pytest -q`, `uv run ruff check app tests`, `uv run mypy app`: all clean.
      Commit `fix: verify the session before serving stored data`.

### Task 3: Never build a path from the uploaded filename (ERP-117)

**Files:** repository `enterprise-rag-platform`: modify `app/ingestion/router.py` (`upload_pdf`);
test `tests/ingestion/test_router.py`.

**Interfaces:**
- Produces: `safe_filename(name: str) -> str` in `app/ingestion/filenames.py`: last path component
  only (both `/` and `\`), control characters removed, at most 200 characters keeping `.pdf`,
  `"upload.pdf"` when nothing usable remains. The temporary file is always `tmp_dir / "upload.pdf"`;
  the safe name is used only as the display name.

- [ ] Unit tests for `safe_filename`: `"../../x.pdf"` -> `"x.pdf"`, `"/etc/x.pdf"` -> `"x.pdf"`,
      `"..\\..\\x.pdf"` -> `"x.pdf"`, `".."` -> `"upload.pdf"`, a 400-character name -> 200.
- [ ] Router test: upload named `../../escape.pdf` is accepted, nothing is written outside the
      temporary folder, and the stored document is named `escape.pdf`.
- [ ] Run them; they fail. Implement. `uv run pytest tests/ingestion -v`
      (needs local Postgres and Redis). Commit `fix: sanitise uploaded filenames`.

### Task 4: Record and deploy
- [ ] Create tickets `AGT-060.md` and `ERP-117.md` from each repo's template; write the session log
      and update `current-state.md` in both repositories.
- [ ] Ask the owner for go-ahead, then deploy the agent first (larger risk), then the platform.
- [ ] Verify live with two throwaway accounts that one cannot read the other's history, and that a
      normal login, query and upload still work.
