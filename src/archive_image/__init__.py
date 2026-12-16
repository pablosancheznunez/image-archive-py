"""Former name of :mod:`image_archives`, kept so that old code still runs.

``archive_image`` was renamed ``image_archives`` (on PyPI, ``archive-image``
became ``image-archives``). Importing it gives the same package, with a
warning; change ``import archive_image`` to ``import image_archives``.
"""

from __future__ import annotations

import importlib
import pkgutil
import sys
import warnings

import image_archives as _new
from image_archives import *  # noqa: F403
from image_archives import __all__, __version__  # noqa: F401

warnings.warn(
    "archive_image has been renamed image_archives; use `import image_archives as ia`. "
    "The old name will be removed in a future version.",
    FutureWarning,
    stacklevel=2,
)

for _info in pkgutil.iter_modules(_new.__path__):
    if _info.name == "__main__":
        continue
    _module = importlib.import_module(f"image_archives.{_info.name}")
    sys.modules[f"{__name__}.{_info.name}"] = _module
    globals()[_info.name] = _module
