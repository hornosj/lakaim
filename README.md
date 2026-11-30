# Lakaim

A personal aim coach. You train in the browser; Lakaim measures the **mechanism**
of each movement (reaction, direction, overshoot, corrections, realignment lag)
and an agent reads those numbers and your history to tell you what to train.

A direct evolution of [aimscope](https://github.com/hornosj/aimscope): the
kinematic measures (resampling, bout segmentation, SPARC, tremor) come from its
sensor. The browser trainer, the analysis against the real target, the web app
and the agent are new, built for Fly.io's Hacksgiving 2026.

**Live:** https://lakaim.fly.dev (no sign-up: visitors get a guest account of their own)

**Documentation:** [current state and timeline](docs/current-state.md) ·
[architecture decisions (ADRs)](docs/adr/README.md) ·
[gamification](docs/design-gamification.md) ·
[scenario generator](docs/design-generator.md) ·
[enemy detection](docs/design-detection.md) ·
[adaptive](docs/design-adaptive.md)

## How it works

```
browser (aim trainer) ──▶ Fly Machine (site + forwarding) ──Bearer──▶ player's Sprite
                                                                      ├─ per-target analysis
                                                                      ├─ disk: sessions, memory, chat
                                                                      └─ coach (tool loop)
                                                                           │ Anthropic connector
                                                                           ▼
                                                              api.sprites.dev/v1/gateway/anthropic/<id>
```

- **The Sprite is the agent's computer.** The `lakaim` service (port 8080)
  analyzes the session, stores everything on the persistent disk
  (`/home/sprite/lakaim-data`), and the coach writes its read in the background.
  Claude is reached through the gateway's **Anthropic connector**: the Sprite
  holds no key at all, and the connector's policy only allows sprites with the
  `lakaim` label.
- **The coach** (`lakaim.coach`) is a loop over the Messages API
  (`claude-opus-5-5`, adaptive thinking) with tools that only read real
  numbers.
  - Sessions: `list_sessions`, `get_session`, `get_trials`, `compare_sessions`.
  - Matches: `list_recordings`, `get_duels`.
  - Progress: `get_progress`.
  - One action: `generate_scenario`.
  - Durable memory: `read_memory`, `remember`.

  The model writes; the measuring is the sensor's job.
- **The server** (`lakaim.server`) has two modes: engine (on the Sprite) and
  forwarding (`LAKAIM_UPSTREAM` + `LAKAIM_UPSTREAM_TOKEN`, on the Machine).

### Sprite

```powershell
sprite create --skip-console --label lakaim lakaim-<player>
.\sprite\deploy.ps1 -Sprite lakaim-<player> -Connection <anthropic connector id>
```

`deploy.ps1` builds the front end, packs what git knows about and runs
`sprite/setup.sh` inside the Sprite (swaps the code, keeps the venv and the data,
recreates the service). `sprite/smoke.sh` and `sprite/chat_smoke.sh` test from
the inside.

### Players (one coach per person)

Each person signs in with a **personal code** (`lakaim.players`), and everything
of theirs (sessions, coach memory, chat, recordings, generated scenarios) lives
in `<data>/players/<id>/` on the Sprite. The coach only sees the folder of
whoever is talking. The **owner** is whoever pays for the Claude credits: the
Sprite only receives the sha256 of the owner's code (`LAKAIM_OWNER_CODE_SHA256`,
computed by `deploy.ps1` from the `LAKAIM_ACCESS_CODE` user variable), and the
site's **Players** panel creates and revokes guest codes. Codes are stored only
as hashes. Guests have a daily cap on coach calls
(`LAKAIM_GUEST_LLM_PER_DAY`, 30). The Machine only forwards the code; the Sprite
decides.

