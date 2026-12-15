import json
import re

import numpy as np
import pandas as pd
import pytest

import archive_image as aimg
from archive_image import people

pytest.importorskip("cv2")


def test_photo_people_haar_runs_in_parallel(example):
    aimg.configure(workers=4)
    try:
        p = aimg.photo_people(example, method="haar")
    finally:
        aimg.configure(workers=1)
    assert len(p) == len(example)
    assert set(p["people_shot_scale"]) <= {"no_faces", "long", "medium", "close_up"}
    assert (p.loc[p["people_faces"] == 0, "people_face_area_pct"] == 0).all()
    with pytest.raises(ValueError):
        aimg.photo_people(example, method="eyes")


def test_photo_people_measures_from_faces(example, monkeypatch):
    class Fake:
        def setInputSize(self, size):  # noqa: N802 - OpenCV's name
            self.size = size

        def detect(self, img):
            h, w = img.shape[:2]
            # two faces: one a quarter of the height, one small
            return 1, np.array(
                [[0.1 * w, 0.1 * h, 0.25 * h, 0.25 * h, 0.9], [0.7 * w, 0.5 * h, 0.05 * h, 0.05 * h, 0.9]]
            )

    monkeypatch.setattr(people, "_detector", lambda method: Fake())
    p = aimg.photo_people(example.head(2))
    r = p.iloc[0]
    assert r["people_faces"] == 2 and r["people_shot_scale"] == "close_up"
    assert r["people_largest_face"] == pytest.approx(0.25, abs=0.01) and r["people_spacing"] > 0


def test_yunet_model_is_checked(tmp_path, monkeypatch):
    import requests

    class R:
        status_code = 200
        content = b"not a model"

    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    with pytest.warns(UserWarning, match="Downloading"), pytest.raises(aimg.ArchiveError, match="checksum"):
        people._yunet_model()


def test_explore_writes_a_map(tmp_path, example):
    f = aimg.features(example)
    out = aimg.explore(example, tmp_path / "map.html", measures=f, colour_by="process", title="Early <b>")
    page = out.read_text(encoding="utf-8")
    data = json.loads(re.search(r"const D=(\{.*?\});\n", page, re.S).group(1).replace("<\\/", "</"))
    assert len(data["points"]) == len(example) and "Early &lt;b&gt;" in page
    assert all(-0.03 <= p["x"] <= 1.03 and p["img"].startswith("data:image/jpeg") for p in data["points"])
    assert "Daguerreotype" in data["colours"]  # readable process names
    by_date = aimg.explore(example, tmp_path / "d.html", colour_by="decade")
    assert by_date.exists()

    class Emb:
        ids = tuple(example["photo_id"])
        vectors = np.random.default_rng(0).normal(size=(len(example), 8))
        model = "test"

    aimg.explore(example.assign(reuse="restricted"), tmp_path / "e.html", measures=Emb())
    assert '"img": null' in (tmp_path / "e.html").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="colour"):
        aimg.explore(example, tmp_path / "x.html", colour_by="nothing")
    with pytest.raises(ValueError, match="measures"):
        aimg.explore(example, tmp_path / "x.html", measures=pd.DataFrame({"photo_id": ["none"], "a": [1.0]}))
