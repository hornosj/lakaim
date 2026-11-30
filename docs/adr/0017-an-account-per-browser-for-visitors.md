# 0017 — An account of its own per browser for visitors without a code

Date: 2026-11-29 · Status: accepted; not published · Amends [0013](0013-demo-account-without-credentials.md)

## Context

ADR 0013 sends every visitor without a code to ONE shared demo account. With the
Hacksgiving judges and the owner's friends trying the site at the same time,
they would all see each other's sessions, recordings and coach memory. The owner
asked for a way to test that is not a shared database, and considered Supabase
for accounts.

Options:

- **Supabase (or another auth provider):** real sign-in (e-mail, Google), but a new
  service, JWT verification on the Sprite, a sign-in screen, and the data would
  still live on the Sprite. Worth it for an open product, not for an evaluation.
- **An account per browser:** the server already isolates players by code
  (ADR 0006); a visitor without a code just needs a code of their own.

## Decision

1. **`POST /api/guest`** creates a `guest-<id>` player and returns its code once.
   The browser keeps it (localStorage) and sends it like any personal code, so
   each browser has isolated sessions, recordings, memory and generated maps.
2. **The web app** does it on the first visit without a code. The header shows
   "Guest", a "my code" button (to continue on another device by signing in with
   it) and "sign in with a code". A guest's code is kept until another code signs
   in: it is the only way back to that data.
3. **Guards for the owner's API budget:**
   - at most `LAKAIM_GUESTS_PER_IP_HOUR` (5) new guests per IP per hour; the Machine
     forwards the visitor's IP (`Fly-Client-IP`) to the Sprite as `x-lakaim-client-ip`;
   - besides each guest's daily cap (30), all guests together share
     `LAKAIM_GUESTS_LLM_PER_DAY_TOTAL` (300) coach calls per day;
   - guests idle for `LAKAIM_GUEST_IDLE_DAYS` (14) are removed (checked at most hourly).
4. **The shared demo account stays as the fallback** when a guest cannot be created
   (limit reached or `LAKAIM_GUESTS=0`).

## Consequences

- No new service, no sign-in screen; the per-player folders of ADR 0006 do the isolation.
- Clearing the browser's storage loses the guest account (unless its code was saved).
- The IP limit is per Sprite process and resets on restart: it slows abuse, it does
  not stop a determined one. The global coach ceiling is what bounds the cost.
- A real product would still want proper sign-in (Supabase or similar) later.
