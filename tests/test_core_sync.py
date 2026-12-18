"""Some modules are copies of contentcoding, kept in step by its tools/sync.py."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_core_copies_are_not_edited_by_hand() -> None:
    record = json.loads((ROOT / "core-sync.json").read_text(encoding="utf-8"))
    for name, want in record["files"].items():
        text = (ROOT / name).read_text(encoding="utf-8")  # newlines read as \n
        have = hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert have == want, f"{name} was edited here: change contentcoding and run its tools/sync.py"
