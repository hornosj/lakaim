# KovaaK's maps from the owner's playlists

Status: **in the code** since 2026-11-24: 749 maps classified and searchable
by the coach (`search_knowledge`, `kind="mapa"`). Since 11/25 they also **run
on the site** (Maps tab) and the coach creates **variations** of them
([ADR 0011](adr/0011-kovaaks-maps-playable-by-approximation.md)).

## Where they come from

1. **The owner's subscribed playlists: 101, via the web.** The game showed
   129; the difference is probably local playlists or ones removed from the
   server.
   - The KovaaK's API `subscribed` filter only responds with the player's
     session. The owner logged into kovaaks.com in their own Chrome, and the
     list was read from the page itself (`/kovaaks/playlists`, "Subscribed"
     toggle).
   - The token was neither read nor used: the extension blocks it, and that's
     how it should be.
2. **Each playlist's scenarios,** via the public search
   (`/webapp-backend/playlist/playlists?search=`), checking the id or the
   subscriber count.
   - 92 playlists came this way.
   - The other 9 (generic names like "2024", or with a corrupted `?`) were
     read by clicking the playlist on screen.
3. **Each map's data,** via the public API:
   - `scenario/popular?scenarioNameSearch=` gives plays, description, authors
     and `leaderboardId`;
   - `scenario/details?leaderboardId=` gives tags, aim type and date.
   - Of 749 unique maps, 742 have a leaderboard, 741 have a description and
     501 have tags.

The sources are in `backend/kvk_maps/fonte/`: `playlists.json`,
`scenarios.json` and `classificacao.json`, the classifier's cache.

## The schema (`backend/lakaim/coach/kovaaks_maps.json`)

| Field | Values |
|---|---|
| `category` / `subcategory` | **Clicking**: Dynamic / Static / Linear Clicking; **Tracking**: Precise / Reactive / Control Tracking; **Switching**: Speed / Evasive / Stability Switching; **Movement**: Movement Aiming; **Other**: Other |
| `skills` | closed vocabulary: flick, micro-adjustment, speed, precision, reaction, strafe reading, smoothness, reactivity, arm control, target switching, stability, vertical, headshot, crosshair placement, player movement, timing, perception (Portuguese labels until 2026-11-29) |
| `target` | `size` (tiny…large, mixed), `motion` (static, strafe, linear, smooth, erratic, bounce, 3d, mixed), `count` (1, 2-3, 4+) |
| `difficulty` | Novice, Intermediate, Advanced, Expert (estimated) |
| `valorant` | high, medium, low (how much it transfers) |
| `weaknesses` | ids of the coach's weakness cards (`overshoot`, `correcoes`, `realinhar`…) |
| `lakaim_family` | the most similar Lakaim scenario (`faisca` = VT Pasu…), or `null` |
| `summary`, `confidence` | a one-sentence summary in English (Portuguese until 2026-11-29) and the confidence (`alta`, `média` or `baixa`: high, medium, low) |
| `playlists`, `plays`, `authors`, `leaderboardId`, `kovaaks_tags` | what came from KovaaK's |

The categories are those of the Voltaic S5 benchmark, the same ones the Lakaim
catalog now uses ([ADR 0010](adr/0010-kovaaks-names-and-models.md)).
**Movement** and **Other** exist because the owner's playlists have
aiming-while-moving maps and generic warm-ups, which don't fit the 9
categories.

## How it was classified (`backend/kvk_maps/build.py`)

- **Model:** Sonnet 5.5 with structured output (`output_config.format` with a
  JSON schema and closed enums).
- **Batches:** 25 maps per batch. Each one carries the name, description,
  tags, aim type and playlists.
- **Cache:** kept in `classificacao.json`, so running again only classifies
  what's missing (`--force` redoes everything).

```powershell
cd backend
.\.venv\Scripts\python.exe -m kvk_maps.build
```

**Limitation:** the classification is the model's inference from the name,
description and tags, not from the scenario's parameters (the `.sce` isn't
public). That's why each map carries a `confidence`, and opaque names ("jane
test", "vib 3 1of1") come out with low confidence.

## How the coach uses them

