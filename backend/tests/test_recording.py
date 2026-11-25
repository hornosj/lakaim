"""Gravação de Valorant → duelos: cada medida recupera o que foi plantado, e os
falsos inimigos (faixa larga, HUD fixo) ficam de fora."""

import pytest

from lakaim import recording
from lakaim.synth_recording import SynthDuel, write

DUELS = [
    SynthDuel(appear_ms=500, world_yaw=14.0, world_pitch=-1.0, reaction_ms=210),
    SynthDuel(appear_ms=2500, world_yaw=-6.0, world_pitch=0.5, reaction_ms=190),
    SynthDuel(appear_ms=4500, world_yaw=20.0, world_pitch=-2.0, reaction_ms=230),
    SynthDuel(appear_ms=6500, world_yaw=2.0, world_pitch=0.0, reaction_ms=200),
]


def report(tmp_path, duels=DUELS, **kw):
    return recording.extract(recording.load(write(tmp_path / "rec", duels, **kw)))


def test_finds_each_duel_and_drops_the_fakes(tmp_path):
    rep = report(tmp_path)
    assert len(rep.duels) == len(DUELS)
    assert rep.dropped_hud >= 1  # o ícone fixo do HUD
    # a faixa larga nem vira candidata (forma errada)
    assert all(d.body_height_deg > 1 for d in rep.duels)


def test_appear_times_and_flick_angles_are_recovered(tmp_path):
    rep = report(tmp_path)
    for d, s in zip(rep.duels, DUELS):
        assert d.t_appear_ms == pytest.approx(s.appear_ms, abs=10)
    # o primeiro: a câmera está em 0,0; a cabeça a ~14° à direita
    first = rep.duels[0]
    assert first.offset_yaw == pytest.approx(14.0, abs=0.3)
    assert first.flick_deg == pytest.approx(14.0, abs=1.2)


def test_reaction_is_recovered(tmp_path):
    rep = report(tmp_path)
    for d, s in zip(rep.duels, DUELS):
        assert d.reaction_ms == pytest.approx(s.reaction_ms, abs=25)
        assert not d.anticipated


def test_crosshair_placement_error_is_the_head_height(tmp_path):
    # inimigo no centro, 3° abaixo: a cabeça fica abaixo da mira (erro negativo)
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=8.0, world_pitch=-3.0, body_deg=4.0)], hud=False)
    head = -3.0 + 4.0 * (0.5 - 0.09)
    assert rep.duels[0].head_offset_pitch == pytest.approx(head, abs=0.3)


def test_shot_on_target_and_likely_kill(tmp_path):
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, visible_ms=550)], hud=False)
    d = rep.duels[0]
    assert d.first_shot_ms == pytest.approx(200 + 180 + 15, abs=10)
    assert d.first_shot_on_body is True
    assert d.likely_kill is True


def test_enemy_strafe_speed_is_measured_in_the_world(tmp_path):
    moving = [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, speed=18.0, reversal_ms=400, visible_ms=1500)]
    rep = report(tmp_path, moving, hud=False)
    d = rep.duels[0]
    # a câmera o segue, mas a velocidade dele no mundo continua sendo ~18°/s
    assert d.enemy_speed_deg_s == pytest.approx(18.0, rel=0.25)
    assert d.enemy_reversals >= 2


def test_enemy_side_switch_period_is_recovered(tmp_path):
    # troca de lado a cada 550 ms: o serrilhado de pixel e de count não pode virar troca
    moving = [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=2400)]
    d = report(tmp_path, moving, hud=False).duels[0]
    period = d.duration_ms / max(d.enemy_reversals, 1)
    assert period == pytest.approx(550, rel=0.25)


def test_big_flicks_do_not_invent_side_switches(tmp_path):
    # flicks grandes e overshoot: a mira gira rápido enquanto o inimigo está na tela
    ds = [
        SynthDuel(appear_ms=500 + 2200 * i, world_yaw=y, world_pitch=p, speed=14.0 * (-1) ** i, reversal_ms=550,
                  visible_ms=1400, reaction_ms=r, overshoot_deg=o)
        for i, (y, p, r, o) in enumerate([(14, -1, 230, 0), (-6, 0.5, 190, 1.5), (20, -2, 260, 0), (3, 0, 200, 2.0)])
    ]
    for d in report(tmp_path, ds).duels:
        # 1400 ms trocando a cada 550 ms: 2 trocas (aceita 1 a 3 pela borda da janela)
        assert 1 <= d.enemy_reversals <= 3, (d.t_appear_ms, d.enemy_reversals)


