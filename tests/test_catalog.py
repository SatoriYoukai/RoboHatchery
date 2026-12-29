"""Bad submissions, dependency drift and the checked-in examples."""

import json

import pytest

from catalog.__main__ import main
from catalog.registry import load, resolve, validate


def card():
    return {
        "id": "fetch-pick", "kind": "task", "title": "Example", "summary": "Test fixture",
        "version": "1.0", "license": "MIT", "maker": "Test", "status": "upstream",
        "source": "https://example.org/task", "license_url": "https://example.org/LICENSE",
        "tags": [], "compatibility": ["test"], "requires": [], "commands": [], "artifacts": [],
    }


@pytest.mark.parametrize(("field", "value"), [
    ("id", "../load"), ("id", "Upper"), ("kind", "archive"), ("license", "unknown"),
    ("license_url", "javascript:alert(1)"), ("source", "http://example.com/test"),
    ("source", "https://example.com/../test"), ("source", 'https://example.com/"onerror=1'),
    ("source", "https://github.com@evil.test/path"), ("summary", "hidden\u202evalue"),
    ("maker", "two\nlines"), ("version", ""), ("compatibility", []), ("tags", ["cpu", "cpu"]),
    ("pins", {"fake": "2"}), ("requires", ["missing-pin"]), ("status", "tested"),
    ("evidence", "/etc/passwd"), ("artifacts", ["data"]), ("commands", ["echo run"]),
    ("script", "arbitrary"), ("interface", {"action": "unknown"}),
    ("preview", "docs/media/../page.png"), ("video", "https://example.com/movie.mp4"),
    ("preview", "docs/media/file.svg"), ("video", "docs/media/file.jpg"),
    ("title_zh", ""), ("summary_zh", "a\nb"),
])
def test_bad_cards(field, value):
    with pytest.raises(ValueError):
        validate({**card(), field: value})


@pytest.mark.parametrize("command", [
    "python -m robotfoundry ; whoami", "python -c pass", "python -m examples.x $(whoami)",
    "python -m robotfoundry > config", "python -m catalog check\nrun",
])
def test_commands_are_plain_examples(command):
    with pytest.raises(ValueError):
        validate({**card(), "status": "bundled", "commands": [command]})


def submit(root, content):
    resources = root / "catalog/resources"
    resources.mkdir(parents=True, exist_ok=True)
    path = resources / "fetch-pick.json"
    path.write_text(content, encoding="utf-8")
    return path


def test_bad_json_or_filename(tmp_path):
    path = submit(tmp_path, '{"id":"a","id":"b"}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        load(tmp_path)
    path.write_text(json.dumps({**card(), "id": "fetch"}))
    with pytest.raises(ValueError, match="filename"):
        load(tmp_path)
    path.write_text(json.dumps({**card(), "evidence": "catalog/../outside.json"}))
    with pytest.raises(ValueError, match="unsafe path"):
        load(tmp_path)


def test_broken_references(tmp_path):
    row = {**card(), "requires": ["other"], "pins": {"other": "1"}}
    path = submit(tmp_path, json.dumps(row))
    with pytest.raises(ValueError, match="unknown resource"):
        load(tmp_path)
    other = path.with_name("other.json")
    base = {**card(), "id": "other", "version": "2"}
    other.write_text(json.dumps(base))
    with pytest.raises(ValueError, match="needs other@1"):
        load(tmp_path)
    other.write_text(json.dumps({**base, "version": "1", "requires": ["fetch-pick"],
                                 "pins": {"fetch-pick": row["version"]}}))
    with pytest.raises(ValueError, match="cycle"):
        load(tmp_path)


def test_profile_and_action_order_mismatch():
    data = load()
    with pytest.raises(ValueError, match="profile"):
        resolve(data, ["gantry-ab", "g1"])
    data["gantry-ab"]["interface"]["action"] = "[y, x, z, half_gap] absolute world setpoints in m"
    with pytest.raises(ValueError, match="interface mismatch in action"):
        resolve(data, ["gantry-l2"])


def test_index_optional_for_submissions(tmp_path):
    submit(tmp_path, json.dumps(card()))
    (tmp_path / "docs").mkdir()
    assert main(["check"], tmp_path) == 0
    assert main(["check", "--index"], tmp_path) == 1
    assert main(["build"], tmp_path) == 0
    assert main(["check", "--index"], tmp_path) == 0
    submit(tmp_path, json.dumps({**card(), "title": "Updated"}))
    assert main(["check", "--index"], tmp_path) == 1


def test_optional_local_media(tmp_path):
    row = {**card(), "preview": "docs/media/item.png", "video": "docs/media/item.mp4",
           "title_zh": "抓放", "summary_zh": "在仿真中放置物体。"}
    submit(tmp_path, json.dumps(row))
    folder = tmp_path / "docs/media"
    folder.mkdir(parents=True)
    (folder / "item.png").touch()
    assert main(["check"], tmp_path) == 1
    (folder / "item.mp4").touch()
    assert load(tmp_path)[row["id"]] == row


def test_cli(tmp_path, capsys):
    assert main(["list", "--with", "gantry", "--kind", "weights", "--json"]) == 0
    names = {x["id"] for x in json.loads(capsys.readouterr().out)}
    assert "gantry-ab" in names and "g1-policy" not in names
    assert main(["plan", "gantry-l2", "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["order"].index("gantry-a") < plan["order"].index("place-demos")
    assert main(["fetch", "gantry-l2", "--out", str(tmp_path)]) == 0
    assert {"A.npz", "B.npz", "AB.npz", "pick.npz", "place.npz", "rollout-500.npz"} <= {
        path.name for path in tmp_path.iterdir()
    }
    assert main(["fetch", "g1-policy", "--out", str(tmp_path)]) == 1
    assert main(["show", "no-such-id"]) == 1
    assert main(["plan", "gantry-ab", "g1-policy"]) == 1
    assert main(["show", "g1-bridge"]) == 0
