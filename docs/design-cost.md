# Coach cost: where the tokens go and what was cut

Status: **in the code** since 2026-11-25, not deployed yet. The decision is in
[ADR 0012](adr/0012-moving-cache-and-lean-outputs-in-coach.md).

The owner found the coach's token usage excessive. This document measures
where the spend was, what changed, and proves that quality stayed the same.

## How to measure

`agent.Result` sums, per request, the four `usage` fields of each turn:
`input_tokens` (full price), `cache_creation_input_tokens` (write, 1.25×),
`cache_read_input_tokens` (read, 0.05× on Sonnet 5.5) and `output_tokens`
(includes thinking). From them it computes the cost (`llm.cost_usd`, table
`llm.PRICES`). It also keeps each turn's `usage` in `per_turn`.

- **On the server:** the log has one line per reading (`coach <sessão>: …`),
  per chat (`chat: …`) and per generated map (`gerador <gravação>: …`), with
  turns, tools, the four numbers and the cost in US$.
- **In the evals:** `evals/run.py` and `evals/gen_bench.py` record the four
  numbers, `per_turn` and `usd` per case; the summary has the average cost per
  reading and per chat.

Before this change only `input_tokens` and `output_tokens` were summed. Since
the system prompt was already cached, `input_tokens` hid ~11k tokens read from
the cache per turn.

## Where the spend was (baseline, 2026-11-25, commit `ed1e669`)

Sonnet 5.5, `medium` effort, evals with 10 cases × 2 and the generator
benchmark with 6 cases × 2.

**The fixed prefix is 11,210 tokens** (counted with `count_tokens`):

| Piece | Tokens |
|---|---:|
| playbook | 2,830 |
| catalog (KovaaK's names) | 1,092 |
| "Data and knowledge" (cards and maps) | 927 |
| the measures | 881 |
| Valorant matches and generated scenarios | 639 |
| adaptive mode | 511 |
| progress, track and ruler | 505 |
| rules, opening and "what to prescribe" | 727 |
| **system** | **8,112** |
| the 12 tools (~350 fixed for tool use + the definitions) | 3,165 |

**A typical reading** has 3 turns: (1) `read_memory`, `get_session` and
`list_sessions` in parallel, (2) `search_knowledge` and (3) the answer. Costs:

| Part | Tokens | US$ | Share |
|---|---:|---:|---:|
| prefix read from cache (3 × 11.2k) | 33,600 | 0.0034 | 14% |
| loop history resent at full price (260 + 2.2k + 4.3k) | 6,800 | 0.0136 | 57% |
| output (thinking, calls and the ~180-word answer) | 700–900 | 0.0080 | 33% |
| **reading with a warm cache** | | **~0.024** | |
| writing the prefix when the cache went cold (> 5 min with no request) | 11,210 × 1.25 | +0.027 | |

**Findings:**

1. **The loop history had no breakpoint.** On every turn, everything after the
   system prompt went at full price again: the initial message, the calls and
   the tool results. That was the biggest cost of a warm reading.
2. **The tools were already cached:** they come before the system prompt in
   prompt order, and the system breakpoint covers both.
3. **Large tool outputs:**
   - `search_knowledge` with `weakness` returned ~5.5k characters. Map cards
     came with `tags`, `measures`, `plays`, `confidence` and the same source on
     each one; that is only useful for the search.
   - `get_session` for Flick returned ~3.2k characters, 1.9k of which were
     `by_distance` with p25, p75 and mean of each measure in each bin.
   - `get_duels` repeated the names of the 12 fields in every duel (~2.6k
     characters with 8 duels; up to ~8.5k with 30).
4. **Chat** rebuilt the last 12 messages on every request, with the window
   sliding one at a time. The start of the history changed with every message
   and nothing was reused across requests.
5. **Writing the cold prefix** ($0.027) is more than half of a cold reading.
   That depends on the interval between requests, not on the code.
6. **A local cache of identical answers doesn't pay off.** The reading is
   already stored per session (`coach.json`), and identical chats with the
   same history don't happen. What existed was `POST /api/sessions/{sid}/coach`,
   which redid a finished reading if called. Now it returns the stored one.

## What changed

| Change | Where |
|---|---|
| **Moving breakpoint**: on every turn, `cache_control` on the last block of the last message, on a copy (the marker doesn't stay in the history; that's 2 or 3 breakpoints per request, the maximum is 4). Each turn reads from the cache what the previous one sent. | `agent._with_tail_cache` |
| **Chat history with a stable window**: slides 4 messages at a time (keeps 9 to 12), with a breakpoint at the end of the history. The next request reads the history from the cache. | `agent._history_start`, `agent.chat` |
| `get_session`: `by_distance` with only n and medians; the summary without the mean | `tools._medians_by_bin`, `tools._drop_mean` |
| `search_knowledge`: cards without `tags` and `updated`; maps without title, measures, plays, confidence and source (the source goes once in the note); shorter note | `knowledge._public`, `knowledge.search` |
| `get_duels` in columns (`columns` + one list per duel) | `tools.get_duels` |
| `POST /api/sessions/{sid}/coach` returns the finished reading instead of redoing it | `server.retry_coach` |
| `LAKAIM_CACHE_TTL=1h` option for the prefix (default stays 5 min) | `agent._system` |
| `LAKAIM_CHAT_EFFORT` option (effort for chat only; default = `LAKAIM_EFFORT`) | `agent.chat`, `agent.run(effort=)` |
| Full measurement: cache, cost and `per_turn` | `agent.Result`, `llm.cost_usd`, evals |

**What was left out, and why:**

- **Shrinking the system prompt** (for example, moving the adaptive and match
  sections into the outputs of the tools that use them): saves ~1.1k tokens
  per cold write (~$0.003). But the evals don't cover those two flows, so a
  quality loss there would go unnoticed.
- **Playbook:** it's the coach's tone (ADR 0009), measured by the tone score.
  It isn't touched for cost.
- **Switching models:** Sonnet 5.5 stays (ADR 0010).

## Before × after

Same cases, same model (Sonnet 5.5, `medium` effort), fixed Opus judge.
"Warm" = the prefix was already cached. "Cold" = the first request after 5 min
idle, which is warm plus writing the prefix (+$0.027 for the coach, +$0.004
for the generator).

**How the cost was computed.** The synthetic players are identical across
runs, and so are the first turns. So one run reads from the cache what the
previous one wrote, which doesn't happen with real players (the 2nd "after"
run came out at $0.014 per reading, far too optimistic). That's why the cost
below is **reconstructed** from each turn's total tokens (`per_turn`), using
the production rule:
- **before:** each turn reads the prefix and pays full price for the rest;
- **after:** the 1st turn reads the prefix and writes the rest; each
  following turn reads what the previous one sent and writes only the
  difference.

