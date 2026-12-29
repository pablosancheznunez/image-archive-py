"""IIIF: the International Image Interoperability Framework.

Thousands of libraries, archives and museums publish images and their
descriptions with IIIF. These functions read Presentation API manifests and
collections (versions 2 and 3) into the common schema, build Image API
addresses to request any region at any size, read annotations, and publish a
selection as a new manifest that points to the original images.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from . import http
from ._util import is_missing, num1, plain_text, str1, to_json, utc_now
from .table import combine, conform, new_table

__all__ = [
    "build_manifest",
    "iiif_image_url",
    "iiif_region",
    "parse_manifest",
    "read_annotations",
    "read_iiif",
]

_PREFER = ("en", "none", "es")


def iiif_value(x: Any, prefer: Sequence[str] = _PREFER) -> str | None:
    """Return the text of a IIIF value in the preferred language.

    A IIIF value can be a string, a list of strings, a language map
    ``{"en": ["..."]}`` (version 3) or a list of ``{"@value", "@language"}``
    (version 2).
    """
    if x is None:
        return None
    if isinstance(x, str):
        return plain_text(x)
    if isinstance(x, Mapping):
        if "@value" in x:
            return plain_text(x["@value"])
        if not x:
            return None
        key = next((k for k in prefer if k in x), next(iter(x)))
        v = x[key]
        return plain_text("\n".join(str(i) for i in (v if isinstance(v, list) else [v])))
    if isinstance(x, list):
        if x and all(isinstance(v, Mapping) and "@value" in v for v in x):
            langs = [str1(v.get("@language")) or "none" for v in x]
            want = next((k for k in [*prefer, *langs] if k in langs), langs[0])
            chosen = (str(v["@value"]) for v, lang in zip(x, langs, strict=True) if lang == want)
            return plain_text("\n".join(chosen))
        vals = [iiif_value(v, prefer) for v in x]
        present = list(dict.fromkeys(v for v in vals if v))
        return "\n".join(present) if present else None
    return str(x)


def _id(x: Any) -> str | None:
    if isinstance(x, Mapping):
        return str1(x.get("id") or x.get("@id"))
    if isinstance(x, str):
        return x
    return None


def _version(doc: Mapping[str, Any]) -> int:
    ctx = doc.get("@context", "")
    text = " ".join(ctx) if isinstance(ctx, list) else str(ctx)
    return 3 if "presentation/3" in text else 2


def _type(doc: Mapping[str, Any]) -> str | None:
    t = str1(doc.get("type") or doc.get("@type"))
    return t.removeprefix("sc:") if t else None


def _metadata(md: Any) -> list[tuple[str | None, str | None]]:
    if not isinstance(md, list):
        return []
    return [(iiif_value(m.get("label")), iiif_value(m.get("value"))) for m in md if isinstance(m, Mapping)]


def _pick(md: list[tuple[str | None, str | None]], pattern: str) -> str | None:
    rx = re.compile(pattern, re.IGNORECASE)
    for label, value in md:
        if label and rx.search(label) and not is_missing(value):
            return value
    return None


def _one(x: Any) -> Any:
    return x[0] if isinstance(x, list) and x else x


@dataclass
class _Canvas:
    id: str | None
    label: str | None
    width: float | None
    height: float | None
    metadata: list[tuple[str | None, str | None]]
    image: str | None
    service: str | None
    annotation_refs: list[str] = field(default_factory=list)


def _canvases(doc: Mapping[str, Any]) -> list[_Canvas]:
    v = _version(doc)
    if v == 3:
        canvases = doc.get("items") or []
    else:
        seqs = doc.get("sequences") or [{}]
        canvases = (seqs[0] or {}).get("canvases") or []
    out = []
    for cv in canvases:
        if not isinstance(cv, Mapping):
            continue
        if v == 3:
            try:
                ann = cv["items"][0]["items"][0]
            except (KeyError, IndexError, TypeError):
                ann = {}
            body = _one(ann.get("body")) or {}
            refs = [_id(a) for a in cv.get("annotations") or []]
        else:
            img = (cv.get("images") or [{}])[0] or {}
            body = img.get("resource") or {}
            refs = [_id(a) for a in cv.get("otherContent") or []]
        svc = _one(body.get("service")) if isinstance(body, Mapping) else None
        service = _id(svc) if svc else None
        if service:
            service = re.sub(r"/info\.json$", "", service)
        out.append(
            _Canvas(
                id=_id(cv),
                label=iiif_value(cv.get("label")),
                width=num1(cv.get("width")),
                height=num1(cv.get("height")),
                metadata=_metadata(cv.get("metadata")),
                image=_id(body) if isinstance(body, Mapping) else None,
                service=service,
                annotation_refs=[r for r in refs if r],
            )
        )
    return out


def iiif_image_url(
    service: str | None,
    region: str = "full",
    size: str = "!1024,1024",
    rotation: str | int = 0,
    quality: str = "default",
    fmt: str = "jpg",
) -> str | None:
    """Build a IIIF Image API address.

    A IIIF image service returns any region of an image, at any size,
    rotation and quality, without downloading the whole file.

    Parameters
    ----------
    service
        Base URL of the image service (``iiif_service``).
    region
        ``"full"``, ``"square"``, ``"x,y,w,h"`` in pixels or ``"pct:x,y,w,h"``.
    size
        ``"max"``, ``"w,"``, ``",h"``, ``"!w,h"`` (fit inside) or ``"pct:n"``.
    rotation
        Degrees; prefix ``!`` to mirror.
    quality
        ``"default"``, ``"color"``, ``"gray"`` or ``"bitonal"``.
    fmt
        ``"jpg"``, ``"png"`` or another format the server supports.

    Examples
    --------
    >>> import image_archive as ia
    >>> ia.iiif_image_url("https://example.org/iiif/abc", region="pct:25,25,50,50", size="!800,800")
    'https://example.org/iiif/abc/pct:25,25,50,50/!800,800/0/default.jpg'

    """
    if is_missing(service):
        return None
    return f"{str(service).rstrip('/')}/{region}/{size}/{rotation}/{quality}.{fmt}"


def parse_manifest(doc: Mapping[str, Any], url: str | None = None) -> pd.DataFrame:
    """Turn a parsed IIIF manifest into an image table, one row per canvas.

    The manifest's label, summary, every metadata pair (kept as JSON in
    ``metadata_pairs``), rights, required statement and provider are read,
    and maker, date, medium, place and subjects are taken from the metadata
    when their labels say so. Canvas metadata takes precedence over the
    manifest's.
    """
    md = _metadata(doc.get("metadata"))
    label = iiif_value(doc.get("label"))
    summary = iiif_value(doc.get("summary") or doc.get("description"))
    rights = str1(doc.get("rights") or doc.get("license"))
    v = _version(doc)
    req = (
        iiif_value((doc.get("requiredStatement") or {}).get("value"))
        if v == 3
        else iiif_value(doc.get("attribution"))
    )
    provider = (
        iiif_value((doc.get("provider") or [{}])[0].get("label")) if v == 3 and doc.get("provider") else None
    )
    if v == 3 and doc.get("homepage"):
        homepage = _id(_one(doc["homepage"]))
    else:
        homepage = _id(_one(doc.get("related"))) if doc.get("related") else None
    canvases = _canvases(doc)
    manifest_id = _id(doc) or url
    rows = []
    for i, cv in enumerate(canvases, start=1):
        cmd = cv.metadata + md
        title = f"{label} - {cv.label}" if len(canvases) > 1 and cv.label else label
        svc = cv.service
        maker = _pick(cmd, "creator|artist|photographer|author|autor|fotógrafo|auteur|maker|contributor")
        # Museums often add nationality and life dates on further lines ("Name\nEnglish, 1800-1877").
        maker_name, _, maker_bio = (maker or "").partition("\n")
        rows.append(
            {
                "source": "iiif",
                "source_id": cv.id or f"{manifest_id}#{i}",
                "url": homepage or manifest_id,
                "title": title,
                "photographer": maker_name.strip() or None,
                "photographer_bio": maker if maker_bio.strip() else None,
                "date_text": _pick(
                    cmd, r"^date|^created?\b(?! by)|creation|publication|issued|fecha|datum|^year|año"
                )
                or str1(doc.get("navDate")),
                "medium": _pick(cmd, "medium|technique|técnica|material|format|physical"),
                "place_text": _pick(cmd, "place|location|lugar|spatial|coverage|country|país"),
                "subjects": _pick(cmd, "subject|tema|keyword|genre"),
                "description": summary,
                "notes": _pick(cmd, "^note|notas|remark"),
                "inscriptions": _pick(cmd, "inscription"),
                "provenance_text": _pick(cmd, "provenance|procedencia"),
                "institution": provider or _pick(cmd, "repository|institution|holding") or req,
                "collection": _pick(cmd, "collection|colección"),
                "accession": _pick(cmd, "shelfmark|call number|accession|identifier|signatura"),
                "image_url": iiif_image_url(svc, size="!1600,1600") if svc else cv.image,
                "image_thumbnail": iiif_image_url(svc, size="!400,400") if svc else cv.image,
                "iiif_service": svc,
                "iiif_manifest": manifest_id,
                "iiif_canvas": cv.id,
                "metadata_rights": "As stated by the publisher",
                "rights_text": rights or req,
                "rights_uri": rights,
                "attribution_text": req,
                "access_mode": "iiif",
                "request_url": url or manifest_id,
                "retrieved_at": utc_now(),
                "metadata_pairs": to_json([{"label": a, "value": b} for a, b in cmd]),
                "source_record": to_json(
                    {
                        "canvas": {
                            "id": cv.id,
                            "label": cv.label,
                            "width": cv.width,
                            "height": cv.height,
                            "image": cv.image,
                            "service": svc,
                        },
                        "label": label,
                        "metadata": [{"label": a, "value": b} for a, b in cmd],
                        "requiredStatement": req,
                        "rights": rights,
                    }
                ),
            }
        )
    return new_table(rows)


def read_iiif(
    url: str, *, annotations: bool = False, follow: bool = False, max_manifests: int = 50, delay: float = 1.0
) -> pd.DataFrame:
    """Read a IIIF manifest or collection.

    Parameters
    ----------
    url
        URL of a manifest or a collection.
    annotations
        Also read the annotations of each canvas (transcriptions, comments)
        into ``transcription``.
    follow
        For a collection, read each manifest (up to ``max_manifests``);
        otherwise return the list of its manifests.
    max_manifests
        Maximum manifests read from a collection.
    delay
        Seconds between requests to the same host.

    Returns
    -------
    pandas.DataFrame
        An image table, or for a collection with ``follow=False`` a table with
        ``manifest``, ``label`` and ``type``.

    """
    doc = http.get_object(url, delay=delay, cache=True)
    if _type(doc) == "Collection":
        items = doc.get("items") or [*(doc.get("manifests") or []), *(doc.get("collections") or [])]
        listing = pd.DataFrame(
            {
                "manifest": [_id(i) for i in items],
                "label": [iiif_value(i.get("label")) for i in items],
                "type": [_type(i) for i in items],
            }
        )
        if not follow:
            return listing
        urls = listing.loc[listing["type"] == "Manifest", "manifest"].head(max_manifests)
        parts = []
        for u in urls:
            try:
                parts.append(read_iiif(u, annotations=annotations, delay=delay))
            except http.ArchiveError:
                continue
        return combine(*parts)
    out = parse_manifest(doc, url=url)
    if annotations:
        for i, cv in enumerate(_canvases(doc)):
            texts: list[str] = []
            for ref in cv.annotation_refs:
                try:
                    a = read_annotations(ref, delay=delay)
                except http.ArchiveError:
                    continue
                texts.extend(t for t in a["text"] if not is_missing(t))
            if texts and i < len(out):
                out.loc[i, "transcription"] = "\n".join(dict.fromkeys(texts))
    return out


def read_annotations(source: str | Mapping[str, Any], *, delay: float = 1.0) -> pd.DataFrame:
    """Read IIIF annotations: a Web Annotation page (v3) or an annotation list (v2).

    Returns
    -------
    pandas.DataFrame
        ``canvas``, ``motivation``, ``text``, ``language`` and the region
        ``x``, ``y``, ``w``, ``h`` in canvas pixels.

    """
    doc = http.get_json(source, delay=delay, cache=True) if isinstance(source, str) else source
    items = doc.get("items") or doc.get("resources") or []
    rows = []
    for a in items:
        body = _one(a.get("body") or a.get("resource") or {}) or {}
        target = a.get("target") or a.get("on")
        if isinstance(target, Mapping):
            sel = target.get("selector")
            tid = _id(target) or str1(target.get("source"))
            frag = str1(_one(sel).get("value")) if isinstance(_one(sel), Mapping) else None
            target = f"{tid}#{re.sub('^.*xywh=', 'xywh=', frag)}" if frag and tid else tid
        target = str1(target)
        xywh: list[float | None] = [None] * 4
        if target and "xywh=" in target:
            nums = re.sub(r"^.*xywh=(pixel:)?", "", target).split(",")[:4]
            xywh = [num1(n) for n in nums] + [None] * (4 - len(nums))
        rows.append(
            {
                "canvas": re.sub("#.*$", "", target) if target else None,
                "motivation": str1(a.get("motivation")),
                "text": plain_text(body.get("value") or body.get("chars"))
                if isinstance(body, Mapping)
                else None,
                "language": str1(body.get("language")) if isinstance(body, Mapping) else None,
                "x": xywh[0],
                "y": xywh[1],
                "w": xywh[2],
                "h": xywh[3],
            }
        )
    cols = ["canvas", "motivation", "text", "language", "x", "y", "w", "h"]
    return pd.DataFrame(rows, columns=cols)


def build_manifest(
    table: pd.DataFrame, path: str | Path, *, id: str, label: str, summary: str | None = None
) -> Path:
    """Publish a selection as a IIIF Presentation 3 manifest.

    One canvas per image, pointing to the image where it is published (its
    IIIF service or image URL) and carrying its metadata, attribution and
    rights. Viewers such as Mirador or the Universal Viewer can open it, so a
    selection can be shared without copying any image.

    Parameters
    ----------
    table
        An image table.
    path
        Destination JSON file.
    id
        Base URL where the manifest will be published.
    label
        Label of the manifest.
    summary
        Optional summary.

    """
    base = id.rstrip("/")

    def lang(x: Any) -> dict[str, list[str]]:
        return {"en": [str(x)]}

    keep = table["iiif_service"].notna() | table["image_url"].notna()
    if not keep.any():
        raise ValueError("No image in the table has an image or IIIF service to point to.")
    canvases = []
    for i, (_, p) in enumerate(table[keep].iterrows(), start=1):
        cid = f"{base}/canvas/{i}"
        w = h = 1000
        if not is_missing(p.get("image_local")) and Path(str(p["image_local"])).exists():
            from PIL import Image

            with Image.open(p["image_local"]) as im:
                w, h = im.size
        body: dict[str, Any] = {
            "id": p["image_url"]
            if not is_missing(p["image_url"])
            else iiif_image_url(p["iiif_service"], size="max"),
            "type": "Image",
            "format": "image/jpeg",
            "width": w,
            "height": h,
        }
        if not is_missing(p["iiif_service"]):
            body["service"] = [{"id": p["iiif_service"], "type": "ImageService2", "profile": "level1"}]
        md = [
            {"label": lang(name), "value": lang(p[col])}
            for name, col in (
                ("Maker", "photographer"),
                ("Date", "date_text"),
                ("Process", "process"),
                ("Institution", "institution"),
                ("Source", "url"),
            )
            if not is_missing(p[col])
        ]
        cv: dict[str, Any] = {
            "id": cid,
            "type": "Canvas",
            "label": lang(p["title"] if not is_missing(p["title"]) else p["photo_id"]),
            "width": w,
            "height": h,
            "metadata": md,
            "items": [
                {
                    "id": f"{cid}/page",
                    "type": "AnnotationPage",
                    "items": [
                        {
                            "id": f"{cid}/annotation",
                            "type": "Annotation",
                            "motivation": "painting",
                            "body": body,
                            "target": cid,
                        }
                    ],
                }
            ],
        }
        if not is_missing(p["attribution_text"]):
            cv["requiredStatement"] = {"label": lang("Attribution"), "value": lang(p["attribution_text"])}
        if not is_missing(p["rights_uri"]) and re.search(
            "creativecommons.org|rightsstatements.org", p["rights_uri"]
        ):
            cv["rights"] = p["rights_uri"]
        canvases.append(cv)
    manifest: dict[str, Any] = {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": f"{base}/manifest.json",
        "type": "Manifest",
        "label": lang(label),
    }
    if summary:
        manifest["summary"] = lang(summary)
    manifest["items"] = canvases
    out = Path(path)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return out.resolve()


def iiif_region(
    table: pd.DataFrame,
    folder: str | os.PathLike[str],
    *,
    region: str = "full",
    size: str = "!1024,1024",
    quality: str = "default",
    research_cache: bool = False,
    legal_basis: str | None = None,
    delay: float = 1.0,
) -> pd.DataFrame:
    """Download a region of each image at a given size, through the IIIF Image API.

    Useful to study details (a face, an inscription, a corner of a print)
    without downloading whole images: ``region`` is ``"full"``, ``"square"``,
    ``"x,y,w,h"`` in pixels or ``"pct:x,y,w,h"`` in percent. The rights gate
    of :func:`~image_archive.local.download` applies. Returns the table with
    ``image_local`` pointing to the downloaded regions.
    """
    from .local import download

    t = conform(table)
    has = t["iiif_service"].notna()
    if not has.any():
        raise ValueError("No image has a IIIF image service (column iiif_service).")
    suffix = re.sub(r"[^A-Za-z0-9]+", "_", f"{region} {size}").strip("_")
    tmp = t.copy()
    tmp["image_url"] = [
        iiif_image_url(s, region=region, size=size, quality=quality) if h else None
        for s, h in zip(t["iiif_service"], has, strict=True)
    ]
    tmp["image_thumbnail"] = None
    tmp["image_local"] = None
    tmp["photo_id"] = t["photo_id"].astype(str) + "_" + suffix
    got = download(
        tmp, folder, size="full", research_cache=research_cache, legal_basis=legal_basis, delay=delay
    )
    t["image_local"] = got["image_local"].to_numpy()
    return t
