"""image-archive studio, driven as a person would (no network: the example)."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("altair")
from streamlit.testing.v1 import AppTest

APP = Path(__file__).parents[1] / "src" / "image_archive" / "app.py"


def start() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=300)
    at.run()
    return at


def test_opens_on_gather() -> None:
    at = start()
    assert not at.exception
    assert at.header[0].value == "Gather images"


def test_example_through_every_step() -> None:
    at = start()
    at.button[0].click().run()  # load the example
    assert not at.exception, at.exception
    assert "20" in at.sidebar.success[0].value
    for step in (1, 2, 3):
        at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[step]).run()
        assert not at.exception, (step, at.exception)
    code = at.code[0].value
    assert "table = ia.example()" in code and "ia.openness(table)" in code and "ia.text(table)" in code
    labels = [b.label for b in at.get("download_button")]
    assert {"Excel", "CSV"} <= set(labels)
    namespace: dict = {}
    exec(code, namespace)  # the recorded code runs on its own
    assert len(namespace["table"]) == 20


def test_measure_images() -> None:
    at = start()
    at.button[0].click().run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[2]).run()
    measure = next(b for b in at.button if b.label == "Measure the images")
    measure.click().run()
    assert not at.exception, at.exception
    assert any("Quality control" in m.value for m in at.markdown)


def test_spanish() -> None:
    at = start()
    at.sidebar.selectbox[0].set_value("Español").run()
    assert at.header[0].value == "Reunir imágenes"


def test_ready_question_and_methods() -> None:
    at = start()
    at.button[0].click().run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[2]).run()
    at.selectbox(key="recipe").set_value("What can be reused?").run()
    next(b for b in at.button if b.label == "Answer").click().run()
    assert not at.exception, at.exception
    assert any("Done" in s.value for s in at.success)
    assert "recipe_pack" in [b.key for b in at.get("download_button")]
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[3]).run()
    assert not at.exception, at.exception
    assert 'ia.diversity(table, "reuse", by="source")' in at.code[0].value
    assert any("##### Methods" in m.value for m in at.markdown)


def test_paper_draft() -> None:
    at = start()
    at.button[0].click().run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[2]).run()
    at.selectbox(key="recipe").set_value("What can be reused?").run()
    next(b for b in at.button if b.label == "Answer").click().run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[3]).run()
    next(b for b in at.button if b.label == "Write the draft").click().run()
    assert not at.exception, at.exception
    labels = [b.label for b in at.get("download_button")]
    assert "Draft (Word)" in labels and "Figures (PNG and SVG)" in labels


def test_sample_code_and_plate() -> None:
    at = start()
    at.button[0].click().run()  # load the example
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[2]).run()
    assert not at.exception, at.exception
    at.number_input(key="sample_n").set_value(4).run()
    assert any("stratified random sample of 4" in i.value for i in at.info)
    for coder in ("ana", "ben"):
        at.text_input(key="image_coder").set_value(coder).run()
        for _ in range(4):
            for r in [r for r in at.radio if r.key and r.key.startswith("image:")]:
                r.set_value(r.options[0])
            at.button(key="image_next").click().run()
            assert not at.exception, at.exception
    assert any("Krippendorff" in c.value for c in at.caption)
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[3]).run()
    ids = at.multiselect(key="plate_ids").options[:2]
    at.multiselect(key="plate_ids").set_value([o.split("(")[-1].rstrip(")") for o in ids]).run()
    at.button(key="plate_go").click().run()
    assert not at.exception, at.exception
    assert "Plate (PNG, 300 dpi)" in [b.label for b in at.get("download_button")]
    assert "ia.stratified_sample(" in at.code[0].value and "ia.plate(" in at.code[0].value


def test_reference_data_can_be_updated(monkeypatch, tmp_path) -> None:
    import pandas as pd

    import image_archive as pkg

    monkeypatch.setenv("IMAGE_ARCHIVE_DATA", str(tmp_path))
    answers = iter([["updated"], ["not updated: timeout"], ["not updated: its columns differ"]])
    monkeypatch.setattr(pkg, "update_catalogs", lambda: pd.DataFrame({"status": next(answers)}))
    at = start()
    expected = [("success", "Tables updated"), ("warning", "still in use"), ("warning", "newer version")]
    for kind, text in expected:
        at.button(key="reference_update").click().run()
        assert not at.exception, at.exception
        assert any(text in m.value for m in getattr(at.sidebar, kind))


def test_methods_name_the_updated_tables(monkeypatch) -> None:
    import pandas as pd

    import image_archive as pkg

    row = {"catalog": "x.csv", "source": "updated", "retrieved": "2026-12-22T09:00:00", "sha256": "ab" * 32}
    monkeypatch.setattr(pkg, "catalog_info", lambda: pd.DataFrame([row]))
    at = start()
    at.button[0].click().run()  # load the example
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[-1]).run()
    assert not at.exception, at.exception
    assert any("x.csv (2026-12-22, SHA-256 abababababab)" in m.value for m in at.markdown)


@pytest.mark.parametrize("n", [0, 1])
def test_one_image_or_none(n) -> None:
    import image_archive as ia

    at = AppTest.from_file(str(APP), default_timeout=300)
    at.session_state["table"] = ia.example().head(n)
    at.run()
    for step in (1, 2, 3):
        at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[step]).run()
        assert not at.exception, (step, at.exception)
