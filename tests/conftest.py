from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any

import pytest

import archive_image as aimg
from archive_image import images

FIXTURES = Path(__file__).parent / "fixtures"
ORIGINAL_TRANSPORT = aimg.http._requests_transport


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clean_state(tmp_path, monkeypatch):
    """Keep every test independent: no shared image cache, a private disk cache, no network."""
    images.clear_cache()
    aimg.http.configure(cache=tmp_path / "cache")

    def no_network(url, headers, timeout):  # pragma: no cover - fails loudly if a test forgets a transport
        raise AssertionError(f"Unexpected network access to {url}")

    monkeypatch.setattr(aimg.http, "_requests_transport", no_network)
    with warnings.catch_warnings():
        warnings.simplefilter("default")
        yield
    images.clear_cache()


@pytest.fixture(scope="session")
def example():
    return aimg.example()


@pytest.fixture(scope="session")
def example_files(example):
    return list(example["image_local"])
