# confluence-fastmcp-mcp

A Dockerized [FastMCP](https://github.com/jlowin/fastmcp) server that exposes
**Atlassian Confluence Server / Data Center 7.13.2** as MCP tools, so AI
agents can read, search, create, and edit Confluence pages.

This server is built specifically for **self-hosted Confluence** (not Cloud)
and authenticates with a **Personal Access Token (PAT)** sent as
`Authorization: Bearer <token>`.

## Features

- FastMCP-based server, runs over HTTP (default) or stdio
- Confluence Server / Data Center REST API (`/rest/api/...`)
- Tools: `get_page`, `create_page`, `update_page`, `search_pages`,
  `list_spaces`
- Safe updates: `update_page` fetches the current page and increments
  `version.number` automatically
- Docker + Docker Compose are the primary runtime path
- `/health` HTTP endpoint for container health checks
- Tests use mocked HTTP — no real Confluence credentials required

## Compatibility

- **Confluence target:** Server / Data Center **7.13.2** (and other 7.x DC
  versions that support PAT auth — DC 7.9+).
- **Confluence Cloud is NOT supported** by this server. Cloud uses
  email + API token via Basic auth and a different API surface.
- PATs require Confluence Data Center (or Server with the PAT add-on). Create
  one from your profile → **Settings → Personal Access Tokens**.
- The PAT inherits **your Confluence permissions** — the server can only do
  what the PAT owner can do.

## Quick start (Docker Compose)

```bash
git clone https://github.com/fonteijne/confluence-fastmcp-mcp.git
cd confluence-fastmcp-mcp
cp .env.example .env
# edit .env — set CONFLUENCE_BASE_URL and CONFLUENCE_PAT

docker compose up -d --build
curl -fsS http://localhost:8000/health   # -> {"status":"ok"}
```

The MCP server listens on `http://localhost:8000` by default. Override the
published port with `MCP_PUBLISH_PORT=9000 docker compose up -d`.

## Required environment variables

| Variable                | Required | Default                | Notes                                                                                |
| ----------------------- | -------- | ---------------------- | ------------------------------------------------------------------------------------ |
| `CONFLUENCE_BASE_URL`   | yes      | —                      | e.g. `https://wiki.example.com` or `https://example.com/confluence` (with context).  |
| `CONFLUENCE_PAT`        | yes      | —                      | Sent as `Authorization: Bearer <token>`. Never logged.                               |
| `CONFLUENCE_TIMEOUT`    | no       | `30`                   | HTTP timeout in seconds.                                                             |
| `CONFLUENCE_VERIFY_SSL` | no       | `true`                 | Set to `false` only for self-signed certs in trusted dev environments.               |
| `MCP_HOST`              | no       | `0.0.0.0`              | Bind host inside the container.                                                      |
| `MCP_PORT`              | no       | `8000`                 | Bind port inside the container.                                                      |
| `MCP_TRANSPORT`         | no       | `http`                 | `http` (recommended) or `stdio`.                                                     |
| `MCP_PUBLISH_PORT`      | no       | `8000`                 | Host port published by docker-compose.                                               |

## MCP client configuration

### HTTP transport (recommended for Docker)

Most MCP clients accept an HTTP endpoint. Point your client at the running
server URL, e.g. `http://localhost:8000/mcp` (the exact path depends on the
FastMCP version; consult the FastMCP docs and the `/health` endpoint to
confirm the server is reachable).

Example (Claude Desktop / generic MCP client config snippet):

```json
{
  "mcpServers": {
    "confluence": {
      "transport": "http",
      "url": "http://localhost:8000"
    }
  }
}
```

### stdio transport via `docker run`

If your MCP client only supports stdio, run the container in stdio mode:

```json
{
  "mcpServers": {
    "confluence": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--env-file", "/abs/path/to/.env",
        "-e", "MCP_TRANSPORT=stdio",
        "confluence-fastmcp-mcp:latest"
      ]
    }
  }
}
```

Build the image first with `docker compose build` (or
`docker build -t confluence-fastmcp-mcp:latest .`).

## Tools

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

## Storage format vs Markdown

Confluence's `body.storage` is **XHTML with Atlassian extensions**, not
Markdown. Examples:

| You want            | storage-format snippet                                                |
| ------------------- | --------------------------------------------------------------------- |
| Paragraph           | `<p>Hello world</p>`                                                  |
| Bold + italic       | `<p><strong>bold</strong> and <em>italic</em></p>`                    |
| Heading 2           | `<h2>Section</h2>`                                                    |
| Bullet list         | `<ul><li>one</li><li>two</li></ul>`                                   |
| Code block          | `<ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[print("hi")]]></ac:plain-text-body></ac:structured-macro>` |
| Info panel          | `<ac:structured-macro ac:name="info"><ac:rich-text-body><p>Note</p></ac:rich-text-body></ac:structured-macro>` |

If you have Markdown, convert it to storage format before calling
`create_page`/`update_page`. Many agents do this conversion themselves.

## Security notes

- **Never commit `.env`.** It is `.gitignore`'d by default; `.env.example` is
  the template you should commit.
- The PAT grants exactly the Confluence permissions of its owner. Treat it
  like a password.
- Rotate the PAT periodically. Atlassian PATs can be set to auto-expire —
  do that.
- This server does not log token values, but be careful with reverse
  proxies, request loggers, and APM agents that may capture
  `Authorization` headers.
- Run the container behind your normal network controls; the MCP HTTP
  transport itself does not authenticate clients.

## Troubleshooting

- **401 Unauthorized** — PAT is invalid, expired, or not accepted. Recreate
  the PAT in Confluence and update `.env`. Check that the user account is
  active and not locked.
- **403 Forbidden** — PAT is valid but lacks permission on the target space
  or page. Grant the PAT owner the right space permissions.
- **404 Not Found / `<!DOCTYPE html>` error pages** — the most common cause
  is the wrong context path. Self-hosted Confluence is often deployed under
  a path like `/confluence`. Use
  `CONFLUENCE_BASE_URL=https://example.com/confluence`, not
  `https://example.com`.
- **409 / version conflict on update** — someone else edited the page
  between the `GET` and the `PUT`. Retry the update; the server always
  refetches the latest version on each `update_page` call.
- **400 "Invalid storage format"** — `body_storage` must be valid XHTML in
  Confluence storage format. Plain Markdown will be rejected. Validate
  snippets by opening Confluence's "View Storage Format" page tools.
- **SSL errors against an internal CA** — set `CONFLUENCE_VERIFY_SSL=false`
  for local testing, or mount your CA bundle into the container.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Tests mock all HTTP via `respx` and need no real Confluence access.

## License

MIT
