"""FastMCP server for Atlassian Jira Server/Data Center 8.20.x."""

from .config import Settings
from .jira import JiraClient, JiraError

__version__ = "0.1.0"

__all__ = ["JiraClient", "JiraError", "Settings", "__version__"]
