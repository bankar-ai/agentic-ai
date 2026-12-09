import asyncio
import base64
import json

import httpx
import pytest

from app.core.session_store import session_key
from app.rag_client.auth import RagPlatformAuth, RagPlatformAuthError, StaticTokenAuth


def _fake_jwt(sub: str) -> str:
    def b64(obj) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    return f"{b64({'alg': 'HS256'})}.{b64({'sub': sub})}.sig"


class _FakeSessionStore:
    """Stands in for `SessionStore` -- an in-memory dict, no real database."""

    def __init__(self, tokens: dict[str, str] | None = None):
        self._tokens = dict(tokens or {})
        self.deleted: list[str] = []

    async def get_refresh_token(self, user_id: str) -> str | None:
        return self._tokens.get(user_id)

    async def save_refresh_token(self, user_id: str, refresh_token: str) -> None:
        self._tokens[user_id] = refresh_token

    async def delete(self, key: str, refresh_token: str) -> None:
        if self._tokens.get(key) == refresh_token:
            self.deleted.append(key)
            self._tokens.pop(key)


@pytest.fixture
def transport():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/login":
            response = httpx.Response(200, json={"user_id": "u1", "csrf_token": "csrf-1"})
            response.headers["set-cookie"] = "access_token=access-1; Path=/; HttpOnly"
            return response
        if request.url.path == "/auth/refresh":
            assert request.headers.get("x-csrf-token") == "csrf-1"
            response = httpx.Response(200, json={"user_id": "u1", "csrf_token": "csrf-2"})
            response.headers["set-cookie"] = "access_token=access-2; Path=/; HttpOnly"
            return response
        return httpx.Response(404)
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_get_csrf_token_logs_in_once(transport):
    async with httpx.AsyncClient(base_url="http://rag.test", transport=transport) as client:
        auth = RagPlatformAuth("http://rag.test", "svc@example.com", "secret123", client)

        token1 = await auth.get_csrf_token()
        token2 = await auth.get_csrf_token()

        assert token1 == "csrf-1"
        assert token2 == "csrf-1"  # cached, no second login
        assert client.cookies.get("access_token") == "access-1"  # captured via the cookie jar


@pytest.mark.asyncio
async def test_refresh_rotates_csrf_token_and_sends_current_one_as_header(transport):
    async with httpx.AsyncClient(base_url="http://rag.test", transport=transport) as client:
        auth = RagPlatformAuth("http://rag.test", "svc@example.com", "secret123", client)
        await auth.get_csrf_token()

        new_access_token, new_csrf_token = await auth.refresh()

        assert new_csrf_token == "csrf-2"
        assert new_access_token == "access-2"
        assert await auth.get_csrf_token() == "csrf-2"
        assert await auth.get_access_token() == "access-2"


@pytest.mark.asyncio
async def test_login_failure_raises_auth_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Invalid email or password"})

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = RagPlatformAuth("http://rag.test", "svc@example.com", "wrong", client)

        with pytest.raises(RagPlatformAuthError):
            await auth.get_csrf_token()


@pytest.mark.asyncio
async def test_static_token_auth_returns_the_supplied_access_and_csrf_tokens():
    auth = StaticTokenAuth("user-access-token", "user-csrf-token")

    assert await auth.get_access_token() == "user-access-token"
    assert await auth.get_csrf_token() == "user-csrf-token"


@pytest.mark.asyncio
async def test_static_token_auth_refresh_raises_instead_of_recovering():
    auth = StaticTokenAuth("user-access-token", "user-csrf-token")

    with pytest.raises(RagPlatformAuthError):
        await auth.refresh()


# AGT-051: silent refresh, when a session_store/http_client were wired in.


@pytest.mark.asyncio
async def test_static_token_auth_refresh_raises_when_no_stored_refresh_token():
    """session_store/http_client wired in, but nothing stored for this user yet -- same
    "log in again" behavior as before AGT-051, not a crash."""
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore()  # empty
    async with httpx.AsyncClient(base_url="http://rag.test") as client:
        auth = StaticTokenAuth(access_token, "old-csrf", store, client)
        with pytest.raises(RagPlatformAuthError):
            await auth.refresh()


