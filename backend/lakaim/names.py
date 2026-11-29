"""The names the PLAYER sees: the KovaaK's ones (ADR 0010). The internal ids
(faisca-novato…) and the catalog's old Portuguese names (Faísca, Grade, Órbita…)
still exist in sessions, memory notes and chat history from before the switch.
Everything that reaches the coach goes through here, so it doesn't repeat the
old name. Nothing is rewritten on disk: the translation happens on read."""

from __future__ import annotations

import re

# the same table as web/src/trainer/catalog.ts (test_names.py checks it)
FAMILY = {
    "faisca": "VT Pasu", "grade": "VT 1w4ts", "trilho": "VT Frogtagon", "fio": "VT PGT", "vespa": "VT Aether",
    "orbita": "VT Raw Control", "relampago": "VT DotTS", "esquiva": "VT FlyTS", "ricochete": "VT Penta Bounce",
}
KVK = {
    f: {"novato": f"{n} Novice S5", "intermediario": f"{n} Intermediate S5", "avancado": f"{n} Advanced S5"}
    for f, n in FAMILY.items()
}
KVK["grade"] = {"novato": "VT 1w4ts Novice S5", "intermediario": "VT 1w3ts Intermediate S5",
                "avancado": "VT 1w2ts Advanced S5"}

# the catalog names before ADR 0010 (with and without accents); legacy data, keep as is
OLD = {
    "Faísca": "faisca", "Faisca": "faisca", "Grade": "grade", "Trilho": "trilho", "Fio": "fio", "Vespa": "vespa",
    "Órbita": "orbita", "Orbita": "orbita", "Relâmpago": "relampago", "Relampago": "relampago",
    "Esquiva": "esquiva", "Ricochete": "ricochete",
}
OLD_TIER = {"Novato": "Novice", "Intermediário": "Intermediate", "Intermediario": "Intermediate",
            "Avançado": "Advanced", "Avancado": "Advanced", "Adaptativo": "Adaptive"}

_ID = re.compile(r"\b(" + "|".join(FAMILY) + r")-(novato|intermediario|avancado|adaptativo)\b")
_OLD_FULL = re.compile(r"\b(" + "|".join(OLD) + r")\s+(" + "|".join(OLD_TIER) + r")\b")
_OLD = re.compile(r"(?<![\w-])(" + "|".join(OLD) + r")(?![\w-])")


def scenario_name(scenario_id: str | None) -> str | None:
    """'grade-intermediario' -> 'VT 1w3ts Intermediate S5'; None if it is not from the catalog."""
    m = _ID.fullmatch(scenario_id or "")
    if not m:
        return None
    fam, tier = m.groups()
    return f"{FAMILY[fam]} Adaptive" if tier == "adaptativo" else KVK[fam][tier]


def modernize(text: str) -> str:
    """Replaces ids and old names with the KovaaK's ones in free text (memory, chat)."""
    if not text:
        return text
    text = _ID.sub(lambda m: scenario_name(m.group(0)) or m.group(0), text)

    def full(m: re.Match) -> str:
        fam, tier = OLD[m.group(1)], OLD_TIER[m.group(2)]
        if tier == "Adaptive":
            return f"{FAMILY[fam]} Adaptive"
        key = {"Novice": "novato", "Intermediate": "intermediario", "Advanced": "avancado"}[tier]
        return KVK[fam][key]

    text = _OLD_FULL.sub(full, text)
    return _OLD.sub(lambda m: FAMILY[OLD[m.group(1)]], text)
