# 0023 — The player over time, KovaaK's runs, the routine's life and a coach that acts

Date: 2026-12-02. Status: accepted.

## Context

The owner got the first routine (ADR 0022) and asked for the loop around it:

- the routine must remember the deathmatches it came from, and the player needs a way to tell
  it "I started", "I finished the 3 days", "I played new DMs": then Lakaim says whether it worked;
- the routine is played **in KovaaK's**, not on the site, so Lakaim must read KovaaK's runs;
- a **data × time** view: on this date the hand had these errors, now it has others;
- a **side coach** on every page, with the whole context, that can **act**: change the routine,
  rebuild it, ingest recordings and talk about them and the technique on its own;
- recordings named by the player, not only by date.

The owner also flagged that the first routine prescribed maps made for other games (a Fortnite
third-person shotgun map, an Apex glider map, Lightning Gun maps) and **no static or dynamic
clicking map**, for a Valorant player whose main error is shot timing.

## Decision

**KovaaK's runs (`kvk_stats.py`).** KovaaK's writes one `<scenario> - Challenge - <date> Stats.csv`
per run in `FPSAimTrainer/stats`. The player picks that folder once in the browser (Chrome reads the
whole folder); files go up in batches of 50 (`POST /api/kovaaks/stats`) and duplicates are skipped
(`scenario|played_at`). Each run keeps score, kills, accuracy (hits / hits + misses), TTK, overshots
per kill, sens and FOV, and is linked to the catalog map and its technique profile. The file's date
is the player's clock; the browser sends `getTimezoneOffset()` so every run gets an absolute `ts`.

**Timeline (`timeline.py`, `GET /api/timeline`, Evolution tab).** Every processed match on a time
axis with its technique gaps and hand numbers; `then_now` pools the first and the latest 3 matches
and names the errors that went away, stayed and came up; KovaaK's scores per scenario; routines
mark their dates. On screen: a heatmap (technique × match, one hue, light = clean, with a table
view and hover), small multiples of KovaaK's scores (x = run order, the date in the hover).

**The routine's life (`routine.py`, `routine_eval.py`).** `built → started → finished → evaluated`
(`started_ts`, `finished_ts` on the server's clock). After it, the matches recorded after it are
read with `dossier.build(ids=…)` against `based_on.recordings`: each focus technique before/after
(gap and "in N of M"), errors gone/new/stayed, the hand, the match numbers, and KovaaK's inside the
routine's dates (the check map and each routine map: first, best, latest). The verdict
(`worked / partly / did_not_work / not_enough_data`) and its confidence are computed; the coach only
puts them in words (`agent.explain_evaluation`).

**The side coach (`CoachDrawer`, `agent.chat` with `CHAT_TOOLS`).** One conversation on every page.
Each message carries a short `player_brief` (matches, KovaaK's runs, routines and their status).
Tools only the chat gets: `get_routines`, `get_timeline`, `get_kovaaks_runs`, `routine_progress`,
`edit_routine` (the whole new plan, checked like `save_routine`, the old version kept in `history`),
`make_routines`, `process_recording`, `set_recording_mode`, `rename_recording`, and `ask_browser`
for what only the browser can do: `upload_new_recordings` (the page sends the recorder's new
recordings and then tells the coach what came in with a `[browser]` message, so it reads and
comments on them by itself), `import_kovaaks_stats` (a button in the chat: a folder needs the
player's click), `open_tab`, `refresh`. The chat runs in a thread (`asyncio.to_thread`) and the
actions travel back in the reply through a context variable.

**Valorant fit is a hard rule.** `handmaps.rank`, `find_maps` and `routine.check` drop maps whose
catalog `valorant` fit is `low` ("made for another game"); `medium` weighs 0.8. A routine needs at
least one Static or Dynamic Clicking map. The arm-size gate (the map's move at the player's sens
must make the failing part work) now applies only to the techniques that depend on move size
(braking, arm control, flick start, commit, micro); shot timing, reaction and reading the target do
not, and the ranking takes turns across the player's techniques. With the owner's errors (shot
timing, arm passing the target, strafe) the list went from tracking/switching only to Dynamic
Clicking (Pasu), Linear Clicking (Floating Heads Timing) and Static Clicking first.

**Recording names.** `meta.json` `title` (`POST /api/recordings/{id}/name`, the coach's
`rename_recording`); on the Recorder tab each recording has a name field, kept on the PC
(`localStorage`) before it is sent and sent with it.

## Consequences

- The loop is closed: routine → KovaaK's runs imported → DMs recorded after → verdict with numbers.
- An evaluation costs one short model call; `make_routines` from the chat costs two planner runs.
- The side coach can change data (routines, names, modes) without asking each time; every edit of a
  routine keeps the previous version.
- Not done: reading KovaaK's stats automatically through the recorder (it would need the recorder
  to watch the folder); KovaaK's sens to cm/360 for every sens scale.
