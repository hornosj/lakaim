"""Automatic checks on a coach answer (no network).

- `primary_family`: the first catalog scenario named in the prescription;
- `unsupported_numbers`: numbers in the text that do not appear in what the
  tools returned (nor in the prompt, nor as a difference or percentage change
  between two numbers from there): candidates for a made-up number;
- `retrieved_cards`: the cards the search returned in the conversation.
"""

from __future__ import annotations

import itertools
import json
import re
import unicodedata

FAMILY_WORDS = {
    # the KovaaK's names (Voltaic S5 benchmark) of each family and the pair from the same category
    r"pasu|popcorn": "faisca", r"1w[234]ts|ww5t": "grade", r"frogtagon|floating heads": "trilho",
    r"pgt|snake track": "fio", r"aether|ground": "vespa", r"raw control|controlsphere": "orbita",
    r"dotts|eddiets": "relampago", r"flyts|driftts": "esquiva", r"penta bounce|controlts": "ricochete",
}
# "1,200" (thousands separator) and "0.72" (English decimal); "0,72" (decimal comma) is still read as 0.72
NUM_RE = re.compile(r"(?<![\w.,])-?(?:\d{1,3}(?:,\d{3})+(?![\d,])|\d+)(?:[.,]\d+)?")
THOUSANDS_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?")


def fold(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def prescription(text: str) -> str:
    """The prescription part ("Train now" and what comes after it), or the whole text."""
    f = fold(text)
    i = f.find("train now")
    return f[i:] if i >= 0 else f


def primary_family(text: str) -> str | None:
    p = prescription(text)
    best = None
    for word, fam in FAMILY_WORDS.items():
        m = re.search(rf"\b(?:{word})\b", p)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), fam)
    return best[1] if best else None


def numbers(text: str) -> list[float]:
    out = []
    for m in NUM_RE.finditer(text):
        s = m.group(0)
        s = s.replace(",", "") if THOUSANDS_RE.fullmatch(s) else s.replace(",", ".")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def _walk_numbers(obj, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_numbers(v, out)
    elif isinstance(obj, str):
        out.extend(numbers(obj))


def tool_outputs(messages: list[dict]) -> list[dict | str]:
    """The contents of the conversation's tool_results (already decoded when JSON)."""
    out = []
    for m in messages:
        if m.get("role") != "user" or not isinstance(m.get("content"), list):
            continue
        for b in m["content"]:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                c = b.get("content")
                try:
                    out.append(json.loads(c))
                except (TypeError, ValueError):
                    out.append(c)
    return out


def corpus(messages: list[dict], extra_texts: list[str]) -> set[float]:
    base: list[float] = []
    for o in tool_outputs(messages):
        _walk_numbers(o, base)
    for t in extra_texts:
        base.extend(numbers(t))
    vals = {round(v, 4) for v in base}
    vals |= {round(v * 100, 4) for v in base if abs(v) <= 1.5}  # rates stated in %
    vals |= {round(v / 1000, 4) for v in base if abs(v) >= 100}  # ms stated in s
    small = sorted(v for v in vals if abs(v) < 1e6)
    derived = set()
    for a, b in itertools.combinations(small[:400], 2):
        derived.add(round(abs(a - b), 4))  # "dropped 177 ms"
        for x, y in ((a, b), (b, a)):
            if x:
                derived.add(round(abs(y / x - 1) * 100, 4))  # "dropped 27%"
    return vals | derived | {round(-v, 4) for v in vals}


def supported(v: float, pool: set[float]) -> bool:
    if v.is_integer() and 0 <= v <= 10:  # counts and lists ("1 to 2", "2 corrections")
        return True
    tol = 0.51 if v.is_integer() else max(0.051, abs(v) * 0.01)
    return any(abs(v - c) <= tol for c in pool)


def unsupported_numbers(text: str, messages: list[dict], extra_texts: list[str]) -> list[float]:
    pool = corpus(messages, extra_texts)
    return [v for v in numbers(text) if not supported(v, pool)]


def retrieved_cards(messages: list[dict]) -> list[str]:
    ids = []
    for o in tool_outputs(messages):
        if isinstance(o, dict) and isinstance(o.get("cards"), list):
            ids += [c.get("id") for c in o["cards"] if isinstance(c, dict)]
    return ids
