// The Maps tab: the KovaaK's maps from the player's playlists, with search and filters,
// each one playable on the site: the real map when its .sce (Steam Workshop) is on the
// server (trainer/sce.ts), otherwise an approximation from its classification, with the
// rules shown, plus the link that opens the map in KovaaK's.

import { useEffect, useMemo, useState } from "react";
import { fetchKvkLibrary, fetchKvkVariants, type KvkLibrary } from "../api";
import type { ScenarioSpec } from "../trainer/catalog";
import { DIFFICULTIES, kvkSpec, kvkSteamLink, type KvkMap, type KvkVariant } from "../trainer/kvkMaps";
import { t } from "../i18n";

// built at render time, so the labels follow the current language
export function weaknessLabels(): Record<string, string> {
  return {
    overshoot: t("Overshoots the target", "Passa do alvo"),
    correcoes: t("Too many corrections", "Muitas correções"),
    antecipacao: t("Guesses before seeing", "Chuta antes de ver"),
    direcao: t("Starts in the wrong direction", "Sai na direção errada"),
    reacao: t("Slow reaction", "Reação lenta"),
    "tempo-ate-abate": t("Slow to kill", "Demora para matar"),
    "tracking-atras": t("Lags behind when tracking", "Fica atrás no tracking"),
    "tracking-a-frente": t("Runs ahead when tracking", "Adianta no tracking"),
    suavidade: t("Shaky tracking", "Tracking tremido"),
    realinhar: t("Slow to realign", "Demora a realinhar"),
    "troca-lenta": t("Slow target switching", "Troca de alvo lenta"),
    aproveitamento: t("Holds off target", "Segura fora do alvo"),
    "mira-baixa": t("Crosshair too low", "Mira baixa"),
    "chegada-lenta-partida": t("Slow to reach (matches)", "Chegada lenta (partidas)"),
    "overshoot-partida": t("Overshoots the head (matches)", "Passa da cabeça (partidas)"),
  };
}

const CATEGORIES = ["Clicking", "Tracking", "Switching", "Movement", "Other"];
const DIFF_LABEL: Record<string, string> = { Novice: "Novice", Intermediate: "Intermediate", Advanced: "Advanced", Expert: "Expert" };
function confLabel(): Record<string, string> {
  return {
    alta: t("reliable conversion", "conversão confiável"),
    media: t("fair conversion", "conversão razoável"),
    baixa: t("rough conversion", "conversão incerta"),
  };
}
type Sort = "playlists" | "plays" | "name";
const PAGE = 24;

function fold(s: string) {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "");
}

