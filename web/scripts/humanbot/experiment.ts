// Experiments with the human motor model on real KovaaK's maps.
//
//   npx esbuild scripts/humanbot/experiment.ts --bundle --platform=node --format=esm --outfile=<x>.mjs
//   node <x>.mjs <config.json>
//
// config: {
//   maps: [names],
//   players: "reference" | { population: n, seed } | { styles: { name: {body?, skill?} } },
//   deficits: [names from deficits.ts],   // applied to every player
//   seeds: [..], durationMs, out, sessions?: bool,
//   sweep?: { key: "tension", values: [..] }  // optional: overrides a skill key per run
// }
// Writes <out>/results.jsonl and, with `sessions`, one .json.gz per run.

import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { DEFICITS, population, type Player } from "./deficits";
import { loadMap } from "./maps";
import { BODY, SKILL, type Body, type Skill } from "./motor";
import { play } from "./play";

interface Config {
  maps: string[];
  players: "reference" | { population: number; seed: number; gear?: boolean } | { styles: Record<string, { body?: Partial<Body>; skill?: Partial<Skill> }> };
  deficits: string[];
  seeds: number[];
  durationMs: number;
  out: string;
  sessions?: boolean;
  sweep?: { key: keyof Skill; values: number[] };
  /** skill overrides applied to every player after the deficit (model-robustness runs) */
  override?: Partial<Skill>;
}

const cfg: Config = JSON.parse(readFileSync(process.argv[2], "utf-8"));
mkdirSync(join(cfg.out, "sessions"), { recursive: true });
const results = join(cfg.out, "results.jsonl");

let players: Player[];
if (cfg.players === "reference") players = [{ name: "ref", body: BODY, skill: SKILL }];
else if ("population" in cfg.players) players = population(cfg.players.population, cfg.players.seed, cfg.players.gear ?? false);
else
  players = Object.entries(cfg.players.styles).map(([name, s]) => ({
    name,
    body: { ...BODY, ...(s.body ?? {}) },
    skill: { ...SKILL, ...(s.skill ?? {}) },
  }));
writeFileSync(join(cfg.out, "players.json"), JSON.stringify(players, null, 1));

const slug = (s: string) => s.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "");
const sweep = cfg.sweep ?? { key: null as unknown as keyof Skill, values: [NaN] };
const t0 = Date.now();
let n = 0;
for (const name of cfg.maps) {
 try {
  const found = loadMap(name);
  if (!found) {
    console.error(`map not found: ${name}`);
    continue;
  }
  const { spec, subcategory } = found;
  const dur = Math.min(cfg.durationMs, spec.durationMs);
  for (const base of players) {
    for (const d of cfg.deficits) {
      const def = DEFICITS[d];
      if (!def) throw new Error(`unknown deficit ${d}`);
      for (const sv of sweep.values) {
        // the model-robustness override changes the world BEFORE the deficit is planted
        const world = cfg.override ? { ...base, skill: { ...base.skill, ...cfg.override } } : base;
        let p = def.patch(world);
        if (sweep.key) p = { ...p, skill: { ...p.skill, [sweep.key]: sv } };
        for (const seed of cfg.seeds) {
          const r = play(spec, p.body, p.skill, seed, dur);
          const tr = r.truth;
          const shots = tr.shots;
          const line = {
            map: name,
            subcategory,
            interaction: spec.interaction,
            player: base.name,
            cm360: p.body.cm360,
            pad: p.body.pad,
            mouseG: p.body.mouseG,
            deficit: d,
            sweep: sweep.key ? sv : null,
            seed,
            durationMs: dur,
            kills: r.kills,
            killsPerMin: (r.kills / dur) * 60000,
            accuracy: shots.length ? shots.filter((s) => s.hit).length / shots.length : null,
            onTargetFrac: r.onTargetFrac,
            visibleFrac: r.visibleFrac,
            share: tr.share,
            pursuitShare: tr.pursuitShare,
            pursuitCm: tr.pursuitCm,
            pathCm: tr.pathCm,
            slips: tr.slips,
            lifts: tr.lifts,
            stuckMs: tr.stuckMs,
            subs: tr.subs.length,
            shots: shots.length,
            shotRelSpeed: shots.length ? shots.map((s) => s.relSpeed).sort((a, b) => a - b)[shots.length >> 1] : null,
            shotErr: shots.length ? shots.map((s) => s.errDeg / s.rDeg).sort((a, b) => a - b)[shots.length >> 1] : null,
            landings: tr.landings.length,
            pastRate: tr.landings.length ? tr.landings.filter((l) => l[1] > 0).length / tr.landings.length : null,
          };
          appendFileSync(results, JSON.stringify(line) + "\n");
          if (cfg.sessions) {
            const f = `${slug(name)}__${base.name}__${d}${sweep.key ? `__${sv}` : ""}__${seed}.json.gz`;
            writeFileSync(join(cfg.out, "sessions", f), gzipSync(JSON.stringify({ ...r.session, truth: tr, meta: { map: name, subcategory, player: base.name, deficit: d, sweep: sv, seed, body: p.body, skill: p.skill } })));
          }
          n++;
        }
      }
    }
  }
  console.log(`${name}: done (${n} runs, ${((Date.now() - t0) / 1000).toFixed(0)} s)`);
 } catch (e) {
  // one map the engine cannot run must not stop a sweep over hundreds
  console.error(`${name}: failed (${e instanceof Error ? e.message : e})`);
 }
}
console.log(`${n} runs in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
