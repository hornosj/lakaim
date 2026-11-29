# 0012 — Moving cache in the coach loop, chat history in a stable window and lean tool outputs

Date: 2026-11-25 · Status: accepted

## Context

The owner found the coach's token consumption excessive. The measurement
([design-cost](../design-cost.md)) showed that the system prompt was already cached, but:

- the **loop history** (the initial message, the tool calls and the tool
  results) went at full price again on every call, and was the biggest cost of
  a read with a warm cache (~57%);
- the **tool outputs** carried fields the coach doesn't use (the search-only
  fields on map cards, p25/p75/mean per distance band, field names repeated in
  every duel);
- the **chat** rebuilt the window of the last 12 messages moving one at a time,
  and nothing was reused between requests.

The Sprite gateway only forwards the Messages API, without beta features.
Everything here uses only `cache_control` on blocks, which is part of the
standard API.

## Decision

1. **Moving breakpoint** on each loop call (`agent._with_tail_cache`): the
   `cache_control` goes on the last block of the last message, in a **copy** of
   the list. The marker doesn't stay in the history. The system breakpoint
   stays (it covers the tools, rendered before it).
2. **Chat window that moves 4 at a time** (`agent._history_start`), with 9 to 12
   messages and a breakpoint at the end of the history. The next request in the
   conversation reads that stretch from the cache.
3. **Lean outputs:**
   - `get_session`: medians and n per distance band; the summary without the mean.
   - `search_knowledge`: without the fields that only serve the search; the
     maps' source goes once, in the note.
   - `get_duels`: in columns.
4. **A finished read isn't redone:** the read's `POST` returns the stored one.
5. **Permanent measurement:** the four `usage` fields, the cost in US$ and the
   `usage` of each call, in the server log and in the evals.
6. **1-hour TTL as an option** (`LAKAIM_CACHE_TTL=1h`). The default stays at
   5 min until there is real usage data.
7. **Effort per request type as an option** (`LAKAIM_CHAT_EFFORT`). The default
   stays `medium` for both types (see the Effort section of the design).

## Rationale

- **Moving breakpoint instead of automatic caching (`cache_control` at the top
  of the request):** the explicit one works on any path that forwards the
  Messages API. It also keeps the system breakpoint as a guaranteed read point
  for all players, because the prefix has no player data.
- **A copy, not a marker in the history:** accumulated markers would exceed the
  limit of 4 after a few calls.
- **A stepped window, not a shorter history:** the coach still sees up to 12
  messages, and the start of the history stays the same for 2 consecutive
  exchanges.
- **Lean outputs only where the coach didn't use the data:** the numbers the
  prompt says to cite (medians, rates, the summary's p25/p75) stay. The evals
  check right map, right card and zero numbers without a source.

## Consequences

- With a warm cache:
  - read: $0.0257 → $0.0184 (−28%);
  - first chat message: $0.0204 → $0.0180 (−12%);
  - chat in a 12-message conversation: −29%;
  - generated map: $0.0138 → $0.0091 (−34%).

  Quality stayed the same: right map 100%, right card 90%, zero numbers without
  a source, criteria 100% and the map score from 4.22 to 4.47. The table is in
  [design-cost](../design-cost.md).
- `low` effort on chat cuts 22% of the output, but it hasn't been proven
  lossless yet. It stays as an option (`LAKAIM_CHAT_EFFORT`), off.
- The last call of each request writes to the cache a stretch nobody reads
  (+25% on it). That's less than what is gained on the calls in between.
- A cold request (> 5 min without use) still pays ~$0.027 to write the
  11.2k-token prefix. The next steps are the 1-hour TTL, if real usage has gaps
  of 5 to 60 min, and shrinking the system prompt once there are evals for the
  adaptive and match flows.
- The tool output format changed (`by_distance`, map cards, `get_duels` in
  columns). The only reader of these outputs is the model, plus the evals,
  which use the cards' `id`.
