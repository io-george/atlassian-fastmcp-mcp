"""Tests that the FastMCP server registers the expected tools."""

from __future__ import annotations

import pytest

from confluence_fastmcp.config import Settings
from confluence_fastmcp.server import build_mcp


@pytest.fixture()
def settings(monkeypatch) -> Settings:
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://wiki.example.com")
    monkeypatch.setenv("CONFLUENCE_PAT", "test-token")
    return Settings()  # type: ignore[call-arg]


async def _tool_names(mcp) -> set[str]:
    """Different FastMCP versions expose tool enumeration differently:
    - newer: `await mcp.get_tools()` returns dict[name, Tool]
    - others: `await mcp.list_tools()` returns list[Tool]
    """
    import inspect

    for attr in ("get_tools", "list_tools"):
        fn = getattr(mcp, attr, None)
        if fn is None:
            continue
        result = fn()
        if inspect.isawaitable(result):
            result = await result
        if isinstance(result, dict):
            return set(result.keys())
        return {getattr(t, "name", str(t)) for t in result}
    raise AssertionError("Cannot enumerate tools on this FastMCP version")


async def test_all_expected_tools_registered(settings):
    mcp = build_mcp(settings)
    names = await _tool_names(mcp)
    expected = {
        "get_page",
        "create_page",
        "update_page",
        "search_pages",
        "list_spaces",
    }
    missing = expected - names
    assert not missing, f"Missing tools: {missing}; got {names}"


def test_build_mcp_is_idempotent(settings):
    a = build_mcp(settings)
    b = build_mcp(settings)
    assert a is not b  # each call returns a fresh server


def test_settings_normalizes_base_url(monkeypatch):
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://wiki.example.com/")
    monkeypatch.setenv("CONFLUENCE_PAT", "x")
    s = Settings()  # type: ignore[call-arg]
    assert s.confluence_base_url == "https://wiki.example.com"
    assert s.confluence_pat.get_secret_value() == "x"
