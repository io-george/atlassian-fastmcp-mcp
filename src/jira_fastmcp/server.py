"""FastMCP server exposing Jira Server/Data Center 8.20.x tools."""

from __future__ import annotations

import os
from typing import Any

from fastmcp import FastMCP

from .config import Settings
from .jira import JiraClient, JiraError


def _build_client(settings: Settings) -> JiraClient:
    return JiraClient(
        base_url=settings.jira_base_url,
        token=settings.jira_pat.get_secret_value(),
        timeout=settings.jira_timeout,
        verify=settings.jira_verify_ssl,
    )


def _format_error(e: JiraError) -> dict[str, Any]:
    return {
        "ok": False,
        "error": str(e),
        "status_code": e.status_code,
    }


def build_mcp(settings: Settings | None = None) -> FastMCP:
    """Construct the Jira FastMCP server and register all tools.

    Settings are read lazily so importing this module does not require env
    vars to be set (useful for tests).
    """

    mcp = FastMCP(
        name="jira-fastmcp-mcp",
        instructions=(
            "Tools to read, search, create, update, comment on, and transition "
            "Atlassian Jira Server/Data Center 8.20.x issues using a Personal "
            "Access Token. Description and comment bodies use plain text or "
            "Jira Server wiki markup, NOT Jira Cloud ADF."
        ),
    )

    def _settings() -> Settings:
        return settings or Settings()  # type: ignore[call-arg]

    @mcp.tool
    async def get_issue(
        issue_key: str,
        fields: str | None = None,
        expand: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a Jira issue by key.

        Args:
            issue_key: Jira issue key, e.g. "PROJ-123".
            fields: Optional comma-separated list of fields to include
                (e.g. "summary,status,assignee"). Omit for default fields.
            expand: Optional comma-separated expand parameters
                (e.g. "renderedFields,changelog").

        Returns the raw Jira issue object on success, or
        `{ok: false, error, status_code}` on failure.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.get_issue(
                    issue_key, fields=fields, expand=expand
                )
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def search_issues(
        jql: str,
        max_results: int = 25,
        start_at: int = 0,
        fields: list[str] | None = None,
    ) -> dict[str, Any]:
        """Search Jira issues with JQL via POST /rest/api/2/search.

        Args:
            jql: A JQL expression, e.g.
                `project = PROJ AND status = "In Progress" ORDER BY updated DESC`.
            max_results: Maximum issues to return (default 25).
            start_at: Pagination offset (default 0).
            fields: Optional list of field names to include in each issue.

        Returns the raw search response (`issues`, `total`, `startAt`,
        `maxResults`), or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.search_issues(
                    jql,
                    max_results=max_results,
                    start_at=start_at,
                    fields=fields,
                )
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def create_issue(
        project_key: str,
        issue_type: str,
        summary: str,
        description: str | None = None,
        labels: list[str] | None = None,
        assignee: str | None = None,
        priority: str | None = None,
        extra_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a new Jira issue.

        Description is plain text or Jira Server **wiki markup**, NOT Cloud
        ADF. For custom fields or fields not exposed as named parameters, use
        `extra_fields`, which is merged into the `fields` payload (and wins
        over the named arguments on key conflicts).

        Args:
            project_key: e.g. "PROJ".
            issue_type: e.g. "Task", "Bug", "Story".
            summary: Issue summary / title.
            description: Optional plain-text or wiki-markup body.
            labels: Optional list of labels.
            assignee: Optional username (Jira Server "name", not accountId).
            priority: Optional priority name, e.g. "High".
            extra_fields: Optional dict merged into the `fields` payload.
                Use this for custom fields, e.g.
                `{"customfield_10010": "EPIC-1", "components": [{"name": "api"}]}`.

        Returns the created issue stub (`id`, `key`, `self`), or an error
        dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.create_issue(
                    project_key=project_key,
                    issue_type=issue_type,
                    summary=summary,
                    description=description,
                    labels=labels,
                    assignee=assignee,
                    priority=priority,
                    extra_fields=extra_fields,
                )
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def update_issue(
        issue_key: str,
        summary: str | None = None,
        description: str | None = None,
        labels: list[str] | None = None,
        assignee: str | None = None,
        priority: str | None = None,
    ) -> dict[str, Any]:
        """Update basic fields on an existing Jira issue.

        Only basic fields are supported here (summary, description, labels,
        assignee, priority). For custom fields or advanced operations, use
        the Jira REST API directly. Description is plain text or Jira Server
        wiki markup, NOT Cloud ADF.

        Returns `{ok: true, key, updated: [...field names]}` on success, or
        an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.update_issue(
                    issue_key,
                    summary=summary,
                    description=description,
                    labels=labels,
                    assignee=assignee,
                    priority=priority,
                )
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def add_comment(issue_key: str, body: str) -> dict[str, Any]:
        """Add a comment to an issue.

        `body` is plain text or Jira Server wiki markup, NOT Cloud ADF.

        Returns the created comment object, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.add_comment(issue_key, body)
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def get_transitions(issue_key: str) -> dict[str, Any]:
        """List transitions currently available for an issue.

        Returns `{transitions: [{id, name, to: {...}}, ...]}` from
        `/rest/api/2/issue/{key}/transitions`, or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.get_transitions(issue_key)
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def transition_issue(
        issue_key: str,
        transition_id: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Apply a workflow transition to an issue.

        Use `get_transitions` first to discover the valid `transition_id` for
        the issue's current status. If `comment` is provided, it is added in
        the same request via the `update.comment` block.

        Returns `{ok: true, key, transition_id}` on success, or an error
        dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.transition_issue(
                    issue_key, transition_id, comment=comment
                )
            except JiraError as e:
                return _format_error(e)

    @mcp.tool
    async def list_projects() -> Any:
        """List Jira projects visible to the PAT owner.

        Returns the raw `/rest/api/2/project` response (a list of project
        objects), or an error dict.
        """
        async with _build_client(_settings()) as client:
            try:
                return await client.list_projects()
            except JiraError as e:
                return _format_error(e)

    # Optional health endpoint when running over HTTP.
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

    host = settings.mcp_host
    port = settings.mcp_port
    host = os.environ.get("MCP_HOST", host)
    port = int(os.environ.get("MCP_PORT", port))

    try:
        mcp.run(transport=transport, host=host, port=port)
    except TypeError:
        mcp.run(transport=transport)


if __name__ == "__main__":  # pragma: no cover
    main()
