import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cooldown import AlertCandidate, AlertCooldown
from app.tts import PiperTTSWorker
from app.zones import assess_zone, phrase_for


def test_corner_bed_outside_corridor_is_quiet():
    # 640x480 frame -> central 50% corridor is [160, 480], width 320.
    # Bed in left corner [0, 120, 220, 470]: cx=110 (outside), overlap=60/320=18.75% (<25%).
    res = assess_zone([0, 120, 220, 470], 640, 480)
    assert not res.in_path
    assert res.zone == "quiet"


def test_large_object_blocking_over_25_percent_corridor_triggers():
    # Overlap [160, 260] = 100/320 = 31.25% (>=25%), height 300/480 = 62.5% -> close.
    res = assess_zone([20, 150, 260, 450], 640, 480)
    assert res.in_path
    assert res.zone == "close"
    assert res.direction == "left"
    assert phrase_for("chair", res.zone, res.direction) == "Chair close, slightly left"


def test_sub_lanes_and_distance_zones():
    # Frame 600x400 -> corridor [150, 450], thirds: [150,250], [250,350], [350,450].
    left = assess_zone([170, 100, 230, 240], 600, 400)  # h=140/400=0.35 -> ahead
    mid = assess_zone([270, 100, 330, 240], 600, 400)
    right = assess_zone([370, 100, 430, 340], 600, 400)  # h=240/400=0.60 -> close
    far = assess_zone([280, 100, 320, 180], 600, 400)  # h=80/400=0.20 -> quiet
    assert phrase_for("chair", left.zone, left.direction) == "Chair ahead, slightly left"
    assert phrase_for("person", mid.zone, mid.direction) == "Person ahead"
    assert phrase_for("chair", right.zone, right.direction) == "Chair close, slightly right"
    assert far.zone == "quiet" and far.in_path


def test_bottom_edge_proximity_marks_close():
    # h=200/480=0.417 (>=0.40) and y2=450/480=0.9375 (>=0.90) -> close.
    res = assess_zone([260, 250, 380, 450], 640, 480)
    assert res.zone == "close"


def test_flicker_filter_and_cooldowns():
    cd = AlertCooldown(close_cooldown_sec=2.5, ahead_cooldown_sec=5.0, global_gap_sec=1.0, confirm_ticks=2)
    chair_ahead = AlertCandidate("obstacle", "chair", "ahead", "Chair ahead")

    # 1st tick suppressed (flicker filter)
    assert cd.evaluate([chair_ahead], now=10.0) is None
    # 2nd consecutive tick fires
    assert cd.evaluate([chair_ahead], now=10.1) == chair_ahead
    # Suppressed inside 5.0 s ahead cooldown
    assert cd.evaluate([chair_ahead], now=12.0) is None
    assert cd.evaluate([chair_ahead], now=14.9) is None
    # Fires again after 5.0 s
    assert cd.evaluate([chair_ahead], now=15.2) == chair_ahead


def test_ahead_to_close_escalation_bypasses_cooldown_and_global_gap():
    cd = AlertCooldown(close_cooldown_sec=2.5, ahead_cooldown_sec=5.0, global_gap_sec=1.0, confirm_ticks=2)
    person_ahead = AlertCandidate("obstacle", "person", "ahead", "Person ahead")
    person_close = AlertCandidate("obstacle", "person", "close", "Person close")

    assert cd.evaluate([person_ahead], now=10.0) is None
    assert cd.evaluate([person_ahead], now=10.1) == person_ahead
    # Escalation 0.2s later bypasses BOTH 5.0s per-label cooldown and 1.0s global gap!
    assert cd.evaluate([person_close], now=10.3) == person_close
    # Close repeats suppressed inside 2.5s, allowed after 2.5s
    assert cd.evaluate([person_close], now=12.0) is None
    assert cd.evaluate([person_close], now=12.9) == person_close


def test_global_gap_and_priority():
    cd = AlertCooldown(close_cooldown_sec=2.5, ahead_cooldown_sec=5.0, global_gap_sec=1.0, confirm_ticks=2)
    chair_ahead = AlertCandidate("obstacle", "chair", "ahead", "Chair ahead")
    person_close = AlertCandidate("obstacle", "person", "close", "Person close")
    stairs_ahead = AlertCandidate("stairs", "stairs", "ahead", "Stairs ahead")

    assert cd.evaluate([chair_ahead, person_close], now=1.0) is None
    # Close beats ahead
    assert cd.evaluate([chair_ahead, person_close], now=1.1) == person_close
    # Chair ahead blocked by 1.0s global gap
    assert cd.evaluate([chair_ahead], now=1.5) is None
    # First stairs warning bypasses global gap and beats obstacles
    assert cd.evaluate([chair_ahead, stairs_ahead], now=1.6) is None  # tick 1 for stairs
    assert cd.evaluate([chair_ahead, stairs_ahead], now=1.7) == stairs_ahead
    # After global gap expires, chair ahead fires
    assert cd.evaluate([chair_ahead], now=2.8) == chair_ahead


def test_tts_missing_voice_fails_gracefully():
    missing = Path(__file__).parent / "does_not_exist.onnx"
    try:
        PiperTTSWorker(missing)
        raise AssertionError("Expected FileNotFoundError")
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS:", name)
    print("ALL PHASE 2 LOGIC TESTS PASSED!")
