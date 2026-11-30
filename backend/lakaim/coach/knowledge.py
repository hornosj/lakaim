"""The coach's knowledge: curated cards (cards.json), the KovaaK's maps from the
owner's playlists (kovaaks_maps.json) and the search over them.

The cards say HOW to train (which scenario fixes which weakness, how to run the
drill); the player's numbers still come only from the measurement tools
(ADR 0002 and 0009). The maps become kind="mapa" cards: they stay out of the
default search (so they don't drown the curated ones) and come in with
kind="mapa" or with the weakness filter. The corpus is small, so the search is
in-memory BM25, with accents folded and a simple stem: no vector database.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .. import names

CARDS_PATH = Path(__file__).with_name("cards.json")
MAPS_PATH = Path(__file__).with_name("kovaaks_maps.json")
# each map's real definition (.sce from the Steam Workshop), compacted by kvk_maps/sce.py
SCE_DIR = Path(__file__).with_name("kovaaks_sce")
KINDS = ("cenario", "fraqueza", "metodo", "mapa")
FILTER_ORDER = {"fraqueza": 0, "cenario": 1, "metodo": 2, "mapa": 3}  # filter-only search: the remedy first

# weight of each field in the index: title, terms and measures count more than the text
FIELD_WEIGHT = {"title": 3, "tags": 3, "measures": 3, "families": 2, "kovaaks": 2, "body": 1, "progress": 1, "check": 1}
K1, B = 1.2, 0.75
STEM = 6  # stem: the first 6 characters ("correction" and "corrections" -> "correc")
# English stopwords, plus the Portuguese ones (old notes and some players still write in Portuguese)
STOP = set(
    "the of to and in on at a an is are was be been am do does did it its this that these those my your "
    "me you he she they we what which when where how why with without for from by or more very much "
    "can could should would will just about into than then there their our not no so if as too i im "
    "o e de da do das dos em no na nos nas um uma para por com sem que se ao aos as os ou mais muito "
    "meu minha seu sua eu voce ele ela isso esse essa este esta como qual quais quando onde ser estar "
    "tem ter foi sao".split()
)
MAP_SOURCE = "kovaaks-playlists"
# how the map card body words the target's size and motion (the names are historical; the text is English)
SIZE_PT = {"tiny": "tiny", "small": "small", "medium": "medium-sized", "large": "large", "mixed": "mixed-size"}
MOTION_PT = {"static": "static", "strafe": "strafing", "linear": "moving in straight lines",
             "smooth": "moving on smooth curves", "erratic": "with sudden direction changes", "bounce": "bouncing",
             "3d": "moving in 3D", "mixed": "with mixed motion"}


def fold(text: str) -> str:
    """lowercase and without accents ("Relâmpago" -> "relampago")."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", fold(text).replace("_", " ")):
        if w in STOP or len(w) < 2:
            continue
        out.append(w[:STEM])
    return out


def _field_text(card: dict, field: str) -> str:
    v = card.get(field)
    if isinstance(v, list):
        return " ".join(v)
    return v or ""


def map_card(m: dict, weakness_cards: dict[str, dict]) -> dict:
    """A KovaaK's map as a card (kind="mapa"), in the same format as the curated ones."""
    weak = [weakness_cards[w] for w in m.get("weaknesses", []) if w in weakness_cards]
    t = m.get("target") or {}
    alvo = ", ".join(x for x in (SIZE_PT.get(t.get("size", "")), MOTION_PT.get(t.get("motion", ""))) if x)
    n_pl = len(m.get("playlists") or [])
    body = (
        f"{m['summary']} Target: {alvo or 'not specified'}"
        f"{', ' + t['count'] + ' at a time' if t.get('count') not in (None, 'unknown') else ''}. "
        f"Estimated level: {m['difficulty']}. Transfer to Valorant: {m['valorant']}. "
        f"It is in {n_pl} of the player's subscribed playlists"
        + (f" ({'; '.join(m['playlists'][:3])})" if n_pl else "")
        + "."
    )
    return {
        "id": m["id"],
        "kind": "mapa",
        "title": f"{m['name']} — {m['subcategory']}",
        "kovaaks_name": m["name"],
        "families": [m["lakaim_family"]] if m.get("lakaim_family") else [],
        "measures": sorted({x for c in weak for x in c.get("measures", [])}),
        "tags": sorted({m["category"], m["subcategory"], *m.get("skills", []), *m.get("weaknesses", []),
                        *(c["title"] for c in weak), *m.get("kovaaks_tags", [])}),
        "body": body,
        "weaknesses": m.get("weaknesses", []),
        "difficulty": m["difficulty"],
        "valorant": m["valorant"],
        "plays": m.get("plays"),
        "in_playlists": n_pl,
        "sources": [MAP_SOURCE],
        "confidence": m.get("confidence", "media"),
    }


