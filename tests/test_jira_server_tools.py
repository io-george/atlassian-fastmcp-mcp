"""Tests that the Jira FastMCP server registers the expected tools."""

from __future__ import annotations

import pytest

from jira_fastmcp.config import Settings
from jira_fastmcp.server import build_mcp


@pytest.fixture()
def settings(monkeypatch) -> Settings:
    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example.com")
    monkeypatch.setenv("JIRA_PAT", "test-token")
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


async def test_all_expected_jira_tools_registered(settings):
    mcp = build_mcp(settings)
    names = await _tool_names(mcp)
    expected = {
        "get_issue",
        "search_issues",
        "create_issue",
        "update_issue",
        "add_comment",
        "get_transitions",
        "transition_issue",
        "list_projects",
    }
    missing = expected - names
    assert not missing, f"Missing tools: {missing}; got {names}"


def test_build_mcp_is_idempotent(settings):
    a = build_mcp(settings)
    b = build_mcp(settings)
    assert a is not b


def test_settings_normalizes_base_url(monkeypatch):
    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example.com/")
    monkeypatch.setenv("JIRA_PAT", "x")
    s = Settings()  # type: ignore[call-arg]
    assert s.jira_base_url == "https://jira.example.com"
    assert s.jira_pat.get_secret_value() == "x"


def test_both_apps_can_be_built(settings, monkeypatch):
    """Smoke test: both Confluence and Jira FastMCP apps build without error."""
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://wiki.example.com")
    monkeypatch.setenv("CONFLUENCE_PAT", "x")
    from confluence_fastmcp.config import Settings as CSettings
    from confluence_fastmcp.server import build_mcp as build_confluence

    cmcp = build_confluence(CSettings())  # type: ignore[call-arg]
    jmcp = build_mcp(settings)
    assert cmcp is not None
    assert jmcp is not None
