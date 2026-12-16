import importlib
import sys

import pytest

import image_archives as ia


def test_former_name_still_works_with_a_warning():
    for name in [m for m in sys.modules if m == "archive_image" or m.startswith("archive_image.")]:
        del sys.modules[name]
    with pytest.warns(FutureWarning, match="renamed image_archives"):
        old = importlib.import_module("archive_image")
    assert old.reliability is ia.reliability and old.__version__ == ia.__version__
    from archive_image.coding import krippendorff_alpha

    assert krippendorff_alpha is ia.krippendorff_alpha
    assert old.apis is ia.apis