Tokens per request (average):

| Request | | Full input | Cache written | Cache read | Output | Turns |
|---|---|---:|---:|---:|---:|---:|
| Reading | before (n=12) | 7,020 | 0 | 36,432 | 802 | 3.25 |
| | **after (n=24)** | **0** | 2,980 | 35,655 | 735 | 3.04 |
| Chat (no history) | before (n=8) | 5,660 | 0 | 29,426 | 613 | 2.63 |
| | **after (n=16)** | **0** | 3,279 | 32,796 | 654 | 2.75 |
| Generated map | before (n=12) | 4,115 | (cold prefix) | 4,453 | 508 | 3 |
| | **after (n=12)** | **8** | ~1,500 | ~6,100 | 477 | 3 |

Cost per request (Sonnet 5.5: $2/M input, 2.50/M write, 0.10/M read,
10/M output):

| Request | Before, warm | **After, warm** | Before, cold | **After, cold** |
|---|---:|---:|---:|---:|
| Session reading | $0.0257 | **$0.0184 (−28%)** | $0.0526 | **$0.0453 (−14%)** |
| Chat, first message | $0.0204 | **$0.0180 (−12%)** | $0.0473 | **$0.0449 (−5%)** |
| Chat with 12 messages of history, 3 in a row | $0.0237/msg | **$0.0168/msg (−29%)** | | |
| Generated map | $0.0138 | **$0.0091 (−34%)** | $0.0178 | **$0.0131 (−26%)** |

- **Chat with history:** measured separately, with 3 messages in a row in a
  12-message conversation, comparing the old `chat()` with the new one in the
  same loop ($0.0712 → $0.0504 in total). The evals have no history. Part of
  this difference comes from fewer turns on the 3rd message (3 versus 2). The
  gain from the stable window alone is ~1.2–1.5k history tokens no longer
  rewritten per message, ~$0.003.
