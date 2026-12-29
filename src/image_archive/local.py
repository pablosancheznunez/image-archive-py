"""Local images: folders, embedded metadata (EXIF, IPTC, XMP) and downloads."""

from __future__ import annotations

import csv
import hashlib
import os
import re
import threading
import warnings
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pandas as pd
from PIL import ExifTags, Image

from . import http
from ._util import is_missing, progress, str1, strs, to_json, utc_now
from .images import REUSABLE, ImageAccessWarning, ImagesLike, image_inputs
from .table import COLUMNS, conform, new_table

__all__ = ["download", "embedded_metadata", "read_folder"]

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")


def _rational(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _gps(gps: Mapping[str, Any]) -> tuple[float | None, float | None]:
    def deg(value: Any, ref: Any) -> float | None:
        try:
            d, m, s = (float(x) for x in value)
        except (TypeError, ValueError, ZeroDivisionError):
            return None
        out = d + m / 60 + s / 3600
        return -out if str(ref).upper() in ("S", "W") else out

    return deg(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef")), deg(
        gps.get("GPSLongitude"), gps.get("GPSLongitudeRef")
    )


def read_exif(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Read the EXIF tags of an image file into a flat dictionary of named tags."""
    out: dict[str, Any] = {}
    with Image.open(path) as im:
        exif = im.getexif()
        for k, v in exif.items():
            out[ExifTags.TAGS.get(k, str(k))] = v
        try:
            for k, v in exif.get_ifd(0x8769).items():
                out[ExifTags.TAGS.get(k, str(k))] = v
            gps = {ExifTags.GPSTAGS.get(k, str(k)): v for k, v in exif.get_ifd(0x8825).items()}
        except (KeyError, AttributeError):  # pragma: no cover - very old Pillow
            gps = {}
    lat, lon = _gps(gps)
    if lat is not None:
        out["GPSLatitude"], out["GPSLongitude"] = lat, lon
    for k, v in list(out.items()):
        if isinstance(v, bytes):
            out[k] = v.decode("utf-8", "replace").strip("\x00 ")
    return out


def read_folder(
    folder: str | os.PathLike[str],
    *,
    metadata: str | os.PathLike[str] | None = None,
    exif: bool = True,
    recursive: bool = True,
) -> pd.DataFrame:
    """Read the images of a folder into an image table.

    Parameters
    ----------
    folder
        Folder with JPEG, PNG, TIFF or WebP images.
    metadata
        Optional CSV file with a ``file`` column (relative path or file name)
        and any columns of the schema, such as ``title``, ``photographer``,
        ``date_text`` or ``rights_text``; its values take precedence over the
        embedded ones.
    exif
        Read EXIF metadata (camera, lens, exposure, date, GPS).
    recursive
        Include subfolders.

    """
    root = Path(folder)
    pattern = "**/*" if recursive else "*"
    files = sorted(p for p in root.glob(pattern) if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
    if not files:
        raise FileNotFoundError(f"No JPEG, PNG, TIFF or WebP images in {root}")
    meta: dict[str, dict[str, str]] = {}
    if metadata is not None:
        with open(metadata, newline="", encoding="utf-8-sig") as fh:
            for rec in csv.DictReader(fh):
                if rec.get("file"):
                    meta[rec["file"].replace("\\", "/")] = rec
    rows = []
    for f in files:
        rel = f.relative_to(root).as_posix()
        e: dict[str, Any] = {}
        if exif:
            try:
                e = read_exif(f)
            except Exception:  # unreadable EXIF must not stop the folder
                e = {}
        date = str1(e.get("DateTimeOriginal")) or str1(e.get("DateTime"))
        if date:
            date = re.sub(r"^(\d{4}):(\d{2}):(\d{2}).*", r"\1-\2-\3", date)
        fnum = _rational(e.get("FNumber"))
        expo = _rational(e.get("ExposureTime"))
        focal = _rational(e.get("FocalLength"))
        row: dict[str, Any] = {
            "source": "local",
            "source_id": rel,
            "title": f.stem,
            "image_local": f.resolve().as_posix(),
            "photographer": str1(e.get("Artist")),
            "date_text": date,
            "description": str1(e.get("ImageDescription")),
            "rights_text": str1(e.get("Copyright")),
            "camera": strs([e.get("Make"), e.get("Model")], sep=" "),
            "lens": str1(e.get("LensModel")),
            "exposure": (f"1/{round(1 / expo)}" if expo and expo < 1 else f"{expo:g}") if expo else None,
            "aperture": f"f/{fnum:g}" if fnum else None,
            "iso": str1(e.get("ISOSpeedRatings") or e.get("PhotographicSensitivity")),
            "focal_length": f"{focal:g} mm" if focal else None,
            "lat": e.get("GPSLatitude"),
            "lon": e.get("GPSLongitude"),
            "institution": "Local collection",
            "access_mode": "local",
            "retrieved_at": utc_now(),
            "metadata_rights": "As declared",
            "source_record": to_json(
                {"file": rel, **{k: v for k, v in e.items() if isinstance(v, (str, int, float))}}
            ),
        }
        m = meta.get(rel) or meta.get(f.name)
        if m:
            for k, v in m.items():
                if k in COLUMNS and not is_missing(v):
                    row[k] = v
        rows.append(row)
    return new_table(rows)


# Embedded IPTC and XMP --------------------------------------------------------------

_IPTC = {
    5: "iptc_title",
    25: "iptc_keywords",
    55: "iptc_date",
    80: "iptc_creator",
    85: "iptc_creator_title",
    90: "iptc_city",
    92: "iptc_sublocation",
    95: "iptc_province",
    101: "iptc_country",
    105: "iptc_headline",
    110: "iptc_credit",
    115: "iptc_source",
    116: "iptc_copyright",
    120: "iptc_caption",
    122: "iptc_writer",
}
_XMP_SIG = b"http://ns.adobe.com/xap/1.0/\x00"


def _segments(b: bytes) -> list[tuple[int, bytes]]:
    out: list[tuple[int, bytes]] = []
    if len(b) < 4 or b[:2] != b"\xff\xd8":
        return out
    i, n = 2, len(b)
    while i + 3 < n and b[i] == 0xFF:
        marker = b[i + 1]
        if marker in (0xDA, 0xD9):
            break
        length = b[i + 2] * 256 + b[i + 3]
        if length < 2 or i + 2 + length > n:
            break
        out.append((marker, b[i + 4 : i + 2 + length]))
        i += 2 + length
    return out


def _text(raw: bytes) -> str:
    raw = raw.replace(b"\x00", b"")
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode("latin-1").strip()


def _iptc(b: bytes) -> dict[str, str]:
    vals: dict[str, list[str]] = {}
    for marker, d in _segments(b):
        if marker != 0xED or not d.startswith(b"Photoshop 3.0"):
            continue
        i = 14
        while i + 12 <= len(d) and d[i : i + 4] == b"8BIM":
            rid = d[i + 4] * 256 + d[i + 5]
            nlen = d[i + 6]
            j = i + 7 + nlen + (1 if (nlen + 1) % 2 == 1 else 0)
            size = int.from_bytes(d[j : j + 4], "big")
            payload = d[j + 4 : j + 4 + size]
            if rid == 0x0404:
                k = 0
                while k + 4 < len(payload) and payload[k] == 0x1C:
                    rec, ds = payload[k + 1], payload[k + 2]
                    ln = payload[k + 3] * 256 + payload[k + 4]
                    if ln > 32767 or k + 5 + ln > len(payload):
                        break
                    v = _text(payload[k + 5 : k + 5 + ln])
                    if rec == 2 and ds in _IPTC and v:
                        vals.setdefault(_IPTC[ds], []).append(v)
                    k += 5 + ln
            i = j + 4 + size + (size % 2)
    out = {k: "; ".join(dict.fromkeys(v)) for k, v in vals.items()}
    if "iptc_date" in out:
        out["iptc_date"] = re.sub(r"^(\d{4})(\d{2})(\d{2})$", r"\1-\2-\3", out["iptc_date"])
    return out


_XMP_FIELDS = {
    "xmp_title": "dc:title", "xmp_description": "dc:description", "xmp_creator": "dc:creator",
    "xmp_rights": "dc:rights", "xmp_subject": "dc:subject", "xmp_date": "photoshop:DateCreated",
    "xmp_city": "photoshop:City", "xmp_country": "photoshop:Country", "xmp_credit": "photoshop:Credit",
    "xmp_source": "photoshop:Source", "xmp_headline": "photoshop:Headline",
    "xmp_usage_terms": "xmpRights:UsageTerms", "xmp_web_statement": "xmpRights:WebStatement",
}  # fmt: skip
_XMP_NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "photoshop": "http://ns.adobe.com/photoshop/1.0/",
    "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
}


def _xmp(b: bytes) -> dict[str, str]:
    packet = next((d[len(_XMP_SIG) :] for m, d in _segments(b) if m == 0xE1 and d.startswith(_XMP_SIG)), None)
    if packet is None:
        return {}
    try:
        root = ET.fromstring(_text(packet))
    except ET.ParseError:
        return {}
    out: dict[str, str] = {}
    for key, qname in _XMP_FIELDS.items():
        prefix, local = qname.split(":")
        tag = f"{{{_XMP_NS[prefix]}}}{local}"
        values: list[str] = []
        for el in root.iter(tag):
            items = [
                li.text.strip() for li in el.iter() if li.tag.endswith("}li") and li.text and li.text.strip()
            ]
            if items:
                values.extend(items)
            elif el.text and el.text.strip():
                values.append(el.text.strip())
        if not values:
            for el in root.iter():
                if tag in el.attrib and el.attrib[tag].strip():
                    values.append(el.attrib[tag].strip())
                    break
        if values:
            out[key] = "; ".join(dict.fromkeys(values))
    return out


def embedded_metadata(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Read the IPTC and XMP metadata embedded in image files.

    Captions, makers, credits, dates, places and rights written by
    photographers and agencies travel inside JPEG files. For a table, the
    original images (``image_url``) are read, not resized derivatives, which
    usually lose embedded metadata.

    Returns
    -------
    pandas.DataFrame
        ``photo_id``, ``embedded`` (whether anything was found) and one column
        per field found (``iptc_*`` and ``xmp_*``).

    """
    if isinstance(x, pd.DataFrame):
        x = x.assign(iiif_service=None, image_thumbnail=None)
    rows = []
    for pid, src in image_inputs(x, legal_basis=legal_basis):
        try:
            b = http.get_bytes(src) if src.startswith(("http://", "https://")) else Path(src).read_bytes()
        except (OSError, http.ArchiveError):
            continue
        m = {**_iptc(b), **_xmp(b)}
        rows.append({"photo_id": pid, "embedded": bool(m), **m})
    if not rows:
        return pd.DataFrame({"photo_id": pd.Series(dtype="object"), "embedded": pd.Series(dtype="bool")})
    return pd.DataFrame(rows)


def fill_from_embedded(table: pd.DataFrame, meta: pd.DataFrame) -> pd.DataFrame:
    """Fill empty fields of an image table with embedded IPTC and XMP metadata."""
    mapping = {
        "title": ["iptc_title", "iptc_headline", "xmp_title", "xmp_headline"],
        "photographer": ["iptc_creator", "xmp_creator"],
        "caption": ["iptc_caption", "xmp_description"],
        "date_text": ["iptc_date", "xmp_date"],
        "keywords": ["iptc_keywords", "xmp_subject"],
        "credit_line": ["iptc_credit", "xmp_credit"],
        "rights_text": ["iptc_copyright", "xmp_rights", "xmp_usage_terms"],
        "agency": ["iptc_source", "xmp_source"],
    }
    out = conform(table)
    by_id = {r["photo_id"]: r for r in meta.to_dict("records")}
    for i, pid in enumerate(out["photo_id"]):
        r = by_id.get(pid)
        if r is None:
            continue
        for col, keys in mapping.items():
            if is_missing(out.at[i, col]):
                out.at[i, col] = next((r[k] for k in keys if k in r and not is_missing(r[k])), None)
        if is_missing(out.at[i, "place_text"]):
            parts = [
                r.get("iptc_sublocation"),
                r.get("iptc_city") or r.get("xmp_city"),
                r.get("iptc_country") or r.get("xmp_country"),
            ]
            out.at[i, "place_text"] = strs([p for p in parts if not is_missing(p)], sep=", ")
    return out


# Downloads ------------------------------------------------------------------------


def download(
    table: pd.DataFrame,
    folder: str | os.PathLike[str],
    *,
    size: str = "thumbnail",
    research_cache: bool = False,
    legal_basis: str | None = None,
    delay: float = 1.0,
) -> pd.DataFrame:
    """Download images whose rights allow it, and record what was downloaded.

    Open, attribution and non-commercial images are saved in ``folder``.
    Images that are not open are skipped unless ``research_cache=True`` and a
    ``legal_basis`` are given; they are then kept apart in
    ``folder/research-cache`` with a notice not to redistribute them. A
    ``manifest.csv`` records every file, its URL, rights, legal basis and
    attribution, and grows file by file.

    Images are downloaded ``workers`` at a time (see
    :func:`~image_archive.http.configure`), each archive at its own pace.
    Running the same call again resumes an interrupted download: files
    already in ``folder`` are kept and not requested again.

    Returns
    -------
    pandas.DataFrame
        The table, with ``image_local`` set for the downloaded images.

    """
    if research_cache and not legal_basis:
        raise ValueError("legal_basis is required to keep images that are not open.")
    if size not in ("thumbnail", "full"):
        raise ValueError("size must be 'thumbnail' or 'full'.")
    out = conform(table)
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    skipped = 0
    tasks: list[tuple[Any, str, Path, pd.Series, bool]] = []
    names: dict[str, str] = {}
    wanted: dict[Path, Any] = {}
    again: list[tuple[Any, Any]] = []
    for i, r in out.iterrows():
        first, second = (
            ("image_thumbnail", "image_url") if size == "thumbnail" else ("image_url", "image_thumbnail")
        )
        url = r[first] if not is_missing(r[first]) else r[second]
        if is_missing(url) or not is_missing(r["image_local"]):
            continue
        reusable = r["reuse"] in REUSABLE
        if not reusable and not research_cache:
            skipped += 1
            continue
        sub = root if reusable else root / "research-cache"
        sub.mkdir(parents=True, exist_ok=True)
        if not reusable and not (sub / "README.txt").exists():
            (sub / "README.txt").write_text(
                "Images in this folder are protected by copyright or have unknown rights.\n"
                "They were downloaded for research only, on the legal basis recorded in manifest.csv.\n"
                "Do not publish or redistribute them.\n",
                encoding="utf-8",
            )
        m = re.search(r"\.(jpe?g|png|tiff?)(\?.*)?$", str(url), re.IGNORECASE)
        ext = m.group(1).lower() if m else "jpg"
        pid = str(r["photo_id"])
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", pid)
        if not pid.isascii() or names.setdefault(name.lower(), pid) != pid:  # another record has this name
            name += "_" + hashlib.sha256(pid.encode("utf-8")).hexdigest()[:8]
        dest = sub / f"{name}.{ext}"
        if dest in wanted:  # the same record twice
            again.append((i, wanted[dest]))
            continue
        wanted[dest] = i
        if dest.exists():  # downloaded before (this is how an interrupted download resumes)
            out.at[i, "image_local"] = dest.resolve().as_posix()
            continue
        tasks.append((i, str(url), dest, r, reusable))

    mf = root / "manifest.csv"
    lock = threading.Lock()
    failed: list[str] = []

    def fetch(task: tuple[Any, str, Path, pd.Series, bool]) -> tuple[Any, Path | None]:
        i, url, dest, r, reusable = task
        res = http.get(url, delay=delay)
        if not res.ok:
            with lock:
                failed.append(str(r["photo_id"]))
            return i, None
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(res.body)
        part.replace(
            dest
        )  # a file appears only once complete, so an interruption leaves nothing half-written
        entry = {
            "photo_id": r["photo_id"],
            "file": dest.as_posix(),
            "url": url,
            "reuse": r["reuse"],
            "legal_basis": (r["rights_label"] or "reuse permitted") if reusable else legal_basis,
            "attribution": r["attribution_text"],
            "downloaded_at": utc_now(),
        }
        with lock:  # the manifest grows file by file, so it is complete even if the run stops
            pd.DataFrame([entry]).to_csv(mf, mode="a", header=not mf.exists(), index=False)
        return i, dest

    workers = min(http._settings.workers, max(1, len(tasks)))
    with ThreadPoolExecutor(workers) as pool:
        for i, done in progress(pool.map(fetch, tasks), total=len(tasks), desc="downloads"):
            if done is not None:
                out.at[i, "image_local"] = done.resolve().as_posix()
    for i, first in again:
        out.loc[i, "image_local"] = out.loc[first, "image_local"]
    if failed:
        warnings.warn(
            f"{len(failed)} image(s) could not be downloaded: {', '.join(failed[:5])}"
            + (" ..." if len(failed) > 5 else ""),
            ImageAccessWarning,
            stacklevel=2,
        )
    if skipped:
        warnings.warn(
            f"{skipped} image(s) not downloaded because their rights do not allow reuse. "
            "Use research_cache=True with a legal_basis to keep them for research only.",
            ImageAccessWarning,
            stacklevel=2,
        )
    return out
