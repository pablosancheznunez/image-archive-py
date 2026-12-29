"""image-archive leaves nothing on the computer unless a folder is given."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

import image_archive as ia
from image_archive import http


def _count(calls: list[str]) -> Callable[..., http.Response]:
    def answer(url: str, headers: object, timeout: float) -> http.Response:
        calls.append(url)
        return http.Response(url, 200, b"x" * 400)

    return answer


def test_answers_stay_in_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http._settings, "cache", None)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(http, "_memory", type(http._memory)())
    monkeypatch.setattr(http, "_MEMORY_LIMIT", 1000)
    calls: list[str] = []
    with http.use_transport(_count(calls)):
        assert not http.get("https://a.org/1", cache=True).cached
        assert http.get("https://a.org/1", cache=True).cached
        http.get("https://a.org/2", cache=True)
        http.get("https://a.org/1", cache=True)
        http.get("https://a.org/3", cache=True)  # over the limit: the one unused for longest leaves
        assert http.get("https://a.org/1", cache=True).cached
        assert not http.get("https://a.org/2", cache=True).cached
    assert http.cache_dir() is None and not list(tmp_path.iterdir())
    assert sum(map(len, http._memory.values())) <= 1000


def test_a_folder_keeps_them_between_sessions(tmp_path: Path) -> None:
    http.configure(cache=tmp_path / "kept")
    calls: list[str] = []
    with http.use_transport(_count(calls)):
        http.get("https://a.org/1", cache=True)
        assert http.get("https://a.org/1", cache=True).cached
    assert len(calls) == 1 and len(list((tmp_path / "kept" / "http").glob("*.bin"))) == 1


def test_large_files_go_when_python_closes(tmp_path: Path) -> None:
    code = (
        "from image_archive import http, bulkfiles\n"
        "f = bulkfiles._cache_dir() / 'big.csv'; f.parent.mkdir(parents=True); f.write_text('x')\n"
        "assert http.persistent_cache() == http.session_folder() and f.exists()\n"
    )
    env = {**os.environ, **dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(tmp_path))}
    env.pop("IMAGE_ARCHIVE_CACHE", None)
    subprocess.run([sys.executable, "-c", code], check=True, env=env)
    assert not list(tmp_path.iterdir())


def test_a_given_folder_keeps_large_files(tmp_path: Path) -> None:
    ia.configure(cache=tmp_path / "kept")
    assert http.persistent_cache() == tmp_path / "kept"
