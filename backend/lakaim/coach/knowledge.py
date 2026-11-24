"""O conhecimento do coach: cartões curados (cards.json) e a busca sobre eles.

Os cartões dizem COMO treinar (que cenário cura que fraqueza, como conduzir o
treino); os números do jogador continuam vindo só das ferramentas de medida
(ADR 0002 e 0009). O corpus é pequeno e curado, então a busca é BM25 em
memória, com acentos dobrados e um radical simples: sem banco vetorial.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

CARDS_PATH = Path(__file__).with_name("cards.json")
KINDS = ("cenario", "fraqueza", "metodo")
FILTER_ORDER = {"fraqueza": 0, "cenario": 1, "metodo": 2}  # busca só por filtro: o remédio primeiro

# peso de cada campo no índice: título, termos e medidas valem mais que o texto
FIELD_WEIGHT = {"title": 3, "tags": 3, "measures": 3, "families": 2, "kovaaks": 2, "body": 1, "progress": 1, "check": 1}
K1, B = 1.2, 0.75
STEM = 6  # radical: os 6 primeiros caracteres ("correcao" e "correcoes" -> "correc")
STOP = set(
    "a o e de da do das dos em no na nos nas um uma para por com sem que se ao aos as os ou mais muito "
    "meu minha seu sua eu voce ele ela isso esse essa este esta como qual quais quando onde ser estar "
    "tem ter foi sao the of to and in".split()
)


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


@lru_cache(maxsize=1)
def load() -> dict:
    data = json.loads(CARDS_PATH.read_text(encoding="utf-8"))
    docs = []
    for card in data["cards"]:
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
    return {"data": data, "docs": docs, "idf": idf, "avg": avg}


def _bm25(q: list[str], tf: Counter, idf: dict, avg: float) -> float:
    length = sum(tf.values())
    s = 0.0
    for t in set(q):
        f = tf.get(t, 0)
        if f:
            s += idf.get(t, 0.0) * f * (K1 + 1) / (f + K1 * (1 - B + B * length / avg))
    return s


def _public(card: dict, sources: dict) -> dict:
    """O cartão como o modelo vê: sem campos vazios e com as fontes resolvidas."""
    out = {k: v for k, v in card.items() if v not in (None, "", [], {}) and k != "sources"}
    out["sources"] = [
        {"title": sources[s]["title"], **({"url": sources[s]["url"]} if sources[s].get("url") else {})}
        for s in card.get("sources", [])
        if s in sources
    ]
    return out


def search(query: str = "", kind: str | None = None, family: str | None = None,
           measure: str | None = None, limit: int = 4) -> dict:
    idx = load()
    cards, sources = idx["data"]["cards"], idx["data"]["sources"]
    limit = max(1, min(6, int(limit)))
    fam = fold(family).strip() if family else None
    meas = measure.strip() if measure else None

    pool = []
    for i, card in enumerate(cards):
        if kind and card["kind"] != kind:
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
        scored = [(i, s) for i, s in scored if s > 0]
        scored.sort(key=lambda x: -x[1])
        hits = [i for i, _ in scored[:limit]]
    else:  # só filtros: fraquezas primeiro, depois cenários e métodos
        hits = sorted(pool, key=lambda i: FILTER_ORDER.get(cards[i]["kind"], 9))[:limit]

    return {
        "query": query,
        "filters": {k: v for k, v in (("kind", kind), ("family", family), ("measure", measure)) if v},
        "cards": [_public(cards[i], sources) for i in hits],
        "note": (
            "Conhecimento curado (versão " + idx["data"]["version"] + "): diz COMO treinar. "
            "Os números do jogador vêm só das ferramentas de medida. Em 'recommend', 'grade' quer dizer a "
            "família Grade (escolha o nível pela energia ou pelo nível recomendado da trilha) e 'gerado:<foco>' "
            "quer dizer gerar um cenário da partida com esse foco."
        )
        if hits
        else "Nenhum cartão casou. Tente outras palavras (o nome da medida, o termo da comunidade) ou menos filtros.",
    }
