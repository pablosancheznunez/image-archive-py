"""image-archives is now image-archive.

This package only keeps old code working. It installs ``image-archive`` and
makes ``import image_archives`` (and its submodules, such as
``image_archives.http``) give the same objects as ``import image_archive``.
Replace, in your code and requirements::

    pip install image-archive
    import image_archive as ia
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import warnings
from types import ModuleType
from typing import Any

import image_archive as _new
from image_archive import *  # noqa: F403

__version__ = _new.__version__
__all__ = list(getattr(_new, "__all__", []))

warnings.warn(
    "image-archives is now image-archive: run `pip install image-archive` and "
    "`import image_archive`. The old name keeps working for now but gets no updates.",
    FutureWarning,
    stacklevel=2,
)


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serve ``image_archives.<x>`` as ``image_archive.<x>``."""

    def find_spec(self, fullname: str, path: Any, target: Any = None) -> Any:
        if not fullname.startswith("image_archives."):
            return None
        return importlib.util.spec_from_loader(fullname, self)

    def create_module(self, spec: Any) -> ModuleType:
        return importlib.import_module("image_archive" + spec.name[len("image_archives") :])

    def exec_module(self, module: ModuleType) -> None:
        pass


sys.meta_path.insert(0, _Alias())


def __getattr__(name: str) -> Any:
    return getattr(_new, name)
