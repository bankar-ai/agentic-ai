import httpx
import pytest

from app.core.session_store import session_key
from app.rag_client.auth import RagPlatformAuthError, StaticTokenAuth
from app.rag_client.retrieval import RagPlatformRetrievalError
from app.rag_client.verify import verified_user_id


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler))


def _profile(user_id: str) -> httpx.Response:
    return httpx.Response(200, json={"id": user_id, "email": "a@example.com", "role": "user", "is_active": True})


@pytest.mark.asyncio
async def test_returns_the_id_the_platform_confirms_for_this_token():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/me"
        assert request.headers["cookie"] == "access_token=a-token"
        return _profile("confirmed-id")

    async with _client(handler) as client:
        assert await verified_user_id(StaticTokenAuth("a-token", "csrf"), client) == "confirmed-id"


@pytest.mark.asyncio
async def test_rejected_token_raises_auth_error():
    async with _client(lambda request: httpx.Response(401)) as client:
        with pytest.raises(RagPlatformAuthError):
            await verified_user_id(StaticTokenAuth("forged", "csrf"), client)


@pytest.mark.asyncio
async def test_expired_but_issued_session_is_renewed_once_and_verified():
    class _Store:
        async def get_refresh_token(self, key):
            return "refresh-1" if key == session_key("expired") else None

        async def save_refresh_token(self, key, refresh_token):
            pass

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/refresh":
            return httpx.Response(
                200,
                json={"user_id": "u1", "csrf_token": "csrf-2"},
                headers=[("set-cookie", "access_token=renewed; Path=/; HttpOnly")],
            )
        if request.headers["cookie"] == "access_token=renewed":
            return _profile("u1")
        return httpx.Response(401)

    async with _client(handler) as client:
        auth = StaticTokenAuth("expired", "csrf-1", _Store(), client)
        assert await verified_user_id(auth, client) == "u1"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.Response(404), httpx.Response(200, text="not json"), httpx.Response(200, json={})],
)
async def test_unusable_platform_answer_is_an_outage_not_a_rejection(response):
    async with _client(lambda request: response) as client:
        with pytest.raises(RagPlatformRetrievalError):
            await verified_user_id(StaticTokenAuth("a-token", "csrf"), client)


@pytest.mark.asyncio
async def test_unreachable_platform_is_an_outage():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    async with _client(handler) as client:
        with pytest.raises(RagPlatformRetrievalError):
            await verified_user_id(StaticTokenAuth("a-token", "csrf"), client)