- **Generated map:** the "after" cost comes from cold runs, with no
  cross-reading (wrote 1.5k of messages and read 4.4k + the prefix on the 1st
  turn). `get_duels` in columns has half the tokens.
- **Output:** changed little (−8% on the reading). It's now ~40% of the cost
  of a warm reading. The next cut would be there (see Effort).

## Quality (evals with no regression)

Coach (10 cases × 2 before; 10 cases × 2 in two runs after):

| | Before | After (average of the 2 runs) | Earlier runs (11/24) |
|---|---:|---:|---|
| right map | 100% | **100%** | 100% |
| consulted the right card | 90% | **90%** | 90% |
| answers with an unsourced number | 0 | **0** | 0 |
| mandatory criteria | 100% | **100%** | 100% |
| states the measure to check | 100% | **100%** | 100% |
| diagnosis (1–5) | 4.90 | 4.85 | 4.85–4.95 |
| map score (1–5) | 4.22 | **4.47** (4.28 and 4.67) | 4.22–4.44 |
| clarity (1–5) | 3.80 | 3.70 (3.60 and 3.80) | 3.80–4.00 |
| tone (1–5) | 4.45 | 4.30 (4.40 and 4.20) | 4.25–4.45 |
| words per answer | 182 | 182 | |
| time per request | 7.4 s | 6.8 s | |

- The automatic checks (map, card, unsourced number) and the criteria stayed
  the same. The map score went up.
- Clarity and tone swing ±0.2 between identical runs: the two "after" runs,
  with the same code, gave 3.60 and 3.80 for clarity. The averages stay within
  the range of the 11/24 runs.
- The tone comes from the playbook, which didn't change. The only thing the
  model sees differently is the shorter tool outputs.

Map generator (6 cases × 2):

| | Before | After |
|---|---:|---:|
| right focus | 100% | **100%** |
| scenario created | 100% | 100% |
| unsourced number | 0 | **0** |
| justification / clarity / usefulness | 3.67 / 3.75 / 3.42 | 3.83 / 3.83 / 3.42 |
| mandatory criteria | 75% | 75% |
| time | 5.6 s | 5.1 s |

Results: `backend/evals/resultados/20261125-121949` (before),
`20261125-122614` and `20261125-122818` (after), `20261125-122814` (low
effort), `gen-20261125-121918` (before) and `gen-20261125-122545` (after).

## Effort

One run with `--effort low` (10 cases × 2):

| | medium | low |
|---|---:|---:|
| reading output (tokens) | 735 | 788 |
| chat output (tokens) | 654 | **512 (−22%)** |
| warm chat | $0.0180 | **$0.0141** |
| right map (reading) | 100% | 92% (1 miss in 12) |
| map score in chat | 4.58 | 4.17 |
| clarity / tone in chat | 3.88 / 4.56 | 4.12 / 4.62 |

- **On the reading, `low` saves nothing** and got one map wrong. The reading
  stays at `medium`.
- **On chat, `low` cuts 22% of the output** and kept the right map, the
  criteria and zero made-up numbers. But the map score came out lower, with
  only 6 scores.
- **Decision:** the default stays `medium`. `LAKAIM_CHAT_EFFORT=low` turns on
  low effort for chat only. Before turning it on, it's worth running
  `--effort low --repeat 3` on the chat cases.

## 1-hour TTL

With the default 5-minute TTL, every request after 5 min idle rewrites the
11.2k-token prefix for $0.028. With `LAKAIM_CACHE_TTL=1h`, the write costs
$0.045 (2×) and lasts an hour.

- **It pays off** when 2 or more "cold for 5 min" requests arrive within an
  hour: the player reads the result and chats at 5-to-60-minute intervals, or
  several guests use the coach at the same time (the prefix has no player
  data, so it's the same for everyone).
- **It loses $0.017** when usage is one isolated request per hour.

The decision depends on real usage. The default stays at 5 min, and switching
is just a variable on the Sprite.

## How to reproduce

```powershell
cd backend
$env:CLAUDE_API_KEY = [Environment]::GetEnvironmentVariable('CLAUDE_API_KEY','User')
.\.venv\Scripts\python.exe -m evals.run --variants com_cartoes --repeat 2   # ~$1 (coach + Opus judge)
.\.venv\Scripts\python.exe -m evals.gen_bench --models sonnet --repeat 2    # ~$0.5
```

Results with the cost per case are in `backend/evals/resultados/`.
