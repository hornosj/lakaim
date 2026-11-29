// The Maps tab: the KovaaK's maps from the player's playlists, with search and filters,
// each one playable on the site: the real map when its .sce (Steam Workshop) is on the
// server (trainer/sce.ts), otherwise an approximation from its classification, with the
// rules shown, plus the link that opens the map in KovaaK's.

import { useEffect, useMemo, useState } from "react";
import { fetchKvkLibrary, fetchKvkVariants, type KvkLibrary } from "../api";
import type { ScenarioSpec } from "../trainer/catalog";
import { DIFFICULTIES, kvkSpec, kvkSteamLink, type KvkMap, type KvkVariant } from "../trainer/kvkMaps";

export const WEAKNESS_LABEL: Record<string, string> = {
  overshoot: "Overshoots the target",
  correcoes: "Too many corrections",
  antecipacao: "Guesses before seeing",
  direcao: "Starts in the wrong direction",
  reacao: "Slow reaction",
  "tempo-ate-abate": "Slow to kill",
  "tracking-atras": "Lags behind when tracking",
  "tracking-a-frente": "Runs ahead when tracking",
  suavidade: "Shaky tracking",
  realinhar: "Slow to realign",
  "troca-lenta": "Slow target switching",
  aproveitamento: "Holds off target",
  "mira-baixa": "Crosshair too low",
  "chegada-lenta-partida": "Slow to reach (matches)",
  "overshoot-partida": "Overshoots the head (matches)",
};

const CATEGORIES = ["Clicking", "Tracking", "Switching", "Movement", "Other"];
const DIFF_LABEL: Record<string, string> = { Novice: "Novice", Intermediate: "Intermediate", Advanced: "Advanced", Expert: "Expert" };
const CONF_LABEL: Record<string, string> = { alta: "reliable conversion", media: "fair conversion", baixa: "rough conversion" };
type Sort = "playlists" | "plays" | "name";
const PAGE = 24;

function fold(s: string) {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "");
}

