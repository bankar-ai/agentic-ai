"""Query API: runs the agent graph and streams its trace as SSE, one `step` event per agent as
it actually finishes (AGT-008: via `graph.astream(..., stream_mode="updates")`), followed by one
`result` event once the graph reaches an end state.
"""

import json
import logging
import sys
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from langgraph.graph.state import CompiledStateGraph

from app.agents.direct_query import DirectQueryResult, run_direct_query
from app.agents.research import KnowledgeBaseUnavailable
from app.agents.schemas import GraphState, UserSession
from app.api.schemas import QueryRequest
from app.core.config import get_settings
from app.core.content_filter import is_flagged
from app.core.openrouter_budget import maybe_record_openrouter_budget
from app.core.query_cache import (
    HistoryEntry,
    QueryCache,
    get_query_cache,
)
from app.core.query_metrics import (
    record_query_duration,
    record_query_outcome,
    record_retry_count,
)
from app.core.rate_limiter import get_rate_limiter
from app.core.secret_scan import find_likely_secret
from app.core.session_store import SessionStore, get_session_store
from app.core.tracing import get_tracer
from app.graph.build import build_graph
from app.rag_client.auth import RagPlatformAuthError, StaticTokenAuth
from app.rag_client.documents import (
    DocumentListResult,
    RagPlatformDocumentsClient,
    RagPlatformDocumentsError,
)
from app.rag_client.retrieval import (
    RagPlatformRetrievalClient,
    RagPlatformRetrievalError,
)
from app.rag_client.shared_client import get_shared_rag_platform_client
from app.rag_client.verify import verified_user_id

_BEARER_PREFIX = "Bearer "


def extract_user_session(authorization: str | None, csrf_token: str | None) -> UserSession | None:
    """Build a `UserSession` from the request's headers, or None if either is absent/malformed
    (AGT-013/AGT-006) -- a logged-in caller needs BOTH `Authorization: Bearer <access-token>` and
    `X-RAG-CSRF-Token: <csrf-token>` (the platform's post-ERP-116 cookie+CSRF contract requires
    both; see `app/rag_client/auth.py`'s module docstring). There is no anonymous fallback: every
    caller must bring their own `enterprise-rag-platform` account, so a missing/malformed header
    here means the caller is not logged in, and the endpoint below rejects the request.
    """
    if authorization and authorization.startswith(_BEARER_PREFIX) and csrf_token:
        return UserSession(access_token=authorization[len(_BEARER_PREFIX) :], csrf_token=csrf_token)
    return None

logger = logging.getLogger(__name__)

router = APIRouter(tags=["query"])

# `sys.executable`, not a bare "python": the MCP server subprocess must run under the same
# interpreter/venv as this app, not whatever `python` happens to be first on PATH.
MCP_SERVER_COMMAND = [sys.executable, "-m", "app.mcp_server.server"]


def get_graph(user_session: UserSession, session_store: SessionStore | None = None):
    """Build the compiled orchestration graph from current settings, scoped to `user_session`.

    `user_session` (AGT-013/AGT-006): a logged-in end user's RAG-platform session. There is no
    anonymous/service-account fallback -- every query runs as a real `enterprise-rag-platform`
    account, via `StaticTokenAuth`. The Gatekeeper's own exploratory search and Research's MCP
    subprocess call both use this same identity (see `app/graph/build.py`'s `research_node`).

    `session_store` (AGT-051, optional): when provided, `StaticTokenAuth` can silently refresh an
    expired session instead of failing -- plain `get_graph(user_session)` (every existing test's
    call shape) keeps the pre-AGT-051 "no silent refresh" behavior.

    A thin, separately-mockable seam: tests patch this function rather than the graph internals.
    """
    settings = get_settings()

    from app.agents.llm import get_model
    from app.rag_client.auth import StaticTokenAuth
    from app.rag_client.retrieval import RagPlatformRetrievalClient
    from app.rag_client.shared_client import get_shared_rag_platform_client

    model = get_model(settings)
    # AGT-009: one client reused across every request, not a fresh one per call -- safe only
    # because StaticTokenAuth no longer stores per-user state on it (see app/rag_client/auth.py).
    http_client = get_shared_rag_platform_client()
    auth = StaticTokenAuth(user_session.access_token, user_session.csrf_token, session_store, http_client)
    retrieval_client = RagPlatformRetrievalClient(settings.rag_platform_base_url, auth, http_client)
    tracer = get_tracer(settings)
    return build_graph(model, retrieval_client, MCP_SERVER_COMMAND, settings.max_verification_retries, tracer)