- Each map becomes a `kind="mapa"` card in `search_knowledge`.
- **Outside the default search**, so they don't drown out the 37 curated
  cards. Maps come in with `kind="mapa"` or with `weakness="<weakness>"`; the
  latter returns the weakness card plus the maps that address it.
- **Tiebreak:** among similar maps, the one in more of the player's playlists
  and the most played wins.
- **Prompt rule:** besides the Lakaim scenario, recommend **one** KovaaK's map
  for the same weakness, by its exact name, and never make up a name.

## The real maps (.sce), since 2026-11-29

735 of the 736 maps have a Steam Workshop id (the 13 Haeyoday "HYD" maps, gone from the
Workshop and from KovaaK's, were removed: `fonte/excluded.json`), and their `.sce` files run as the
real map in a 3D engine (`web/src/trainer/sce.ts`): same room, spawns, bots,
weapon and scoring. See [ADR 0014](adr/0014-kovaaks-maps-from-their-sce.md).

```powershell
cd backend
python -I kvk_maps/sce.py ids "<KovaaK's>\FPSAimTrainer\cache\SteamScenarioCache_Public.bin"
steamcmd +login <user> +runscript <repo>/backend/kvk_maps/fonte/steamcmd_download.txt
python -I kvk_maps/sce.py build "<steamcmd>\steamapps\workshop\content\824270"
cd ..\web
npm run bot -- --sce ../backend/lakaim/coach/kovaaks_maps.json ../backend/lakaim/coach/kovaaks_sce ../sprite/.build/bot-sce 30
```

The table below is the fallback for the maps without a `.sce`.

## How the player plays them (Maps tab)

- `GET /api/kovaaks/maps` serves the maps, and `web/src/trainer/kvkMaps.ts` converts each one into a `ScenarioSpec`:

| From the classification | Becomes |
|---|---|
| `category` | interaction: Clicking → click, Tracking → hold on target, Switching → hold until kill; Movement and Other keep the family's |
| `lakaim_family` (or the subcategory) | the base family, at the `difficulty` tier (Expert = Advanced with +15% speed and a 15% smaller target) |
| `target.size` | radius: tiny 0.6°, small 0.95°, medium 1.4°, large 2.2° at Advanced; Novice ×1.3, Intermediate ×1.12 |
| `target.motion` | the motion of the family that has it: strafe from VT Pasu, linear from Frogtagon or Penta Bounce, smooth from PGT or Raw Control, erratic from Aether or FlyTS; 3D becomes zigzag |
| `target.count` or the name | simultaneous targets ("1w3ts" = 3); tracking always 1 |

- Each map's rules are kept in `origin.rules` and shown in "How it was converted" and in the result.
- "Open in KovaaK's" uses `steam://run/824270/?action=jump-to-scenario;name=<name>`.
- In the coach's reading and chat, every map cited by its exact name gets the "▶ Play" button.
- The session carries `tier: "kovaaks"` and the base family: it counts toward quests, but not toward energy or the Score.

## Coach variations (`create_map_variant`)

- The coach saves a recipe in `kvk_variants.jsonl`, in the player's folder: base map, `radius_scale` and `speed_scale` (0.5–1.6), `targets` (1–6), `duration_s` (30–120) and `why`.
- The site builds the variation with the same conversion and lists it under Maps → Created by the coach (`GET /api/kovaaks/variants`).
- The same recipe isn't repeated, and a recipe that changes nothing is rejected.

```powershell
cd web
npm run bot -- --kvk ../backend/lakaim/coach/kovaaks_maps.json ../sprite/.build/bot-kvk 3
```

Converts the 749 maps, checks the ranges and plays 3 from each subcategory with the bot.

## How to update

1. **Subscribed list:** log into kovaaks.com, open Playlists and turn on
   "Subscribed". The list comes from the logged-in page, like the first time.
2. **Scenarios and metadata:** save the list read from the page to `fonte/names.tsv` (index, name, subscribers) and run
   `python -I kvk_maps/fetch_playlists.py kvk_maps/fonte` and then
   `python -I kvk_maps/enrich.py kvk_maps/fonte`, which generates `fonte/scenarios.json`.
3. **Classification:** `python -m kvk_maps.build`, which only classifies new
   maps.
