# Coach models: Sonnet 5.5 for analysis and generation

Status: **in the code** since 2026-11-24. The decision is in
[ADR 0010](adr/0010-kovaaks-names-and-models.md).

## The two roles

| Role | Where | Model (variable) | Tools |
|---|---|---|---|
| Analysis: reading each session, and chat | `agent.run` / `coach_session` / `chat` | `claude-sonnet-5-5` (`LAKAIM_MODEL`), `medium` effort (`LAKAIM_EFFORT`) | measures, progress, memory, `search_knowledge`, `generate_scenario` |
| Generating maps from a match | `agent.generate_map` | `claude-sonnet-5-5` (`LAKAIM_GEN_MODEL`) | `list_recordings`, `get_duels`, `create_scenario` |

**Delegation:** the analysis coach doesn't generate maps on its own.
- The `generate_scenario` tool calls the **generator agent**. It has its own
  prompt (`prompts.GEN_SYSTEM`), reads the duels, picks the focus, creates the
  scenario and writes the explanation.
- The coach passes the explanation on to the player.
- If Opus ever goes back to generation, just change `LAKAIM_GEN_MODEL`.

## Generation benchmark (`evals/gen_bench.py`)

**How it works:**
- 6 synthetic matches (`synth_recording`), each with the problem planted in
  the duels: slow arrival, overshoot, first shot off the body, a mixed case,
  a player request that contradicts the numbers, and a clean match.
- Each case runs 3 times per model.
- **Answer key:** the right focus.
- **Judge:** Opus, the same for both, scores the explanation.

| | Sonnet 5.5 | Opus 5.5 |
|---|---|---|
| right focus | 89% (100% with the clean case fixed) | 89% (100%) |
| scenario created and valid | 100% | 100% |
| unsourced numbers | 0 | 0 |
| justification / clarity / usefulness (1–5) | 3.61 / 3.72 / 3.44 | 3.78 / 3.67 / 3.50 |
| time per map | **5.7 s** | 8.6 s |
| cost per map | **$0.013** | $0.031 |

**About the clean case:** the match had 393 ms to the head, right at the
prompt's ~400 ms threshold. Both models picked "slow" 2 times out of 3. The
case was fixed to ~320 ms, and both got 3 of 3. **Decision: Sonnet**, with the
same quality, less than half the cost and faster.

## Analysis on Sonnet (`evals/run.py`, 10 cases × 2, fixed Opus judge)

| | Opus (previous prompt) | Sonnet (previous prompt) | **Sonnet (new prompt)** | Sonnet, high effort |
|---|---|---|---|---|
| right map | 100% | 94% | **100%** | 100% |
| consulted the right card | 90% | 55% | **90%** | 90% |
| diagnosis / map | 4.95 / 4.39 | 4.85 / 4.22 | **4.95 / 4.44** | 4.85 / 4.33 |
| clarity / tone | 3.90 / 4.35 | 3.85 / 4.30 | 3.85 / 4.25 | 3.85 / 4.40 |
| mandatory criteria | 100% | 95% | **100%** | 100% |
| unsourced numbers | 0 | 0 | 0 | 0 |
| time / input tokens | 12.8 s / 12.7k | 7.5 s / 6.0k | **7.1 s / 5.1k** | 9.7 s / 8.5k |

**What separated the two was consulting the cards.** Sonnet is less eager to
use tools, and only consulted the right card in 55% of cases.
- **The fix:** an explicit rule in the prompt ("ALWAYS consult the cards
  before prescribing: … `weakness=<id>` … A prescription without that lookup
  is an error").
- **The result:** Sonnet tied or beat Opus on everything, at about a quarter
  of the cost.
- `high` effort didn't help and made the coach slower.

**Beware of old comparisons:** before 11/24 at 21:00, the judge received the
internal ids ("grade", "faisca") as the appropriate map. After the renaming to
KovaaK's names, that pulled the map score down for no reason. The judge now
receives the KovaaK's names (`evals/run.py`, `FAMILY_NAMES`), and the run with
the old judge was discarded.