async def _require_user_id(user_session: UserSession) -> str:
    """Who the platform says this caller is (AGT-060), or the matching HTTP error."""
    session_store = await get_session_store(get_settings().database_url)
    http_client = get_shared_rag_platform_client()
    auth = StaticTokenAuth(user_session.access_token, user_session.csrf_token, session_store, http_client)
    try:
        return await verified_user_id(auth, http_client)
    except RagPlatformAuthError:
        raise HTTPException(
            status_code=401,
            detail="Your enterprise-rag-platform session has expired. Please log in again.",
        ) from None
    except RagPlatformRetrievalError:
        logger.exception("Could not verify the caller's session")
        raise HTTPException(status_code=502, detail="enterprise-rag-platform is unavailable.") from None


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _record_history_safely(cache: QueryCache, **kwargs) -> None:
    """A history-write failure must never break the query response the user is actually waiting
    on (AGT-041) -- logged and swallowed, not raised."""
    try:
        await cache.record(**kwargs)
    except Exception:
        logger.exception("Failed to record query history (non-fatal)")


async def _event_stream(
    graph: CompiledStateGraph,
    query: str,
    user_session: UserSession | None = None,
    cache: QueryCache | None = None,
    user_id: str | None = None,
) -> AsyncIterator[str]:
    # AGT-057: checked before the cache lookup or anything else -- a flagged query never spends
    # an LLM call, never gets cached, never reaches the pipeline at all.
    if is_flagged(query):
        record_query_outcome("refused")
        record_query_duration("refused", "agentic", 0.0)
        yield _format_sse("result", {
            "final_answer": None,
            "refused": True,
            "duration_seconds": 0.0,
        })
        return

    # AGT-041: a cache hit replays the stored trace/result with no LLM/retrieval work at all --
    # checked before anything else, so a repeat question is near-instant.
    if cache is not None and user_id is not None:
        cached = await cache.lookup(user_id, "agentic", query)
        if cached is not None:
            for step in cached.trace:
                yield _format_sse("step", step)
            record_query_outcome("refused" if cached.refused else "completed")
            record_query_duration("refused" if cached.refused else "completed", "agentic", 0.0)
            await _record_history_safely(
                cache,
                user_id=user_id,
                mode="agentic",
                question=query,
                answer=cached.answer,
                refused=cached.refused,
                trace=cached.trace,
                source_filename=None,
                duration_seconds=0.0,
                served_from_cache=True,
            )
            yield _format_sse("result", {
                "final_answer": None if cached.refused else cached.answer,
                "refused": cached.refused,
                "duration_seconds": 0.0,
            })
            return

    initial_state: GraphState = {
        "query": query, "user_session": user_session, "gatekeeper_decision": None, "evidence": [],
        "draft": None, "verification": None, "retry_count": 0, "final_answer": None, "refused": False,
        "trace": [],
    }
    # AGT-036: start of this generator to the final event -- the authoritative, server-side
    # duration (excludes client network overhead a browser-side stopwatch would include).
    start_time = time.monotonic()
    # The 200 status and headers are already sent once this generator starts, so a failure here
    # can't become an HTTP error status -- it must surface as an explicit `error` event instead of
    # the stream ending silently with an empty body. Any `step` events already yielded before the
    # failure stay sent -- that's the point of streaming: partial progress is still progress.
    final_state = initial_state
    try:
        async for chunk in graph.astream(initial_state, stream_mode="updates"):
            for node_state in chunk.values():
                final_state = node_state
                yield _format_sse("step", node_state["trace"][-1])
    except RagPlatformAuthError:
        # AGT-052: a session that expired or was rejected mid-query is a *specific*, expected
        # condition (StaticTokenAuth.refresh() raises exactly this when it can't silently renew a
        # caller-supplied token) -- distinct from a genuine outage, and the frontend needs to tell
        # them apart to show "please log in again" instead of a generic failure. No stack trace
        # logged: this isn't a bug, just an expected rejection.
        record_query_outcome("error")
        record_query_duration("error", "agentic", time.monotonic() - start_time)
        yield _format_sse("error", {
            "type": "RagPlatformAuthError",
            "message": "Your enterprise-rag-platform session has expired. Please log in again.",
        })
        return
    except RagPlatformRetrievalError as exc:
        # Upstream response bodies stay in the server log, not in the client-facing message.
        logger.exception("RAG platform unavailable while answering query")
        record_query_outcome("error")
        record_query_duration("error", "agentic", time.monotonic() - start_time)
        yield _format_sse("error", {
            "type": type(exc).__name__,
            "message": "The knowledge base (enterprise-rag-platform) is unavailable.",
        })
        return
    except KnowledgeBaseUnavailable:
        # AGT-012: the MCP subprocess's own ToolError/MCPError, mapped to a legible type/message
        # instead of leaking "ToolError" (or similar) straight to the client.
        logger.exception("Knowledge-base MCP tool call failed while answering query")
        record_query_outcome("error")
        record_query_duration("error", "agentic", time.monotonic() - start_time)
        yield _format_sse("error", {
            "type": "KnowledgeBaseUnavailable",
            "message": "The knowledge base is temporarily unavailable. Please try again shortly.",
        })
        return
    except Exception as exc:
        # Unexpected failures: report the type only; details stay in the server log.
        logger.exception("Agent graph failed while answering query")
        record_query_outcome("error")
        record_query_duration("error", "agentic", time.monotonic() - start_time)
        yield _format_sse("error", {"type": type(exc).__name__, "message": "Query failed; see server logs for details."})
        return
    # AGT-056/057: a final, output-side check -- the Verifier's "grounded" only means "supported
    # by evidence," not "safe to show." Checked before the answer is recorded to history/cache or
    # sent to the caller, so a flagged/secret-containing answer never persists or reaches the user.
    if final_state["final_answer"] and (
        find_likely_secret(final_state["final_answer"]) or is_flagged(final_state["final_answer"])
    ):
        final_state["final_answer"] = None
        final_state["refused"] = True
    outcome = "refused" if final_state["refused"] else "completed"
    duration_seconds = time.monotonic() - start_time
    record_query_outcome(outcome)
    record_retry_count(final_state.get("retry_count", 0))
    record_query_duration(outcome, "agentic", duration_seconds)
    if cache is not None and user_id is not None:
        await _record_history_safely(
            cache,
            user_id=user_id,
            mode="agentic",
            question=query,
            answer=final_state["final_answer"] or "",
            refused=final_state["refused"],
            trace=final_state["trace"],
            source_filename=None,
            duration_seconds=duration_seconds,
            served_from_cache=False,
        )
    yield _format_sse("result", {
        "final_answer": final_state["final_answer"],
        "refused": final_state["refused"],
        "duration_seconds": duration_seconds,
    })


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness check for Grafana Cloud Synthetic Monitoring (AGT-022) -- deliberately does
    nothing but confirm the process is up: no auth, no LLM call, no RAG-platform round trip, so
    probing it every 5 minutes costs nothing against either's quota.
    """
    return {"status": "ok"}


@router.get("/history")
async def history(
    authorization: str | None = Header(default=None),
    x_rag_csrf_token: str | None = Header(default=None),
    limit: int = Query(5, ge=1, le=50),
) -> list[HistoryEntry]:
    """The caller's own most recent queries, newest first (AGT-044 part 2) -- server-side, so two
    devices (or a second tab) logged into the same account see the same recent history, not just
    whatever each browser's own `localStorage` happens to hold. Empty list (not an error) when
    `DATABASE_URL` isn't configured -- the frontend's `localStorage` list is the fallback, not
    something this endpoint needs to guarantee.
    """
    user_session = extract_user_session(authorization, x_rag_csrf_token)
    if user_session is None:
        raise HTTPException(
            status_code=401,
            detail="Log in with your enterprise-rag-platform account (Authorization + X-RAG-CSRF-Token headers) to use this service.",
        )
    user_id = await _require_user_id(user_session)
    cache = await get_query_cache(get_settings().database_url)
    if cache is None:
        return []
    return await cache.list_recent(user_id, limit=limit)


@router.get("/documents")
async def documents(
    authorization: str | None = Header(default=None),
    x_rag_csrf_token: str | None = Header(default=None),
    limit: int = 50,
    offset: int = 0,
) -> DocumentListResult:
    """List the caller's own successfully ingested `enterprise-rag-platform` documents (AGT-025)
    -- lets them see what's actually in their knowledge base before asking a question. Read-only
    proxy of that platform's own `GET /documents`; no upload/delete capability here.
    """
    user_session = extract_user_session(authorization, x_rag_csrf_token)
    if user_session is None:
        raise HTTPException(
            status_code=401,
            detail="Log in with your enterprise-rag-platform account (Authorization + X-RAG-CSRF-Token headers) to use this service.",
        )
    settings = get_settings()
    session_store = await get_session_store(settings.database_url)
    auth = StaticTokenAuth(
        user_session.access_token, user_session.csrf_token, session_store, get_shared_rag_platform_client()
    )
    client = RagPlatformDocumentsClient(settings.rag_platform_base_url, auth, get_shared_rag_platform_client())
    try:
        return await client.list_documents(limit=limit, offset=offset)
    except RagPlatformAuthError:
        # AGT-052: a specific, expected condition (expired/rejected session) -- 401, not 502, so
        # the frontend's existing `response.status === 401` handling catches it correctly.
        raise HTTPException(
            status_code=401,
            detail="Your enterprise-rag-platform session has expired. Please log in again.",
        ) from None
    except RagPlatformDocumentsError as exc:
        raise HTTPException(status_code=502, detail=f"enterprise-rag-platform is unavailable: {exc}") from None


@router.post("/query/direct")
async def query_direct(
    request: QueryRequest,
    authorization: str | None = Header(default=None),
    x_rag_csrf_token: str | None = Header(default=None),
) -> DirectQueryResult:
    """Run one retrieval pass and return the top chunk verbatim, no synthesis (AGT-034).

    The baseline the full Gatekeeper->Research->Writer->Verifier pipeline (`POST /query`) is
    compared against -- same auth contract, same shared retrieval logic as the local Gradio demo
    (`app/agents/direct_query.py`), just without the agent graph around it.
    """
    user_session = extract_user_session(authorization, x_rag_csrf_token)
    if user_session is None:
        raise HTTPException(
            status_code=401,
            detail="Log in with your enterprise-rag-platform account (Authorization + X-RAG-CSRF-Token headers) to use this service.",
        )
    # AGT-057: checked before the cache lookup or the retrieval call -- a flagged query never
    # gets recorded or searched for.
    if is_flagged(request.query):
        record_query_outcome("refused")
        record_query_duration("refused", "direct", 0.0)
        return DirectQueryResult(text=None, source_filename=None, duration_seconds=0.0)

    settings = get_settings()
    user_id = await _require_user_id(user_session)

    # AGT-058: checked before the cache lookup or the retrieval call.
    rate_limiter = await get_rate_limiter(settings.database_url)
    if rate_limiter is not None and not await rate_limiter.check_and_record(user_id):
        raise HTTPException(status_code=429, detail="Too many requests -- please slow down and try again shortly.")

    cache = await get_query_cache(settings.database_url)

    # AGT-041: a cache hit skips the retrieval call entirely.
    if cache is not None:
        cached = await cache.lookup(user_id, "direct", request.query)
        if cached is not None:
            record_query_outcome("refused" if cached.refused else "completed")
            record_query_duration("refused" if cached.refused else "completed", "direct", 0.0)
            await _record_history_safely(
                cache,
                user_id=user_id,
                mode="direct",
                question=request.query,
                answer=cached.answer,
                refused=cached.refused,
                trace=[],
                source_filename=cached.source_filename,
                duration_seconds=0.0,
                served_from_cache=True,
            )
            return DirectQueryResult(
                text=None if cached.refused else cached.answer,
                source_filename=cached.source_filename,
                duration_seconds=0.0,
            )

    session_store = await get_session_store(settings.database_url)
    auth = StaticTokenAuth(
        user_session.access_token, user_session.csrf_token, session_store, get_shared_rag_platform_client()
    )
    client = RagPlatformRetrievalClient(settings.rag_platform_base_url, auth, get_shared_rag_platform_client())
    start_time = time.monotonic()
    try:
        result = await run_direct_query(client, request.query)
    except RagPlatformAuthError:
        # AGT-052: a specific, expected condition (expired/rejected session) -- 401, not 502, so
        # the frontend's existing `response.status === 401` handling catches it correctly.
        record_query_duration("error", "direct", time.monotonic() - start_time)
        raise HTTPException(
            status_code=401,
            detail="Your enterprise-rag-platform session has expired. Please log in again.",
        ) from None
    except RagPlatformRetrievalError as exc:
        record_query_duration("error", "direct", time.monotonic() - start_time)
        raise HTTPException(status_code=502, detail=f"enterprise-rag-platform is unavailable: {exc}") from None
    # AGT-056/057: output-side check -- Direct RAG shows raw retrieved text verbatim, which is
    # exactly the case most likely to surface a secret or flagged content straight from an
    # ingested document, with no Writer/Verifier step in between to catch it.
    if result.text and (find_likely_secret(result.text) or is_flagged(result.text)):
        result = result.model_copy(update={"text": None, "source_filename": None})
    duration_seconds = time.monotonic() - start_time
    outcome = "completed" if result.text is not None else "refused"
    record_query_outcome(outcome)
    record_query_duration(outcome, "direct", duration_seconds)
    if cache is not None:
        await _record_history_safely(
            cache,
            user_id=user_id,
            mode="direct",
            question=request.query,
            answer=result.text or "",
            refused=result.text is None,
            trace=[],
            source_filename=result.source_filename,
            duration_seconds=duration_seconds,
            served_from_cache=False,
        )
    return result.model_copy(update={"duration_seconds": duration_seconds})


@router.post("/query")
async def query(
    request: QueryRequest,
    authorization: str | None = Header(default=None),
    x_rag_csrf_token: str | None = Header(default=None),
) -> StreamingResponse:
    """Run a query through the agent graph and stream back its trace and result as SSE.

    Each `step` event is sent as that agent actually finishes (AGT-008), not batched until the
    graph completes. The graph is built before the stream opens, so configuration errors
    (missing settings, etc.) propagate as a normal 5xx response rather than a 200 with an empty
    body.

    AGT-013/AGT-006: requires `Authorization: Bearer <rag-platform-access-token>` +
    `X-RAG-CSRF-Token` headers together, identifying a real `enterprise-rag-platform` account.
    There is no anonymous/service-account fallback -- a caller who isn't logged in gets 401, not a
    demo account's results.
    """
    user_session = extract_user_session(authorization, x_rag_csrf_token)
    if user_session is None:
        raise HTTPException(
            status_code=401,
            detail="Log in with your enterprise-rag-platform account (Authorization + X-RAG-CSRF-Token headers) to use this service.",
        )
    settings = get_settings()
    user_id = await _require_user_id(user_session)

    # AGT-058: checked before the OpenRouter budget check, graph construction, or anything else
    # that costs real time/money -- an over-limit user is rejected immediately.
    rate_limiter = await get_rate_limiter(settings.database_url)
    if rate_limiter is not None and not await rate_limiter.check_and_record(user_id):
        raise HTTPException(status_code=429, detail="Too many requests -- please slow down and try again shortly.")

    # AGT-031: awaited inline, not backgrounded -- Cloud Run only guarantees CPU while a request is
    # actively being handled (the default `cpu-throttling` setting this service runs under); a
    # `StreamingResponse(background=...)` task races the sandbox freezing CPU right after the last
    # SSE chunk is sent and reliably lost that race in practice (confirmed live: zero
    # `openrouter.ai/api/v1/credits` calls ever logged despite no exception either). Already
    # throttled to once per 10 minutes internally, so the added latency on the rare request that
    # actually triggers it is one lightweight GET, not an LLM call.
    if settings.llm_provider == "openrouter" and settings.openrouter_api_key:
        await maybe_record_openrouter_budget(settings.openrouter_api_key)
    session_store = await get_session_store(settings.database_url)
    graph = get_graph(user_session, session_store)
    cache = await get_query_cache(settings.database_url)
    return StreamingResponse(
        _event_stream(graph, request.query, user_session, cache=cache, user_id=user_id),
        media_type="text/event-stream",
    )
