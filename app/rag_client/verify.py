"""Ask `enterprise-rag-platform` who a session belongs to (AGT-060).

This app cannot check a token's signature itself, so anything read out of a token is only a claim.
Every endpoint that serves data this app stores (query history, cached answers) or counts usage
against a user must take the user id from here.
"""

import httpx

from app.rag_client.auth import StaticTokenAuth
from app.rag_client.retrieval import RagPlatformRetrievalError


async def verified_user_id(auth: StaticTokenAuth, http: httpx.AsyncClient) -> str:
    """Return the id the platform confirms for `auth`'s session, renewing an expired one once.

    Raises `RagPlatformAuthError` when the session is rejected, `RagPlatformRetrievalError` when
    the platform cannot be reached or gives no usable answer.
    """
    try:
        response = await _get_profile(http, await auth.get_access_token())
        if response.status_code == 401:
            access_token, _ = await auth.refresh()
            response = await _get_profile(http, access_token)
        if response.status_code == 200:
            user_id = response.json().get("id")
            if isinstance(user_id, str) and user_id:
                return user_id
    except (httpx.HTTPError, ValueError) as exc:
        raise RagPlatformRetrievalError(f"Session check failed: {exc}") from exc
    raise RagPlatformRetrievalError(f"Session check failed: {response.status_code}")


async def _get_profile(http: httpx.AsyncClient, access_token: str) -> httpx.Response:
    # An explicit Cookie header, never the shared client's cookie jar (AGT-009).
    return await http.get("/auth/me", headers={"Cookie": f"access_token={access_token}"})
