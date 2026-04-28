"""FastMCP server for Atlassian Confluence Server/Data Center 7.13.2."""

from .config import Settings
from .confluence import ConfluenceClient, ConfluenceError

__version__ = "0.1.0"

__all__ = ["ConfluenceClient", "ConfluenceError", "Settings", "__version__"]
