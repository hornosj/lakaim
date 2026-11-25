"""O conhecimento do coach: cartões curados (cards.json), os mapas do KovaaK's
das playlists do dono (kovaaks_maps.json) e a busca sobre eles.

Os cartões dizem COMO treinar (que cenário cura que fraqueza, como conduzir o
treino); os números do jogador continuam vindo só das ferramentas de medida
(ADR 0002 e 0009). Os mapas viram cartões kind="mapa": ficam fora da busca
padrão (para não afogar os curados) e entram com kind="mapa" ou com o filtro
weakness. O corpus é pequeno, então a busca é BM25 em memória, com acentos
dobrados e um radical simples: sem banco vetorial.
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
KINDS = ("cenario", "fraqueza", "metodo", "mapa")
FILTER_ORDER = {"fraqueza": 0, "cenario": 1, "metodo": 2, "mapa": 3}  # busca só por filtro: o remédio primeiro

# peso de cada campo no índice: título, termos e medidas valem mais que o texto
FIELD_WEIGHT = {"title": 3, "tags": 3, "measures": 3, "families": 2, "kovaaks": 2, "body": 1, "progress": 1, "check": 1}
K1, B = 1.2, 0.75
STEM = 6  # radical: os 6 primeiros caracteres ("correcao" e "correcoes" -> "correc")
STOP = set(
    "a o e de da do das dos em no na nos nas um uma para por com sem que se ao aos as os ou mais muito "
    "meu minha seu sua eu voce ele ela isso esse essa este esta como qual quais quando onde ser estar "
    "tem ter foi sao the of to and in".split()
)
MAP_SOURCE = "kovaaks-playlists"
SIZE_PT = {"tiny": "minúsculo", "small": "pequeno", "medium": "médio", "large": "grande", "mixed": "variado"}
MOTION_PT = {"static": "parado", "strafe": "em strafe", "linear": "em linha reta", "smooth": "em curvas suaves",
             "erratic": "com mudanças bruscas", "bounce": "quicando", "3d": "em 3D", "mixed": "variado"}


def fold(text: str) -> str:
    """minúsculas e sem acento ("Relâmpago" -> "relampago")."""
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
    """Um mapa do KovaaK's como cartão (kind="mapa"), no mesmo formato dos curados."""
    weak = [weakness_cards[w] for w in m.get("weaknesses", []) if w in weakness_cards]
    t = m.get("target") or {}
    alvo = ", ".join(x for x in (SIZE_PT.get(t.get("size", "")), MOTION_PT.get(t.get("motion", ""))) if x)
    n_pl = len(m.get("playlists") or [])
    body = (
        f"{m['summary']} Alvo {alvo or 'não informado'}"
        f"{', ' + t['count'] + ' de cada vez' if t.get('count') not in (None, 'unknown') else ''}. "
        f"Nível estimado: {m['difficulty']}. Transferência para o Valorant: {m['valorant']}. "
        f"Está em {n_pl} das playlists inscritas do jogador"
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
    """O kovaaks_maps.json como está (ou vazio, se ainda não foi gerado)."""
    if not MAPS_PATH.exists():
        return {"version": None, "maps": []}
    return json.loads(MAPS_PATH.read_text(encoding="utf-8"))


def maps_payload() -> dict:
    """O que a aba Mapas do site recebe: a versão e os mapas (o site converte cada um em cenário)."""
    data = raw_maps()
    return {"version": data.get("version"), "maps": data.get("maps", [])}


def find_map(ref: str) -> dict | None:
    """Um mapa pelo id ("mapa:<slug>"), pelo slug ou pelo nome exato do KovaaK's (sem caixa nem acento)."""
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
            "title": f"KovaaK's: as playlists inscritas do jogador e os dados públicos de cada cenário ({maps_version})",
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
    """Desempate dos mapas: a fraqueza pedida como a PRINCIPAL do mapa (a primeira
    listada), a confiança da classificação, a presença nas playlists do jogador
    e as jogadas."""
    if card["kind"] != "mapa":
        return 0.0
    ws = card.get("weaknesses") or []
    primary = 1.0 if weak and ws and ws[0] == weak else 0.0
    conf = {"alta": 0.4, "media": 0.15}.get(card.get("confidence", ""), 0.0)
    return primary + conf + 0.15 * min(card.get("in_playlists") or 0, 6) + 0.05 * math.log10((card.get("plays") or 0) + 1)


# Campos que só servem à busca (BM25 e desempate) e não ao coach: ficam fora do que
# o modelo lê. Nos mapas, as fontes são sempre as mesmas (vão uma vez, na nota).
_SEARCH_ONLY = {"tags", "updated"}
_MAP_SEARCH_ONLY = _SEARCH_ONLY | {"title", "measures", "plays", "confidence", "sources"}


def _public(card: dict, sources: dict) -> dict:
    """O cartão como o modelo vê: sem campos vazios, sem o que só serve à busca e
    com as fontes resolvidas."""
    if card["kind"] == "mapa":
        out = {k: v for k, v in card.items() if v not in (None, "", [], {}) and k not in _MAP_SEARCH_ONLY}
        out["subcategory"] = card.get("title", "").split(" — ", 1)[-1]
        if out.get("families"):
            out["families"] = [f"{f} = {names.FAMILY[f]}" if f in names.FAMILY else f for f in out["families"]]
        return out
    out = {k: v for k, v in card.items() if v not in (None, "", [], {}) and k != "sources" and k not in _SEARCH_ONLY}
    if out.get("families"):  # o id é interno; o nome do KovaaK's vai junto, para o coach não inventar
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
            continue  # mapas só quando pedidos: não afogam os curados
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
        # a medida citada com o nome exato vale um empurrão (ex.: "reversal_lag_ms")
        exact = {w for w in re.findall(r"[a-z_]+", (query or "").lower()) if "_" in w}
        scored = [(i, s + (2.0 if exact & set(cards[i].get("measures", [])) else 0.0)) for i, s in scored]
        scored = [(i, s + _popularity(cards[i], weak)) for i, s in scored if s > 0]
        scored.sort(key=lambda x: -x[1])
        hits = [i for i, _ in scored[:limit]]
    else:  # só filtros: fraquezas primeiro, depois cenários, métodos e mapas (os mais presentes nas playlists)
        hits = sorted(pool, key=lambda i: (FILTER_ORDER.get(cards[i]["kind"], 9), -_popularity(cards[i], weak)))[:limit]

    return {
        "query": query,
        "filters": {k: v for k, v in (("kind", kind), ("family", family), ("measure", measure), ("weakness", weakness)) if v},
        "cards": [_public(cards[i], sources) for i in hits],
        "note": (
            "Conhecimento curado (versão " + idx["data"]["version"] + "): diz COMO treinar; número do jogador só "
            "das ferramentas de medida. Em 'families', o id é interno: ao jogador, só o nome do KovaaK's que vem "
            "junto (ex.: 'grade = VT 1w4ts'; nível pela trilha); 'gerado' = gerar um cenário da partida."
            + (" kind='mapa': mapa do KovaaK's das playlists do jogador (fonte: playlists inscritas no KovaaK's e "
               "dados públicos de cada cenário); cite o nome exato (kovaaks_name)."
               if any(cards[i]["kind"] == "mapa" for i in hits) else "")
        )
        if hits
        else "Nenhum cartão casou. Tente outras palavras (o nome da medida, o termo da comunidade) ou menos filtros.",
    }
