"""Unit tests for the MCP bearer token."""

import asyncio

from ConnectEd.core.settings import SETTINGS_DIR_ENV
from ConnectEd.ai.mcp.auth   import BearerTokenMiddleware, loadOrCreateToken, tokenPath


def test_token_is_created_once_and_kept(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    token = loadOrCreateToken()
    assert len(token) >= 32
    assert tokenPath().parent == tmp_path
    assert tokenPath().read_text(encoding="ascii") == token
    assert loadOrCreateToken() == token


def _request(headers : list[tuple[bytes, bytes]]) -> tuple[list[dict], bool]:
    """Send one HTTP request through the middleware. Returns (messages, reached app)."""
    sent    : list[dict] = []
    reached : list[bool] = []

    async def inner(scope, receive, send) -> None:
        reached.append(True)

    async def send(message) -> None:
        sent.append(message)

    async def receive():
        return {"type" : "http.request"}

    app = BearerTokenMiddleware(inner, "secret")
    asyncio.run(app({"type" : "http", "headers" : headers}, receive, send))
    return sent, bool(reached)


def test_request_with_the_token_passes() -> None:
    sent, reached = _request([(b"authorization", b"Bearer secret")])
    assert reached and sent == []


def test_request_without_the_token_is_rejected() -> None:
    sent, reached = _request([])
    assert not reached
    assert sent[0]["status"] == 401


def test_request_with_a_wrong_token_is_rejected() -> None:
    sent, reached = _request([(b"authorization", b"Bearer other")])
    assert not reached
    assert sent[0]["status"] == 401


def test_instance_record_round_trip(monkeypatch, tmp_path) -> None:
    import os

    from ConnectEd.ai.mcp      import auth
    from ConnectEd.core.settings import SETTINGS_DIR_ENV
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    assert auth.readInstance() is None
    auth.writeInstance(8427)
    assert auth.readInstance() == {"port" : 8427, "pid" : os.getpid()}
    auth.removeInstance()
    assert auth.readInstance() is None


def test_instance_of_another_process_is_left_alone(monkeypatch, tmp_path) -> None:
    from ConnectEd.ai.mcp      import auth
    from ConnectEd.core.settings import SETTINGS_DIR_ENV
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    auth.instancePath().write_text('{"port": 9000, "pid": 1}', encoding="ascii")
    auth.removeInstance()
    assert auth.readInstance() == {"port" : 9000, "pid" : 1}


def test_damaged_instance_record_reads_as_none(monkeypatch, tmp_path) -> None:
    from ConnectEd.ai.mcp      import auth
    from ConnectEd.core.settings import SETTINGS_DIR_ENV
    monkeypatch.setenv(SETTINGS_DIR_ENV, str(tmp_path))
    auth.instancePath().write_text("not json", encoding="ascii")
    assert auth.readInstance() is None
