# 0006 — One coach per player: personal code and separate folders on a single Sprite

Date: 2026-11-24 · Status: accepted

## Context

The owner sent the link to a friend to test, and the friend **could see the
owner's data**: a single access code, a single Sprite and a single folder. Each
person needs their own coach, with separate memory, sessions, recordings and
conversation.

Options:

- accounts with login;
- one Sprite per player. The Free plan has 3 sprites, and the org already uses 3.
- one Sprite with a folder per player.

## Decision (the user's choice)

1. **Personal code** (`backend/lakaim/players.py`).
   - It is stored **only as sha256** and compared in constant time.
   - The plaintext code is shown once, at creation.
   - The `x-lakaim-code` header goes with every request. The Machine only forwards; the Sprite decides.
2. **One Sprite, separate folders**:
   - the middleware resolves the player per request (contextvar);
   - `store()` points to `players/<id>/`;
   - the coach only sees the folder of whoever is talking.
3. **The owner** comes from the sha256 of their code (`LAKAIM_OWNER_CODE_SHA256`),
   which `deploy.ps1` computes from the `LAKAIM_ACCESS_CODE` user variable.
   - The Sprite never sees the owner's code.
   - The owner inherits the old data lying loose at the root (`ensure_owner`).
4. **The Players panel**, owner only, creates and revokes codes.
5. **Cap for guests**: 30 coach calls per day (`LAKAIM_GUEST_LLM_PER_DAY`),
   because they spend the owner's credits. Above that, the chat returns 429 and
   the read gets status `limit`.

## Rationale

- It's the smallest step that fixes the leak without login, email or a database.
- Per-player folders keep the "disk is memory" model of
  [0001](0001-agent-on-sprite-machine-only-forwards.md).

## Consequences

- The owner's old code was replaced, because the friend had it.
- The data the friend generated before the change ended up mixed into the
  owner's folder. It was cleaned by hand and moved to `lakaim-data/lixeira/` (trash).
- Isolation was proven on the public site with two players (0/0/0, 404 and 403,
  401 after revoking). The admin routes responded on the Machine; the bug was
  fixed and became a test.
- The league ([0007](0007-provisional-ruler-and-derived-gamification.md)) reads
  all players on the Sprite, but only exposes name, %, Score and the week's XP.
- One Sprite per player is still possible later: the player folder is already the unit.
