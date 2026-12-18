"""The ``image-archives`` command, now ``image-archive``."""

import sys


def main() -> int:
    """Warn about the new name and run ``image-archive``."""
    from image_archive.cli import main as new_main

    print("image-archives is now image-archive: use the `image-archive` command.", file=sys.stderr)
    return int(new_main() or 0)
