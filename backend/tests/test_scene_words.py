"""What the player reads about a phase: plain words, no degrees (ADR 0020)."""

import re

from lakaim import composer, scenes
from lakaim.coach import tools


def test_scene_groups_in_plain_portuguese_and_english():
    plan = {"structures": [{"id": "w1", "type": "wall", "x": -3, "z": 15, "w": 4, "h": 3},
                           {"id": "w2", "type": "wall", "x": 3, "z": 15, "w": 4, "h": 3},
                           {"id": "c1", "type": "crate", "x": 0, "z": 12, "w": 1, "h": 1}],
            "groups": [{"model": "agent", "behavior": "wide_swing", "count": 2, "anchor": {"edge": "w1", "side": "right"}},
                       {"model": "head", "behavior": "still", "count": 1, "anchor": {"behind": "c1"}}]}
    lay = scenes.layout(plan, scenes.SceneCtx())
    assert not lay.problems
    en, pt = scenes._describe(lay)
    assert pt == "2 agentes fazem wide swing pela quina direita da parede 1; uma cabeça parada atrás da caixa"
    assert en == "2 agents wide-swing from the right edge of the wall 1; one head holds still behind the crate"


def test_block_texts_the_player_reads_have_no_degrees():
    deg = re.compile(r"\d\s*°|× (a sua|your) rea")
    for b in composer.BLOCKS:
        assert not deg.search(composer.WHAT_PT.get(b.id, "")), b.id
        assert not deg.search(composer.WHAT_EN.get(b.id, b.what)), b.id


def test_scene_moves_land_on_a_part_of_the_arm():
    # 40 cm/360 → 9°/cm: a group 30° away is a ~3.3 cm (wrist) move; two groups 60° apart are arm moves
    groups = [{"group": 1, "yaw_deg": [-32, -28], "pitch_deg": [0, 1]},
              {"group": 2, "yaw_deg": [28, 32], "pitch_deg": [0, 1]}]
    m = tools._scene_moves(groups, 9.0)
    assert [x["part"] for x in m["crosshair_to_group"]] == ["wrist", "wrist"]
    assert m["between_groups_part"] == ["arm"]
