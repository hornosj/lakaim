# Human motor model experiments

A simulated human (arm, wrist, fingers, grip tension, delayed vision, submovements,
tremor, clutch, mousepad and mouse weight) plays the real KovaaK's maps on Lakaim's
`.sce` engine. The model lives in `web/scripts/humanbot/`; this folder holds the
analyses. Findings and caveats: [docs/research/technique-biomechanics.md](../../../docs/research/technique-biomechanics.md).

## Run

```bash
# 1. build the runner (from web/)
npx esbuild scripts/humanbot/experiment.ts --bundle --platform=node --format=esm --outfile=<tmp>/exp.mjs
# 2. a config from configs/, with "out" pointing at a scratch folder (not the repo)
node <tmp>/exp.mjs <config.json>
# 3. the analysis (from backend/evals/humanbot/, with the backend venv: numpy + scipy)
python e2_costs.py <out>/e2
```

| Config | What | Analysis |
|---|---|---|
| `e1` | reference player at 9 sensitivities (3–160 cm/360), 30 maps | `e1_demand.py`, `e1b_amplitudes.py` (model-free) |
| `e2` | 8 players × 22 planted deficits × 30 maps | `e2_costs.py` |
| `e3` | 16 players × 22 deficits × 6 maps, sessions saved | `e3_detect.py`, `e3_binary.py` |
| `e3g` | same with mousepad and mouse weight varying in the population | same |
| `e4` | grip tension 0..1 sweep | `e4_tension.py` |
| `e5`, `e6` | E3 and E4 in an alternative world (no stick-slip, fixed tremor frequency, click push rising with tension, slower correction loop, noisier fingers) | same as E3 / E4 |
| `e7` | mousepad × mouse weight × tension | `e7_gear.py` |
| `punish` | the 735 catalog maps × 3 players × 17 defects (the measured map profiles, ADR 0021) | `../../kvk_maps/punish_build.py` → `lakaim/coach/map_punish.json`; `punish_agreement.py` |

Maps imported only for research (Viscose S2, Voltaic S5.5 Intermediate) are compacted by
`backend/kvk_maps/research_build.py` into `backend/kvk_maps/research/`; the production catalog
is untouched. Debug aids: `clutchcheck.ts` (every lift happens at the pad edge, sensor silent
while lifted), `pitchcheck.ts`, `inspect.ts`.
