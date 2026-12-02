// Draws one frame of each catalog map on a recording canvas, the camera on each bot in
// turn, and reports how each bot shape was drawn: "pill" (arcs: two caps), "ellipse",
// or "box" (straight-edged polygon only).
//   npx esbuild scripts/humanbot/shapecheck.ts --bundle --platform=node --format=esm --outfile=<x>.mjs && node <x>.mjs [filter]
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { KvkMap } from "../../src/trainer/kvkMaps";
import { makeScenario } from "../../src/trainer/scenarios";
import { DEFAULT_APPEARANCE } from "../../src/trainer/appearance";
import { getSce } from "../../src/trainer/sce";
import { loadMap } from "./maps";
import { mulberry32 } from "./motor";

const ROOT = process.env.LAKAIM_ROOT ?? join(process.cwd(), "..");
const COACH = join(ROOT, "backend", "lakaim", "coach");
const maps: KvkMap[] = JSON.parse(readFileSync(join(COACH, "kovaaks_maps.json"), "utf-8")).maps;
const index = JSON.parse(readFileSync(join(COACH, "kovaaks_sce", "index.json"), "utf-8"));
const filter = process.argv[2]?.toLowerCase();

function recorder() {
  const log: string[] = [];
  const grad = { addColorStop() {} };
  const ctx: any = new Proxy(
    {},
    {
      get(_t, k: string) {
        if (k === "createLinearGradient" || k === "createRadialGradient") return () => grad;
        if (k === "measureText") return () => ({ width: 10 });
        return (..._a: unknown[]) => log.push(k);
      },
      set() {
        return true;
      },
    },
  );
  return { ctx, log };
}

const tally: Record<string, Record<string, number>> = {};
for (const m of maps) {
  if (!index[m.id] || (filter && !m.name.toLowerCase().includes(filter))) continue;
  const found = loadMap(m.name);
  if (!found) continue;
  const real = Math.random;
  Math.random = mulberry32(7);
  try {
    const sc = makeScenario(found.spec.id, found.spec) as any;
    sc.start(0, { yaw: 0, pitch: 0 });
    sc.update(500, { yaw: 0, pitch: 0 }, false);
    const info = sc.inspect({ yaw: 0, pitch: 0 }).bots as any[];
    const shapes = [...new Set(info.map((b) => b.shape as string))];
    if (shapes.length !== 1 || !info.length) continue; // one shape per map keeps the count clean
    const b = info[0];
    const cam = { yaw: (Math.atan2(b.pos.x, b.pos.z) * 180) / Math.PI, pitch: (Math.atan2(b.pos.y, Math.hypot(b.pos.x, b.pos.z)) * 180) / Math.PI };
    // the bots' drawing = a frame with them minus the same frame without them
    const a = recorder();
    sc.draw(a.ctx, DEFAULT_APPEARANCE, cam, 1920, 1080, 103, 1, true);
    const z = recorder();
    sc.draw(z.ctx, DEFAULT_APPEARANCE, cam, 1920, 1080, 103, 1, false);
    const n = (log: string[], k: string) => log.filter((x) => x === k).length;
    const arcs = n(a.log, "arc") - n(z.log, "arc");
    const ell = n(a.log, "ellipse") - n(z.log, "ellipse");
    const lines = n(a.log, "lineTo") - n(z.log, "lineTo");
    const kind = ell > 0 ? "ellipse" : arcs >= 2 ? "pill" : lines > 0 ? "box" : "not drawn";
    const sh = shapes[0];
    (tally[sh] ??= {})[kind] = (tally[sh][kind] ?? 0) + 1;
    if (filter) console.log(m.name, sh, b.r, b.h, "->", kind, { arcs, ell, lines });
  } finally {
    Math.random = real;
  }
}
console.log("shape -> how it is drawn (maps):", JSON.stringify(tally));
