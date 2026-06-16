"""FastMCP server exposing Confluence Server/Data Center 7.13.2 tools."""

from __future__ import annotations

import base64
import os
from typing import Any

from fastmcp import FastMCP

from .config import Settings
from .confluence import ConfluenceClient, ConfluenceError

DEFAULT_GET_EXPAND = "body.storage,version,space,ancestors"


def _build_client(settings: Settings) -> ConfluenceClient:
    return ConfluenceClient(
        base_url=settings.confluence_base_url,
        token=settings.confluence_pat.get_secret_value(),
        timeout=settings.confluence_timeout,
        verify=settings.confluence_verify_ssl,
    )


def _format_error(e: ConfluenceError) -> dict[str, Any]:
    return {
        "ok": False,
        "error": str(e),
        "status_code": e.status_code,
    }


def build_mcp(settings: Settings | None = None) -> FastMCP:
    """Construct the FastMCP server and register all tools.

    Settings are read lazily so importing this module does not require env vars
    to be set (useful for tests).
    """

    mcp = FastMCP(
        name="confluence-fastmcp-mcp",
        instructions=(
            "Tools to read, create, update, and search Atlassian Confluence "
            "Server/Data Center 7.13.2 pages using a Personal Access Token. "
            "Page bodies use Confluence storage format (XHTML), not Markdown. "
            "Supports attachment management (upload, list, update, delete) "
            "with base64-encoded file content."
        ),
    )

    def _settings() -> Settings:
        return settings or Settings()  # type: ignore[call-arg]

    @mcp.tool
    async def get_page(
        page_id: str,
        expand: str = DEFAULT_GET_EXPAND,
    ) -> dict[str, Any]:
        """Fetch a Confluence page by ID.

        Args:
            page_id: Numeric page ID (string).
            expand: Comma-separated Confluence expand parameters. Defaults to
                `body.storage,version,space,ancestors`.

        Returns the raw Confluence content object on success, or
        `{ok: false, error, status_code}` on failure.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.get_content(page_id, expand=expand)
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def create_page(
        space_key: str,
        title: str,
        body_storage: str,
        parent_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a new Confluence page.

        Args:
            space_key: Confluence space key (e.g. "DOCS").
            title: Page title (must be unique within the space).
            body_storage: Page body in Confluence **storage format** (XHTML),
                NOT Markdown. Example:
                `"<p>Hello <strong>world</strong></p>"`.
            parent_id: Optional parent page ID; if omitted the page is created
                at the space root.

        Returns the created content object, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.create_page(
                    space_key=space_key,
                    title=title,
                    body_storage=body_storage,
                    parent_id=parent_id,
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def update_page(
        page_id: str,
        body_storage: str,
        title: str | None = None,
        minor_edit: bool = False,
        version_message: str | None = None,
    ) -> dict[str, Any]:
        """Update an existing Confluence page.

        Fetches the current version automatically and increments
        `version.number` by one. Pass `title=None` to keep the existing title.

        Args:
            page_id: Numeric page ID (string).
            body_storage: New body in Confluence **storage format** (XHTML).
            title: Optional new title; if omitted the existing title is kept.
            minor_edit: Mark this revision as a minor edit (no notifications).
            version_message: Optional human-readable changelog entry.

        Returns the updated content object, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.update_page(
                    page_id=page_id,
                    body_storage=body_storage,
                    title=title,
                    minor_edit=minor_edit,
                    version_message=version_message,
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def search_pages(
        cql: str,
        limit: int = 25,
        start: int = 0,
        expand: str | None = None,
    ) -> dict[str, Any]:
        """Search Confluence content using CQL.

        Uses `/rest/api/content/search`, which is supported on Confluence
        Server/Data Center 7.x. Example CQL:
        `space = "DOCS" AND type = page AND title ~ "release"`.

        Args:
            cql: A Confluence Query Language expression.
            limit: Max results (default 25).
            start: Offset for pagination (default 0).
            expand: Optional comma-separated expand parameters.

        Returns the raw Confluence search response, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.search_content(
                    cql, limit=limit, start=start, expand=expand
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def list_spaces(limit: int = 25, start: int = 0) -> dict[str, Any]:
        """List Confluence spaces visible to the PAT owner.

        Args:
            limit: Max results (default 25).
            start: Offset for pagination (default 0).
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.list_spaces(limit=limit, start=start)
            except ConfluenceError as e:
                return _format_error(e)

    # ----- Attachment tools -----------------------------------------------------

    @mcp.tool
    async def list_attachments(
        page_id: str,
        limit: int = 25,
        start: int = 0,
        filename: str | None = None,
    ) -> dict[str, Any]:
        """List attachments on a Confluence page.

        Args:
            page_id: Numeric page ID (string).
            limit: Max results (default 25).
            start: Offset for pagination (default 0).
            filename: Optional exact filename filter.

        Returns the Confluence attachments response (with `results` array),
        or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.get_attachments(
                    page_id, start=start, limit=limit, filename=filename,
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def upload_attachment(
        page_id: str,
        file_name: str,
        file_content_base64: str,
        media_type: str = "application/octet-stream",
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Upload a new attachment to a Confluence page.

        If an attachment with the same filename already exists, use
        `update_attachment` instead.

        Args:
            page_id: Numeric page ID to attach to.
            file_name: Filename for the attachment (e.g. "diagram.png").
            file_content_base64: File content encoded as base64 string.
            media_type: MIME type (default "application/octet-stream").
            comment: Optional version comment.

        Returns the created attachment object, or an error dict.
        """
        try:
            file_bytes = base64.b64decode(file_content_base64)
        except Exception as e:
            return {"ok": False, "error": f"Invalid base64 content: {e}"}
        async with _build_client(_settings()) as client:
            try:
                return await client.create_attachment(
                    page_id,
                    file_name=file_name,
                    file_content=file_bytes,
                    media_type=media_type,
                    comment=comment,
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def update_attachment(
        page_id: str,
        attachment_id: str,
        file_name: str,
        file_content_base64: str,
        media_type: str = "application/octet-stream",
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Replace the binary data of an existing attachment.

        Use `list_attachments` first to find the attachment ID.

        Args:
            page_id: Numeric page ID the attachment belongs to.
            attachment_id: Numeric attachment ID (from list_attachments).
            file_name: Filename for the new version.
            file_content_base64: New file content encoded as base64 string.
            media_type: MIME type (default "application/octet-stream").
            comment: Optional version comment.

        Returns the updated attachment object, or an error dict.
        """
        try:
            file_bytes = base64.b64decode(file_content_base64)
        except Exception as e:
            return {"ok": False, "error": f"Invalid base64 content: {e}"}
        async with _build_client(_settings()) as client:
            try:
                return await client.update_attachment_data(
                    page_id, attachment_id,
                    file_name=file_name,
                    file_content=file_bytes,
                    media_type=media_type,
                    comment=comment,
                )
            except ConfluenceError as e:
                return _format_error(e)

    @mcp.tool
    async def delete_attachment(
        attachment_id: str,
        purge: bool = False,
    ) -> dict[str, Any]:
        """Delete an attachment (move to trash, or permanently purge).

        Args:
            attachment_id: Numeric attachment ID.
            purge: If True, permanently deletes (irreversible). If False
                (default), moves to Space Trash.

        Returns `{ok: true}` on success, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                await client.delete_content(attachment_id, status="current")
                if purge:
                    await client.delete_content(attachment_id, status="trashed")
                return {"ok": True, "attachment_id": attachment_id, "purged": purge}
            except ConfluenceError as e:
                return _format_error(e)

    # Optional health endpoint when running over HTTP. Older FastMCP versions
    # may not expose `custom_route`, so guard the registration.
    custom_route = getattr(mcp, "custom_route", None)
    if callable(custom_route):
        try:
            from starlette.responses import JSONResponse

            @mcp.custom_route("/health", methods=["GET"])
            async def _health(_request: Any) -> Any:  # pragma: no cover - trivial
                return JSONResponse({"status": "ok"})
        except Exception:  # pragma: no cover - best-effort
            pass

    return mcp


def main() -> None:
    """Entry point used by the console script and the Docker CMD."""
    settings = Settings()  # type: ignore[call-arg]
    mcp = build_mcp(settings)

    transport = settings.mcp_transport
    if transport == "stdio":
        mcp.run(transport="stdio")
        return

    # FastMCP HTTP transport binds host/port; older versions may use
    # different keyword names, so try the common ones.
    host = settings.mcp_host
    port = settings.mcp_port
    # Allow Docker/process managers to override at the last second.
    host = os.environ.get("MCP_HOST", host)
    port = int(os.environ.get("MCP_PORT", port))

    try:
        mcp.run(transport=transport, host=host, port=port)
    except TypeError:
        # Fallback for FastMCP versions without host/port kwargs.
        mcp.run(transport=transport)


if __name__ == "__main__":  # pragma: no cover
    main()
