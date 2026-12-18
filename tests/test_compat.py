import importlib
import sys
from pathlib import Path

import pytest

COMPAT = Path(__file__).parents[1] / "compat" / "image-archives" / "src"


def test_former_name_still_imports_with_a_warning(monkeypatch):
    monkeypatch.syspath_prepend(str(COMPAT))
    for name in [m for m in sys.modules if m == "image_archives" or m.startswith("image_archives.")]:
        monkeypatch.delitem(sys.modules, name)
    import image_archive as new

    with pytest.warns(FutureWarning, match="now image-archive"):
        old = importlib.import_module("image_archives")
    assert old.configure is new.configure
    assert importlib.import_module("image_archives.http") is new.http
    assert old.__version__ == new.__version__
