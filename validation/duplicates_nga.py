"""Validate duplicates() on open images of the National Gallery of Art and altered copies.

N open-access (CC0) photographs of the National Gallery of Art are
downloaded at 400 pixels, and each is copied with nine alterations that
archives commonly introduce: reduced, recompressed, cropped, rotated,
mirrored, brightened, turned to greyscale, framed by a white margin, and
cropped and reduced together. Every copy should be found as a duplicate of
its original; no two different photographs should. Different photographs
include series by the same photographer, the hardest case.

    python validation/duplicates_nga.py FOLDER_WITH_NGA_FILES WORK_FOLDER [N]

Results go to validation/results/.
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pandas as pd
from PIL import Image, ImageEnhance, ImageOps

import archive_image as aimg

HERE = Path(__file__).parent
CONTACT = "https://github.com/pablosancheznunez/archive-image"


def crop(im: Image.Image, f: float) -> Image.Image:
    w, h = im.size
    return im.crop((int(w * f), int(h * f), int(w * (1 - f)), int(h * (1 - f))))


ALTERATIONS = {
    "half_size": lambda im: im.resize((max(1, im.width // 2), max(1, im.height // 2))),
    "jpeg_q20": lambda im: im,  # saved with quality 20 below
    "crop_5pct": lambda im: crop(im, 0.05),
    "rot90": lambda im: im.rotate(90, expand=True),
    "mirror": ImageOps.mirror,
    "brighter_20pct": lambda im: ImageEnhance.Brightness(im).enhance(1.2),
    "greyscale": lambda im: ImageOps.grayscale(im).convert("RGB"),
    "white_margin": lambda im: ImageOps.expand(im, border=max(4, im.width // 20), fill="white"),
    "crop_10pct_half": lambda im: crop(im, 0.10).resize((max(1, im.width // 2), max(1, im.height // 2))),
}


def evaluate(index: pd.DataFrame, robust: bool) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pairs = aimg.duplicates([str(f) for f in index["file"]], threshold=20, robust=robust)
    meta = index.set_index("photo_id")
    pairs["base_a"] = pairs["photo_id_a"].map(meta["base"])
    pairs["base_b"] = pairs["photo_id_b"].map(meta["base"])
    pairs["same"] = pairs["base_a"] == pairs["base_b"]
    pairs["same_photographer"] = pairs["photo_id_a"].map(meta["photographer"]) == pairs["photo_id_b"].map(
        meta["photographer"]
    )
    # Pairs of copies of the same original are duplicates too; positives are original-copy pairs.
    alt_a = pairs["photo_id_a"].map(meta["alteration"])
    alt_b = pairs["photo_id_b"].map(meta["alteration"])
    pairs["alteration"] = [
        b if a == "original" else (a if b == "original" else "copy_copy")
        for a, b in zip(alt_a, alt_b, strict=True)
    ]
    bases = index["base"].nunique()
    positives = bases * len(ALTERATIONS)
    negatives = len(index) * (len(index) - 1) // 2 - bases * (len(ALTERATIONS) + 1) * len(ALTERATIONS) // 2
    rows = []
    for threshold in (4, 6, 8, 10, 12):
        for verify in (None, 0.8, 0.85, 0.9, 0.95):
            p = pairs[pairs["distance"] <= threshold]
            if verify is not None:
                p = p[p["similarity"] >= verify]
            tp = int(((p["alteration"] != "copy_copy") & p["same"]).sum())
            fp = int((~p["same"]).sum())
            rows.append(
                {
                    "threshold": threshold,
                    "min_similarity": verify if verify is not None else "none",
                    "found_pct": round(100 * tp / positives, 1),
                    "false_pairs": fp,
                    "false_pairs_same_photographer": int((~p["same"] & p["same_photographer"]).sum()),
                    "false_per_million_pairs": round(1e6 * fp / negatives, 1),
                }
            )
    summary = pd.DataFrame(rows)
    by_alt = []
    for alt in ALTERATIONS:
        p = pairs[(pairs["alteration"] == alt) & pairs["same"]]
        by_alt.append(
            {
                "alteration": alt,
                "found_default_pct": round(100 * (p["distance"] <= 8).sum() / bases, 1),
                "found_verified_pct": round(
                    100 * ((p["distance"] <= 8) & (p["similarity"] >= 0.9)).sum() / bases, 1
                ),
                "median_distance": p["distance"].median(),
                "median_similarity": p["similarity"].median(),
            }
        )
    by_alt_df = pd.DataFrame(by_alt)
    # Different photographs that pass the similarity check: the false pairs worth looking at.
    false = pairs[~pairs["same"] & (pairs["distance"] <= 10) & (pairs["similarity"] >= 0.8)].sort_values(
        "distance"
    )
    return summary, by_alt_df, false


def main() -> None:
    nga, work = Path(sys.argv[1]), Path(sys.argv[2])
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    aimg.configure(contact=CONTACT, progress=False)
    warnings.simplefilter("ignore")
    photos = aimg.bulk("nga", nga)
    photos = photos[photos["reuse"] == "open"].sample(n=n, random_state=1)
    originals = work / "originals"
    copies = work / "copies"
    originals.mkdir(parents=True, exist_ok=True)
    copies.mkdir(parents=True, exist_ok=True)
    files = []
    for pid, service, maker in zip(
        photos["photo_id"], photos["iiif_service"], photos["photographer"], strict=True
    ):
        name = pid.replace(":", "_")
        f = originals / f"{name}.jpg"
        if not f.exists():
            res = aimg.http.get(f"{service}/full/!400,400/0/default.jpg", delay=0.5)
            if res.status != 200:
                continue
            f.write_bytes(res.body)
        im = Image.open(f).convert("RGB")
        files.append((f, name, "original", maker))
        for alt, fn in ALTERATIONS.items():
            g = copies / f"{name}__{alt}.jpg"
            if not g.exists():
                fn(im).save(g, quality=20 if alt == "jpeg_q20" else 90)
            files.append((g, name, alt, maker))
    index = pd.DataFrame(files, columns=["file", "base", "alteration", "photographer"])
    index["photo_id"] = [Path(f).name for f in index["file"]]
    summaries, by_alts, falses = [], [], []
    for robust in (False, True):
        summary, by_alt_df, false = evaluate(index, robust)
        summaries.append(summary.assign(robust=robust))
        by_alts.append(by_alt_df.assign(robust=robust))
        falses.append(false.assign(robust=robust))
    summary = pd.concat(summaries)
    by_alt_df = pd.concat(by_alts)
    false = pd.concat(falses)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    summary.to_csv(out / "duplicates_nga_summary.csv", index=False, lineterminator="\n")
    by_alt_df.to_csv(out / "duplicates_nga_by_alteration.csv", index=False, lineterminator="\n")
    false[["robust", "base_a", "base_b", "distance", "transform", "similarity", "same_photographer"]].to_csv(
        out / "duplicates_nga_false_pairs.csv", index=False, lineterminator="\n"
    )
    print(f"{index['base'].nunique()} photographs, {len(index)} images")
    print(summary.to_string(index=False))
    print(by_alt_df.to_string(index=False))
    print(
        false.head(15)[["base_a", "base_b", "distance", "similarity", "same_photographer"]].to_string(
            index=False
        )
    )


if __name__ == "__main__":
    main()
