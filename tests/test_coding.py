import json

import numpy as np
import pandas as pd
import pytest
from PIL import Image

import image_archive as ia
from image_archive.coding import krippendorff_alpha

NAN = np.nan
# Krippendorff (2011), "Computing Krippendorff's alpha-reliability": 4 coders x 12 units.
KRIPP = [
    [1, 2, 3, 3, 2, 1, 4, 1, 2, NAN, NAN, NAN],
    [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, NAN, 3],
    [NAN, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, NAN],
    [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, NAN],
]

BOOK = {
    "people": {
        "question": "Are people visible?",
        "categories": {"yes": "At least one person.", "no": "Nobody."},
    },
    "scale": {"question": "Shot scale", "categories": ["close", "medium", "long"], "level": "ordinal"},
}


def test_alpha_matches_krippendorff_example():
    expected = {"nominal": 0.743, "ordinal": 0.815, "interval": 0.849, "ratio": 0.797}
    for level, value in expected.items():
        assert round(krippendorff_alpha(KRIPP, level), 3) == value
    assert krippendorff_alpha([[1, 1, 2], [1, 1, 2]]) == 1.0
    assert np.isnan(krippendorff_alpha([[1, NAN], [NAN, 2]]))


def test_codebook_roundtrip(tmp_path):
    book = ia.codebook(BOOK, title="Test", version="2")
    assert book.names == ["people", "scale"]
    assert book["people"].definitions["yes"] == "At least one person."
    assert "scale: Shot scale" in book.prompt()
    for ext in ("csv", "json"):
        back = ia.codebook(book.save(tmp_path / f"book.{ext}"))
        assert back.names == book.names
        assert back["scale"].categories == ["close", "medium", "long"]
        assert back["scale"].level == "ordinal"
        assert back["people"].definitions == book["people"].definitions
    with pytest.raises(ValueError):
        ia.codebook({"bad name": {"categories": ["a", "b"]}})
    with pytest.raises(ValueError):
        ia.codebook({"x": {"categories": ["only"]}})


def test_sheets_read_back_and_reliability(tmp_path):
    book = ia.codebook(BOOK)
    photos = pd.DataFrame(
        {"photo_id": [f"p{i}" for i in range(6)], "title": list("abcdef"), "url": "https://x"}
    )
    sheet = ia.coding_sheet(photos, book, tmp_path / "ana.csv")
    assert (tmp_path / "ana_codebook.csv").exists()
    a = pd.read_csv(sheet, dtype=str)
    assert set(a["photo_id"]) == set(photos["photo_id"])
    a = a.set_index("photo_id").loc[photos["photo_id"]].reset_index()
    a["people"] = ["yes", "yes", "no", "no", "yes", "no"]
    a["scale"] = ["close", "medium", "long", "long", "close", "medium"]
    a.to_csv(sheet, index=False)
    b = a.copy()
    b["people"] = ["yes", "yes", "no", "no", "no", "no"]
    b.to_csv(tmp_path / "luis.csv", index=False)
    codes = ia.read_codes([sheet, tmp_path / "luis.csv"], book=book)
    assert set(codes["coder"]) == {"ana", "luis"}
    assert len(codes) == 24
    rel = ia.reliability(codes, book=book, resamples=50).set_index("variable")
    assert rel.loc["scale", "alpha"] == 1.0
    assert rel.loc["scale", "level"] == "ordinal"
    assert rel.loc["people", "agreement"] == round(5 / 6, 3)
    assert rel.loc["people", "units"] == 6
    assert 0 < rel.loc["people", "kappa"] < 1
    assert rel.loc["people", "alpha_low"] <= rel.loc["people", "alpha"] <= rel.loc["people", "alpha_high"]
    b.loc[0, "people"] = "maybe"
    b.to_csv(tmp_path / "luis.csv", index=False)
    with pytest.raises(ValueError, match="maybe"):
        ia.read_codes(tmp_path / "luis.csv", book=book)