function plays(n: number) {
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M plays`;
  if (n >= 1e3) return `${Math.round(n / 1e3)}K plays`;
  return `${n} ${n === 1 ? "play" : "plays"}`;
}

export default function MapsPanel({ valid, onPlay }: { valid: boolean; onPlay(spec: ScenarioSpec): void }) {
  const [lib, setLib] = useState<KvkLibrary | null>(null);
  const [variants, setVariants] = useState<KvkVariant[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<string | null>(null);
  const [weak, setWeak] = useState("");
  const [diff, setDiff] = useState("");
  const [playlist, setPlaylist] = useState("");
  const [sort, setSort] = useState<Sort>("playlists");
  const [shown, setShown] = useState(PAGE);

  useEffect(() => {
    fetchKvkLibrary()
      .then(setLib)
      .catch((e) => setError((e as Error).message));
    fetchKvkVariants().then(setVariants);
  }, []);

  const maps = lib?.maps ?? [];
  const byId = useMemo(() => new Map(maps.map((m) => [m.id, m])), [maps]);
  const playlists = useMemo(() => [...new Set(maps.flatMap((m) => m.playlists))].sort((a, b) => a.localeCompare(b)), [maps]);

  const filtered = useMemo(() => {
    const words = fold(q).split(/\s+/).filter(Boolean);
    const out = maps.filter((m) => {
      if (cat && m.category !== cat) return false;
      if (weak && !m.weaknesses.includes(weak)) return false;
      if (diff && m.difficulty !== diff) return false;
      if (playlist && !m.playlists.includes(playlist)) return false;
      if (!words.length) return true;
      const hay = fold([m.name, m.subcategory, m.summary, ...m.skills, ...m.authors, ...m.kovaaks_tags].join(" "));
      return words.every((w) => hay.includes(w));
    });
    out.sort((a, b) =>
      sort === "name"
        ? a.name.localeCompare(b.name)
        : sort === "plays"
          ? b.plays - a.plays
          : b.playlists.length - a.playlists.length || b.plays - a.plays,
    );
    return out;
  }, [maps, q, cat, weak, diff, playlist, sort]);

  useEffect(() => setShown(PAGE), [q, cat, weak, diff, playlist, sort]);

  const count = (c: string) => maps.filter((m) => m.category === c).length;

  if (error) return <p className="error">{error}</p>;
  if (!lib) return <p className="muted pulse">Loading maps…</p>;
  if (!maps.length) return <p className="muted">There are no KovaaK's maps on this server yet.</p>;

  const coachVariants = variants.filter((v) => byId.has(v.map_id));

  const real = maps.filter((m) => m.sce).length;
  return (
    <>
      <p className="muted small">
        The {maps.length} maps from the {playlists.length} KovaaK's playlists the owner subscribes to.{" "}
        {real} of them run from their own KovaaK's file (the Workshop .sce): the same room, spawns, bots, weapon and
        scoring. You don't walk (Lakaim has no WASD), and the score isn't comparable to KovaaK's. The other {maps.length - real}{" "}
        are rebuilt from the map's classification, as an approximation; the details are under each card.
      </p>

      {coachVariants.length > 0 && (
        <section className="cat">
          <div className="cat-head">
            <h3>Made by your coach</h3>
          </div>
          <div className="scenarios">
            {coachVariants.map((v) => (
              <MapCard key={v.id} map={byId.get(v.map_id)!} variant={v} valid={valid} onPlay={onPlay} />
            ))}
          </div>
        </section>
      )}

      <div className="maps-filters">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search by name, skill or author"
          aria-label="Search maps"
        />
        <select value={weak} onChange={(e) => setWeak(e.target.value)} aria-label="Weakness">
          <option value="">Any weakness</option>
          {Object.entries(WEAKNESS_LABEL).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        <select value={diff} onChange={(e) => setDiff(e.target.value)} aria-label="Difficulty">
          <option value="">Any level</option>
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {DIFF_LABEL[d]}
            </option>
          ))}
        </select>
        <select value={playlist} onChange={(e) => setPlaylist(e.target.value)} aria-label="Playlist">
          <option value="">All playlists</option>
          {playlists.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort">
          <option value="playlists">In most playlists</option>
          <option value="plays">Most played</option>
          <option value="name">Name</option>
        </select>
      </div>
      <div className="tiers" role="radiogroup" aria-label="Category">
        <button role="radio" aria-checked={cat === null} className={cat === null ? "chip on" : "chip"} onClick={() => setCat(null)}>
          All · {maps.length}
        </button>
        {CATEGORIES.filter(count).map((c) => (
          <button key={c} role="radio" aria-checked={cat === c} className={cat === c ? "chip on" : "chip"} onClick={() => setCat(c)}>
            {c} · {count(c)}
          </button>
        ))}
      </div>

      <p className="muted small">{filtered.length === maps.length ? `${maps.length} maps` : `${filtered.length} of ${maps.length} maps`}</p>
      <div className="scenarios">
        {filtered.slice(0, shown).map((m) => (
          <MapCard key={m.id} map={m} valid={valid} onPlay={onPlay} />
        ))}
      </div>
      {filtered.length > shown && (
        <button className="ghost" onClick={() => setShown((n) => n + PAGE)}>
          Show more ({filtered.length - shown})
        </button>
      )}
      {!filtered.length && <p className="muted">No maps match these filters.</p>}
    </>
  );
}

const realLabel = "The real map, from its KovaaK's file";

function MapCard({
  map: m,
  variant,
  valid,
  onPlay,
}: {
  map: KvkMap;
  variant?: KvkVariant;
  valid: boolean;
  onPlay(spec: ScenarioSpec): void;
}) {
  const spec = useMemo(() => kvkSpec(m, variant), [m, variant]);
  return (
    <article className={variant ? "scenario map adaptive" : "scenario map"}>
      <strong>
        {variant ? variant.name : m.name} <small className="muted">· {m.subcategory}</small>
      </strong>
      {variant && (
        <span>
          A version of <b>{m.name}</b>
          {variant.why ? `: ${variant.why}` : ""}
        </span>
      )}
      <span>{m.summary}</span>
      <div className="map-tags">
        {m.weaknesses.slice(0, 3).map((w) => (
          <span key={w} className="map-tag">
            {WEAKNESS_LABEL[w] ?? w}
          </span>
        ))}
      </div>
      <em>
        {m.difficulty} · {spec.radiusDeg.toFixed(2)}° · {spec.targets} target{spec.targets > 1 ? "s" : ""} · in{" "}
        {m.playlists.length} playlist{m.playlists.length > 1 ? "s" : ""} · {plays(m.plays)}
      </em>
      <details className="map-rules">
        <summary className="muted small">
          {m.sce ? realLabel : `How it was converted (${CONF_LABEL[m.confidence] ?? m.confidence})`}
        </summary>
        <ul className="small muted">
          {spec.origin?.rules.map((r) => <li key={r}>{r}</li>)}
          <li>playlists: {m.playlists.join("; ")}</li>
        </ul>
      </details>
      <div className="row">
        <button className="primary" disabled={!valid} onClick={() => onPlay(spec)}>
          Play here
        </button>
        <a className="ghost button-link" href={kvkSteamLink(m.name)} title="Opens the original map in KovaaK's (Steam)">
          Open in KovaaK's
        </a>
      </div>
    </article>
  );
}
