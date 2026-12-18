"""The hosted studio: its entry point runs, and its look matches the package's."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def test_config_matches_the_theme() -> None:
    tomllib = pytest.importorskip("tomllib")
    from image_archive.studio.theme import STREAMLIT_FLAGS

    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text("utf-8"))
    flags = {}
    for flag in STREAMLIT_FLAGS:
        key, value = flag.removeprefix("--").split("=", 1)
        section, name = key.split(".", 1)
        flags[(section, name)] = value
    assert flags == {(s, n): str(v).lower() if isinstance(v, bool) else str(v)
                     for s, table in config.items() for n, v in table.items()}  # fmt: skip


def test_entry_point_opens_the_studio() -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=300).run()
    assert not at.exception, at.exception
    assert at.header
