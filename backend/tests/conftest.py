import pytest


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """No test calls the real Claude, even in a terminal that has the key."""
    for v in ("LAKAIM_ANTHROPIC_CONNECTION", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY"):
        monkeypatch.delenv(v, raising=False)


@pytest.fixture(autouse=True)
def process_inline(monkeypatch):
    """POST .../process answers with the result directly (the background path has its own test)."""
    from lakaim import server

    monkeypatch.setattr(server, "RUN_JOBS_INLINE", True)
