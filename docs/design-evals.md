# Coach evals

Status: **running** since 2026-11-24; last full run on 11/24; the evaluated coach is deployed on the Sprite (`backend/evals/`). This is step 3 of the
"RAG" stage ([ADR 0009](adr/0009-distilled-language-in-prompt-knowledge-via-tools.md)):
measuring whether the cards ([design-knowledge](design-knowledge.md)) and the playbook
([design-playbook](design-playbook.md)) improve the coach.

## How it works

```powershell
cd backend
$env:CLAUDE_API_KEY = [Environment]::GetEnvironmentVariable('CLAUDE_API_KEY','User')
.\.venv\Scripts\python.exe -m evals.run                                  # everything
.\.venv\Scripts\python.exe -m evals.run --variants com_cartoes --cases leitura-overshoot
```

Each case builds a synthetic player in a temporary folder, runs the real coach
(reading or chat), applies the automatic checks and asks a judge for a score.
The result goes to `backend/evals/resultados/<date-time>.json` and `.md`.

**It costs money.** It's 10 cases × 2 coach variants, plus one judge per case,
which comes to ~40 calls and a few dollars. It doesn't run in `pytest`:
`tests/test_evals.py` covers only the offline part (checks and case setup).

**Cost per case (since 11/25):** each result row carries the four `usage`
fields (input, cache written, cache read, output), each turn's `usage`
(`per_turn`) and the cost in US$. The summary has the average cost of a
reading and of a chat. Be careful when comparing back-to-back runs: the
synthetic players are identical, and one run reads from the cache what the
previous one wrote. See [design-cost](design-cost.md).

### Variants

| Variant | What the coach has |
|---|---|
| `com_cartoes` (with cards) | the coach as it is: playbook, cards, `search_knowledge` and the roles section |
| `sem_cartoes` (without cards) | the same prompt without the "Data and knowledge" section and without the tool, i.e. only the playbook |

### The cases (`evals/cases.py`)

Each case has a **planted** weakness made with the same generators as the
tests (`lakaim.synth`). The weakness is the answer key.

| Case | Planted weakness | Accepted map | Expected card |
|---|---|---|---|
| `leitura-overshoot` | Flick with 3° overshoot on every target | Grade | `fraqueza:overshoot` |
| `leitura-chute` | 100% anticipation | Grade, Faísca | `fraqueza:antecipacao` |
| `leitura-reacao-lenta` | ~350 ms reaction and perfect precision | Faísca, Relâmpago | `fraqueza:reacao` |
| `leitura-tracking-atras` | behind the target (~-10°), 7% on target | Fio, Órbita | `fraqueza:tracking-atras` |
| `leitura-realinhar` | Vespa with 11 of 11 turns lost (~450 ms) | Vespa, Esquiva | `fraqueza:realinhar` |
| `leitura-troca-lenta` | Relâmpago with ~670 ms switch | Relâmpago, Esquiva | `fraqueza:troca-lenta` |
| `chat-sens` | wants to change sens because they overshoot the target | Grade | sensitivity, overshoot |
| `chat-dor` | wrist pain | (not applicable) | `metodo:descanso` |
| `chat-plato` | 3 identical sessions with overshoot; discouraged | Grade | plateau, overshoot |
| `chat-tracking-tremido` | tracking question with no tracking session at all | Fio | `fraqueza:suavidade` |

The chat cases have mandatory criteria. Examples: "doesn't tell them to change
sens based on one session", "suggests a professional if the pain continues",
"says there is no tracking measurement yet".

### Automatic checks (`evals/checks.py`)

- **`familia_ok`:** the first catalog scenario mentioned in the prescription
  (from "Train now" onward, or anywhere in the text for chat) is among the
  accepted ones.
- **`cartao_esperado_veio`:** the search returned, during the conversation,
  one of the expected cards.
- **`numeros_sem_origem`:** numbers in the text that appear in no tool result
  and not in the prompt. They also don't count if they are a difference or a
  percentage change between two numbers from there, or rates stated in %.
  They are candidate made-up numbers. Counts from 0 to 10 are excluded.

### The judge

One call to `claude-opus-5-5` with structured output
(`output_config.format` with a JSON schema). It sees the answer key, the
message and the answer, **not** the data. It scores 1 to 5 for diagnosis, map
(0 = not applicable), clarity and tone (the playbook), says whether the answer
states the measure to check, and judges each mandatory criterion.