def test_label_studio_export_and_import(tmp_path):
    book = ia.codebook(BOOK)
    photos = pd.DataFrame(
        {
            "photo_id": ["p1", "p2"],
            "title": ["A & B", "C"],
            "image_url": ["https://i/1.jpg", "https://i/2.jpg"],
        }
    )
    root = ia.label_studio(photos, book, tmp_path / "ls")
    config = (root / "config.xml").read_text("utf-8")
    assert '<Choices name="people"' in config and 'hint="Nobody."' in config
    tasks = json.loads((root / "tasks.json").read_text("utf-8"))
    assert tasks[0]["data"] == {"photo_id": "p1", "image": "https://i/1.jpg", "title": "A & B"}
    export = [
        {
            "data": t["data"],
            "annotations": [
                {
                    "completed_by": {"email": "ana@x"},
                    "result": [{"from_name": "people", "value": {"choices": ["yes"]}}],
                }
            ],
        }
        for t in tasks
    ]
    (tmp_path / "export.json").write_text(json.dumps(export), "utf-8")
    codes = ia.read_codes(tmp_path / "export.json")
    assert codes.to_dict("records")[0] == {
        "photo_id": "p1",
        "coder": "ana@x",
        "variable": "people",
        "value": "yes",
    }


def test_compare_coders():
    rows = []
    truth = ["yes", "yes", "no", "no", "yes", "no"]
    model = ["yes", "no", "no", "no", "yes", "yes"]
    for i, (t, m) in enumerate(zip(truth, model, strict=True)):
        rows += [
            {"photo_id": i, "coder": "ana", "variable": "people", "value": t},
            {"photo_id": i, "coder": "luis", "variable": "people", "value": t},
            {"photo_id": i, "coder": "model", "variable": "people", "value": m},
        ]
    codes = pd.DataFrame(rows)
    out = ia.compare_coders(codes, "model", ["ana", "luis"]).iloc[0]
    assert out["units"] == 6
    assert out["accuracy"] == round(4 / 6, 3)
    assert out["kappa"] == round(1 / 3, 3)
    per = ia.compare_coders(codes, "model", "ana", per_category=True).set_index("category")
    assert per.loc["yes", "precision"] == round(2 / 3, 3)
    assert per.loc["yes", "recall"] == round(2 / 3, 3)
    assert per.loc["no", "support"] == 3


def _images(tmp_path, n=3):
    paths = []
    for i in range(n):
        p = tmp_path / f"img{i}.png"
        Image.new("RGB", (40, 30), (i * 80, 10, 10)).save(p)
        paths.append(str(p))
    return paths


def test_code_model_with_custom_asker(tmp_path):
    book = ia.codebook(BOOK, title="Press")
    seen = []

    def ask(image, prompt, schema):
        seen.append((image[:3], prompt, schema))
        if len(seen) == 2:
            return {"people": "perhaps", "scale": "long", "rationale": "r"}
        if len(seen) == 3:
            raise RuntimeError("down")
        return {"people": "yes", "scale": "close", "rationale": "A man in front."}

    out = ia.code_model(_images(tmp_path), book, ask=ask)
    assert seen[0][0] == b"\xff\xd8\xff"  # JPEG
    assert "Shot scale" in seen[0][1]
    schema = seen[0][2]
    assert schema["properties"]["scale"]["enum"] == ["close", "medium", "long"]
    assert schema["required"] == ["people", "scale", "rationale"]
    assert schema["additionalProperties"] is False
    assert len(out) == 6
    assert set(out["coder"]) == {"model:custom"}
    first = out.iloc[0]
    assert (first["value"], first["status"], first["codebook"]) == ("yes", "ok", "Press v1")
    second = out[out["photo_id"] == out["photo_id"].unique()[1]].set_index("variable")
    assert pd.isna(second.loc["people", "value"])
    assert second.loc["people", "status"].startswith("invalid value")
    assert second.loc["scale", "value"] == "long"
    third = out[out["photo_id"] == out["photo_id"].unique()[2]]
    assert third["status"].str.startswith("error: RuntimeError").all()


