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
