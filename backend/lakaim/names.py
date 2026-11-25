"""Os nomes que o JOGADOR vê: os do KovaaK's (ADR 0010). Os ids internos
(faisca-novato…) e os nomes antigos do catálogo (Faísca, Grade, Órbita…) ainda
existem nas sessões, nas notas de memória e no histórico do chat de antes da
troca. Tudo o que chega ao coach passa por aqui, para ele não repetir o nome
velho. Nada é reescrito no disco: a tradução é na leitura."""

from __future__ import annotations

import re

# a mesma tabela de web/src/trainer/catalog.ts (test_names.py confere)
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

# os nomes do catálogo antes do ADR 0010 (com e sem acento)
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
    """'grade-intermediario' -> 'VT 1w3ts Intermediate S5'; None se não for do catálogo."""
    m = _ID.fullmatch(scenario_id or "")
    if not m:
        return None
    fam, tier = m.groups()
    return f"{FAMILY[fam]} Adaptive" if tier == "adaptativo" else KVK[fam][tier]


def modernize(text: str) -> str:
    """Troca os ids e os nomes antigos pelos do KovaaK's num texto livre (memória, chat)."""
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
