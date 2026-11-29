# 0002 — The coach is its own tool loop, and every number comes from a tool

Date: 2026-11-24 · Status: accepted

## Context

aimscope had its coach in Clojure: a deterministic mode (skills, residual,
GOAP) and an Embabel agent with an additive LLM. Three runtimes (Rust, Python
and Clojure) were expensive to maintain and to put on a Sprite. The user
preferred Python.

The central risk of an LLM coach is **making up numbers**: praising a reaction
that wasn't measured or citing an improvement that didn't happen.

## Decision

1. **Python, the official `anthropic` SDK, a hand-written loop** (`backend/lakaim/coach/agent.py`).
   - Model `claude-opus-5-5` (`LAKAIM_MODEL`), `thinking: adaptive` and `medium` effort.
   - Up to 10 model calls per request and 16,000 output tokens.
   - The system prompt is sent with `cache_control` to reuse the cache.
2. **Tools that only read real numbers** (`coach/tools.py`):
   - sessions: `list_sessions`, `get_session`, `get_trials`, `compare_sessions`;
   - matches: `list_recordings`, `get_duels`;
   - progress: `get_progress`;
   - memory: `read_memory` and `remember`, with at most 600 characters per note;
   - action: `generate_scenario`.
3. **Prompt rule 1** (`coach/prompts.py`): every number cited comes from a tool
   in this conversation. What wasn't measured is stated as not measured.
4. The read of each session runs **in the background**. The result screen shows
   the measures right away and the read arrives later (status `pending`, `done`,
   `error` or `limit`).
5. Memory is one `memory.jsonl` per player, with short durable notes. There is
   no vector database.

## Rationale

- A ~100-line loop gives full control over cost (cap on calls, daily cap for
  guests) and format. No extra runtime on the Sprite.
- Measuring is the sensor's job and writing is the model's job. Separating the
  two makes the coach auditable: every number on screen has a source tool.
- The Claude Agent SDK and Managed Agents were considered. They were left out
  because the agent has to live on the Sprite, because of the disk and the
  connector ([0001](0001-agent-on-sprite-machine-only-forwards.md)), and because
  a loop with 10 tools doesn't call for orchestration.

## Consequences

- Changing a measure requires updating its description in the prompt. The
  prompt is the documentation the model reads.
- The coach tests run with a fake client (`tests/test_coach.py`). The real
  model was only exercised by hand, on the Sprite.
