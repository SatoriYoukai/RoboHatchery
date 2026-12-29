"""Check the coaching protocol independently of simulator performance."""

import pytest

from robotfoundry import coach


@pytest.fixture
def runs(monkeypatch, tmp_path):
    def fake_cli(folder, level, span, command, flag, name):
        seed, count = span
        report = dict(seed=seed, count=count, successes=count, failures={})
        report["episodes"] = [{"success": True}] * count
        if command == "train":
            if name == "B":
                assert (folder / "A.npz").read_bytes() == b"A"
            for candidate in coach.CANDIDATES[name]:
                (folder / f"{candidate}.npz").write_bytes(candidate.encode())
            report.update(training_rows=count, rows_by_phase={"0": count})
        else:
            assert span == coach.DEV
        coach._write(folder / f"{command}-{name}.json", report)

    monkeypatch.setattr(coach, "_run", fake_cli)
    return tmp_path / "session"


def test_extend_and_freeze(runs, tmp_path):
    first = coach.step(runs, skill="A", level=1, count=24, note="Learn pick")
    with pytest.raises(ValueError, match="complete policy"):
        coach.freeze(runs, number=1, policy="A", note="Cannot ship a partial skill")
    with pytest.raises(ValueError, match="same level"):
        coach.step(runs, skill="B", level=2, count=1, parent=1, note="Cross-level")
    second = coach.step(runs, skill="B", level=1, count=24, parent=1, note="Add placement")
    assert first["train"]["seed"] + first["train"]["count"] <= second["train"]["seed"]
    assert second["train"]["seed"] + second["train"]["count"] <= second["dev"]["AB"]["seed"]
    chosen = coach.freeze(runs, number=2, policy="AB", note="Select composed policy")
    assert (runs / "frozen" / "AB.npz").read_bytes() == b"AB"
    with pytest.raises(ValueError, match="frozen"):
        coach.step(runs, skill="AB", level=1, count=2, note="Late update")
    recipe = runs / "frozen" / "recipe.json"
    assert coach.replay(tmp_path / "replay", recipe) == chosen
    changed = coach._read(recipe)
    changed["rounds"][1]["dev"]["AB"]["successes"] -= 1
    edited = tmp_path / "edited.json"
    coach._write(edited, changed)
    with pytest.raises(ValueError, match="Different metrics"):
        coach.replay(tmp_path / "mismatch", edited)
    assert not (tmp_path / "mismatch" / "frozen").exists()


def test_direct_and_invalid_rounds(runs):
    for count in (0, 49, 1000):
        with pytest.raises(ValueError):
            coach.step(runs, skill="AB", level=1, count=count, note="Over budget")
    result = coach.step(runs, skill="AB", level=1, count=48, note="Direct baseline")
    assert set(result["dev"]) == {"mean", "joint"}
    with pytest.raises(ValueError, match="Parent"):
        coach.step(runs, skill="B", level=1, count=2, parent=1, note="Invalid branch")
    with pytest.raises(ValueError, match="complete policy"):
        coach.freeze(runs, number=1, policy="AB", note="Wrong policy name")

def test_failed_training_keeps_evidence(monkeypatch, runs):
    def failed(folder, level, span, *command):
        coach._write(folder / "train-A.json", {
            "seed": 100, "count": 1, "successes": 0, "failures": {"miss": 1},
            "training_rows": 0, "rows_by_phase": {}, "episodes": [{"success": False}],
        })
        raise SystemExit(2)

    monkeypatch.setattr(coach, "_run", failed)
    result = coach.step(runs, skill="A", level=1, count=1, note="Attempt pick")
    assert not result["dev"]
    assert result["train"]["failed_seeds"] == [100]
    with pytest.raises(ValueError, match="produced an A"):
        coach.step(runs, skill="B", level=1, count=2, parent=1, note="Missing A")
