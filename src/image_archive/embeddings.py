# Copied from contentcoding by its tools/sync.py: edit it there, not here.
"""Image embeddings: search by text, find similar images and group a collection.

Embeddings place images in a space where visual and semantic similarity is
distance. With a CLIP model (``pip install "image-archive[embeddings]"``)
images can also be searched with words ("a street at night", "studio
portrait of a child"). Any other model can be used by passing an ``encoder``.

Embeddings reflect the data the model was trained on, which under-represents
many places, periods and communities; treat similarities as leads to look at,
not as classifications.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .images import ImagesLike, image_inputs, read_image

__all__ = ["Embeddings", "clip_encoder", "embed"]

ImageEncoder = Callable[[list[np.ndarray]], np.ndarray]
TextEncoder = Callable[[list[str]], np.ndarray]


def _normalise(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.where(n == 0, 1, n)


@dataclass
class Embeddings:
    """Embeddings of a set of images, one unit vector per image."""

    ids: list[str]
    vectors: np.ndarray
    model: str
    text_encoder: TextEncoder | None = field(default=None, repr=False)

    def __len__(self) -> int:
        return len(self.ids)

    def to_frame(self) -> pd.DataFrame:
        """Return one row per image with ``photo_id``, ``embedding_model`` and ``emb_0``, ``emb_1``, ..."""
        cols = {f"emb_{i}": self.vectors[:, i] for i in range(self.vectors.shape[1])}
        return pd.DataFrame({"photo_id": self.ids, "embedding_model": self.model, **cols})

    def similar(self, photo_id: str, k: int = 10) -> pd.DataFrame:
        """Return the ``k`` images most similar to one image, with their cosine similarity."""
        try:
            i = self.ids.index(photo_id)
        except ValueError:
            raise KeyError(f"{photo_id!r} has no embedding") from None
        return self._rank(self.vectors[i], k, exclude=i)

    def search(self, text: str, k: int = 10) -> pd.DataFrame:
        """Return the ``k`` images that best match a text description (needs a text encoder)."""
        if self.text_encoder is None:
            raise ValueError("These embeddings have no text encoder; use a CLIP model to search with words.")
        q = _normalise(self.text_encoder([text]))[0]
        return self._rank(q, k)

    def _rank(self, q: np.ndarray, k: int, exclude: int | None = None) -> pd.DataFrame:
        sims = self.vectors @ q
        order = [int(j) for j in np.argsort(-sims, kind="stable") if j != exclude][:k]
        return pd.DataFrame(
            {
                "photo_id": [self.ids[j] for j in order],
                "similarity": [round(float(sims[j]), 4) for j in order],
            }
        )

    def cluster(self, k: int = 8, *, iterations: int = 50, seed: int = 0) -> pd.DataFrame:
        """Group the images into ``k`` clusters (spherical k-means, reproducible with ``seed``).

        Returns ``photo_id``, ``cluster`` and ``similarity`` to the cluster
        centre; clusters are numbered by size.
        """
        n = len(self.ids)
        k = max(1, min(k, n))
        rng = np.random.default_rng(seed)
        # k-means++ seeding on cosine distance.
        centres = [self.vectors[rng.integers(n)]]
        for _ in range(1, k):
            d = 1 - np.max(self.vectors @ np.array(centres).T, axis=1)
            p = np.clip(d, 0, None)
            p = p / p.sum() if p.sum() > 0 else np.full(n, 1 / n)
            centres.append(self.vectors[rng.choice(n, p=p)])
        c = np.array(centres)
        labels = np.zeros(n, dtype=int)
        for it in range(iterations):
            new = np.argmax(self.vectors @ c.T, axis=1)
            if it and np.array_equal(new, labels):
                break
            labels = new
            for j in range(k):
                members = self.vectors[labels == j]
                if len(members):
                    c[j] = _normalise(members.mean(axis=0, keepdims=True))[0]
        sizes = np.bincount(labels, minlength=k)
        rank = {int(old): new for new, old in enumerate(np.argsort(-sizes, kind="stable"))}
        sims = np.einsum("ij,ij->i", self.vectors, c[labels])
        return pd.DataFrame(
            {"photo_id": self.ids, "cluster": [rank[int(j)] for j in labels], "similarity": np.round(sims, 4)}
        )


def clip_encoder(
    model: str = "ViT-B-32", pretrained: str = "laion2b_s34b_b79k", device: str | None = None
) -> tuple[ImageEncoder, TextEncoder, str]:  # pragma: no cover - needs torch
    """Load a CLIP model with open_clip and return image and text encoders and the model name."""
    try:
        import open_clip
        import torch
        from PIL import Image
    except ImportError as e:
        raise ImportError('CLIP embeddings need: pip install "image-archive[embeddings]"') from e
    dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
    net, _, preprocess = open_clip.create_model_and_transforms(model, pretrained=pretrained, device=dev)
    net.eval()
    tokenizer = open_clip.get_tokenizer(model)

    def images(batch: list[np.ndarray]) -> np.ndarray:
        tensors = [preprocess(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))) for a in batch]
        with torch.no_grad():
            return net.encode_image(torch.stack(tensors).to(dev)).float().cpu().numpy()

    def texts(batch: list[str]) -> np.ndarray:
        with torch.no_grad():
            return net.encode_text(tokenizer(batch).to(dev)).float().cpu().numpy()

    return images, texts, f"open_clip:{model}:{pretrained}"


def embed(
    x: ImagesLike,
    *,
    encoder: ImageEncoder | None = None,
    text_encoder: TextEncoder | None = None,
    model_name: str | None = None,
    batch_size: int = 16,
    legal_basis: str | None = None,
    **clip_args: Any,
) -> Embeddings:
    """Compute an embedding for each image.

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    encoder
        A function that takes a list of RGB arrays and returns one vector per
        image. By default a CLIP model is loaded with :func:`clip_encoder`
        (arguments ``model``, ``pretrained`` and ``device`` are passed on).
    text_encoder
        A function from a list of texts to vectors in the same space, for
        :meth:`Embeddings.search`.
    model_name
        Name recorded with the embeddings.
    batch_size
        Images encoded at once.
    legal_basis
        Needed to analyse, in memory, images that are not open.
    **clip_args
        ``model``, ``pretrained`` and ``device``, passed to :func:`clip_encoder`.

    """
    if encoder is None:  # pragma: no cover - needs torch
        encoder, text_encoder, model_name = clip_encoder(**clip_args)
    inputs = image_inputs(x, legal_basis=legal_basis, size=512)
    ids: list[str] = []
    chunks: list[np.ndarray] = []
    batch: list[np.ndarray] = []
    batch_ids: list[str] = []

    def flush() -> None:
        if batch:
            chunks.append(np.asarray(encoder(batch), dtype=np.float32))
            ids.extend(batch_ids)
            batch.clear()
            batch_ids.clear()

    for pid, src in inputs:
        try:
            batch.append(read_image(src))
        except Exception:  # unreadable images are skipped, as in every analysis
            continue
        batch_ids.append(pid)
        if len(batch) >= batch_size:
            flush()
    flush()
    vectors = _normalise(np.vstack(chunks)) if chunks else np.zeros((0, 0), dtype=np.float32)
    return Embeddings(ids=ids, vectors=vectors, model=model_name or "custom", text_encoder=text_encoder)
