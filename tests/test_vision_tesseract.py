import os

import pytest

import image_archives as ia
from image_archives import vision


class FakeTesseract:
    class pytesseract:  # noqa: N801 - mirrors the module
        tesseract_cmd = "tesseract"

    @staticmethod
    def get_languages(config=""):
        return ["eng", "osd"]


def test_tesseract_is_found_and_languages_checked(tmp_path, monkeypatch):
    exe = tmp_path / "tesseract.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("TESSERACT_CMD", str(exe))
    vision._tesseract(FakeTesseract, "eng")
    assert FakeTesseract.pytesseract.tesseract_cmd == str(exe)
    with pytest.raises(ValueError, match="no data for spa"):
        vision._tesseract(FakeTesseract, "eng+spa")


def test_missing_tesseract_says_how_to_install(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setattr(vision, "_TESSERACT_PLACES", (os.path.join("nowhere", "tesseract"),))
    with pytest.raises(RuntimeError, match="winget install"):
        vision._tesseract(FakeTesseract, "eng")
    assert ia.ocr  # still importable without Tesseract
