// A aba Mapas: os mapas do KovaaK's das playlists do jogador, com busca e filtros,
// cada um jogável no motor do Lakaim (uma aproximação pela classificação, com as
// regras à vista) e com o link que abre o mapa de verdade no KovaaK's.

import { useEffect, useMemo, useState } from "react";
import { fetchKvkLibrary, fetchKvkVariants, type KvkLibrary } from "../api";
import type { ScenarioSpec } from "../trainer/catalog";
import { DIFFICULTIES, kvkSpec, kvkSteamLink, type KvkMap, type KvkVariant } from "../trainer/kvkMaps";

export const WEAKNESS_LABEL: Record<string, string> = {
  overshoot: "Passa do alvo",
  correcoes: "Muitas correções",
  antecipacao: "Chuta antes de ver",
  direcao: "Sai na direção errada",
  reacao: "Reação lenta",
  "tempo-ate-abate": "Demora para matar",
  "tracking-atras": "Fica atrás no tracking",
  "tracking-a-frente": "Adianta no tracking",
  suavidade: "Tracking tremido",
  realinhar: "Demora a realinhar",
  "troca-lenta": "Troca de alvo lenta",
  aproveitamento: "Segura fora do alvo",
  "mira-baixa": "Mira baixa",
  "chegada-lenta-partida": "Chegada lenta (partidas)",
  "overshoot-partida": "Passa da cabeça (partidas)",
};

const CATEGORIES = ["Clicking", "Tracking", "Switching", "Movement", "Other"];
const DIFF_PT: Record<string, string> = { Novice: "Novice", Intermediate: "Intermediate", Advanced: "Advanced", Expert: "Expert" };
const CONF_PT: Record<string, string> = { alta: "conversão confiável", media: "conversão razoável", baixa: "conversão incerta" };
type Sort = "playlists" | "plays" | "name";
const PAGE = 24;

function fold(s: string) {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "");
}

function plays(n: number) {
  if (n >= 1e6) return `${(n / 1e6).toFixed(1).replace(".", ",")} mi de jogadas`;
  if (n >= 1e3) return `${Math.round(n / 1e3)} mil jogadas`;
  return `${n} jogadas`;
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
  if (!lib) return <p className="muted pulse">Carregando os mapas…</p>;
  if (!maps.length) return <p className="muted">Ainda não há mapas do KovaaK's neste servidor.</p>;

  const coachVariants = variants.filter((v) => byId.has(v.map_id));

  return (
    <>
      <p className="muted small">
        Os {maps.length} mapas das {playlists.length} playlists do KovaaK's em que o dono está inscrito. O arquivo do mapa
        não é público: o Lakaim monta cada um no motor dele a partir da classificação (categoria, tamanho e movimento do
        alvo, dificuldade). É uma aproximação, e as regras da conversão ficam em "Como foi convertido". Para o mapa
        idêntico, abra no KovaaK's.
      </p>

      {coachVariants.length > 0 && (
        <section className="cat">
          <div className="cat-head">
            <h3>Criados pelo coach</h3>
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
          placeholder="Buscar por nome, habilidade ou autor"
          aria-label="Buscar mapas"
        />
        <select value={weak} onChange={(e) => setWeak(e.target.value)} aria-label="Fraqueza">
          <option value="">Qualquer fraqueza</option>
          {Object.entries(WEAKNESS_LABEL).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        <select value={diff} onChange={(e) => setDiff(e.target.value)} aria-label="Dificuldade">
          <option value="">Qualquer nível</option>
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {DIFF_PT[d]}
            </option>
          ))}
        </select>
        <select value={playlist} onChange={(e) => setPlaylist(e.target.value)} aria-label="Playlist">
          <option value="">Todas as playlists</option>
          {playlists.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Ordem">
          <option value="playlists">Em mais playlists</option>
          <option value="plays">Mais jogados</option>
          <option value="name">Nome</option>
        </select>
      </div>
      <div className="tiers" role="radiogroup" aria-label="Categoria">
        <button role="radio" aria-checked={cat === null} className={cat === null ? "chip on" : "chip"} onClick={() => setCat(null)}>
          Todas · {maps.length}
        </button>
        {CATEGORIES.filter(count).map((c) => (
          <button key={c} role="radio" aria-checked={cat === c} className={cat === c ? "chip on" : "chip"} onClick={() => setCat(c)}>
            {c} · {count(c)}
          </button>
        ))}
      </div>

      <p className="muted small">{filtered.length === maps.length ? `${maps.length} mapas` : `${filtered.length} de ${maps.length} mapas`}</p>
      <div className="scenarios">
        {filtered.slice(0, shown).map((m) => (
          <MapCard key={m.id} map={m} valid={valid} onPlay={onPlay} />
        ))}
      </div>
      {filtered.length > shown && (
        <button className="ghost" onClick={() => setShown((n) => n + PAGE)}>
          Mostrar mais ({filtered.length - shown})
        </button>
      )}
      {!filtered.length && <p className="muted">Nenhum mapa com esses filtros.</p>}
    </>
  );
}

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
          Versão de <b>{m.name}</b>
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
        {m.difficulty} · {spec.radiusDeg.toFixed(2)}° · {spec.targets} alvo{spec.targets > 1 ? "s" : ""} · em{" "}
        {m.playlists.length} playlist{m.playlists.length > 1 ? "s" : ""} · {plays(m.plays)}
      </em>
      <details className="map-rules">
        <summary className="muted small">Como foi convertido ({CONF_PT[m.confidence] ?? m.confidence})</summary>
        <ul className="small muted">
          {spec.origin?.rules.map((r) => <li key={r}>{r}</li>)}
          <li>playlists: {m.playlists.join("; ")}</li>
        </ul>
      </details>
      <div className="row">
        <button className="primary" disabled={!valid} onClick={() => onPlay(spec)}>
          Jogar aqui
        </button>
        <a className="ghost button-link" href={kvkSteamLink(m.name)} title="Abre o mapa original no KovaaK's (Steam)">
          Abrir no KovaaK's
        </a>
      </div>
    </article>
  );
}
