// The reference human plays every catalog map once (30 s, seed 1) and writes what the
// research measures (kills/min, accuracy, time on target, targets seen), so two engine
// versions can be compared map by map before re-running the big experiments.
//   npx esbuild scripts/humanbot/impact.ts --bundle --platform=node --format=esm --outfile=<x>.mjs && node <x>.mjs <out.json>
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { KvkMap } from "../../src/trainer/kvkMaps";
import { loadMap } from "./maps";
import { BODY, SKILL } from "./motor";
import { play } from "./play";

const ROOT = process.env.LAKAIM_ROOT ?? join(process.cwd(), "..");
const COACH = join(ROOT, "backend", "lakaim", "coach");
const maps: KvkMap[] = JSON.parse(readFileSync(join(COACH, "kovaaks_maps.json"), "utf-8")).maps;
const index = JSON.parse(readFileSync(join(COACH, "kovaaks_sce", "index.json"), "utf-8"));
const out: Record<string, unknown> = {};
let k = 0;
for (const m of maps) {
  if (!index[m.id] || (process.argv[3] && !m.name.toLowerCase().includes(process.argv[3].toLowerCase()))) continue;
  const found = loadMap(m.name);
  if (!found) continue;
  try {
    const dur = Math.min(30000, found.spec.durationMs);
    const r = play(found.spec, { ...BODY, cm360: 40, dpi: 800 }, { ...SKILL, rtMs: 225, primaryGain: 0.95 }, 1, dur);
    const shots = r.truth.shots as { hit: boolean }[];
    const targets = (r.session.targets as unknown[]).length;
    out[m.id] = {
      kills: r.kills,
      kpm: +((r.kills / dur) * 60000).toFixed(2),
      acc: shots.length ? +(shots.filter((s) => s.hit).length / shots.length).toFixed(3) : null,
      onTarget: +(+r.onTargetFrac).toFixed(3),
      visible: +(+r.visibleFrac).toFixed(3),
      targets,
    };
  } catch (e) {
    out[m.id] = { error: (e as Error).message };
  }
  if (++k % 100 === 0) console.log(k);
}
writeFileSync(process.argv[2], JSON.stringify(out));
console.log(`${Object.keys(out).length} maps`);
