# 0001 — The agent lives on a Sprite; the public Machine only serves the site and forwards

Date: 2026-11-24 · Status: accepted

## Context

Lakaim was born for Fly.io's Hacksgiving 2026, which requires an agent running
on a **Sprite** and using at least one **Sprites Connector**. The agent needs
three things an ephemeral process doesn't provide:

- a disk that persists: sessions, coach memory, conversation, recordings and generated scenarios;
- access to Claude without the API key living in the code or on the disk;
- a public address for friends to use.

The Sprite has a persistent disk and sleeps on its own, but its URL is private:
it requires the whole org token (`org/id/token-id/value`). There is no
documented private network between Sprite and Machine (6PN).

## Decision

1. **The Sprite is the agent's computer** (`lakaim-joao`). The `lakaim` service
   (`sprite-env services`, port 8080) runs the server in **engine mode**:
   - analyzes the session;
   - stores everything in `/home/sprite/lakaim-data`;
   - runs the coach in the background.
2. **Claude is reached through the gateway's Anthropic connector**
   (`https://api.sprites.dev/v1/gateway/anthropic/<connection>`).
   - The gateway recognizes the Sprite by Fly's signature and attaches the credential.
   - The SDK only receives a fake key (`sprites-gateway`).
   - The connector's policy only allows sprites with the `lakaim` label.
3. **The public Fly Machine** (`lakaim.fly.dev`, region `gru`, `auto_stop`) runs
   the same server in **forwarding mode** (`LAKAIM_UPSTREAM`):
   - serves the built site;
   - forwards `/api/*` to the Sprite with the token in `Authorization: Bearer`;
   - stores the token only as a secret (`LAKAIM_UPSTREAM_TOKEN`).
4. A single codebase (`backend/lakaim/server.py`) covers both modes. Routes that
   only make sense on the engine, like `/api/access` and `/api/admin/*`, exist
   only there (`tests/test_proxy_mode.py`).

## Rationale

- The Sprite's disk is the player's memory. No database and no volume to
  manage, and the Sprite sleeps along with it.
- The Claude key stays in the Fly org, not on the Sprite or the Machine. Leaking
  the disk doesn't leak the key.
- The Machine sleeps without traffic and wakes on the first request. Cost stays
  near zero, and the Sprite is never exposed directly.

## Consequences

- Every request pays for two hops: browser → Machine → Sprite. If the Sprite is
  asleep, the first request waits for it to wake up. The forwarding timeouts
  are generous.
- `sprite/deploy.ps1` has to wake the Sprite before uploading the package
  (commit `66321d3`).
- One Machine for N players and a single Sprite: see [0006](0006-one-coach-per-player-one-sprite.md).