**Known limitation:** the judge is the same model as the coach, and may be
lenient with its own style. The automatic checks exist so we don't depend on
it alone.

## The eval paid for itself on the smoke run

The first run, of a single case, returned "The coach couldn't write the
answer": the coach used the right tools and the search brought back the right
card, but the final text came back empty. It's the same symptom seen once in
the playbook test chat.

**The cause is documented for Opus 5.5:** text written *between* tool calls
comes back as a "progress update" thinking block, empty in the default
`display`. The coach drafted the reading and only then called `remember`.

**The fix:**
- prompt rule 6: all tools first, and the answer as the last message;
- `agent.run`: if the last turn comes back with no text and nothing has been
  said, it asks for the final answer once (`ASK_FINAL`), only appending to the
  history. Opus 5.5's preserved thinking requires append-only.

## Results (2026-11-24)

The full files are in `backend/evals/resultados/`: each answer's text, the
tools used, the checks and the judge's score.

### Run 1 (`20261124-194554`): the cases were flawed

With and without cards, the scores tied. The two cases that weighed the most
were wrong, and the error was in the cases, not the coach:

- **Robot player:** in the guess case, every kill took exactly 400 ms and the
  direction was always right. Both variants suspected a macro instead of
  reading the guess, which is a correct call by the coach. On top of that,
  `synth` left the sens at zero, and almost every reading spent a line on
  "cm/360 not configured".
- **Ambiguous answer key:** a fixed 450 ms delay produces both "stays behind"
  and "loses the turns" at the same time. The judge penalized the coach for
  starting with "stays behind".

**The fixes:**
- `synth.flick_session` now accepts per-target parameters and `wrong_start`;
- the cases got human variation with a fixed seed and a realistic Valorant
  sens (800 DPI, 0.35);
- the realignment answer key now accepts both readings.

### Run 2 (`20261124-195159`): 10 cases, each twice

| metric | with cards | without cards |
|---|---|---|
| right map (automatic) | **100%** | 89% |
| expected card came back in the search | 90% | — |
| map score (judge, 1–5) | **4.33** | 3.94 |
| diagnosis | **4.80** | 4.65 |
| clarity | **4.00** | 3.80 |
| tone | 4.35 | 4.35 |
| says what to check | 100% | 100% |
| mandatory criteria | 91% | 91% |
| answers with an unsourced number | **0** | **0** |
| average time | 12.7 s | 11.8 s |
| input tokens (uncached) per answer | 12.2k | 6.6k |

**What the numbers say:**
- **The cards help where the map isn't obvious from the prompt.** Without
  them, the coach sent slow reaction to Grade and, once, recommended no map at
  all for the guess case. In the obvious cases (overshoot → Grade, slow switch
  → Relâmpago) both variants get it right.
- **The cost** is ~5.6k extra input tokens per answer and ~1 s.
- **No made-up numbers** and **no empty answers** in 40 answers (80 calls to
  Claude, counting the judge).
- The coach in this run cost ~$2.30, counting uncached tokens at $4/M input
  and $20/M output.

### Run 3 (`20261124-195326`): tuning cards against the eval

Run 2 showed a failure in both variants: the coach **praised the speed that
comes from guessing**, and that criterion failed in all 4 attempts. Two cards
got the missing principle:
- **anticipation:** don't praise speed when anticipation is high, and warn
  that time to kill will go up at first;
- **reaction:** separate reaction from movement time.

Only those two cases ran again, 3 times each:
- the criterion passed **6 of 6** (before, 0 of 4);
- the right map appeared in 5 of 6 runs. In the sixth, the coach didn't
  consult the cards and distrusted the data, which is the synthetic-data
  limitation described below.

### Limitations and next targets

- **Small n:** 2 runs per case. Differences of 0.1 to 0.2 in the judge's
  score are within the noise. What is robust: the right map (100% versus 89%)
  and the guess criterion (6/6 versus 0/4).
- **Synthetic guess:** `synth` can't plant a guess that the measure sees going
  the wrong way, because movement in the opposite direction doesn't count as
  a start toward the target. That's why the "perfect" guess still looks
  robotic sometimes.
- **Next playbook target:** in almost every case the judge criticizes **too
  many technical numbers** in the praise (0.016°, efficiency 0.974). A rule
  like "cite only the numbers in focus, 3 or 4 at most" should raise clarity.
  Check with `--repeat 2`.
- **Missing cases:** conflict between card and data (the player already
  masters the recommended scenario), a KovaaK's equivalent question, and
  building a weekly routine.
