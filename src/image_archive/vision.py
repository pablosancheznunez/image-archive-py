"""Reading images with models: text, descriptions, objects, scenes, dates and circulation.

- :func:`ocr` reads the text printed or written in photographs (captions,
  signs, stamps) with Tesseract;
- :func:`describe` asks a vision-language model (Claude by default) for a
  description, the objects, the setting and the text it sees;
- :func:`tag` labels images with any vocabulary of objects or scenes,
  without training, through CLIP;
- :func:`detect_objects` finds and counts objects (people, cars...) with an
  openly licensed detector (torchvision's Faster R-CNN trained on COCO);
- :class:`DateModel` (:func:`date_model`) estimates when a photograph was
  taken from its look, trained on the dated images of a collection and
  validated by cross-validation;
- :func:`circulation` follows the same image across archives and years.

Models see what images show, not who people are: nothing here infers
identity, gender, race or age from faces. Machine labels are measurements
with error; validate them against people (see :func:`compare_coders`) before
using them in a paper.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ._util import is_missing
from .coding import Asker, _jpeg, _model_name, asker_for, default_model
from .images import ImagesLike, image_inputs, read_image

__all__ = [
    "SCENES",
    "DateModel",
    "circulation",
    "date_model",
    "describe",
    "detect_objects",
    "ocr",
    "tag",
]

SCENES = (
    "a street",
    "a crowd",
    "a protest",
    "a war scene",
    "a disaster",
    "a sports event",
    "a portrait",
    "a group portrait",
    "an interior",
    "a landscape",
    "a city view",
    "a building",
    "a factory or industry",
    "agriculture",
    "a ship or harbour",
    "a train or railway",
    "an aircraft",
    "a car or traffic",
    "a ceremony",
    "a still life",
    "animals",
    "children playing",
    "a market",
    "a political meeting",
    "soldiers",
    "a ruin",
    "the sea or a beach",
    "mountains",
    "night",
    "a document or text",
)
"""A default vocabulary of scenes for :func:`tag`; give your own for a study."""


# OCR -------------------------------------------------------------------------------------------

_TESSERACT_PLACES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "~/AppData/Local/Programs/Tesseract-OCR/tesseract.exe",
    "/opt/homebrew/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/usr/bin/tesseract",
)


def _tesseract(pytesseract: Any, lang: str) -> None:
    """Point pytesseract at the Tesseract program and check the languages."""
    import os
    import shutil
    from pathlib import Path

    cmd = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if not cmd:
        cmd = next(
            (str(Path(c).expanduser()) for c in _TESSERACT_PLACES if Path(c).expanduser().is_file()), None
        )
    if not cmd:
        raise RuntimeError(
            "ocr() needs the Tesseract program: install it "
            "(Windows: winget install UB-Mannheim.TesseractOCR; macOS: brew install tesseract; "
            "Linux: apt install tesseract-ocr) or set TESSERACT_CMD to its path."
        )
    pytesseract.pytesseract.tesseract_cmd = cmd
    have = set(pytesseract.get_languages(config=""))
    missing = [code for code in lang.split("+") if code not in have]
    if missing:
        raise ValueError(
            f"Tesseract has no data for {', '.join(missing)}; installed: {', '.join(sorted(have))}. "
            "Add the traineddata files (https://github.com/tesseract-ocr/tessdata) to its tessdata folder."
        )


def ocr(
    x: ImagesLike,
    *,
    lang: str = "eng",
    min_confidence: float = 60,
    legal_basis: str | None = None,
    size: int = 2000,
) -> pd.DataFrame:
    """Read the text in images with Tesseract.

    Needs the Tesseract program and ``pip install "image-archive[ocr]"``.
    The program is looked for on the PATH, in ``TESSERACT_CMD`` and in the
    usual install folders.
    ``lang`` takes Tesseract codes, joined with ``+`` (``"eng+spa"``).
    Returns ``photo_id``, ``text`` (words with confidence of at least
    ``min_confidence``, in reading order), ``words`` and ``confidence``
    (their mean).
    """
    try:
        import pytesseract
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise ImportError('ocr() needs: pip install "image-archive[ocr]" and the Tesseract program') from e
    from PIL import Image

    _tesseract(pytesseract, lang)
    rows = []
    for pid, src in image_inputs(x, legal_basis=legal_basis, size=size):
        img = Image.fromarray((np.clip(read_image(src), 0, 1) * 255).astype(np.uint8))
        data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
        rows.append({"photo_id": pid, **_words(data, min_confidence)})
    return pd.DataFrame(rows, columns=["photo_id", "text", "words", "confidence"])


def _words(data: Mapping[str, Sequence[Any]], min_confidence: float) -> dict[str, Any]:
    lines: dict[tuple[int, int, int], list[str]] = {}
    confs = []
    for i, word in enumerate(data["text"]):
        conf = float(data["conf"][i])
        if not str(word).strip() or conf < min_confidence:
            continue
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        lines.setdefault(key, []).append(str(word).strip())
        confs.append(conf)
    text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
    return {
        "text": text or None,
        "words": len(confs),
        "confidence": round(float(np.mean(confs)), 1) if confs else None,
    }


# Descriptions with a vision-language model ----------------------------------------------------------

_DESCRIBE = (
    "Describe this photograph for a researcher cataloguing an archive. Report only what is visible, "
    "plainly and without interpretation of intent or emotion. Do not identify people by name unless the "
    "archival record below names them, and do not guess anyone's gender, race, ethnicity, age or other "
    "personal traits."
)

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "description": {
            "type": "string",
            "description": "Two to four sentences on what the photograph shows.",
        },
        "objects": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Main visible objects, singular nouns.",
        },
        "setting": {"type": "string", "description": "Indoor or outdoor, and the kind of place."},
        "people_count": {
            "type": "integer",
            "description": "Number of people visible (0 if none; estimate crowds).",
        },
        "text_in_image": {
            "type": "string",
            "description": "Any legible text in the image, verbatim, or empty.",
        },
    },
    "required": ["description", "objects", "setting", "people_count", "text_in_image"],
    "additionalProperties": False,
}


def describe(
    x: ImagesLike,
    *,
    model: str | None = None,
    effort: str | None = None,
    ask: Asker | None = None,
    instructions: str = _DESCRIBE,
    context: Sequence[str] = ("title", "caption", "date_text", "place_text"),
    size: int = 1024,
    legal_basis: str | None = None,
) -> pd.DataFrame:
    """Describe photographs with a vision-language model.

    Each image is sent with the record's ``context`` columns; the model
    answers with ``description``, ``objects``, ``setting``,
    ``people_count`` and ``text_in_image``. The model is ``model``
    (``"claude-opus-5-5"``, ``"openai:gpt-5"``, ``"ollama:qwen2.5vl:7b"``), by
    default :func:`default_model`: Claude through the Anthropic API unless
    configured (``pip install "image-archive[models]"`` and ``ant auth login``
    or ``ANTHROPIC_API_KEY``); ``ask`` plugs in any other model (see
    :data:`Asker`). Sending images to a model provider is a
    disclosure to a third party: images that are not open need a
    ``legal_basis`` that allows it.

    Returns one row per image with those columns, ``model`` and ``status``.
    """
    spec = model or default_model()
    asker = ask or asker_for(spec, effort=effort)
    name = _model_name(spec) if ask is None else "custom"
    records: dict[str, Any] = {}
    if isinstance(x, pd.DataFrame) and "photo_id" in x:
        records = {str(r["photo_id"]): r for r in x.to_dict("records")}
    rows = []
    for pid, src in image_inputs(x, legal_basis=legal_basis, size=size):
        rec = records.get(str(pid), {})
        facts = [f"{c}: {rec[c]}" for c in context if isinstance(rec.get(c), str) and rec[c].strip()]
        prompt = instructions + ("\n\nArchival record:\n" + "\n".join(facts) if facts else "")
        try:
            answer = dict(asker(_jpeg(src, size), prompt, _SCHEMA))
            status = str(answer.pop("_status", "ok"))
        except Exception as e:  # one failure must not stop a corpus; it is recorded
            answer, status = {}, f"error: {type(e).__name__}: {e}"[:200]
        objects = answer.get("objects")
        rows.append(
            {
                "photo_id": pid,
                "description": answer.get("description"),
                "objects": "; ".join(objects) if isinstance(objects, list) else objects,
                "setting": answer.get("setting"),
                "people_count": answer.get("people_count"),
                "text_in_image": answer.get("text_in_image") or None,
                "model": answer.get("_model", name),
                "status": status,
            }
        )
    return pd.DataFrame(rows)


# Open-vocabulary tags (CLIP) -------------------------------------------------------------------------


def tag(
    x: ImagesLike,
    labels: Sequence[str] = SCENES,
    *,
    embeddings: Any = None,
    top: int = 3,
    template: str = "a photograph of {}",
    legal_basis: str | None = None,
) -> pd.DataFrame:
    """Label images with a vocabulary of objects or scenes, without training (CLIP zero-shot).

    Returns ``photo_id``, ``rank``, ``label`` and ``score`` (the softmax
    probability over the vocabulary) for the ``top`` labels of each image.
    Scores compare labels within an image; across images, prefer
    :meth:`Embeddings.search` with a threshold validated on a sample.
    """
    from .embeddings import embed

    emb = embeddings if embeddings is not None else embed(x, legal_basis=legal_basis)
    if emb.text_encoder is None:
        raise ValueError("tag() needs embeddings with a text encoder (a CLIP model).")
    if not len(labels):
        raise ValueError("tag() needs at least one label.")
    if len(emb.ids) == 0:
        return pd.DataFrame(columns=["photo_id", "rank", "label", "score"])
    t = np.asarray(emb.text_encoder([template.format(lab) for lab in labels]), dtype=np.float32)
    t = t / np.linalg.norm(t, axis=1, keepdims=True)
    logits = 100.0 * np.asarray(emb.vectors, dtype=np.float32) @ t.T
    p = np.exp(logits - logits.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    k = min(top, len(labels))
    rows = []
    for i, pid in enumerate(emb.ids):
        best = np.argsort(-p[i])[:k]
        for r, j in enumerate(best, start=1):
            rows.append(
                {"photo_id": pid, "rank": r, "label": labels[int(j)], "score": round(float(p[i, j]), 4)}
            )
    return pd.DataFrame(rows)


# Object detection (torchvision) ----------------------------------------------------------------------

Detector = Callable[[np.ndarray], Sequence[Mapping[str, Any]]]
"""A function from an RGB image (H x W x 3, 0-1) to detections ``{"label", "score", "box"}``."""


def _torchvision_detector(threshold: float) -> Detector:  # pragma: no cover - needs torchvision weights
    try:
        import torch
        from torchvision.models.detection import (
            FasterRCNN_ResNet50_FPN_V2_Weights,
            fasterrcnn_resnet50_fpn_v2,
        )
    except ImportError as e:
        raise ImportError(
            'detect_objects() needs: pip install "image-archive[embeddings]" (torch, torchvision)'
        ) from e
    weights = FasterRCNN_ResNet50_FPN_V2_Weights.DEFAULT
    net = fasterrcnn_resnet50_fpn_v2(weights=weights, box_score_thresh=threshold).eval()
    names = weights.meta["categories"]

    def run(img: np.ndarray) -> list[dict[str, Any]]:
        t = torch.from_numpy(np.ascontiguousarray(img.transpose(2, 0, 1))).float()
        with torch.no_grad():
            out = net([t])[0]
        return [
            {"label": names[int(lab)], "score": float(s), "box": [float(v) for v in b]}
            for lab, s, b in zip(out["labels"], out["scores"], out["boxes"], strict=True)
        ]

    return run


def detect_objects(
    x: ImagesLike,
    *,
    threshold: float = 0.6,
    detector: Detector | None = None,
    legal_basis: str | None = None,
    size: int = 1024,
) -> pd.DataFrame:
    """Find objects in images: one row per detection, and counts per image in ``attrs["counts"]``.

    By default torchvision's Faster R-CNN (ResNet-50 FPN v2) trained on the
    80 everyday categories of COCO (person, car, bicycle, dog...). Weights are
    downloaded on first use. Returns ``photo_id``, ``label``, ``score`` and
    the box (``x0``, ``y0``, ``x1``, ``y1``, as shares of width and height,
    so that sizes compare across images).
    """
    run = detector or _torchvision_detector(threshold)
    rows = []
    for pid, src in image_inputs(x, legal_basis=legal_basis, size=size):
        img = read_image(src)
        h, w = img.shape[:2]
        for d in run(img):
            if d["score"] < threshold:
                continue
            x0, y0, x1, y1 = d["box"]
            rows.append(
                {
                    "photo_id": pid,
                    "label": d["label"],
                    "score": round(float(d["score"]), 3),
                    "x0": round(x0 / w, 4),
                    "y0": round(y0 / h, 4),
                    "x1": round(x1 / w, 4),
                    "y1": round(y1 / h, 4),
                }
            )
    out = pd.DataFrame(rows, columns=["photo_id", "label", "score", "x0", "y0", "x1", "y1"])
    out.attrs["counts"] = out.pivot_table(
        index="photo_id", columns="label", values="score", aggfunc="count", fill_value=0
    )
    return out


# Visual dating -------------------------------------------------------------------------------------


@dataclass
class DateModel:
    """Ridge regression from image embeddings to the year a photograph was taken."""

    coef: np.ndarray
    intercept: float
    alpha: float
    model: str
    validation: pd.DataFrame = field(repr=False)
    summary: dict[str, float] = field(default_factory=dict)

    def predict(self, embeddings: Any) -> pd.DataFrame:
        """Estimate the year of each image: ``photo_id`` and ``year_estimate``."""
        v = np.asarray(embeddings.vectors, dtype=float)
        return pd.DataFrame(
            {"photo_id": embeddings.ids, "year_estimate": np.round(v @ self.coef + self.intercept, 1)}
        )


def _ridge(x: np.ndarray, y: np.ndarray, alpha: float) -> tuple[np.ndarray, float]:
    mx, my = x.mean(axis=0), y.mean()
    xc = x - mx
    coef = np.linalg.solve(xc.T @ xc + alpha * np.eye(x.shape[1]), xc.T @ (y - my))
    return coef, float(my - mx @ coef)


def _year_of(v: Any) -> float:
    if is_missing(v):
        return np.nan
    m = re.search(r"-?\d{4}", str(v))
    return float(m.group()) if m else np.nan


def date_model(
    embeddings: Any,
    table: pd.DataFrame,
    *,
    year: str = "date_start",
    alphas: Sequence[float] = (0.1, 1.0, 10.0, 100.0),
    folds: int = 5,
    seed: int = 1,
) -> DateModel:
    """Learn to date photographs from their look, and say how well it does.

    Embeddings of the dated images of ``table`` (``year`` column, or the
    first four-digit year in it) train a ridge regression. The penalty is
    chosen, and the error measured, by ``folds``-fold cross-validation, so
    that the error reported is that on photographs the model did not see.

    Returns
    -------
    DateModel
        With ``validation`` (``photo_id``, ``year``, ``year_estimate``,
        ``error`` out of fold) and ``summary``: ``n``, ``mae`` (mean absolute
        error in years), ``median_error``, ``within_5``, ``within_10`` (shares
        of photographs dated within 5 and 10 years) and ``baseline_mae`` (the
        error of always guessing the median year, to beat).

    """
    years = table.set_index(table["photo_id"].astype(str))[year].map(_year_of)
    years = years[~years.index.duplicated()]
    ids = [i for i in embeddings.ids if i in years.index and np.isfinite(years.get(i, np.nan))]
    if len(ids) < max(10, folds * 2):
        raise ValueError(
            f"date_model() needs {max(10, folds * 2)} dated images with embeddings or more; found {len(ids)}."
        )
    pos = {pid: k for k, pid in enumerate(embeddings.ids)}
    x = np.asarray(embeddings.vectors, dtype=float)[[pos[i] for i in ids]]
    y = years.loc[ids].to_numpy(dtype=float)
    fold = np.random.default_rng(seed).permutation(len(ids)) % folds
    best_alpha, best_mae, best_pred = None, np.inf, None
    for a in alphas:
        pred = np.empty(len(ids))
        for f in range(folds):
            coef, b = _ridge(x[fold != f], y[fold != f], a)
            pred[fold == f] = x[fold == f] @ coef + b
        mae = float(np.abs(pred - y).mean())
        if mae < best_mae:
            best_alpha, best_mae, best_pred = a, mae, pred
    assert best_alpha is not None and best_pred is not None
    coef, b = _ridge(x, y, best_alpha)
    err = best_pred - y
    validation = pd.DataFrame(
        {"photo_id": ids, "year": y, "year_estimate": np.round(best_pred, 1), "error": np.round(err, 1)}
    )
    base = float(np.abs(y - np.median(y)).mean())
    summary = {
        "n": len(ids),
        "alpha": best_alpha,
        "mae": round(best_mae, 2),
        "median_error": round(float(np.median(np.abs(err))), 2),
        "within_5": round(float((np.abs(err) <= 5).mean()), 3),
        "within_10": round(float((np.abs(err) <= 10).mean()), 3),
        "baseline_mae": round(base, 2),
    }
    return DateModel(coef, b, best_alpha, getattr(embeddings, "model", ""), validation, summary)


# Circulation ----------------------------------------------------------------------------------------


def circulation(
    table: pd.DataFrame, pairs: pd.DataFrame | None = None, **duplicates_args: Any
) -> pd.DataFrame:
    """Follow the same image across archives: one row per image found in more than one record.

    Copies are linked by :func:`duplicates` (or by ``pairs`` already
    computed) and joined transitively. For each group of copies: ``copies``,
    ``institutions``, ``sources``, ``first_year`` and ``last_year`` (by
    ``date_start``), ``first_institution`` (the holder of the earliest dated
    copy), ``span`` in years and the ``photo_ids``. ``attrs["members"]``
    gives each record its ``image_group``.
    """
    if pairs is None:
        from .dedup import duplicates

        pairs = duplicates(table, **duplicates_args)
    parent: dict[str, str] = {}

    def find(a: str) -> str:
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in zip(pairs["photo_id_a"].astype(str), pairs["photo_id_b"].astype(str), strict=True):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    members = pd.DataFrame({"photo_id": list(parent)})
    members["image_group"] = members["photo_id"].map(find)
    t = table.assign(photo_id=table["photo_id"].astype(str)).merge(members, on="photo_id")
    t["_year"] = t["date_start"].map(_year_of) if "date_start" in t else np.nan
    rows = []
    for gid, g in t.groupby("image_group", sort=False):
        dated = g.dropna(subset=["_year"]).sort_values("_year", kind="stable")
        first = dated.iloc[0] if len(dated) else None
        insts = g["institution"].dropna().astype(str) if "institution" in g else pd.Series(dtype=str)
        rows.append(
            {
                "image_group": gid,
                "copies": len(g),
                "institutions": insts.nunique(),
                "sources": g["source"].nunique() if "source" in g else None,
                "first_year": first["_year"] if first is not None else np.nan,
                "last_year": dated["_year"].max() if len(dated) else np.nan,
                "first_institution": first.get("institution") if first is not None else None,
                "span": float(dated["_year"].max() - dated["_year"].min()) if len(dated) else np.nan,
                "photo_ids": "; ".join(g["photo_id"]),
            }
        )
    out = pd.DataFrame(rows)
    if len(out):
        out = out.sort_values(["institutions", "copies"], ascending=False, kind="stable").reset_index(
            drop=True
        )
    out.attrs["members"] = members
    return out
