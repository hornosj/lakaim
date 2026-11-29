"""Where Claude comes from.

- On the Sprite: through the gateway's Anthropic connector. The Sprite holds no
  key; the gateway identifies the Sprite by its Fly signature and attaches the
  credential. Only LAKAIM_ANTHROPIC_CONNECTION (the connector id) is needed.
- Outside the Sprite (development): the key from the ANTHROPIC_API_KEY or
  CLAUDE_API_KEY variable.
- With neither, the coach is off and the site shows only the measures.
"""

from __future__ import annotations

import os

import anthropic

GATEWAY = "https://api.sprites.dev/v1/gateway/anthropic/{connection}"
# the gateway ignores the client's key; the SDK just requires one to exist
GATEWAY_PLACEHOLDER_KEY = "sprites-gateway"

# Two roles, two models (benchmark in docs/design-models.md):
# - analysis: the reading of each session and the chat (the volume: fast and cheap);
# - generation: the agent that reads the duels of a match and generates the map.
MODEL = os.environ.get("LAKAIM_MODEL", "claude-sonnet-5-5")
# The 2026-11-24 benchmark (evals/gen_bench.py) tied Sonnet and Opus on generation
# (right focus, explanation), with Sonnet 2.4x cheaper and faster: Sonnet stays.
GEN_MODEL = os.environ.get("LAKAIM_GEN_MODEL", "claude-sonnet-5-5")

# US$ per million tokens: (input, output, cache read). Cache writes
# (5 min TTL) cost 1.25× the input. API price table as of 2026-11-25.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_write: int = 0, cache_read: int = 0,
             cache_write_1h: int = 0) -> float:
    """The cost of a request from the `usage` fields (0 if the model is not in the table).
    `cache_write` is the total written; `cache_write_1h` is the part with a 1 hour TTL (2×)."""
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