function plays(n: number) {
  if (n >= 1e6) return t(`${(n / 1e6).toFixed(1)}M plays`, `${(n / 1e6).toFixed(1).replace(".", ",")} mi de jogadas`);
  if (n >= 1e3) return t(`${Math.round(n / 1e3)}K plays`, `${Math.round(n / 1e3)} mil jogadas`);
  return t(`${n} ${n === 1 ? "play" : "plays"}`, `${n} ${n === 1 ? "jogada" : "jogadas"}`);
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
  if (!lib) return <p className="muted pulse">{t("Loading maps…", "Carregando os mapas…")}</p>;
  if (!maps.length) return <p className="muted">{t("There are no KovaaK's maps on this server yet.", "Ainda não há mapas do KovaaK's neste servidor.")}</p>;

  const coachVariants = variants.filter((v) => byId.has(v.map_id));

  const real = maps.filter((m) => m.sce).length;
  const weakLabels = weaknessLabels();
  return (
    <>
      <p className="muted small">
        {t(
          `The ${maps.length} maps from the ${playlists.length} KovaaK's playlists the owner subscribes to. ${real} of them run from their own KovaaK's file (the Workshop .sce): the same room, spawns, bots, weapon and scoring. You don't walk (Lakaim has no WASD), and the score isn't comparable to KovaaK's. The other ${maps.length - real} are rebuilt from the map's classification, as an approximation; the details are under each card.`,
          `Os ${maps.length} mapas das ${playlists.length} playlists do KovaaK's em que o dono está inscrito. ${real} deles rodam a partir do próprio arquivo do KovaaK's (o .sce do Workshop): a mesma sala, spawns, bots, arma e pontuação. Você não anda (o Lakaim não tem WASD), e o score não é comparável ao do KovaaK's. Os outros ${maps.length - real} são montados a partir da classificação do mapa, como uma aproximação; os detalhes ficam embaixo de cada card.`,
        )}
      </p>

      {coachVariants.length > 0 && (
        <section className="cat">
          <div className="cat-head">
            <h3>{t("Made by your coach", "Criados pelo coach")}</h3>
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
          placeholder={t("Search by name, skill or author", "Buscar por nome, habilidade ou autor")}
          aria-label={t("Search maps", "Buscar mapas")}
        />
        <select value={weak} onChange={(e) => setWeak(e.target.value)} aria-label={t("Weakness", "Fraqueza")}>
          <option value="">{t("Any weakness", "Qualquer fraqueza")}</option>
          {Object.entries(weakLabels).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        <select value={diff} onChange={(e) => setDiff(e.target.value)} aria-label={t("Difficulty", "Dificuldade")}>
          <option value="">{t("Any level", "Qualquer nível")}</option>
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {DIFF_LABEL[d]}
            </option>
          ))}
        </select>
        <select value={playlist} onChange={(e) => setPlaylist(e.target.value)} aria-label="Playlist">
          <option value="">{t("All playlists", "Todas as playlists")}</option>
          {playlists.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label={t("Sort", "Ordem")}>
          <option value="playlists">{t("In most playlists", "Em mais playlists")}</option>
          <option value="plays">{t("Most played", "Mais jogados")}</option>
          <option value="name">{t("Name", "Nome")}</option>
        </select>
      </div>
      <div className="tiers" role="radiogroup" aria-label={t("Category", "Categoria")}>
        <button role="radio" aria-checked={cat === null} className={cat === null ? "chip on" : "chip"} onClick={() => setCat(null)}>
          {t("All", "Todas")} · {maps.length}
        </button>
        {CATEGORIES.filter(count).map((c) => (
          <button key={c} role="radio" aria-checked={cat === c} className={cat === c ? "chip on" : "chip"} onClick={() => setCat(c)}>
            {c === "Other" ? t("Other", "Outros") : c} · {count(c)}
          </button>
        ))}
      </div>

      <p className="muted small">{filtered.length === maps.length
          ? t(`${maps.length} maps`, `${maps.length} mapas`)
          : t(`${filtered.length} of ${maps.length} maps`, `${filtered.length} de ${maps.length} mapas`)}</p>
      <div className="scenarios">
        {filtered.slice(0, shown).map((m) => (
          <MapCard key={m.id} map={m} valid={valid} onPlay={onPlay} />
        ))}
      </div>
      {filtered.length > shown && (
        <button className="ghost" onClick={() => setShown((n) => n + PAGE)}>
          {t("Show more", "Mostrar mais")} ({filtered.length - shown})
        </button>
      )}
      {!filtered.length && <p className="muted">{t("No maps match these filters.", "Nenhum mapa com esses filtros.")}</p>}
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
          {t("A version of", "Versão de")} <b>{m.name}</b>
          {variant.why ? `: ${variant.why}` : ""}
        </span>
      )}
      <span>{m.summary}</span>
      <div className="map-tags">
        {m.weaknesses.slice(0, 3).map((w) => (
          <span key={w} className="map-tag">
            {weaknessLabels()[w] ?? w}
          </span>
        ))}
      </div>
      <em>
        {m.difficulty} · {spec.radiusDeg.toFixed(2)}° · {spec.targets} {t("target", "alvo")}
        {spec.targets > 1 ? "s" : ""} · {t("in", "em")}{" "}
        {m.playlists.length} playlist{m.playlists.length > 1 ? "s" : ""} · {plays(m.plays)}
      </em>
      <details className="map-rules">
        <summary className="muted small">
          {m.sce
            ? t("The real map, from its KovaaK's file", "O mapa real, do próprio arquivo do KovaaK's")
            : t(`How it was converted (${confLabel()[m.confidence] ?? m.confidence})`, `Como foi convertido (${confLabel()[m.confidence] ?? m.confidence})`)}
        </summary>
        <ul className="small muted">
          {spec.origin?.rules.map((r) => <li key={r}>{r}</li>)}
          <li>playlists: {m.playlists.join("; ")}</li>
        </ul>
      </details>
      <div className="row">
        <button className="primary" disabled={!valid} onClick={() => onPlay(spec)}>
          {t("Play here", "Jogar aqui")}
        </button>
        <a className="ghost button-link" href={kvkSteamLink(m.name)} title={t("Opens the original map in KovaaK's (Steam)", "Abre o mapa original no KovaaK's (Steam)")}>
          {t("Open in KovaaK's", "Abrir no KovaaK's")}
        </a>
      </div>
    </article>
  );
}
