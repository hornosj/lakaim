"""De onde vem o Claude.

- No Sprite: pelo connector Anthropic do gateway. O Sprite não guarda chave; o
  gateway identifica o Sprite pela assinatura da Fly e anexa a credencial.
  Basta LAKAIM_ANTHROPIC_CONNECTION (o id do connector).
- Fora do Sprite (desenvolvimento): a chave da variável ANTHROPIC_API_KEY ou
  CLAUDE_API_KEY.
- Sem nenhum dos dois, o coach fica desligado e o site mostra só as medidas.
"""

from __future__ import annotations

import os

import anthropic

GATEWAY = "https://api.sprites.dev/v1/gateway/anthropic/{connection}"
# o gateway ignora a chave do cliente; o SDK só exige que exista uma
GATEWAY_PLACEHOLDER_KEY = "sprites-gateway"

# Dois papéis, dois modelos (benchmark em docs/design-modelos.md):
# - análise: a leitura de cada sessão e o chat (o volume: rápido e barato);
# - geração: o agente que lê os duelos de uma partida e gera o mapa.
MODEL = os.environ.get("LAKAIM_MODEL", "claude-sonnet-5-5")
# O benchmark de 24/11/2026 (evals/gen_bench.py) empatou Sonnet e Opus na geração
# (foco certo, explicação), com o Sonnet 2,4x mais barato e mais rápido: fica o Sonnet.
GEN_MODEL = os.environ.get("LAKAIM_GEN_MODEL", "claude-sonnet-5-5")

# US$ por milhão de tokens: (entrada, saída, leitura de cache). A escrita de cache
# (TTL de 5 min) custa 1,25× a entrada. Tabela da API em 25/11/2026.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_write: int = 0, cache_read: int = 0,
             cache_write_1h: int = 0) -> float:
    """O custo de um pedido pelos campos de `usage` (0 se o modelo não está na tabela).
    `cache_write` é o total gravado; `cache_write_1h` é a parte com TTL de 1 hora (2×)."""
    p_in, p_out, p_read = PRICES.get(model, (0.0, 0.0, 0.0))
    write = (cache_write - cache_write_1h) * 1.25 + cache_write_1h * 2.0
    return (input_tokens * p_in + write * p_in + cache_read * p_read + output_tokens * p_out) / 1e6


def mode() -> str:
    if os.environ.get("LAKAIM_ANTHROPIC_CONNECTION"):
        return "gateway"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_API_KEY"):
        return "api_key"
    return "off"


def make_client() -> anthropic.Anthropic | None:
    m = mode()
    if m == "gateway":
        conn = os.environ["LAKAIM_ANTHROPIC_CONNECTION"]
        return anthropic.Anthropic(api_key=GATEWAY_PLACEHOLDER_KEY, base_url=GATEWAY.format(connection=conn))
    if m == "api_key":
        return anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY") or os.environ["CLAUDE_API_KEY"])
    return None