**Demo account (no credentials needed).** Opening the site without a code drops
you straight into a shared, initially empty guest account ("Demo account"), so
anyone evaluating Lakaim can train, get a coach reading and chat without signing
in. It is a regular guest (same daily coach cap, no admin). A wrong code is still
refused, and "sign in with a code" in the header switches to a personal account.
The owner turns the demo off by revoking it in the Players panel, or with
`LAKAIM_DEMO=0` (`deploy.ps1 -NoDemo`). See
[ADR 0013](docs/adr/0013-demo-account-without-credentials.md).

### Public Machine (https://lakaim.fly.dev)

The `Dockerfile` builds the front end and runs the server in forwarding mode.
`fly.toml` points `LAKAIM_UPSTREAM` at the Sprite, and the machine sleeps when
there is no traffic. A single secret:

- `LAKAIM_UPSTREAM_TOKEN`: the Sprites org token, the WHOLE thing
  (`org/id/token-id/value`). Sending only the last part gives a 401.

The Machine stores no access code: it forwards each request's `x-lakaim-code`,
and the Sprite decides who the player is (see "Players" above).

```powershell
fly deploy --app lakaim --remote-only --ha=false
```

On Windows, pass secrets through a file (`cmd /c "fly secrets import < file"`):
through the PowerShell 5.1 pipe the text arrives with a BOM and the first
secret's name is rejected.

- `web/`: React + TypeScript.
  - The trainer is a canvas with Pointer Lock (`unadjustedMovement`, the raw mouse count) read via `pointerrawupdate`.
  - Camera and targets sit in a 3D room the size of the target area (`src/trainer/world.ts`, `room.ts`).
  - Automatic fullscreen when a scenario opens.
  - Two keys per action in the Controls tab (`src/trainer/keys.ts`).
- `backend/`: Python. `lakaim.analyze` turns the session (schema 1,
  `web/src/trainer/types.ts`) into the measures; `lakaim.server` is the FastAPI app.

