"""Configuration loaded from environment variables."""

from __future__ import annotations

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Reads from environment variables, prefixed or unprefixed. A `.env` file at
    the project root is honored for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    confluence_base_url: str = Field(
        ...,
        description=(
            "Confluence Server/Data Center base URL, including any context path "
            "(e.g. https://wiki.example.com or https://example.com/confluence)."
        ),
    )
    confluence_pat: SecretStr = Field(
        ...,
        description="Personal Access Token (Bearer). Never logged.",
    )
    confluence_timeout: float = Field(
        default=30.0, description="HTTP timeout in seconds.", ge=1.0
    )
    confluence_verify_ssl: bool = Field(
        default=True, description="Verify TLS certificates."
    )

    mcp_host: str = Field(default="0.0.0.0", description="MCP HTTP bind host.")
    mcp_port: int = Field(default=8000, description="MCP HTTP bind port.")
    mcp_transport: str = Field(
        default="http",
        description="MCP transport: 'http' (recommended for Docker) or 'stdio'.",
    )

    @field_validator("confluence_base_url")
    @classmethod
    def _strip_trailing_slash(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("CONFLUENCE_BASE_URL must not be empty")
        return v.rstrip("/")

    @field_validator("mcp_transport")
    @classmethod
    def _validate_transport(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {"http", "stdio", "sse"}:
            raise ValueError("MCP_TRANSPORT must be one of: http, stdio, sse")
        return v
