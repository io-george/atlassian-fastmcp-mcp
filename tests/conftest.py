import os

# Ensure config-loading code in tests has dummy values; individual tests
# override env via monkeypatch when they need different values.
os.environ.setdefault("CONFLUENCE_BASE_URL", "https://wiki.example.com")
os.environ.setdefault("CONFLUENCE_PAT", "test-token")
os.environ.setdefault("JIRA_BASE_URL", "https://jira.example.com")
os.environ.setdefault("JIRA_PAT", "test-token")
