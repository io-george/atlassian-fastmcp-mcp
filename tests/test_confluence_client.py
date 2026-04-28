"""Tests for the Confluence REST client."""

from __future__ import annotations

import httpx
import pytest
import respx

from confluence_fastmcp.confluence import (
    ConfluenceClient,
    ConfluenceError,
    _normalize_base_url,
)


def test_normalize_base_url_strips_slashes_and_rest_api():
    assert _normalize_base_url("https://wiki.example.com/") == "https://wiki.example.com"
    assert (
        _normalize_base_url("https://wiki.example.com/rest/api")
        == "https://wiki.example.com"
    )
    assert (
        _normalize_base_url("https://example.com/confluence/rest/api/")
        == "https://example.com/confluence"
    )
    assert (
        _normalize_base_url("https://example.com/confluence/")
        == "https://example.com/confluence"
    )


def test_client_requires_token():
    with pytest.raises(ValueError):
        ConfluenceClient(base_url="https://wiki.example.com", token="")


@respx.mock
async def test_get_content_sends_bearer_auth():
    route = respx.get(
        "https://wiki.example.com/rest/api/content/12345",
        params={"expand": "body.storage,version"},
    ).mock(return_value=httpx.Response(200, json={"id": "12345", "title": "Hi"}))

    async with ConfluenceClient(
        base_url="https://wiki.example.com/", token="secret-pat"
    ) as client:
        result = await client.get_content("12345", expand="body.storage,version")

    assert result == {"id": "12345", "title": "Hi"}
    assert route.called
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer secret-pat"
    assert request.headers["accept"] == "application/json"


@respx.mock
async def test_create_page_sends_expected_payload():
    route = respx.post("https://wiki.example.com/rest/api/content").mock(
        return_value=httpx.Response(200, json={"id": "9001", "title": "T"})
    )

    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="t"
    ) as client:
        result = await client.create_page(
            space_key="DOCS",
            title="T",
            body_storage="<p>hi</p>",
            parent_id="42",
        )

    assert result["id"] == "9001"
    assert route.called
    body = route.calls.last.request.read().decode()
    import json

    payload = json.loads(body)
    assert payload == {
        "type": "page",
        "title": "T",
        "space": {"key": "DOCS"},
        "body": {"storage": {"value": "<p>hi</p>", "representation": "storage"}},
        "ancestors": [{"id": "42"}],
    }


@respx.mock
async def test_create_page_without_parent_omits_ancestors():
    respx.post("https://wiki.example.com/rest/api/content").mock(
        return_value=httpx.Response(200, json={"id": "1"})
    )
    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="t"
    ) as client:
        await client.create_page(space_key="X", title="t", body_storage="<p/>")
    import json

    payload = json.loads(respx.calls.last.request.read().decode())
    assert "ancestors" not in payload


@respx.mock
async def test_update_page_increments_version_number():
    respx.get("https://wiki.example.com/rest/api/content/55").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "55",
                "type": "page",
                "title": "Old Title",
                "version": {"number": 7},
                "space": {"key": "DOCS"},
            },
        )
    )
    put_route = respx.put("https://wiki.example.com/rest/api/content/55").mock(
        return_value=httpx.Response(200, json={"id": "55", "version": {"number": 8}})
    )

    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="t"
    ) as client:
        result = await client.update_page(
            page_id="55",
            body_storage="<p>new</p>",
            minor_edit=True,
            version_message="cleanup",
        )

    assert result["version"]["number"] == 8
    assert put_route.called
    import json

    payload = json.loads(put_route.calls.last.request.read().decode())
    assert payload["id"] == "55"
    assert payload["title"] == "Old Title"  # preserved
    assert payload["space"] == {"key": "DOCS"}
    assert payload["version"]["number"] == 8  # 7 + 1
    assert payload["version"]["minorEdit"] is True
    assert payload["version"]["message"] == "cleanup"
    assert payload["body"]["storage"]["representation"] == "storage"
    assert payload["body"]["storage"]["value"] == "<p>new</p>"


@respx.mock
async def test_update_page_uses_new_title_when_provided():
    respx.get("https://wiki.example.com/rest/api/content/55").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "55",
                "type": "page",
                "title": "Old",
                "version": {"number": 1},
                "space": {"key": "S"},
            },
        )
    )
    put_route = respx.put("https://wiki.example.com/rest/api/content/55").mock(
        return_value=httpx.Response(200, json={"id": "55"})
    )

    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="t"
    ) as client:
        await client.update_page(
            page_id="55", body_storage="<p/>", title="New Title"
        )

    import json

    payload = json.loads(put_route.calls.last.request.read().decode())
    assert payload["title"] == "New Title"
    assert payload["version"]["number"] == 2


@respx.mock
async def test_error_response_raises_confluence_error_without_token():
    respx.get("https://wiki.example.com/rest/api/content/1").mock(
        return_value=httpx.Response(401, text="unauthorized")
    )
    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="super-secret"
    ) as client:
        with pytest.raises(ConfluenceError) as ei:
            await client.get_content("1")
    err = ei.value
    assert err.status_code == 401
    assert "super-secret" not in str(err)


@respx.mock
async def test_search_content_passes_cql_and_limit():
    route = respx.get("https://wiki.example.com/rest/api/content/search").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    async with ConfluenceClient(
        base_url="https://wiki.example.com", token="t"
    ) as client:
        await client.search_content("space = DOCS", limit=5, start=10)
    assert route.called
    qs = route.calls.last.request.url.params
    assert qs["cql"] == "space = DOCS"
    assert qs["limit"] == "5"
    assert qs["start"] == "10"


@respx.mock
async def test_context_path_base_url_routes_correctly():
    route = respx.get(
        "https://example.com/confluence/rest/api/content/1"
    ).mock(return_value=httpx.Response(200, json={"id": "1"}))
    async with ConfluenceClient(
        base_url="https://example.com/confluence", token="t"
    ) as client:
        await client.get_content("1")
    assert route.called