@pytest.mark.asyncio
async def test_static_token_auth_silently_refreshes_with_a_stored_refresh_token():
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore({session_key(access_token): "stored-refresh-token"})

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/refresh"
        assert "refresh_token=stored-refresh-token" in request.headers["cookie"]
        assert request.headers["x-csrf-token"] == "old-csrf"
        response = httpx.Response(200, json={"user_id": "user-1", "csrf_token": "new-csrf"})
        response.headers["set-cookie"] = "access_token=new-access; Path=/; HttpOnly"
        return response

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = StaticTokenAuth(access_token, "old-csrf", store, client)
        new_access_token, new_csrf_token = await auth.refresh()

    assert new_access_token == "new-access"
    assert new_csrf_token == "new-csrf"
    assert await auth.get_access_token() == "new-access"


@pytest.mark.asyncio
async def test_static_token_auth_saves_a_rotated_refresh_token():
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore({session_key(access_token): "old-refresh-token"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"user_id": "user-1", "csrf_token": "new-csrf"},
            headers=[
                ("set-cookie", "access_token=new-access; Path=/; HttpOnly"),
                ("set-cookie", "refresh_token=rotated-refresh-token; Path=/; HttpOnly"),
            ],
        )

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = StaticTokenAuth(access_token, "old-csrf", store, client)
        await auth.refresh()

    assert await store.get_refresh_token(session_key(access_token)) == "rotated-refresh-token"


@pytest.mark.asyncio
async def test_static_token_auth_deletes_a_dead_stored_refresh_token_and_raises():
    """The platform rejecting the stored refresh token (expired/revoked server-side) must clean
    it up, not keep retrying a credential that will never work again."""
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore({session_key(access_token): "dead-refresh-token"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Invalid or expired refresh token"})

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = StaticTokenAuth(access_token, "old-csrf", store, client)
        with pytest.raises(RagPlatformAuthError):
            await auth.refresh()

    assert store.deleted == [session_key(access_token)]
    assert await store.get_refresh_token(session_key(access_token)) is None


def _refreshed(csrf: str, access: str, refresh: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"user_id": "user-1", "csrf_token": csrf},
        headers=[
            ("set-cookie", f"access_token={access}; Path=/; HttpOnly"),
            ("set-cookie", f"refresh_token={refresh}; Path=/; HttpOnly"),
        ],
    )


@pytest.mark.asyncio
async def test_forged_token_with_another_users_sub_cannot_refresh():
    issued = _fake_jwt("user-1")
    forged = issued.rsplit(".", 1)[0] + ".forged"
    # The second row is a leftover from before AGT-060, when rows were keyed by user id.
    store = _FakeSessionStore({session_key(issued): "victims-refresh-token", "user-1": "legacy-refresh-token"})
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _refreshed("new-csrf", "new-access", "rotated")

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = StaticTokenAuth(forged, "any-csrf", store, client)
        with pytest.raises(RagPlatformAuthError):
            await auth.refresh()

    assert calls == []
    assert await store.get_refresh_token(session_key(issued)) == "victims-refresh-token"


@pytest.mark.asyncio
async def test_rotation_keeps_the_issued_token_as_the_key():
    """The browser keeps sending the token it was given at login, so a second renewal must work."""
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore({session_key(access_token): "refresh-1"})

    def handler(request: httpx.Request) -> httpx.Response:
        return _refreshed("csrf-2", "access-2", "refresh-2")

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        auth = StaticTokenAuth(access_token, "csrf-1", store, client)
        await auth.refresh()
        await auth.refresh()

    assert await store.get_refresh_token(session_key(access_token)) == "refresh-2"


@pytest.mark.asyncio
async def test_concurrent_refreshes_of_one_session_all_succeed():
    """The platform accepts each refresh token once; parallel requests must not race for it."""
    access_token = _fake_jwt("user-1")
    store = _FakeSessionStore({session_key(access_token): "refresh-0"})
    current = ["refresh-0"]

    async def handler(request: httpx.Request) -> httpx.Response:
        presented = request.headers["cookie"].split(";")[0].removeprefix("refresh_token=")
        await asyncio.sleep(0.01)
        if presented != current[0]:
            return httpx.Response(401)
        current[0] = f"refresh-{int(presented.rsplit('-', 1)[1]) + 1}"
        return _refreshed("new-csrf", "new-access", current[0])

    async with httpx.AsyncClient(base_url="http://rag.test", transport=httpx.MockTransport(handler)) as client:
        results = await asyncio.gather(
            *(StaticTokenAuth(access_token, "csrf", store, client).refresh() for _ in range(2))
        )

    assert results == [("new-access", "new-csrf")] * 2
    assert await store.get_refresh_token(session_key(access_token)) == "refresh-2"
