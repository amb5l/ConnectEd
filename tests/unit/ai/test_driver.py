"""Unit tests for the AI GUI driver."""

from ConnectEd.ai.driver import AiDriver


def test_ping_returns_client_identity() -> None:
    driver = AiDriver.__new__(AiDriver)
    assert driver.ping() == "ConnectEd AI chat client"


def _driver() -> AiDriver:
    from ConnectEd.ai.refs import RefRegistry
    driver = AiDriver.__new__(AiDriver)
    driver._window   = None  # type: ignore[assignment]
    driver._registry = RefRegistry()
    return driver


def test_unknown_tool_is_an_error_result() -> None:
    import json
    result = json.loads(_driver().call("no_such_tool", {}))
    assert result["ok"] is False
    assert "no_such_tool" in result["error"]


def test_exception_in_a_tool_is_an_error_result(monkeypatch) -> None:
    import json

    def boom(*args):
        raise AttributeError("'int' object has no attribute 'strip'")

    monkeypatch.setattr("ConnectEd.ai.driver.callTool", boom)
    result = json.loads(_driver().call("get_sheet", {}))
    assert result["ok"] is False
    assert "AttributeError" in result["error"]
