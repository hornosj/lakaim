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

MODEL = os.environ.get("LAKAIM_MODEL", "claude-opus-5-5")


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
