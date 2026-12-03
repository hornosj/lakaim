// How big are the movements each catalog map asks for? Read from the targets on
// the engine (a reference human plays 20 s so the map runs as it does for a
// player): the flick from one target to the next, or, on tracking maps, how far
// the target travels between two turns. The coach turns degrees into centimetres
// at the player's sensitivity, and the centimetres into a body part
// (docs/research/technique-biomechanics.md, E1b).
//
//   npx esbuild scripts/humanbot/mapsizes.ts --bundle --platform=node --format=esm --outfile=<x>.mjs
//   node <x>.mjs   (from web/; writes ../backend/lakaim/coach/map_sizes.json)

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

const pct = (xs: number[], p: number) => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  return +s[Math.min(s.length - 1, Math.floor(p * (s.length - 1) + 0.5))].toFixed(1);
};

const out: Record<string, { need: "flick" | "sweep"; median_deg: number | null; p90_deg: number | null; n: number }> = {};
let k = 0;
for (const m of maps) {
  if (!index[m.id]) continue;
  const found = loadMap(m.name);
  if (!found) continue;
  const r = play(found.spec, { ...BODY, cm360: 40, dpi: 800 }, SKILL, 1, Math.min(20000, found.spec.durationMs));
  const tp = r.session.tpath as number[][];
  const tracking = found.spec.interaction === "track";
  const vals: number[] = [];
  if (!tracking) {
    // the flicks the reference player actually made (its primary submovements): with
    // several targets up, a player goes to the nearest one, not to the newest
    for (const sub of r.truth.subs as number[][]) if (sub[2] === 0) vals.push(sub[6]);
  } else {
    const ids = [...new Set(tp.map((x) => x[1]))];
    for (const id of ids) {
      const y = tp.filter((x) => x[1] === id).map((x) => x[2]);
      // smooth over ~50 ms of frames, then the extremes of the yaw at least 0.5° apart
      const s: number[] = [];
      for (let i = 3; i < y.length - 3; i++) s.push((y[i - 3] + y[i - 2] + y[i - 1] + y[i] + y[i + 1] + y[i + 2] + y[i + 3]) / 7);
      if (s.length < 10) continue;
      const ext = [s[0]];
      let dir = 0;
      for (const v of s.slice(1)) {
        const d = v - ext[ext.length - 1];
        if (dir === 0) {
          if (Math.abs(d) >= 0.5) {
            dir = Math.sign(d);
            ext.push(v);
          }
        } else if (Math.sign(d) === dir) ext[ext.length - 1] = v;
        else if (Math.abs(d) >= 0.5) {
          dir = -dir;
          ext.push(v);
        }
      }
      for (let i = 1; i < ext.length; i++) vals.push(Math.abs(ext[i] - ext[i - 1]));
    }
  }
  out[m.id] = { need: tracking ? "sweep" : "flick", median_deg: pct(vals, 0.5), p90_deg: pct(vals, 0.9), n: vals.length };
  if (++k % 50 === 0) console.log(`${k} maps`);
}
writeFileSync(join(COACH, "map_sizes.json"), JSON.stringify(out, null, 0));
console.log(`${Object.keys(out).length} maps measured`);
