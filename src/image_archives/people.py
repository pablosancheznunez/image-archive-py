"""People in photographs: how many faces, how large, how far apart.

Faces are *detected*, never identified: the measures say that a photograph
is a close-up portrait or a crowd scene, not who is in it.

Two detectors are available:

* ``"yunet"`` (default): OpenCV's YuNet neural network (Wu et al., 2023),
  which also finds small faces and faces turned partly away. Its model
  (230 KB, from the OpenCV model zoo) is downloaded once to the cache and
  checked against its SHA-256.
* ``"haar"``: OpenCV's classic frontal face classifier (Viola and Jones), the
  method of ``pa_photo_people()`` in the R package photoarchive. Faster, but
  it misses many faces in old photographs and sees faces in patterns.

Both use the same thresholds as photoarchive for the shot scale. Detectors
miss faces in profile, tiny or blurred, and can work less well on some old
processes and on darker skin under poor light: treat the counts as lower
bounds and check a sample by eye.

Install with ``pip install "image-archives[people]"``.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import http
from .images import ImagesLike, measure_rows, read_image

__all__ = ["photo_people"]

YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"

_local = threading.local()


def _cv2() -> Any:
    try:
        import cv2
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise ImportError(
            'photo_people() needs OpenCV: pip install "image-archives[people]" (or opencv-python-headless<5).'
        ) from e
    return cv2


def _yunet_model() -> Path:
    base = http._settings.cache or Path(os.environ.get("ARCHIVE_IMAGE_CACHE", "~/.cache/image-archives"))
    path = Path(base).expanduser() / "models" / "face_detection_yunet_2023mar.onnx"
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == YUNET_SHA256:
        return path
    import warnings

    import requests

    warnings.warn(
        f"Downloading the YuNet face detector (230 KB) to {path.parent}; it is reused next time.",
        stacklevel=4,
    )
    r = requests.get(YUNET_URL, headers={"User-Agent": http.user_agent()}, timeout=http._settings.timeout)
    if r.status_code != 200:
        raise http.ArchiveError(f"Could not download the face detector: HTTP {r.status_code}")
    if hashlib.sha256(r.content).hexdigest() != YUNET_SHA256:
        raise http.ArchiveError("The face detector downloaded does not match its expected checksum.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return path


def _detector(method: str) -> Any:
    """One detector per thread: OpenCV's detectors are not safe to share between threads."""
    key = f"detector_{method}"
    det = getattr(_local, key, None)
    if det is None:
        cv2 = _cv2()
        if method == "haar":
            if not hasattr(cv2, "CascadeClassifier"):  # pragma: no cover - OpenCV 5 moved it out
                raise ImportError(f"method='haar' needs OpenCV 4 (found {cv2.__version__}).")
            det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        else:
            det = cv2.FaceDetectorYN.create(str(_yunet_model()), "", (320, 320), 0.8, 0.3, 5000)
        setattr(_local, key, det)
    return det


def faces_in(rgb: np.ndarray, method: str = "yunet") -> np.ndarray:
    """Detect faces in an RGB image with values from 0 to 1; returns rows of ``x, y, width, height``."""
    a = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    if a.ndim == 2:
        a = np.stack([a] * 3, axis=-1)
    h, w = a.shape[:2]
    det = _detector(method)
    if method == "haar":
        grey = np.ascontiguousarray(a @ np.array([0.299, 0.587, 0.114])).astype(np.uint8)
        side = max(24, int(min(h, w) * 0.03))
        found = det.detectMultiScale(grey, scaleFactor=1.1, minNeighbors=5, minSize=(side, side))
    else:
        det.setInputSize((w, h))
        _, found = det.detect(np.ascontiguousarray(a[:, :, ::-1]))
        found = np.zeros((0, 4)) if found is None else np.asarray(found)[:, :4]
    return np.asarray(found, dtype=float).reshape(-1, 4)


def _measure(src: str, method: str) -> dict[str, Any]:
    rgb = read_image(src)
    h, w = rgb.shape[:2]
    faces = faces_in(rgb, method)
    if not len(faces):
        return {
            "people_faces": 0,
            "people_largest_face": None,
            "people_shot_scale": "no_faces",
            "people_spacing": None,
            "people_face_area_pct": 0.0,
        }
    largest = float(faces[:, 3].max()) / h
    centres = faces[:, :2] + faces[:, 2:] / 2
    spacing = None
    if len(faces) > 1:
        d = np.sqrt(((centres[:, None, :] - centres[None, :, :]) ** 2).sum(axis=-1))
        np.fill_diagonal(d, np.inf)
        spacing = round(float(d.min(axis=1).mean()) / w, 3)
    scale = "close_up" if largest >= 0.2 else "medium" if largest >= 0.07 else "long"
    return {
        "people_faces": len(faces),
        "people_largest_face": round(largest, 3),
        "people_shot_scale": scale,
        "people_spacing": spacing,
        "people_face_area_pct": round(100 * float((faces[:, 2] * faces[:, 3]).sum()) / (h * w), 2),
    }


def photo_people(x: ImagesLike, *, method: str = "yunet", legal_basis: str | None = None) -> pd.DataFrame:
    """Count the faces in each photograph and estimate the shot scale.

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    method
        ``"yunet"`` (neural network, recommended) or ``"haar"`` (the method
        of the R package photoarchive).
    legal_basis
        Needed to analyse, in memory, images that are not open.

    Returns
    -------
    pandas.DataFrame
        One row per image: ``people_faces`` (faces detected),
        ``people_largest_face`` (height of the largest face over the height
        of the image), ``people_shot_scale`` (``close_up`` from 0.2,
        ``medium`` from 0.07, ``long`` below, or ``no_faces``),
        ``people_spacing`` (mean distance from each face to the nearest
        other, over the width; for groups and crowds) and
        ``people_face_area_pct`` (share of the image covered by faces).

    Notes
    -----
    Faces are detected, never recognised or identified.

    """
    if method not in ("yunet", "haar"):
        raise ValueError("method must be 'yunet' or 'haar'")
    _detector(method)  # fail early, before reading any image
    return measure_rows(x, lambda src: _measure(src, method), legal_basis=legal_basis, size=1024)