## Running

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\python -m pip install -e ".[dev]"
cd ..\web; npm install; npm run build
cd ..\backend; .\.venv\Scripts\python -m uvicorn lakaim.server:app --port 8000
```

Open http://localhost:8000 in Chrome or Edge (Firefox has no
`pointerrawupdate` and applies the system's mouse acceleration).

## Tests

```powershell
cd backend; .\.venv\Scripts\python -m pytest
cd web; npm run typecheck
```

The tests generate synthetic sessions with known properties (reaction,
overshoot, slow correction, tracking lag) and require each measure to recover
what was injected. The synthetic sessions imitate the real hand from the first
session: 0.028°/count, ±4 counts of tremor, and the hand still moving when the
target spawns. After changing a measure, `python -m lakaim.reanalyze` redoes the
stored history.

## Scenarios

`web/src/trainer/catalog.ts` defines 9 original families, one per Voltaic
benchmark subcategory (KovaaK's S5.5), each with 3 levels, plus the diagnostic
Flick and Tracking. The engine and parameters are Lakaim's own; the catalog
shows each family under the KovaaK's name of the scenario that trains the same
skill (e.g. "VT Pasu", see [ADR 0010](docs/adr/0010-kovaaks-names-and-models.md)).

| Category | Family (internal id) | Subcategory | Interaction | Trains like |
|---|---|---|---|---|
| Clicking | Spark (`faisca`) | Dynamic | click | Pasu, Popcorn, domiClick |
| Clicking | Grid (`grade`) | Static | click | 1w4ts, ww5t |
| Clicking | Rail (`trilho`) | Linear | click | Frogtagon, Floating Heads |
| Tracking | Thread (`fio`) | Precise | hold | PGT, Snake Track |
| Tracking | Wasp (`vespa`) | Reactive | hold | Aether, Air Angelic, Ground |
| Tracking | Orbit (`orbita`) | Control | hold | Raw Control, Controlsphere |
| Switching | Lightning (`relampago`) | Speed | hold until kill | DotTS, voxTS, EddieTS |
| Switching | Dodge (`esquiva`) | Evasive | hold until kill | AvasiveTS, FlyTS |
| Switching | Ricochet (`ricochete`) | Stability | hold until kill | ControlTS, Penta Bounce |

A parametric engine (`specScenario`) builds all of them from the spec: 5
movement types (still, strafe, linear, smooth curves, erratic) and 3
interactions. The whole spec goes into the session, and the analysis
(`lakaim.spec_analysis`) reads the radius and the interaction from there.

Appearance (`appearance.ts`): 5 themes (Lakaim, Simple Static, Tracking Focus,
High Contrast, Sky) and settings for background, target, color while the
crosshair is on the target, crosshair and health ring. Hitsounds (`sound.ts`):
synthesized with Web Audio, no files.

The bot `web/scripts/bot.ts` (`npm run bot`) plays the 27 scenarios with the
real engine and records real sessions: it is the end-to-end proof of
engine → session → analysis.

**Adaptive** (`docs/design-adaptive.md`): adaptive Spark adjusts the target's
speed, target by target, with a staircase that converges to ~70% hits; the
result is the equilibrium speed. The **harness** (`npm run harness`) has 4
simulated players play with the real engine and a fixed seed, and proves that a
better player settles faster, with no overlap. The staircase exists in
TypeScript and in Python, and a test checks that both agree trial by trial.

## Assessment, path and league (gamification)

Inspired by Duolingo, but with MEASURED progress (see `docs/design-gamification.md`):

1. **Assessment.** 9 scenarios of 40 s, one per skill. It ends in the **Lakaim Score**, the harmonic mean of the energies from 100 to 1200 on the Voltaic scale, shown as a number and a star (radar).
2. **Path.** The coach suggests the order, from the weakest skill to the strongest, but the player chooses. Each unit has lessons and a test.
3. **Habit.** XP, daily goal, a streak with one rest day per week, daily stamina and quests.
4. **Friends league.** Whoever improved the most during the week wins, not whoever aims best.
5. **Match maps with stars.** The star measures how close you get to the real head size.
6. **Ruler.** It is provisional: it comes from the harness's simulated players. Linking a KovaaK's account anchors it to the Voltaic S5 benchmarks.

## Recorder and scenarios generated from your matches

`recorder/` is the Rust recorder (an evolution of aimscope's recorder): Raw Input
at 1000 Hz and the screen via DXGI on the same QPC clock, plus detection of
Valorant enemies by outline color, without recording video.
`lakaim-recorder.exe` runs on the PC and listens on `127.0.0.1:47800`; the site
(**Recorder** tab) tells it to record, stop and upload. On the Sprite, the match
becomes duels (`lakaim.recording`) and the duels become a scenario
(`lakaim.generator`), which shows up under **Generated for you**. The coach can
also generate one from the chat ("generate a scenario for my weak spot").
Design and decisions in `docs/design-generator.md`.

```powershell
.\recorder\docker-test.ps1          # detection tests (Linux, in Docker)
.\recorder\docker-test.ps1 -Exe     # the Windows .exe, in recorder\target-win\
```

## Measures

| Scenario | Measure | What it is |
|---|---|---|
| Flick | Reaction | spawn → start of movement TOWARD the target (the velocity component in its direction, from the foot of the ramp). The hand is still sliding from the previous kill, so total movement doesn't work |
| Flick | Anticipation | movement toward the target that starts before 100 ms: a guess, not a reaction. It is left out of the reaction average and becomes its own rate |
| Flick | Direction error | angle between the first 40 ms of movement and the direction of the target |
| Flick | Overshoot | how far the crosshair went past the target's CENTER, along the spawn → target line |
| Flick | Corrections | submovements after the first one, up to the kill, that move the crosshair ≥ 0.2° (net displacement: tremor jitter doesn't count) |
| Flick | Efficiency | distance to the target / path traveled |
| Tracking | Time on target | fraction of time with the crosshair inside the target |
| Tracking | Ahead / behind | signed yaw error in the direction of the target's movement |
| Tracking | Realignment lag | target reversal → the crosshair turns with it (above 350 ms = lost) |
