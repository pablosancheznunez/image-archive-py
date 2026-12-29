"""Files and pages image-archive studio writes: the wall of prints, spreadsheets, projects and code.

These functions do not need Streamlit, so they can be tested and used on
their own.
"""

from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .._version import __version__
from ..columns import excel_ready
from ..table import conform
from .theme import REUSE_COLOURS

__all__ = [
    "PROJECT_VERSION",
    "flat",
    "load_project",
    "save_project",
    "script",
    "thumbnail",
    "to_excel",
    "wall_html",
    "zip_folder",
]

PROJECT_VERSION = 1


def _missing(value: Any) -> bool:
    return value is None or value is pd.NA or (isinstance(value, float) and bool(np.isnan(value)))


def _cell(value: Any) -> Any:
    if isinstance(value, list | tuple | set | np.ndarray):
        return "; ".join(str(v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, default=str)
    return value


def flat(table: pd.DataFrame | pd.Series) -> pd.DataFrame:
    """Return a copy with list and dict cells as text, as spreadsheets need."""
    df = table.to_frame() if isinstance(table, pd.Series) else table
    if not isinstance(df.index, pd.RangeIndex):
        df = df.reset_index(drop=all(n is None for n in df.index.names))
    out = df.copy()
    out.attrs = {}
    for col in out.columns:
        if out[col].dtype == object:
            out[col] = out[col].map(_cell)
    return out


def to_excel(sheets: Mapping[str, pd.DataFrame | pd.Series]) -> bytes:
    """Return an Excel workbook with one sheet per table (needs openpyxl)."""
    buffer = io.BytesIO()
    used: set[str] = set()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, table in sheets.items():
            sheet = re.sub(r"[\[\]:*?/\\]", " ", str(name))[:31] or "Sheet"
            base, n = sheet, 2
            while sheet.lower() in used:  # Excel does not tell capitals apart
                sheet = f"{base[:28]} {n}"
                n += 1
            used.add(sheet.lower())
            excel_ready(flat(table)).to_excel(writer, sheet_name=sheet, index=False)
    return buffer.getvalue()


def thumbnail(path: str | Path, side: int = 320) -> str | None:
    """Return a local image as a JPEG data URI no larger than ``side`` pixels, or None if unreadable."""
    from PIL import Image, ImageOps

    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((side, side))
            buffer = io.BytesIO()
            im.save(buffer, format="JPEG", quality=82)
    except (OSError, ValueError):
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _src(row: Mapping[str, Any]) -> str | None:
    local = row.get("image_local")
    if not _missing(local) and Path(str(local)).exists():
        return thumbnail(str(local))
    for col in ("image_thumbnail", "image_url"):
        value = row.get(col)
        if not _missing(value) and str(value).startswith(("http://", "https://")):
            return str(value)
    return None


def wall_html(table: pd.DataFrame, *, limit: int = 24, labels: Mapping[str, str] | None = None) -> str:
    """Return photographs as prints on a wall (HTML): each in a mount, with a museum label.

    The label gives the title, maker, date, institution and whether the image
    can be reused. ``labels`` names ``open``, ``restricted``, ``unknown``,
    ``untitled``, ``anonymous`` and ``no_image`` in the language of the page.
    """
    words = {
        "open": "open",
        "restricted": "restricted",
        "unknown": "rights unknown",
        "untitled": "Untitled",
        "anonymous": "Unknown maker",
        "no_image": "no image",
        **(labels or {}),
    }
    prints = []
    for row in table.head(limit).to_dict("records"):
        src = _src(row)
        title = row.get("title")
        title = words["untitled"] if _missing(title) else str(title)
        title = title if len(title) <= 110 else title[:107].rstrip() + "…"
        maker = row.get("photographer")
        maker = words["anonymous"] if _missing(maker) else str(maker)
        date = "" if _missing(row.get("date_text")) else f", {row['date_text']}"
        place = row.get("institution")
        place = row.get("source") if _missing(place) else place
        reuse = row.get("reuse")
        reuse = "unknown" if _missing(reuse) or reuse not in REUSE_COLOURS else str(reuse)
        image = (
            f'<img src="{escape(src, quote=True)}" alt="{escape(title, quote=True)}" loading="lazy">'
            if src
            else f'<span class="none">{escape(words["no_image"])}</span>'
        )
        url = row.get("url")
        heading = f'<span class="t">{escape(title)}</span>'
        if not _missing(url) and str(url).startswith(("http://", "https://")):
            heading = f'<a href="{escape(str(url), quote=True)}" target="_blank" rel="noopener">{heading}</a>'
        prints.append(
            '<figure class="ia-print">'
            f'<div class="ia-mount">{image}</div>'
            f'<figcaption class="ia-label">{heading}<br>{escape(maker)}{escape(date)}<br>'
            f'<span class="m">{escape("" if _missing(place) else str(place))}</span><br>'
            f'<span class="ia-reuse" style="--r:{REUSE_COLOURS[reuse]}">{escape(words[reuse])}</span>'
            "</figcaption></figure>"
        )
    return '<div class="ia-wall">' + "".join(prints) + "</div>"


def zip_folder(folder: str | Path) -> bytes:
    """Return the files of a folder, with their subfolders, as a zip."""
    root = Path(folder)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(root)))
    return buffer.getvalue()


def script(code: Iterable[str], *, title: str = "Analysis made with image-archive studio") -> str:
    """Return a Python script that repeats, step by step, what was done in the studio."""
    created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = [
        f"# {title}",
        f"# Written by image-archive {__version__} on {created}.",
        "# Run it with Python after: pip install image-archive",
        "",
        "import pandas as pd",
        "",
        "import image_archive as ia",
        "",
    ]
    return "\n".join(head + list(code)) + "\n"


def save_project(
    table: pd.DataFrame, code: Iterable[str], *, settings: Mapping[str, Any] | None = None
) -> bytes:
    """Return a project file (zip): the image table, the code that made it and the settings.

    The images themselves are not included: the table keeps their addresses
    and, for local images, their paths.
    """
    buffer = io.BytesIO()
    meta = {
        "project_version": PROJECT_VERSION,
        "image_archive_version": __version__,
        "saved": datetime.now(timezone.utc).isoformat(),
        "settings": dict(settings or {}),
    }
    code = list(code)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("images.json", flat(table).to_json(orient="records", force_ascii=False))
        zf.writestr("analysis.py", script(code))
        zf.writestr("code.json", json.dumps(code, ensure_ascii=False, indent=1))
        zf.writestr("project.json", json.dumps(meta, ensure_ascii=False, indent=1, default=str))
    return buffer.getvalue()


def load_project(data: bytes) -> tuple[pd.DataFrame, list[str], dict[str, Any]]:
    """Read a project file: the image table, the code and the project's metadata."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        meta = json.loads(zf.read("project.json"))
        if meta.get("project_version", 0) > PROJECT_VERSION:
            raise ValueError("The project was saved by a newer image-archive; update it to open the project.")
        table = conform(pd.read_json(io.BytesIO(zf.read("images.json")), orient="records", dtype=False))
        code = json.loads(zf.read("code.json"))
    return table, code, meta
