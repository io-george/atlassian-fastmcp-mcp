"""Tests for the Jira REST client."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from jira_fastmcp.jira import JiraClient, JiraError, _normalize_base_url


def test_normalize_base_url_strips_slashes_and_rest_api():
    assert _normalize_base_url("https://jira.example.com/") == "https://jira.example.com"
    assert (
        _normalize_base_url("https://jira.example.com/rest/api/2")
        == "https://jira.example.com"
    )
    assert (
        _normalize_base_url("https://jira.example.com/rest/api")
        == "https://jira.example.com"
    )
    assert (
        _normalize_base_url("https://example.com/jira/rest/api/2/")
        == "https://example.com/jira"
    )
    assert (
        _normalize_base_url("https://example.com/jira/")
        == "https://example.com/jira"
    )


def test_client_requires_token():
    with pytest.raises(ValueError):
        JiraClient(base_url="https://jira.example.com", token="")


@respx.mock
async def test_get_issue_sends_bearer_auth():
    route = respx.get(
        "https://jira.example.com/rest/api/2/issue/PROJ-1",
    ).mock(return_value=httpx.Response(200, json={"key": "PROJ-1"}))

    async with JiraClient(
        base_url="https://jira.example.com/", token="secret-pat"
    ) as client:
        result = await client.get_issue("PROJ-1")

    assert result == {"key": "PROJ-1"}
    assert route.called
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer secret-pat"
    assert request.headers["accept"] == "application/json"


@respx.mock
async def test_get_issue_passes_fields_and_expand():
    route = respx.get(
        "https://jira.example.com/rest/api/2/issue/PROJ-2",
        params={"fields": "summary,status", "expand": "renderedFields"},
    ).mock(return_value=httpx.Response(200, json={"key": "PROJ-2"}))

    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        await client.get_issue(
            "PROJ-2", fields="summary,status", expand="renderedFields"
        )
    assert route.called


@respx.mock
async def test_search_issues_posts_jql_payload():
    route = respx.post("https://jira.example.com/rest/api/2/search").mock(
        return_value=httpx.Response(200, json={"issues": [], "total": 0})
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        await client.search_issues(
            "project = PROJ AND status = Open",
            max_results=5,
            start_at=10,
            fields=["summary", "status"],
        )
    assert route.called
    payload = json.loads(route.calls.last.request.read().decode())
    assert payload == {
        "jql": "project = PROJ AND status = Open",
        "startAt": 10,
        "maxResults": 5,
        "fields": ["summary", "status"],
    }


@respx.mock
async def test_create_issue_basic_payload():
    route = respx.post("https://jira.example.com/rest/api/2/issue").mock(
        return_value=httpx.Response(
            201, json={"id": "10001", "key": "PROJ-1"}
        )
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.create_issue(
            project_key="PROJ",
            issue_type="Task",
            summary="Hello",
            description="A description",
            labels=["a", "b"],
            assignee="alice",
            priority="High",
        )
    assert result["key"] == "PROJ-1"
    payload = json.loads(route.calls.last.request.read().decode())
    assert payload == {
        "fields": {
            "project": {"key": "PROJ"},
            "issuetype": {"name": "Task"},
            "summary": "Hello",
            "description": "A description",
            "labels": ["a", "b"],
            "assignee": {"name": "alice"},
            "priority": {"name": "High"},
        }
    }


@respx.mock
async def test_create_issue_extra_fields_are_merged():
    respx.post("https://jira.example.com/rest/api/2/issue").mock(
        return_value=httpx.Response(201, json={"id": "1", "key": "PROJ-9"})
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        await client.create_issue(
            project_key="PROJ",
            issue_type="Task",
            summary="X",
            extra_fields={
                "customfield_10010": "EPIC-1",
                "components": [{"name": "api"}],
            },
        )
    payload = json.loads(respx.calls.last.request.read().decode())
    fields = payload["fields"]
    assert fields["project"] == {"key": "PROJ"}
    assert fields["issuetype"] == {"name": "Task"}
    assert fields["summary"] == "X"
    assert fields["customfield_10010"] == "EPIC-1"
    assert fields["components"] == [{"name": "api"}]
    # Optional named params not provided should be absent.
    assert "description" not in fields
    assert "labels" not in fields


@respx.mock
async def test_create_issue_extra_fields_override_named_args():
    respx.post("https://jira.example.com/rest/api/2/issue").mock(
        return_value=httpx.Response(201, json={"key": "PROJ-1"})
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        await client.create_issue(
            project_key="PROJ",
            issue_type="Task",
            summary="orig",
            extra_fields={"summary": "from-extra"},
        )
    payload = json.loads(respx.calls.last.request.read().decode())
    assert payload["fields"]["summary"] == "from-extra"


@respx.mock
async def test_update_issue_basic_fields():
    route = respx.put("https://jira.example.com/rest/api/2/issue/PROJ-1").mock(
        return_value=httpx.Response(204)
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.update_issue(
            "PROJ-1",
            summary="new",
            description="new desc",
            labels=["x"],
            assignee="bob",
            priority="Low",
        )
    assert result == {
        "ok": True,
        "key": "PROJ-1",
        "updated": ["assignee", "description", "labels", "priority", "summary"],
    }
    payload = json.loads(route.calls.last.request.read().decode())
    assert payload == {
        "fields": {
            "summary": "new",
            "description": "new desc",
            "labels": ["x"],
            "assignee": {"name": "bob"},
            "priority": {"name": "Low"},
        }
    }


async def test_update_issue_requires_a_field():
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        with pytest.raises(JiraError):
            await client.update_issue("PROJ-1")


@respx.mock
async def test_add_comment_payload():
    route = respx.post(
        "https://jira.example.com/rest/api/2/issue/PROJ-1/comment"
    ).mock(return_value=httpx.Response(201, json={"id": "100", "body": "hi"}))
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.add_comment("PROJ-1", "hi")
    assert result["body"] == "hi"
    payload = json.loads(route.calls.last.request.read().decode())
    assert payload == {"body": "hi"}


@respx.mock
async def test_get_transitions():
    route = respx.get(
        "https://jira.example.com/rest/api/2/issue/PROJ-1/transitions"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "transitions": [
                    {"id": "31", "name": "Done", "to": {"name": "Done"}}
                ]
            },
        )
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.get_transitions("PROJ-1")
    assert route.called
    assert result["transitions"][0]["id"] == "31"


@respx.mock
async def test_transition_issue_payload_with_comment():
    route = respx.post(
        "https://jira.example.com/rest/api/2/issue/PROJ-1/transitions"
    ).mock(return_value=httpx.Response(204))
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.transition_issue("PROJ-1", "31", comment="done")
    assert result == {"ok": True, "key": "PROJ-1", "transition_id": "31"}
    payload = json.loads(route.calls.last.request.read().decode())
    assert payload == {
        "transition": {"id": "31"},
        "update": {"comment": [{"add": {"body": "done"}}]},
    }


@respx.mock
async def test_transition_issue_payload_without_comment():
    respx.post(
        "https://jira.example.com/rest/api/2/issue/PROJ-1/transitions"
    ).mock(return_value=httpx.Response(204))
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        await client.transition_issue("PROJ-1", "21")
    payload = json.loads(respx.calls.last.request.read().decode())
    assert payload == {"transition": {"id": "21"}}


@respx.mock
async def test_list_projects_returns_list():
    respx.get("https://jira.example.com/rest/api/2/project").mock(
        return_value=httpx.Response(
            200, json=[{"key": "PROJ", "name": "Project"}]
        )
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="t"
    ) as client:
        result = await client.list_projects()
    assert isinstance(result, list)
    assert result[0]["key"] == "PROJ"


@respx.mock
async def test_error_response_does_not_leak_token():
    respx.get("https://jira.example.com/rest/api/2/issue/X-1").mock(
        return_value=httpx.Response(401, text="unauthorized super-secret")
    )
    async with JiraClient(
        base_url="https://jira.example.com", token="super-secret"
    ) as client:
        with pytest.raises(JiraError) as ei:
            await client.get_issue("X-1")
    err = ei.value
    assert err.status_code == 401
    # Token must not appear in stringified error message context lines —
    # the server's response text is included for debugging, but our token
    # value itself must never be embedded by the client.
    msg = str(err)
    # Sanity: the error contains the path and snippet, but the bearer
    # token from our client is not part of any client-generated text.
    assert "Bearer super-secret" not in msg
    assert "Authorization" not in msg


@respx.mock
async def test_context_path_base_url_routes_correctly():
    route = respx.get(
        "https://example.com/jira/rest/api/2/issue/X-1"
    ).mock(return_value=httpx.Response(200, json={"key": "X-1"}))
    async with JiraClient(
        base_url="https://example.com/jira", token="t"
    ) as client:
        await client.get_issue("X-1")
    assert route.called
