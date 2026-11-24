import pytest


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Nenhum teste chama o Claude de verdade, mesmo num terminal com a chave."""
    for v in ("LAKAIM_ANTHROPIC_CONNECTION", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY"):
        monkeypatch.delenv(v, raising=False)
