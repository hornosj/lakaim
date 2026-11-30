# 0013 — Demo account: a visitor without a code enters a shared, empty account

Date: 2026-11-29 · Status: amended by [0017](0017-an-account-per-browser-for-visitors.md) (the demo account is now the fallback)

## Context

Lakaim is a Fly.io Hacksgiving 2026 entry. Whoever evaluates it should be able
to open https://lakaim.fly.dev and try it right away. Since
[0006](0006-one-coach-per-player-one-sprite.md), every request needs a personal
code (`x-lakaim-code`), so a judge would first have to receive a code from the
owner. The judge should also not land in the owner's data.

Options:

- send a guest code to each judge (friction, and it has to reach them);
- create a fresh account per visitor (no shared state, but anyone could create
  unlimited accounts, each with its own daily coach budget paid by the owner);
- one shared demo account for every visitor without a code.

## Decision

1. **A request without a code enters the demo account** (`players.ensure_demo`,
   `server._resolve`). It is created on first use, empty, as a regular guest:
   `demo: true` in `players.json`, a random code that is hashed and discarded, so
   nobody can sign in to it with a code.
2. **A wrong code is still refused** (401). Only the *absence* of a code means demo.
3. **Same limits as any guest:** the daily cap on coach calls
   (`LAKAIM_GUEST_LLM_PER_DAY`, 30) and no access to `/api/admin/*`.
4. **The web app** enters the demo automatically; the header shows "Demo account"
   and "sign in with a code", and the code screen offers "Try the demo account".
5. **Switches:** on by default (`LAKAIM_DEMO`, `setup.sh` 5th argument,
   `deploy.ps1 -NoDemo` turns it off). Revoking the demo account in the Players
   panel also turns it off.

## Rationale

- Zero friction for the judges, with no new sign-up flow.
- One account means one budget: the worst case is 30 coach calls a day, not 30
  per visitor.
- The owner's data stays isolated by the same per-player folders as in 0006.

## Consequences

- Everyone without a code shares the same history, memory and chat: a second
  judge sees what the first one did. The league shows the demo account like any
  other player.
- The demo budget can be used up by one visitor in a day; after that the coach
  answers 429 / `limit` until the next day.
- Resetting the demo means revoking it and clearing its entry in `players.json`
  by hand (or a future admin action).