def test_following_a_strafing_enemy_is_not_overshoot(tmp_path):
    # acompanhar o inimigo que anda não é passar da cabeça: a referência é a cabeça AGORA
    moving = [SynthDuel(appear_ms=500, world_yaw=12.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=1400)]
    assert report(tmp_path, moving, hud=False).duels[0].overshoot_deg < 0.5
    over = [SynthDuel(appear_ms=500, world_yaw=12.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=1400,
                      overshoot_deg=2.0)]
    assert report(tmp_path / "b", over, hud=False).duels[0].overshoot_deg == pytest.approx(2.0, abs=0.6)


def test_overshoot_is_recovered(tmp_path):
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=16.0, world_pitch=0.0, overshoot_deg=2.0)], hud=False)
    assert rep.duels[0].overshoot_deg == pytest.approx(2.0, abs=0.5)


def test_summary(tmp_path):
    s = report(tmp_path).to_dict()["summary"]
    assert s["duels"] == len(DUELS)
    assert 180 <= s["reaction_ms"] <= 240
    # o lado é relativo à MIRA no instante do duelo: depois do 1º (14°), o 2º
    # (-6°) fica à esquerda, o 3º (20°) à direita e o 4º (2°) à esquerda
    assert s["side_right_rate"] == pytest.approx(0.5)


def test_report_is_json_serializable(tmp_path):
    import json

    json.dumps(report(tmp_path).to_dict())


# ------------------------------------------------- diagnóstico (25/11/2026)
# A primeira partida real deu 0 duelos sem dizer por quê: a captura de tela do
# gravador 0.2.0 parou aos 4,7 s de 303 s (ACCESS_LOST ao entrar na tela cheia
# exclusiva) e o mouse gravou sozinho. Estes testes reproduzem essa partida.

LONG = 40_000.0  # uma partida "longa": o diagnóstico de cobertura só vale a partir de 30 s


def codes(rep):
    return [p["code"] for p in rep.problems]


def test_a_healthy_recording_has_no_problems(tmp_path):
    assert report(tmp_path).problems == []


def test_screen_that_stopped_is_named_with_the_fix(tmp_path):
    rep = report(tmp_path, total_ms=LONG, screen_until_ms=4_700, app_version="0.2.0",
                 game_window_mode="fullscreen", enemy_color="yellow")
    assert codes(rep)[0] == "screen_stopped"
    msg = rep.problems[0]["message"]
    assert "parou aos 5 s de 40 s" in msg
    assert "0.3.0" in msg and "tela cheia exclusiva" in msg
    assert rep.quality["screen_coverage"] < 0.2


def test_new_recorder_with_gaps_points_to_borderless(tmp_path):
    rep = report(tmp_path, total_ms=LONG, screen_until_ms=4_700, app_version="0.3.0",
                 stats_extra={"reopens": 7, "last_error": "DuplicateOutput: E_ACCESSDENIED"})
    assert codes(rep)[0] == "screen_gaps"
    assert "E_ACCESSDENIED" in rep.problems[0]["message"] and "janela sem borda" in rep.problems[0]["message"]


def _hist(peak_deg: float) -> list[int]:
    h = [0] * 36
    h[int(peak_deg // 10)] = 5000
    h[0] = 50  # um pouco de vermelho do cenário
    return h


def test_no_color_seen_near_the_range_blames_the_calibration(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=False, enemy_color="yellow",
                 stats_extra={"hue_hist": _hist(44), "enemy_hue_range": [48, 66]})
    assert codes(rep) == ["no_color_seen"]
    msg = rep.problems[0]["message"]
    assert "Nenhum contorno amarelo" in msg and "45°" in msg and "calibração" in msg


def test_no_color_seen_far_from_the_range_asks_for_the_game_setting(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=False, enemy_color="yellow",
                 stats_extra={"hue_hist": _hist(125), "enemy_hue_range": [48, 66]})
    msg = rep.problems[0]["message"]
    assert "noutra cor" in msg and "Acessibilidade" in msg


def test_only_wide_boxes_are_not_people(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=True)
    assert rep.boxes > 0 and rep.candidates == 0 and rep.dropped_shape == rep.boxes
    assert codes(rep) == ["no_person_shape"]


def test_few_duels_says_how_many_are_needed(tmp_path):
    rep = report(tmp_path, DUELS[:2])
    assert codes(rep) == ["few_duels"] and "pelo menos 4" in rep.problems[0]["message"]


def test_box_angles_use_the_screen_width_of_each_frame(tmp_path):
    # monitor de 2560 px; o screen_stats (como no gravador antigo) diz 1920
    rep = report(tmp_path, [DUELS[0]], hud=False, width=2560, stats_width=1920)
    assert rep.duels[0].offset_yaw == pytest.approx(14.0, abs=0.3)
