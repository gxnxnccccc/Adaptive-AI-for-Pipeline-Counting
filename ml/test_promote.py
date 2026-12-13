"""Entry test rules without a real model: run from the repo root with  python -m pytest ml -q"""

import json
import sys

import numpy as np
import pytest

import promote


@pytest.fixture
def slot(tmp_path, monkeypatch):
    """models/ holds "old" (4 pipes off per photo); the new model's error is set by the test."""
    models = tmp_path / "models"
    models.mkdir()
    (models / "best.pt").write_bytes(b"old")
    (models / "best.json").write_text('{"name": "old", "conf": 0.45, "imgsz": 1280}')
    new = tmp_path / "new.pt"
    new.write_bytes(b"new")
    monkeypatch.setattr(promote, "MODELS", models)

    def run(new_boxes, *extra):
        boxes = {models / "best.pt": 14, new: new_boxes}
        monkeypatch.setattr(promote, "load_split", lambda w, *_: ([10], [np.full(boxes[w], 0.5)], ["a.jpg"]))
        monkeypatch.setattr(sys, "argv", ["promote.py", str(new), str(tmp_path), "--name", "new", *extra])
        return promote.main()

    return models, run


def test_better_model_goes_in_and_the_old_pair_is_kept(slot):
    models, run = slot
    assert run(11) == 0
    assert (models / "best.pt").read_bytes() == b"new"
    assert json.loads((models / "best.json").read_text()) == {"name": "new", "conf": 0.1, "imgsz": 1280}
    old = sorted((models / "old").iterdir())
    assert [p.suffix for p in old] == [".json", ".pt"] and old[1].read_bytes() == b"old"
    assert json.loads(old[0].read_text())["conf"] == 0.45


@pytest.mark.parametrize("boxes, extra, code", [(14, (), 1), (30, (), 1), (11, ("--dry-run",), 0)])
def test_nothing_changes_when_not_better_or_dry_run(slot, boxes, extra, code):
    models, run = slot
    # 14 boxes = exactly as far off as the old model: a tie keeps the old one
    assert run(boxes, *extra) == code
    assert (models / "best.pt").read_bytes() == b"old" and not (models / "old").exists()


def test_stops_when_the_current_model_has_no_settings_file(slot):
    models, run = slot
    (models / "best.json").unlink()
    with pytest.raises(SystemExit):
        run(11)
    assert (models / "best.pt").read_bytes() == b"old"