@lru_cache(maxsize=1)
def raw_maps() -> dict:
    """kovaaks_maps.json as it is (or empty, if it has not been generated yet)."""
    if not MAPS_PATH.exists():
        return {"version": None, "maps": []}
    return json.loads(MAPS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sce_index() -> dict:
    """map id -> summary of its .sce (count, size, motion, interaction, Workshop id)."""
    p = SCE_DIR / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def maps_payload() -> dict:
    """What the site's Maps tab receives: the version and the maps (the site turns each one into a scenario).

    A map whose .sce is known carries `sce` (its summary): the site then runs the real map."""
    data = raw_maps()
    idx = sce_index()
    maps = [{**m, "sce": idx[m["id"]]} if m["id"] in idx else m for m in data.get("maps", [])]
    return {"version": data.get("version"), "maps": maps}


def sce_bytes(workshop_id: str) -> bytes | None:
    """The compacted .sce of a map (JSON), by its Workshop id."""
    import gzip

    if not re.fullmatch(r"\d{5,12}", workshop_id or ""):
        return None
    p = SCE_DIR / f"{workshop_id}.json.gz"
    return gzip.decompress(p.read_bytes()) if p.exists() else None


def find_map(ref: str) -> dict | None:
    """A map by id ("mapa:<slug>"), by slug or by the exact KovaaK's name (ignoring case and accents)."""
    key = fold(ref or "").strip()
    if not key:
        return None
    for m in raw_maps().get("maps", []):
        if key in (fold(m["id"]), fold(m["id"]).split(":", 1)[-1], fold(m["name"]).strip()):
            return m
    return None


@lru_cache(maxsize=1)
def load() -> dict:
    data = json.loads(CARDS_PATH.read_text(encoding="utf-8"))
    cards = list(data["cards"])
    sources = dict(data["sources"])
    maps_version = None
    if MAPS_PATH.exists():
        maps = raw_maps()
        maps_version = maps.get("version")
        weak = {c["id"].split(":", 1)[1]: c for c in cards if c["kind"] == "fraqueza"}
        cards += [map_card(m, weak) for m in maps.get("maps", [])]
        sources[MAP_SOURCE] = {
            "title": f"KovaaK's: the player's subscribed playlists and the public data of each scenario ({maps_version})",
            "url": "https://kovaaks.com/kovaaks/playlists",
        }
    docs = []
    for card in cards:
        tf: Counter = Counter()
        for field, w in FIELD_WEIGHT.items():
            for t in tokens(_field_text(card, field)):
                tf[t] += w
        docs.append(tf)
    n = len(docs)
    df: Counter = Counter()
    for tf in docs:
        df.update(tf.keys())
    idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
    avg = sum(sum(tf.values()) for tf in docs) / max(n, 1)
    return {"data": {**data, "cards": cards, "sources": sources}, "docs": docs, "idf": idf, "avg": avg,
            "maps_version": maps_version}


def _bm25(q: list[str], tf: Counter, idf: dict, avg: float) -> float:
    length = sum(tf.values())
    s = 0.0
    for t in set(q):
        f = tf.get(t, 0)
        if f:
            s += idf.get(t, 0.0) * f * (K1 + 1) / (f + K1 * (1 - B + B * length / avg))
    return s


def _popularity(card: dict, weak: str | None = None) -> float:
    """Tie-breaker for maps: the requested weakness as the map's MAIN one (the first
    listed), the classification confidence, presence in the player's playlists
    and the play count."""
    if card["kind"] != "mapa":
        return 0.0
    ws = card.get("weaknesses") or []
    primary = 1.0 if weak and ws and ws[0] == weak else 0.0
    conf = {"alta": 0.4, "media": 0.15}.get(card.get("confidence", ""), 0.0)
    return primary + conf + 0.15 * min(card.get("in_playlists") or 0, 6) + 0.05 * math.log10((card.get("plays") or 0) + 1)


# Fields that only serve the search (BM25 and tie-breaking), not the coach: they stay out
# of what the model reads. For maps, the sources are always the same (they go once, in the note).
_SEARCH_ONLY = {"tags", "updated"}
_MAP_SEARCH_ONLY = _SEARCH_ONLY | {"title", "measures", "plays", "confidence", "sources"}


def _public(card: dict, sources: dict) -> dict:
    """The card as the model sees it: no empty fields, nothing that only serves the
    search, and with the sources resolved."""
    if card["kind"] == "mapa":
        out = {k: v for k, v in card.items() if v not in (None, "", [], {}) and k not in _MAP_SEARCH_ONLY}
        out["subcategory"] = card.get("title", "").split(" — ", 1)[-1]
        if out.get("families"):
            out["families"] = [f"{f} = {names.FAMILY[f]}" if f in names.FAMILY else f for f in out["families"]]
        return out
    out = {k: v for k, v in card.items() if v not in (None, "", [], {}) and k != "sources" and k not in _SEARCH_ONLY}
    if out.get("families"):  # the id is internal; the KovaaK's name goes with it, so the coach does not make one up
        out["families"] = [f"{f} = {names.FAMILY[f]}" if f in names.FAMILY else f for f in out["families"]]
    for k in ("title", "body", "progress", "check"):
        if isinstance(out.get(k), str):
            out[k] = names.modernize(out[k])
    out["sources"] = [
        {"title": sources[s]["title"], **({"url": sources[s]["url"]} if sources[s].get("url") else {})}
        for s in card.get("sources", [])
        if s in sources
    ]
    return out


def search(query: str = "", kind: str | None = None, family: str | None = None,
           measure: str | None = None, weakness: str | None = None, limit: int = 4) -> dict:
    idx = load()
    cards, sources = idx["data"]["cards"], idx["data"]["sources"]
    limit = max(1, min(6, int(limit)))
    fam = fold(family).strip() if family else None
    meas = measure.strip() if measure else None
    weak = fold(weakness).strip().replace(" ", "-") if weakness else None
    if weak and weak.startswith("fraqueza:"):
        weak = weak.split(":", 1)[1]
    want_maps = kind == "mapa" or (weak is not None and kind is None)

    pool = []
    for i, card in enumerate(cards):
        if kind and card["kind"] != kind:
            continue
        if not kind and card["kind"] == "mapa" and not want_maps:
            continue  # maps only when asked for: they do not drown the curated cards
        if weak and card["kind"] == "mapa" and weak not in card.get("weaknesses", []):
            continue
        if weak and card["kind"] != "mapa" and card["id"] != f"fraqueza:{weak}":
            continue
        if fam and fam not in card.get("families", []) and not card["id"].endswith(":" + fam):
            continue
        if meas and meas not in card.get("measures", []):
            continue
        pool.append(i)

    q = tokens(query or "")
    if q:
        scored = [(i, _bm25(q, idx["docs"][i], idx["idf"], idx["avg"])) for i in pool]
        # a measure quoted by its exact name gets a boost (e.g. "reversal_lag_ms")
        exact = {w for w in re.findall(r"[a-z_]+", (query or "").lower()) if "_" in w}
        scored = [(i, s + (2.0 if exact & set(cards[i].get("measures", [])) else 0.0)) for i, s in scored]
        scored = [(i, s + _popularity(cards[i], weak)) for i, s in scored if s > 0]
        scored.sort(key=lambda x: -x[1])
        hits = [i for i, _ in scored[:limit]]
    else:  # filters only: weaknesses first, then scenarios, methods and maps (the ones most present in the playlists)
        hits = sorted(pool, key=lambda i: (FILTER_ORDER.get(cards[i]["kind"], 9), -_popularity(cards[i], weak)))[:limit]

    return {
        "query": query,
        "filters": {k: v for k, v in (("kind", kind), ("family", family), ("measure", measure), ("weakness", weakness)) if v},
        "cards": [_public(cards[i], sources) for i in hits],
        "note": (
            "Curated knowledge (version " + idx["data"]["version"] + "): it says HOW to train; player numbers only "
            "come from the measurement tools. In 'families', the id is internal: to the player, use only the KovaaK's "
            "name that comes with it (e.g. 'grade = VT 1w4ts'; tier from the path); 'gerado' = generate a scenario "
            "from the match."
            + (" kind='mapa': a KovaaK's map from the player's playlists (source: subscribed KovaaK's playlists and "
               "public data of each scenario); quote its exact name (kovaaks_name)."
               if any(cards[i]["kind"] == "mapa" for i in hits) else "")
        )
        if hits
        else "No card matched. Try other words (the measure name, the community term) or fewer filters.",
    }


# ------------------------------------------------------------ drill ideas (the generator's research)

IDEAS_PATH = Path(__file__).with_name("drill_ideas.json")


@lru_cache(maxsize=1)
def _ideas() -> dict:
    return json.loads(IDEAS_PATH.read_text(encoding="utf-8"))


DRILL_PRINCIPLES: list[str] = _ideas()["principles"]


def drill_ideas(techniques: list[str], bottleneck: str | None = None, k: int = 6) -> list[dict]:
    """Archetypes that train the player's drill targets (worst first counts more) and fit
    the bottleneck, picked so their surfaces differ (target model, layout, motion)."""
    weights = {t: 1.0 / (i + 1) for i, t in enumerate(techniques)}
    pool = []
    for idea in _ideas()["ideas"]:
        cov = sum(weights.get(t, 0.0) for t in idea["trains"])
        if techniques and cov == 0:
            continue
        fit = 0.6 if bottleneck and bottleneck in idea.get("bottleneck", []) else 0.0
        pool.append((cov + fit, idea))
    pool.sort(key=lambda x: -x[0])

    def surface(idea: dict) -> set:
        b = idea["build"]
        sc = b.get("scene")
        if sc:
            return {f"model:{sc.get('model', 'agent')}", f"layout:{sc['layout']}", f"behavior:{sc['behavior']}"}
        return {f"block:{b['block']}", "model:sphere" if not b["block"] in _scene_block_ids() else "model:agent"}

    picked: list[tuple[float, dict]] = []
    while pool and len(picked) < k:
        best = max(pool, key=lambda it: it[0] - 0.5 * max(
            (len(surface(it[1]) & surface(p)) / 3 for _, p in picked), default=0.0))
        pool.remove(best)
        picked.append(best)
    return [{key: v for key, v in idea.items() if key != "id"} | {"id": idea["id"]} for _, idea in picked]


def _scene_block_ids() -> set:
    from ..composer import SCENE_BLOCKS

    return {b.id for b in SCENE_BLOCKS}
