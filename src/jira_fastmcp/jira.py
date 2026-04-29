"""Jira Server / Data Center 8.20.x REST client.

Uses Personal Access Tokens via `Authorization: Bearer <token>` and the
`/rest/api/2/...` endpoints. Designed for Jira Server/DC, NOT Jira Cloud.
Description and comment bodies are plain text / Jira wiki markup, not Cloud
Atlassian Document Format (ADF).
"""

from __future__ import annotations

from typing import Any

import httpx


class JiraError(RuntimeError):
    """Raised for any non-2xx Jira response or transport failure."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_text: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text

    def __str__(self) -> str:  # pragma: no cover - trivial
        base = super().__str__()
        if self.status_code is not None:
            return f"[{self.status_code}] {base}"
        return base


def _normalize_base_url(base_url: str) -> str:
    """Strip trailing slashes and any trailing `/rest/api/2`/`/rest/api`/`/rest`
    so callers can pass either `https://jira.example.com` or
    `https://example.com/jira`.
    """
    url = base_url.strip().rstrip("/")
    for suffix in ("/rest/api/2", "/rest/api", "/rest"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


class JiraClient:
    """Thin async client over the Jira Server REST API v2."""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 30.0,
        verify: bool = True,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not token:
            raise ValueError("Jira PAT must not be empty")
        self._base_url = _normalize_base_url(base_url)
        self._token = token
        self._timeout = timeout
        self._verify = verify
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            verify=verify,
            headers=self._default_headers(),
        )

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def api_root(self) -> str:
        return f"{self._base_url}/rest/api/2"

    def _default_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def __aenter__(self) -> JiraClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        expect_json: bool = True,
    ) -> Any:
        url = f"{self.api_root}{path}"
        headers = self._default_headers()
        try:
            resp = await self._client.request(
                method, url, params=params, json=json, headers=headers
            )
        except httpx.HTTPError as e:
            # Never include the token in error messages.
            raise JiraError(f"HTTP transport error: {e!s}") from e

        if resp.status_code >= 400:
            text = resp.text
            snippet = text[:1000]
            raise JiraError(
                f"Jira request failed: {method} {path}: {snippet}",
                status_code=resp.status_code,
                response_text=text,
            )
        if not resp.content:
            return {}
        if not expect_json:
            return {}
        try:
            return resp.json()
        except ValueError as e:
            raise JiraError(
                f"Non-JSON response from Jira: {resp.text[:500]}"
            ) from e

    # ----- Issue endpoints -----------------------------------------------------

    async def get_issue(
        self,
        issue_key: str,
        *,
        fields: str | None = None,
        expand: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if fields:
            params["fields"] = fields
        if expand:
            params["expand"] = expand
        return await self._request(
            "GET", f"/issue/{issue_key}", params=params or None
        )

    async def search_issues(
        self,
        jql: str,
        *,
        max_results: int = 25,
        start_at: int = 0,
        fields: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "jql": jql,
            "startAt": int(start_at),
            "maxResults": int(max_results),
        }
        if fields:
            payload["fields"] = list(fields)
        return await self._request("POST", "/search", json=payload)

    async def create_issue(
        self,
        *,
        project_key: str,
        issue_type: str,
        summary: str,
        description: str | None = None,
        labels: list[str] | None = None,
        assignee: str | None = None,
        priority: str | None = None,
        extra_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "project": {"key": project_key},
            "issuetype": {"name": issue_type},
            "summary": summary,
        }
        if description is not None:
            fields["description"] = description
        if labels is not None:
            fields["labels"] = list(labels)
        if assignee is not None:
            # Jira Server: "name"; Jira DC newer: "accountId" — use "name" to
            # stay compatible with 8.20.
            fields["assignee"] = {"name": assignee}
        if priority is not None:
            fields["priority"] = {"name": priority}
        if extra_fields:
            # Caller-provided extras win over our defaults.
            fields.update(extra_fields)
        return await self._request("POST", "/issue", json={"fields": fields})

    async def update_issue(
        self,
        issue_key: str,
        *,
        summary: str | None = None,
        description: str | None = None,
        labels: list[str] | None = None,
        assignee: str | None = None,
        priority: str | None = None,
    ) -> dict[str, Any]:
        """PUT basic fields. Jira returns 204 No Content on success."""
        fields: dict[str, Any] = {}
        if summary is not None:
            fields["summary"] = summary
        if description is not None:
            fields["description"] = description
        if labels is not None:
            fields["labels"] = list(labels)
        if assignee is not None:
            fields["assignee"] = {"name": assignee}
        if priority is not None:
            fields["priority"] = {"name": priority}
        if not fields:
            raise JiraError("update_issue requires at least one field to change")
        await self._request(
            "PUT",
            f"/issue/{issue_key}",
            json={"fields": fields},
            expect_json=False,
        )
        return {"ok": True, "key": issue_key, "updated": sorted(fields.keys())}

    async def add_comment(
        self, issue_key: str, body: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST", f"/issue/{issue_key}/comment", json={"body": body}
        )

    async def get_transitions(self, issue_key: str) -> dict[str, Any]:
        return await self._request("GET", f"/issue/{issue_key}/transitions")

    async def transition_issue(
        self,
        issue_key: str,
        transition_id: str,
        *,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"transition": {"id": str(transition_id)}}
        if comment:
            payload["update"] = {"comment": [{"add": {"body": comment}}]}
        await self._request(
            "POST",
            f"/issue/{issue_key}/transitions",
            json=payload,
            expect_json=False,
        )
        return {"ok": True, "key": issue_key, "transition_id": str(transition_id)}

    # ----- Project endpoints ---------------------------------------------------

    async def list_projects(self) -> Any:
        return await self._request("GET", "/project")
