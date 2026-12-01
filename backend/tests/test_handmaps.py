"""Maps for my hand: findings → defects → the maps that punish them, fitting the failing body part."""

from lakaim import body, handmaps


def _read(**over):
    read = {
        "cm_per_360": 40.0,
        "parts": {"by_part": {"arm": {"moves": 10, "share": 0.5, "past": 0.8, "short": 0.0, "fixed": 0.8, "clean": 0.2},
                              "wrist": {"moves": 10, "share": 0.5, "past": 0.1, "short": 0.0, "fixed": 0.1, "clean": 0.9}},
                  "main": "arm", "weakest": "arm"},
        "flicks": {"moves": 20, "past": 0.45, "short": 0.0, "two_plus_fixes": 0.0, "habit": "past"},
        "reaction": {"median_ms": 210, "n": 20, "band": "normal"},
        "tension": {"level": "none", "signs": [], "loose_click": None},
        "clicks": None,
        "tracking": None,
    }
    read.update(over)
    return read


def test_findings_point_to_the_defects():
    fs = handmaps.findings(_read())
    ids = [f["finding"] for f in fs]
    assert "arm_past" in ids  # the weak part goes past: a part-specific finding, not a generic one
    arm = next(f for f in fs if f["finding"] == "arm_past")
    assert arm["defects"]["overflick"] == 1.0 and "arm_noise" in arm["defects"]

    fs = handmaps.findings(_read(tracking={"pattern": "behind", "turn_ms": 420},
                                 clicks={"clicks": 20, "hesitating": 0.5},
                                 tension={"level": "some", "signs": [{"sign": "shaky_landing", "rate": 0.4}],
                                          "loose_click": None}))
    defects = {d for f in fs for d in f["defects"]}
    assert {"no_predict", "slow_correction", "over_confirm", "tension_stop"} <= defects


def test_match_gaps_point_to_defects_too():
    gaps = [{"technique": "shot_timing", "name": "Shot timing", "gap": 0.9, "confidence": "high"},
            {"technique": "vertical", "name": "Vertical control", "gap": 0.2, "confidence": "high"},  # too small
            {"technique": "braking", "name": "Braking", "gap": 0.8, "confidence": "low"}]  # too unsure
    fs = handmaps.findings({}, gaps)
    assert [f["finding"] for f in fs] == ["gap_shot_timing"]
    assert fs[0]["defects"] == {"shoot_through": 1.0}


def test_rank_prefers_maps_that_train_the_technique_on_the_failing_part(monkeypatch):
    # going past the target → the map must train braking; the player's big (arm) moves fail
    prof = lambda **w: {t: 0 for t in ("braking", "micro", "strafe_follow", "arm_control")} | w  # noqa: E731
    maps = [
        {"id": "m:arm-braking", "name": "arm-braking", "subcategory": "a", "playlists": [],
         "techniques": prof(braking=3), "technique_top3": ["braking"]},
        {"id": "m:finger-braking", "name": "finger-braking", "subcategory": "b", "playlists": [],
         "techniques": prof(braking=3), "technique_top3": ["braking"]},
        {"id": "m:arm-tracking", "name": "arm-tracking", "subcategory": "c", "playlists": [],
         "techniques": prof(strafe_follow=3), "technique_top3": ["strafe_follow"]},
        {"id": "m:broken", "name": "broken", "subcategory": "d", "playlists": [],
         "techniques": prof(braking=3), "technique_top3": ["braking"]},
    ]
    table = {"m:broken": {"costs": {"overflick": -90}, "playable": False},
             "m:arm-braking": {"costs": {"overflick": -20}, "playable": True}}
    sizes = {"m:arm-braking": {"need": "flick", "median_deg": 70, "p90_deg": 110},
             "m:finger-braking": {"need": "flick", "median_deg": 5, "p90_deg": 8},
             "m:arm-tracking": {"need": "sweep", "median_deg": 70, "p90_deg": 110},
             "m:broken": {"need": "flick", "median_deg": 70, "p90_deg": 110}}
    monkeypatch.setattr(handmaps, "punish_table", lambda: table)
    handmaps._defect_scale.cache_clear()
    monkeypatch.setattr(body, "_SIZES", sizes)
    got = handmaps.rank(handmaps.findings(_read()), 40.0, "arm", k=4, maps=maps)
    names = [m["name"] for m in got]
    assert names[0] == "arm-braking"  # trains the technique AND makes the arm work
    assert names.index("finger-braking") > names.index("arm-braking")
    assert "arm-tracking" not in names  # makes the arm work but does not train braking
    assert "broken" not in names  # the engine cannot run it well
    assert got[0]["trains"] == "braking" and got[0]["defect"] == "overflick"
    assert got[0]["at_player_sens"]["trains"] == "arm"
    handmaps._defect_scale.cache_clear()


def test_no_findings_no_maps():
    clean = _read(parts={"by_part": {}, "main": None, "weakest": None},
                  flicks={"moves": 20, "past": 0.05, "short": 0.0, "two_plus_fixes": 0.0, "habit": None})
    assert handmaps.findings(clean) == []
    assert handmaps.for_read(clean) is None
