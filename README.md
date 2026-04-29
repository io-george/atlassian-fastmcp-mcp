# atlassian-fastmcp-mcp

Two Dockerized [FastMCP](https://github.com/jlowin/fastmcp) servers in one
repository:

- **Confluence MCP** — exposes **Atlassian Confluence Server / Data Center
  7.13.2** as MCP tools (read, search, create, edit pages).
- **Jira MCP** — exposes **Atlassian Jira Server / Data Center 8.20.x**
  (tested against `Atlassian Jira Project Management Software v8.20.1`) as
  MCP tools (read, search, create, update, comment, transition issues).

Both services are built specifically for **self-hosted Atlassian** (not
Cloud) and authenticate with a **Personal Access Token (PAT)** sent as
`Authorization: Bearer <token>`. Jira Cloud's Atlassian Document Format
(ADF) is **not** used — descriptions and comments are plain text or
Jira Server wiki markup.

## Features

- FastMCP-based servers, run over HTTP (default) or stdio.
- Confluence Server / Data Center REST (`/rest/api/...`).
- Jira Server / Data Center REST v2 (`/rest/api/2/...`).
- One Docker image, two services selected by `MCP_SERVICE=confluence|jira`.
- `docker compose up -d` runs both services side by side on different host
  ports (defaults: Confluence **9988**, Jira **9989**).
- `/health` HTTP endpoint on each service for container health checks.
- Tests use mocked HTTP — no real Atlassian credentials required.

## Compatibility

- **Confluence:** Server / Data Center **7.13.2** (and other 7.x DC
  versions that support PAT auth — DC 7.9+).
- **Jira:** Server / Data Center **8.20.x**, e.g.
  `Atlassian Jira Project Management Software v8.20.1#820001-sha1:6d4b94d`.
- **Atlassian Cloud is NOT supported.** Cloud uses email + API token via
  Basic auth and ADF, neither of which is compatible with this server.
- PATs require Data Center (or Server with the PAT add-on). Create one
  from your profile → **Personal Access Tokens** in either product.
- Each PAT inherits **its owner's permissions** — the server can only do
  what the PAT owner can do.

## Quick start (Docker Compose)

```bash
git clone https://github.com/fonteijne/atlassian-fastmcp-mcp.git
cd atlassian-fastmcp-mcp
cp .env.example .env
# edit .env — set CONFLUENCE_* and JIRA_* base URLs and PATs

docker compose up -d --build

curl -fsS http://localhost:9988/health   # -> {"status":"ok"}   Confluence MCP
curl -fsS http://localhost:9989/health   # -> {"status":"ok"}   Jira MCP
```

The two services listen on `http://localhost:9988` (Confluence) and
`http://localhost:9989` (Jira) by default. Override the published ports
with `CONFLUENCE_MCP_PORT=...` and `JIRA_MCP_PORT=...` in `.env`.

You can run only one service:

```bash
docker compose up -d confluence-mcp
docker compose up -d jira-mcp
```

## Required environment variables

Both services share the same `.env` file. Each service reads only the
variables it needs.

### Confluence

| Variable                | Required | Default | Notes                                                                               |
| ----------------------- | -------- | ------- | ----------------------------------------------------------------------------------- |
| `CONFLUENCE_BASE_URL`   | yes      | —       | e.g. `https://wiki.example.com` or `https://example.com/confluence` (with context). |
| `CONFLUENCE_PAT`        | yes      | —       | Sent as `Authorization: Bearer <token>`. Never logged.                              |
| `CONFLUENCE_TIMEOUT`    | no       | `30`    | HTTP timeout in seconds.                                                            |
| `CONFLUENCE_VERIFY_SSL` | no       | `true`  | Set to `false` only for self-signed certs in trusted dev environments.              |

### Jira

| Variable           | Required | Default | Notes                                                                          |
| ------------------ | -------- | ------- | ------------------------------------------------------------------------------ |
| `JIRA_BASE_URL`    | yes      | —       | e.g. `https://jira.example.com` or `https://example.com/jira` (with context).  |
| `JIRA_PAT`         | yes      | —       | Sent as `Authorization: Bearer <token>`. Never logged.                         |
| `JIRA_TIMEOUT`     | no       | `30`    | HTTP timeout in seconds.                                                       |
| `JIRA_VERIFY_SSL`  | no       | `true`  | Set to `false` only for self-signed certs in trusted dev environments.         |

### Server / transport

| Variable              | Required | Default      | Notes                                                                   |
| --------------------- | -------- | ------------ | ----------------------------------------------------------------------- |
| `MCP_HOST`            | no       | `0.0.0.0`    | Bind host inside the container.                                         |
| `MCP_PORT`            | no       | `8000`       | Bind port inside the container.                                         |
| `MCP_TRANSPORT`       | no       | `http`       | `http` (recommended) or `stdio`.                                        |
| `MCP_SERVICE`         | no       | `confluence` | Which service the container runs: `confluence` or `jira`. Set per-service in `docker-compose.yml`. |
| `CONFLUENCE_MCP_PORT` | no       | `9988`       | Host port published by docker-compose for Confluence.                   |
| `JIRA_MCP_PORT`       | no       | `9989`       | Host port published by docker-compose for Jira.                         |

## MCP client configuration

### HTTP transport (recommended for Docker)

Point your MCP client at each running server URL.

```json
{
  "mcpServers": {
    "confluence": {
      "transport": "http",
      "url": "http://localhost:9988"
    },
    "jira": {
      "transport": "http",
      "url": "http://localhost:9989"
    }
  }
}
```

The exact MCP path depends on the FastMCP version; the `/health`
endpoint confirms reachability.

### stdio transport via `docker run`

For clients that only support stdio, run the image directly and select
the service with `MCP_SERVICE`:

```json
{
  "mcpServers": {
    "confluence": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--env-file", "/abs/path/to/.env",
        "-e", "MCP_TRANSPORT=stdio",
        "-e", "MCP_SERVICE=confluence",
        "atlassian-fastmcp-mcp:latest"
      ]
    },
    "jira": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--env-file", "/abs/path/to/.env",
        "-e", "MCP_TRANSPORT=stdio",
        "-e", "MCP_SERVICE=jira",
        "atlassian-fastmcp-mcp:latest"
      ]
    }
  }
}
```

Build the image first with `docker compose build` (or
`docker build -t atlassian-fastmcp-mcp:latest .`).

## Confluence tools

All tools return either the raw Confluence response object or, on failure,
`{ "ok": false, "error": "...", "status_code": 4xx|5xx|null }`.

### `get_page(page_id, expand="body.storage,version,space,ancestors")`
Fetch a page by numeric ID.

### `create_page(space_key, title, body_storage, parent_id?)`
Create a new page. **`body_storage` must be Confluence storage format
(XHTML), not Markdown.**

```python
create_page(
    space_key="DOCS",
    title="Release notes 2026.04",
    body_storage="<p>Highlights:</p><ul><li><strong>New</strong> tools</li></ul>",
    parent_id="1234567",
)
```

### `update_page(page_id, body_storage, title?, minor_edit?, version_message?)`
Updates an existing page. The server fetches the current `version.number`
and submits `current + 1`, so callers don't need to track versions.

### `search_pages(cql, limit=25, start=0, expand?)`
Search using CQL via `/rest/api/content/search`. Example CQL:
`space = "DOCS" AND type = page AND title ~ "release"`.

### `list_spaces(limit=25, start=0)`
List spaces visible to the PAT owner.

### Storage format vs Markdown

Confluence's `body.storage` is **XHTML with Atlassian extensions**, not
Markdown. Examples:

| You want      | storage-format snippet                                                |
| ------------- | --------------------------------------------------------------------- |
| Paragraph     | `<p>Hello world</p>`                                                  |
| Bold + italic | `<p><strong>bold</strong> and <em>italic</em></p>`                    |
| Heading 2     | `<h2>Section</h2>`                                                    |
| Bullet list   | `<ul><li>one</li><li>two</li></ul>`                                   |
| Code block    | `<ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[print("hi")]]></ac:plain-text-body></ac:structured-macro>` |
| Info panel    | `<ac:structured-macro ac:name="info"><ac:rich-text-body><p>Note</p></ac:rich-text-body></ac:structured-macro>` |

If you have Markdown, convert it to storage format before calling
`create_page`/`update_page`.

## Jira tools

All tools return either the raw Jira response or, on failure,
`{ "ok": false, "error": "...", "status_code": 4xx|5xx|null }`. Description
and comment bodies are plain text or Jira Server **wiki markup**, NOT
Cloud ADF.

### `get_issue(issue_key, fields?, expand?)`
Fetch an issue by key, e.g. `PROJ-123`.

### `search_issues(jql, max_results=25, start_at=0, fields?)`
JQL search via `POST /rest/api/2/search`.

```python
search_issues(
    jql='project = PROJ AND status = "In Progress" ORDER BY updated DESC',
    max_results=10,
    fields=["summary", "status", "assignee"],
)
```

### `create_issue(project_key, issue_type, summary, description?, labels?, assignee?, priority?, extra_fields?)`
Create a new issue. The simple interface covers the common starter set;
`extra_fields` is merged into the `fields` payload for custom fields and
anything else not exposed as a named parameter.

```python
create_issue(
    project_key="PROJ",
    issue_type="Bug",
    summary="Login fails on Safari",
    description="Steps to reproduce:\n1. ...\n2. ...",
    labels=["regression", "browser-safari"],
    assignee="alice",
    priority="High",
    extra_fields={
        "components": [{"name": "frontend"}],
        "customfield_10010": "EPIC-12",
    },
)
```

### `update_issue(issue_key, summary?, description?, labels?, assignee?, priority?)`
Update **basic fields only**. For custom-field updates or advanced
operations, call the Jira REST API directly. Returns
`{ok: true, key, updated: [...]}`.

### `add_comment(issue_key, body)`
Add a comment. Plain text / wiki markup.

### `get_transitions(issue_key)`
List transitions currently available for the issue's status.

### `transition_issue(issue_key, transition_id, comment?)`
Apply a workflow transition. Use `get_transitions` first to discover the
valid `transition_id`. If `comment` is provided, it is added in the same
request via the `update.comment` block.

```python
get_transitions("PROJ-1")
# -> {"transitions": [{"id": "31", "name": "Done", "to": {"name": "Done"}}, ...]}
transition_issue("PROJ-1", "31", comment="Verified in staging")
```

### `list_projects()`
List Jira projects visible to the PAT owner.

## Security notes

- **Never commit `.env`.** It is `.gitignore`'d by default; `.env.example`
  is the template you should commit.
- Each PAT grants exactly the Confluence/Jira permissions of its owner.
  Treat them like passwords.
- Rotate PATs periodically. Atlassian PATs can be set to auto-expire — do
  that.
- These servers do not log token values, but be careful with reverse
  proxies, request loggers, and APM agents that may capture
  `Authorization` headers.
- Run the containers behind your normal network controls; the MCP HTTP
  transport itself does not authenticate clients.

## Troubleshooting

Confluence and Jira share the same self-hosted error patterns.

- **401 Unauthorized** — PAT is invalid, expired, or not accepted.
  Recreate the PAT in Confluence/Jira and update `.env`. Check that the
  user account is active and not locked.
- **403 Forbidden** — PAT is valid but lacks permission. For Confluence,
  grant the PAT owner the right space permissions; for Jira, check
  project / issue permissions and the workflow.
- **404 Not Found / `<!DOCTYPE html>` error pages** — the most common
  cause is the wrong context path. Self-hosted instances are often
  deployed under a path like `/confluence` or `/jira`. Use
  `CONFLUENCE_BASE_URL=https://example.com/confluence` or
  `JIRA_BASE_URL=https://example.com/jira`, not the bare host.
- **400 "Field 'X' cannot be set"** (Jira `create_issue`) — the field is
  not on the create screen for that project/issue type, or is restricted
  by a workflow. Configure the screen in Jira admin, or omit the field /
  use `extra_fields` accordingly.
- **400 "customfield_XXXXX cannot be set"** — custom fields require the
  exact ID (e.g. `customfield_10010`) and the format Jira expects (string,
  object with `value`, array of objects, etc.). Inspect the field's
  current value via `get_issue(... , expand="renderedFields")` to learn
  its shape.
- **"Transition is not valid"** — `transition_id` does not match a
  transition currently available from the issue's status. Always call
  `get_transitions` first; valid transitions depend on the workflow and
  the PAT owner's permissions.
- **409 / version conflict on Confluence update** — someone else edited
  the page between the `GET` and the `PUT`. Retry; `update_page` always
  refetches the latest version.
- **400 "Invalid storage format"** (Confluence) — `body_storage` must be
  valid XHTML in storage format. Plain Markdown will be rejected.
- **SSL errors against an internal CA** — set `CONFLUENCE_VERIFY_SSL=false`
  / `JIRA_VERIFY_SSL=false` for local testing, or mount your CA bundle
  into the container.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Tests mock all HTTP via `respx` and need no real Atlassian access. Lint
with `ruff check .`.

## License

MIT
