FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --upgrade pip \
 && pip install .

RUN useradd --create-home --uid 1000 mcp \
 && chown -R mcp:mcp /app
USER mcp

ENV MCP_HOST=0.0.0.0 \
    MCP_PORT=8000 \
    MCP_TRANSPORT=http \
    MCP_SERVICE=confluence

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${MCP_PORT}/health" || exit 1

# Single image, two services. MCP_SERVICE=confluence|jira selects the entry
# point at container start. docker-compose sets this per service.
CMD ["sh", "-c", "case \"${MCP_SERVICE:-confluence}\" in jira) exec jira-fastmcp-mcp ;; confluence) exec confluence-fastmcp-mcp ;; *) echo \"Unknown MCP_SERVICE: ${MCP_SERVICE}\" >&2; exit 64 ;; esac"]
