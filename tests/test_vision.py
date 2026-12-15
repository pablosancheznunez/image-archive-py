import numpy as np
import pandas as pd
import pytest
from PIL import Image

import archive_image as aimg
from archive_image.vision import _words


def _images(tmp_path, n=2):
    paths = []
    for i in range(n):
        p = tmp_path / f"v{i}.png"
        Image.new("RGB", (80, 40), (60 * i, 100, 140)).save(p)
        paths.append(str(p))
    return paths


def test_ocr_words_are_ordered_and_filtered():
    data = {
        "text": ["", "PARIS", "1944", "x", "Liberation"],
        "conf": [-1, 91, 88, 20, 75],
        "block_num": [0, 1, 1, 1, 1],
        "par_num": [0, 1, 1, 1, 1],
        "line_num": [0, 2, 2, 2, 1],
    }
    out = _words(data, 60)
    assert out == {"text": "Liberation\nPARIS 1944", "words": 3, "confidence": 84.7}
    assert _words({**data, "conf": [0] * 5}, 60)["text"] is None


def test_describe_with_custom_model(tmp_path):
    table = pd.DataFrame(
        {
            "photo_id": ["a", "b"],
            "image_local": _images(tmp_path),
            "title": ["Dock strike", ""],
            "reuse": "open",
        }
    )
    prompts = []

    def ask(image, prompt, schema):
        prompts.append(prompt)
        assert image[:3] == b"\xff\xd8\xff" and "people_count" in schema["required"]
        if len(prompts) == 2:
            return {"_status": "refused"}
        return {
            "description": "Men stand on a quay.",
            "objects": ["ship", "crane"],
            "setting": "outdoor harbour",
            "people_count": 12,
            "text_in_image": "",
        }

    out = aimg.describe(table, ask=ask)
    assert "title: Dock strike" in prompts[0] and "Archival record" not in prompts[1]
    assert "gender" in prompts[0]  # the instruction not to guess personal traits travels with every image
    first = out.iloc[0]
    assert (first["objects"], first["people_count"], first["status"], first["model"]) == (
        "ship; crane",
        12,
        "ok",
        "custom",
    )
    assert pd.isna(first["text_in_image"])
    assert out.iloc[1]["status"] == "refused" and pd.isna(out.iloc[1]["description"])


class _Emb:
    model = "fake"

    def __init__(self, ids, vectors):
        self.ids = ids
        self.vectors = np.asarray(vectors, dtype=np.float32)

    def text_encoder(self, texts):
        return np.array(
            [
                [1.0, 0.0, 0.0] if "street" in t else [0.0, 1.0, 0.0] if "crowd" in t else [0.0, 0.0, 1.0]
                for t in texts
            ]
        )


def test_tag_ranks_labels():
    emb = _Emb(["a", "b"], [[1, 0, 0], [0, 0.6, 0.8]])
    out = aimg.tag(None, ["a street", "a crowd", "a ship"], embeddings=emb, top=2)
    assert out[out["photo_id"] == "a"]["label"].tolist() == ["a street", "a crowd"]
    assert out[out["photo_id"] == "b"]["label"].tolist() == ["a ship", "a crowd"]
    assert out["rank"].tolist() == [1, 2, 1, 2]
    with pytest.raises(ValueError):
        aimg.tag(None, embeddings=type("E", (), {"text_encoder": None})())


def test_detect_objects_with_custom_detector(tmp_path):
    paths = _images(tmp_path)

    def detector(img):
        h, w = img.shape[:2]
        return [
            {"label": "person", "score": 0.9, "box": [0, 0, w / 2, h]},
            {"label": "car", "score": 0.3, "box": [0, 0, 1, 1]},
        ]

    out = aimg.detect_objects(paths, detector=detector, threshold=0.5)
    assert out["label"].tolist() == ["person", "person"]
    assert out.iloc[0][["x0", "y0", "x1", "y1"]].tolist() == [0, 0, 0.5, 1]
    assert out.attrs["counts"]["person"].tolist() == [1, 1]


def test_date_model_learns_and_validates():
    rng = np.random.default_rng(0)
    n = 200
    years = rng.integers(1900, 2000, n)
    signal = (years - 1950) / 50
    vectors = np.column_stack([signal, rng.normal(size=(n, 7)) * 0.3]) + rng.normal(0, 0.02, (n, 8))
    ids = [f"p{i}" for i in range(n)]
    table = pd.DataFrame(
        {"photo_id": ids, "date_start": [f"ca. {y}" if i % 10 else None for i, y in enumerate(years)]}
    )
    model = aimg.date_model(_Emb(ids, vectors), table)
    s = model.summary
    assert s["n"] == 180
    assert s["mae"] < 3 and s["mae"] < s["baseline_mae"] / 5
    assert s["within_10"] > 0.95
    assert set(model.validation.columns) == {"photo_id", "year", "year_estimate", "error"}
    pred = model.predict(_Emb(ids[:10:9], vectors[:10:9])).set_index("photo_id")["year_estimate"]
    assert abs(pred["p0"] - years[0]) < 6
    with pytest.raises(ValueError, match="dated images"):
        aimg.date_model(_Emb(ids[:5], vectors[:5]), table)


def test_circulation_groups_copies_across_archives():
    table = pd.DataFrame(
        {
            "photo_id": ["m1", "l1", "b1", "x1", "y1", "z1"],
            "institution": ["Met", "LoC", "BnF", "Met", "Met", "Rijksmuseum"],
            "source": ["met", "loc", "gallica", "met", "met", "rijks"],
            "date_start": [1936, "1935-06-01", None, 1950, 1951, 1990],
        }
    )
    pairs = pd.DataFrame({"photo_id_a": ["m1", "b1", "x1"], "photo_id_b": ["l1", "l1", "y1"]})
    out = aimg.circulation(table, pairs)
    top = out.iloc[0]
    assert (top["copies"], top["institutions"], top["sources"]) == (3, 3, 3)
    assert (top["first_year"], top["last_year"], top["first_institution"], top["span"]) == (
        1935,
        1936,
        "LoC",
        1,
    )
    assert sorted(top["photo_ids"].split("; ")) == ["b1", "l1", "m1"]
    assert out.iloc[1]["institutions"] == 1
    assert len(out) == 2 and "z1" not in set(out.attrs["members"]["photo_id"])
