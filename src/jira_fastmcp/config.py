"""Configuration loaded from environment variables for the Jira MCP."""

from __future__ import annotations

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Jira FastMCP server.

    Reads environment variables; a `.env` file at the project root is honored
    for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    jira_base_url: str = Field(
        ...,
        description=(
            "Jira Server/Data Center base URL, including any context path "
            "(e.g. https://jira.example.com or https://example.com/jira)."
        ),
    )
    jira_pat: SecretStr = Field(
        ...,
        description="Personal Access Token (Bearer). Never logged.",
    )
    jira_timeout: float = Field(
        default=30.0, description="HTTP timeout in seconds.", ge=1.0
    )
    jira_verify_ssl: bool = Field(
        default=True, description="Verify TLS certificates."
    )

    mcp_host: str = Field(default="0.0.0.0", description="MCP HTTP bind host.")
    mcp_port: int = Field(default=8000, description="MCP HTTP bind port.")
    mcp_transport: str = Field(
        default="http",
        description="MCP transport: 'http' (recommended for Docker) or 'stdio'.",
    )

    @field_validator("jira_base_url")
    @classmethod
    def _strip_trailing_slash(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("JIRA_BASE_URL must not be empty")
        return v.rstrip("/")

    @field_validator("mcp_transport")
    @classmethod
    def _validate_transport(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {"http", "stdio", "sse"}:
            raise ValueError("MCP_TRANSPORT must be one of: http, stdio, sse")
        return v
