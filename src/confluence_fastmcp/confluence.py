"""Confluence Server / Data Center 7.13.2 REST client.

Uses Personal Access Tokens via `Authorization: Bearer <token>` and the
`/rest/api` endpoints. The client is intentionally small and synchronous-feeling
on top of httpx.AsyncClient so it can be reused across MCP tools.
"""

from __future__ import annotations

from typing import Any

import httpx


class ConfluenceError(RuntimeError):
    """Raised for any non-2xx Confluence response or transport failure."""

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
    """Strip trailing slashes and any trailing `/rest/api` so callers can pass
    either `https://wiki.example.com` or `https://wiki.example.com/confluence`.
    """
    url = base_url.strip().rstrip("/")
    for suffix in ("/rest/api", "/rest"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


class ConfluenceClient:
    """Thin async client over the Confluence Server REST API."""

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
            raise ValueError("Confluence PAT must not be empty")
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
        return f"{self._base_url}/rest/api"

    def _default_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }

    async def __aenter__(self) -> ConfluenceClient:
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
    ) -> dict[str, Any]:
        url = f"{self.api_root}{path}"
        # Always set headers explicitly in case a shared client was injected.
        headers = {**self._default_headers(), "Content-Type": "application/json"}
        try:
            resp = await self._client.request(
                method, url, params=params, json=json, headers=headers
            )
        except httpx.HTTPError as e:
            # Never include the token in error messages.
            raise ConfluenceError(f"HTTP transport error: {e!s}") from e

        if resp.status_code >= 400:
            text = resp.text
            # Truncate huge HTML error pages so logs stay readable.
            snippet = text[:1000]
            raise ConfluenceError(
                f"Confluence request failed: {method} {path}: {snippet}",
                status_code=resp.status_code,
                response_text=text,
            )
        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError as e:
            raise ConfluenceError(
                f"Non-JSON response from Confluence: {resp.text[:500]}"
            ) from e

    async def _request_multipart(
        self,
        method: str,
        path: str,
        *,
        files: dict[str, Any],
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.api_root}{path}"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
            "X-Atlassian-Token": "no-check",
        }
        try:
            resp = await self._client.request(
                method, url, files=files, data=data or {}, params=params,
                headers=headers,
            )
        except httpx.HTTPError as e:
            raise ConfluenceError(f"HTTP transport error: {e!s}") from e

        if resp.status_code >= 400:
            snippet = resp.text[:1000]
            raise ConfluenceError(
                f"Confluence request failed: {method} {path}: {snippet}",
                status_code=resp.status_code,
                response_text=resp.text,
            )
        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError as e:
            raise ConfluenceError(
                f"Non-JSON response from Confluence: {resp.text[:500]}"
            ) from e

    # ----- Content endpoints ---------------------------------------------------

    async def get_content(
        self, content_id: str, *, expand: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if expand:
            params["expand"] = expand
        return await self._request("GET", f"/content/{content_id}", params=params)

    async def create_content(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/content", json=payload)

    async def update_content(
        self, content_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request("PUT", f"/content/{content_id}", json=payload)

    async def search_content(
        self, cql: str, *, limit: int = 25, start: int = 0, expand: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"cql": cql, "limit": limit, "start": start}
        if expand:
            params["expand"] = expand
        return await self._request("GET", "/content/search", params=params)

    async def list_spaces(
        self, *, limit: int = 25, start: int = 0
    ) -> dict[str, Any]:
        return await self._request(
            "GET", "/space", params={"limit": limit, "start": start}
        )

    async def delete_content(
        self, content_id: str, *, status: str = "current"
    ) -> dict[str, Any]:
        return await self._request(
            "DELETE", f"/content/{content_id}", params={"status": status}
        )

    # ----- Attachment endpoints ------------------------------------------------

    async def get_attachments(
        self,
        content_id: str,
        *,
        start: int = 0,
        limit: int = 25,
        filename: str | None = None,
        expand: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"start": start, "limit": limit}
        if filename:
            params["filename"] = filename
        if expand:
            params["expand"] = expand
        return await self._request(
            "GET", f"/content/{content_id}/child/attachment", params=params
        )

    async def create_attachment(
        self,
        content_id: str,
        *,
        file_name: str,
        file_content: bytes,
        media_type: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        files = {"file": (file_name, file_content, media_type)}
        data: dict[str, Any] = {}
        if comment:
            data["comment"] = comment
        return await self._request_multipart(
            "POST", f"/content/{content_id}/child/attachment",
            files=files, data=data,
        )

    async def update_attachment_data(
        self,
        content_id: str,
        attachment_id: str,
        *,
        file_name: str,
        file_content: bytes,
        media_type: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        files = {"file": (file_name, file_content, media_type)}
        data: dict[str, Any] = {}
        if comment:
            data["comment"] = comment
        return await self._request_multipart(
            "POST",
            f"/content/{content_id}/child/attachment/{attachment_id}/data",
            files=files, data=data,
        )

    # ----- High-level page helpers --------------------------------------------

    async def create_page(
        self,
        *,
        space_key: str,
        title: str,
        body_storage: str,
        parent_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": "page",
            "title": title,
            "space": {"key": space_key},
            "body": {
                "storage": {
                    "value": body_storage,
                    "representation": "storage",
                }
            },
        }
        if parent_id:
            payload["ancestors"] = [{"id": str(parent_id)}]
        return await self.create_content(payload)

    async def update_page(
        self,
        *,
        page_id: str,
        body_storage: str,
        title: str | None = None,
        minor_edit: bool = False,
        version_message: str | None = None,
    ) -> dict[str, Any]:
        """Fetch the current page, then PUT with `version.number + 1`.

        Confluence rejects updates whose `version.number` does not match
        `current + 1`, so we always read first.
        """
        current = await self.get_content(page_id, expand="version,space,body.storage")
        current_version = int(current.get("version", {}).get("number", 0))
        if current_version <= 0:
            raise ConfluenceError(
                f"Could not determine current version for page {page_id}"
            )
        new_title = title or current.get("title")
        if not new_title:
            raise ConfluenceError(f"Page {page_id} has no title to preserve")

        payload: dict[str, Any] = {
            "id": str(page_id),
            "type": current.get("type", "page"),
            "title": new_title,
            "version": {
                "number": current_version + 1,
                "minorEdit": bool(minor_edit),
            },
            "body": {
                "storage": {
                    "value": body_storage,
                    "representation": "storage",
                }
            },
        }
        if version_message:
            payload["version"]["message"] = version_message
        space_key = current.get("space", {}).get("key")
        if space_key:
            payload["space"] = {"key": space_key}
        return await self.update_content(page_id, payload)
