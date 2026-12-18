import asyncio
import zipfile

import pytest

from image_archive.mcp_server import Assistant, build_server


def test_assistant_answers_a_question(tmp_path):
    a = Assistant()
    with pytest.raises(ValueError, match="No images loaded"):
        a.summary()
    assert "20 images loaded" in a.load_example()
    assert "rijksmuseum" in a.archives() and "reuse" in a.questions()
    text = a.answer_question("reuse")
    assert text.startswith("# What can be reused?") and "## Methods" in text and "20 photographs" in text
    pytest.importorskip("openpyxl")
    assert "answer.zip" in a.save_answer(str(tmp_path / "answer"))
    assert "references.bib" in zipfile.ZipFile(tmp_path / "answer.zip").namelist()
    space: dict = {}
    exec(a.script(), space)
    assert len(space["table"]) == 20


def test_server_lists_the_tools():
    pytest.importorskip("mcp")
    tools = asyncio.run(build_server().list_tools())
    assert {"load_example", "search_archive", "read_iiif", "answer", "script"} <= {t.name for t in tools}
