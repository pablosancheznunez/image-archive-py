# Copied from contentcoding by its tools/sync.py: edit it there, not here.
"""Match the columns of someone's own spreadsheet to the columns a package needs.

People bring Excel files whose columns are named in their own way: *Fecha*,
*Texto del tuit*, *Autor/a*. :func:`guess_columns` proposes which column
plays each role, from the names and from the values; the studio shows the
guesses for the person to confirm, and :func:`apply_columns` renames them.
:func:`template` gives an empty spreadsheet with the expected columns.
"""

from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

__all__ = ["Role", "apply_columns", "guess_columns", "template"]


@dataclass(frozen=True)
class Role:
    """A column a package needs: its name, the words that usually name it, and what its values look like."""

    name: str
    synonyms: tuple[str, ...]
    kind: str = "text"  # text, date, number, url, list
    required: bool = False
    description: tuple[str, str] = ("", "")  # Spanish, English


def _plain(text: object) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _kind_score(values: pd.Series, kind: str) -> float:
    v = values.dropna().astype(str).head(50)
    if v.empty:
        return 0.0
    if kind == "date":
        parsed = pd.to_datetime(v, errors="coerce", format="mixed")
        return float(parsed.notna().mean())
    if kind == "number":
        return float(pd.to_numeric(v.str.replace(",", ".", regex=False), errors="coerce").notna().mean())
    if kind == "url":
        return float(v.str.match(r"https?://").mean())
    if kind == "list":
        return float(v.str.contains(r"[;|]").mean())
    return float((v.str.len() > 20).mean()) * 0.5


def guess_columns(frame: pd.DataFrame, roles: Sequence[Role]) -> dict[str, str | None]:
    """Return, for each role, the column of ``frame`` that most likely plays it (or ``None``).

    A column named exactly as a synonym wins; then one whose name contains a
    synonym; values that look right (dates, numbers, links) break ties. Each
    column is given to one role at most.
    """
    taken: set[str] = set()
    out: dict[str, str | None] = {}
    plain = {c: _plain(c) for c in frame.columns}
    for role in roles:
        words = [_plain(s) for s in (role.name, *role.synonyms)]
        best, best_score = None, 0.0
        for column, name in plain.items():
            if column in taken:
                continue
            score = 0.0
            if name in words:
                score = 3.0
            elif any(w and (w in name.split() or (len(w) > 3 and w in name)) for w in words):
                score = 2.0
            if score or role.kind in ("date", "url"):
                score += _kind_score(frame[column], role.kind)
            if score > best_score:
                best, best_score = column, score
        if best is not None and best_score >= 1.0:
            out[role.name] = str(best)
            taken.add(best)
        else:
            out[role.name] = None
    return out


def apply_columns(frame: pd.DataFrame, mapping: Mapping[str, str | None]) -> pd.DataFrame:
    """Return ``frame`` with the chosen columns renamed to their roles (the other columns are kept)."""
    rename = {column: role for role, column in mapping.items() if column and column != role}
    clashes = [role for column, role in rename.items() if role in frame.columns and role not in rename]
    out = frame.drop(columns=clashes)
    return out.rename(columns=rename)


def template(roles: Sequence[Role], lang: str = "en") -> bytes:
    """Return an Excel workbook with the expected columns and a sheet that explains each."""
    i = 0 if lang == "es" else 1
    data = pd.DataFrame({r.name: pd.Series(dtype=str) for r in roles})
    guide = pd.DataFrame(
        {
            ("columna" if i == 0 else "column"): [r.name for r in roles],
            ("obligatoria" if i == 0 else "required"): [
                ("sí" if i == 0 else "yes") if r.required else "" for r in roles
            ],
            ("qué poner" if i == 0 else "what to enter"): [r.description[i] for r in roles],
        }
    )
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        data.to_excel(xl, sheet_name="datos" if i == 0 else "data", index=False)
        guide.to_excel(xl, sheet_name="guía" if i == 0 else "guide", index=False)
    return out.getvalue()
