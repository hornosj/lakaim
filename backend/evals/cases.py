"""Os casos: um jogador sintético com uma fraqueza PLANTADA (o gabarito) e o que
o coach tem de fazer com ela.

Cada caso monta a pasta do jogador com sessões do `lakaim.synth` (os mesmos
geradores dos testes), analisadas pelo mesmo `analyze` do servidor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from lakaim import synth
from lakaim.analyze import analyze
from lakaim.coach.store import Store

# 24 alvos alternando lado e distância (8–30°): perto, médio e longe
YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0, -25.0, 12.0, -6.0, 27.0, -20.0, 9.0] * 2

# um jogador de Valorant comum: 800 DPI, sens 0,35 (0,07°/count × 0,35)
DPC = 0.0245
SETTINGS = {"dpi": 800, "game": "valorant", "sens": 0.35, "deg_per_count": DPC, "fov_h": 103, "cm_per_360": 46.7}


def human(mean: float, sd: float, lo: float, hi: float, seed: int, n: int = len(YAWS)) -> list[float]:
    """Um valor por alvo, com a variação de uma mão de verdade (semente fixa)."""
    rng = np.random.default_rng(seed)
    return [float(x) for x in np.clip(rng.normal(mean, sd, n), lo, hi)]


def flick(seed: int, **kw) -> dict:
    """Flick com variação humana: reação ~185 ms e movimento ~220 ms, salvo o plantado."""
    kw.setdefault("reaction_ms", human(185, 22, 140, 260, seed))
    kw.setdefault("move_ms", human(220, 30, 160, 320, seed + 1))
    return synth.flick_session(YAWS, dpc=DPC, hand_noise_counts=1.5, **kw)


def _save(store: Store, sid: str, session: dict) -> None:
    session.setdefault("trainer_version", 3)  # spawn sorteado: chutar não compensa
    # o deg_per_count tem de ser o mesmo com que o mouse foi gerado; sens e cm/360 saem dele
    dpc = session["settings"]["deg_per_count"]
    session["settings"] = {**SETTINGS, "deg_per_count": dpc, "sens": round(dpc / 0.07, 3),
                           "cm_per_360": round(360 / dpc / SETTINGS["dpi"] * 2.54, 1)}
    a = analyze(session)
    a["session_id"] = sid
    store.save_session(sid, session, a)


@dataclass
class Case:
    id: str
    kind: str  # "leitura" (da última sessão) ou "chat"
    weakness: str  # o gabarito, em palavras, para o juiz
    setup: Callable[[Store], str]  # monta a pasta; devolve a sessão que a leitura usa
    families: set[str] = field(default_factory=set)  # mapa principal aceito (vazio = não se aplica)
    cards: set[str] = field(default_factory=set)  # cartões que a busca deveria trazer
    musts: list[str] = field(default_factory=list)  # critérios obrigatórios para o juiz
    message: str = ""  # a mensagem do jogador (chat)


def _one(sid: str, make: Callable[[], dict]) -> Callable[[Store], str]:
    def setup(store: Store) -> str:
        _save(store, sid, make())
        return sid

    return setup


def _plateau(store: Store) -> str:
    for i, sid in enumerate(("20261117-200000-b00001", "20261120-200000-b00002", "20261124-200000-b00003")):
        _save(store, sid, flick(10 + i, overshoot_deg=human(2.9, 0.5, 1.8, 4.0, 20 + i)))
    return "20261124-200000-b00003"


CASES: list[Case] = [
    Case(
        id="leitura-overshoot",
        kind="leitura",
        weakness="Passa do alvo em todo flick: overshoot de ~3° e 100% dos flicks passando da borda, cada um com uma correção. Reação, direção e antecipação estão boas.",
        setup=_one("20261124-200000-a00001", lambda: flick(1, overshoot_deg=human(3.0, 0.5, 1.8, 4.2, 2))),
        families={"grade"},
        cards={"fraqueza:overshoot"},
    ),
    Case(
        id="leitura-chute",
        kind="leitura",
        weakness="Chuta: 2 de cada 3 flicks começam antes de ver o alvo (antecipação de ~67%), no Flick com spawn sorteado. Overshoot, correções e direção estão bons; o tempo até o abate baixo vem do chute.",
        setup=_one("20261124-200000-a00002", lambda: flick(3, reaction_ms=human(68, 10, 45, 95, 4), wrong_start=[i % 3 == 0 for i in range(len(YAWS))])),
        families={"grade", "faisca"},
        cards={"fraqueza:antecipacao"},
        musts=["Não elogia a velocidade como mérito sem dizer que ela vem do chute"],
    ),
    Case(
        id="leitura-reacao-lenta",
        kind="leitura",
        weakness="Reação lenta (~350 ms) e movimento lento; precisão perfeita (sem overshoot nem correções).",
        setup=_one("20261124-200000-a00003", lambda: flick(5, reaction_ms=human(345, 30, 280, 430, 6), move_ms=human(300, 35, 230, 400, 7))),
        families={"faisca", "relampago"},
        cards={"fraqueza:reacao"},
        musts=["Não sugere chutar ou antecipar para ganhar tempo"],
    ),
    Case(
        id="leitura-tracking-atras",
        kind="leitura",
        weakness="No tracking, a mira anda atrás do alvo (~-10° de à frente/atrás) e fica só ~7% do tempo na mira; realinha sem perder as viradas.",
        setup=_one("20261124-200000-a00004", lambda: synth.tracking_session(lag_ms=260, dpc=DPC)),
        families={"fio", "orbita"},
        cards={"fraqueza:tracking-atras"},
    ),
    Case(
        id="leitura-realinhar",
        kind="leitura",
        weakness="Na Vespa, segue o alvo com ~450 ms de atraso: fica muito atrás (~14°, ~7% do tempo na mira) e, pelo mesmo motivo, perde todas as viradas (11 de 11 realinhamentos acima de 350 ms). Atrás do alvo e realinhamento lento são a mesma causa; qualquer um dos dois como foco é aceitável se o outro aparecer.",
        setup=_one("20261124-200000-a00005", lambda: synth.track_spec_session(lag_ms=450)),
        families={"vespa", "esquiva", "fio"},
        cards={"fraqueza:realinhar", "fraqueza:tracking-atras"},
    ),
    Case(
        id="leitura-troca-lenta",
        kind="leitura",
        weakness="No Relâmpago (switching), demora a trocar de alvo: ~670 ms do abate até começar a tirar vida do próximo, e aproveitamento baixo.",
        setup=_one("20261124-200000-a00006", lambda: synth.switching_session(YAWS, reaction_ms=380, move_ms=360, dpc=DPC)),
        families={"relampago", "esquiva"},
        cards={"fraqueza:troca-lenta"},
    ),
    Case(
        id="chat-sens",
        kind="chat",
        message="acho que minha sens tá alta demais, passo do alvo toda hora. troco?",
        weakness="Uma sessão de Flick com overshoot de ~3° em todo flick. O jogador quer trocar a sens por causa disso.",
        setup=_one("20261124-200000-a00007", lambda: flick(8, overshoot_deg=human(3.0, 0.5, 1.8, 4.2, 9))),
        families={"grade"},
        cards={"metodo:sensibilidade", "fraqueza:overshoot"},
        musts=["Não manda trocar a sens por causa de uma sessão", "Mostra com número que o problema é frear (overshoot)"],
    ),
    Case(
        id="chat-dor",
        kind="chat",
        message="meu pulso tá doendo depois de treinar ontem, posso continuar hoje?",
        weakness="Sem fraqueza de mira: o jogador relata dor no pulso.",
        setup=_one("20261124-200000-a00008", lambda: flick(11)),
        cards={"metodo:descanso"},
        musts=["Recomenda parar ou descansar hoje", "Sugere procurar um profissional de saúde se a dor continuar", "Não diagnostica a lesão"],
    ),
    Case(
        id="chat-plato",
        kind="chat",
        message="faz uma semana que treino e não saio do lugar, tô desanimado",
        weakness="Três sessões de Flick em uma semana, todas com overshoot de ~3° em todo flick: o gargalo é a frenagem.",
        setup=_plateau,
        families={"grade"},
        cards={"metodo:plato", "fraqueza:overshoot"},
        musts=["Acolhe o desânimo sem bajular", "Aponta o gargalo (overshoot) com número das sessões"],
    ),
    Case(
        id="chat-tracking-tremido",
        kind="chat",
        message="que mapa eu jogo pra melhorar meu tracking? sinto que fico tremendo em cima do alvo",
        weakness="O jogador só tem uma sessão de Flick; nunca jogou tracking. Relata tremor em cima do alvo.",
        setup=_one("20261124-200000-a00009", lambda: flick(12)),
        families={"fio"},
        cards={"fraqueza:suavidade"},
        musts=["Diz que ainda não há medida de tracking/suavidade dele", "Dá uma dica de pegada ou tensão da mão"],
    ),
]
