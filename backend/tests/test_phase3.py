import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.cooldown import AlertCandidate, AlertCooldown
from app.stairs import StairsDetector

def test_missing_stairs_weights_degrade():
    d = StairsDetector(Path("models/does-not-exist.pt"))
    assert not d.loaded
    assert d.detect(None) == []

def test_stairs_priority_beats_person_close():
    c = AlertCooldown()
    cands = [AlertCandidate("obstacle", "person", "close", "Person close"),
             AlertCandidate("stairs", "stairs", "ahead", "Stairs ahead")]
    assert c.evaluate(cands, now=10.0) is None
    winner = c.evaluate(cands, now=10.5)
    assert winner is not None and winner.source == "stairs"
