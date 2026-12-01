// Finds a KovaaK's map by name (catalog first, then the research set made by
// backend/kvk_maps/research_build.py), registers its .sce and returns the spec.

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import type { ScenarioSpec } from "../../src/trainer/catalog";
import { kvkSpec, type KvkMap } from "../../src/trainer/kvkMaps";
import { registerSce, type SceMap, type SceSummary } from "../../src/trainer/sce";

const ROOT = process.env.LAKAIM_ROOT ?? join(process.cwd(), "..");
const COACH = join(ROOT, "backend", "lakaim", "coach");
const RESEARCH = join(ROOT, "backend", "kvk_maps", "research");

const index: Record<string, SceSummary> = JSON.parse(readFileSync(join(COACH, "kovaaks_sce", "index.json"), "utf-8"));
const all: KvkMap[] = JSON.parse(readFileSync(join(COACH, "kovaaks_maps.json"), "utf-8")).maps;
const research: Record<string, { name: string; summary: SceSummary }> = existsSync(join(RESEARCH, "index.json"))
  ? JSON.parse(readFileSync(join(RESEARCH, "index.json"), "utf-8"))
  : {};

export function loadMap(name: string): { spec: ScenarioSpec; subcategory: string } | null {
  let m = all.find((x) => x.name === name);
  let sum: SceSummary | undefined = m ? index[m.id] : undefined;
  let file = sum ? join(COACH, "kovaaks_sce", `${sum.workshop_id}.json.gz`) : "";
  if (!m || !sum) {
    const r = Object.entries(research).find(([, v]) => v.name === name);
    if (!r) return null;
    const [wid, v] = r;
    // no classification: borrow a catalog entry of the same interaction as a stub
    const template = all.find((x) => index[x.id]?.interaction === v.summary.interaction) ?? all[0];
    m = { ...template, id: `mapa:research-${wid}`, name, subcategory: "research" } as KvkMap;
    sum = v.summary;
    file = join(RESEARCH, `${wid}.json.gz`);
  }
  if (!existsSync(file)) return null;
  registerSce(JSON.parse(gunzipSync(readFileSync(file)).toString("utf-8")) as SceMap);
  return { spec: kvkSpec({ ...m, sce: sum } as KvkMap), subcategory: m.subcategory };
}