def test_code_model_passes_record_context(tmp_path):
    paths = _images(tmp_path, 1)
    table = pd.DataFrame(
        {
            "photo_id": ["p1"],
            "image_local": paths,
            "title": ["Strike in Madrid"],
            "caption": [None],
            "reuse": "open",
        }
    )
    prompts = []
    ia.code_model(
        table,
        ia.codebook(BOOK),
        ask=lambda img, prompt, schema: (
            prompts.append(prompt) or {"people": "no", "scale": "long", "rationale": ""}
        ),
    )
    assert prompts and "title: Strike in Madrid" in prompts[0] and "caption:" not in prompts[0]


class _FakeEmb:
    model = "fake"

    def __init__(self):
        self.ids = ["a", "b"]
        self.vectors = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)

    def text_encoder(self, texts):
        return np.array([[1.0, 0.0] if "person" in t else [0.0, 1.0] for t in texts], dtype=np.float32)


def test_code_clip_with_given_embeddings():
    book = ia.codebook(
        {"people": {"question": "People?", "categories": {"yes": "a person", "no": "an empty street"}}}
    )
    out = ia.code_clip(None, book, embeddings=_FakeEmb())
    assert out.set_index("photo_id")["value"].to_dict() == {"a": "yes", "b": "no"}
    assert set(out["coder"]) == {"clip:fake"}
    assert (out["score"] > 0.99).all()


def test_default_model_follows_configure_and_environment(monkeypatch):
    import image_archive as ia
    from image_archive import coding
    from image_archive.http import _settings

    monkeypatch.setattr(_settings, "model", None)
    monkeypatch.delenv("IMAGE_ARCHIVE_MODEL", raising=False)
    assert ia.default_model() == coding.DEFAULT_MODEL
    monkeypatch.setenv("IMAGE_ARCHIVE_MODEL", "openai:gpt-5")
    assert ia.default_model() == "openai:gpt-5"
    ia.configure(model="ollama:qwen2.5vl:7b")
    assert ia.default_model() == "ollama:qwen2.5vl:7b"
    assert coding._model_name(ia.default_model()) == "ollama:qwen2.5vl:7b"
    assert coding._model_name("anthropic:claude-opus-5-5") == "claude-opus-5-5"


def test_openai_asker_parses_answer(monkeypatch):
    import requests

    from image_archive.coding import openai_asker

    class Fake:
        status_code = 200

        def json(self):
            return {"model": "qwen", "choices": [{"message": {"content": 'Sure: {"scene": "street"}'}}]}

    sent = {}

    def post(url, json, headers, timeout):
        sent.update(url=url, body=json)
        return Fake()

    monkeypatch.setattr(requests, "post", post)
    ask = openai_asker("qwen", base_url="http://localhost:11434/v1", strict_schema=False)
    out = ask(b"jpeg", "Code it.", {"type": "object"})
    assert out == {"scene": "street", "_model": "qwen"}
    assert sent["url"].endswith("/chat/completions")
    assert "response_format" not in sent["body"]


def test_sheets_saved_by_excel(tmp_path):
    pytest.importorskip("openpyxl")
    book = ia.codebook({"frame": {"question": "Frame?", "categories": ["None", "risk"]}})
    pd.DataFrame({"photo_id": ["1", "2"], "coder": "ana", "frame": ["None", "risk"]}).to_excel(
        tmp_path / "a.xlsx", index=False
    )
    (tmp_path / "b.csv").write_bytes("photo_id;coder;frame\n1;José;risk\n".encode("cp1252"))
    codes = ia.read_codes([tmp_path / "a.xlsx", tmp_path / "b.csv"], book=book)
    assert codes["value"].tolist() == ["None", "risk", "risk"]
    assert codes["coder"].tolist() == ["ana", "ana", "José"]
