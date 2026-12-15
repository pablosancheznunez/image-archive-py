"""Compare archive-image (Python) with photoarchive (R) on the same images.

Run ``Rscript validation/r_reference.R validation/images validation/r_reference``
first, then ``python validation/cross_language.py``. Writes
``validation/cross_language.csv`` (one row per measure) and prints a summary.

Agreement is measured per measure:

* numeric measures: the largest absolute difference, the difference relative
  to the spread of the measure across images (max |diff| / sd), and Pearson
  and Spearman correlations;
* categorical measures: the share of images with the same value;
* hashes: the share of identical bits;
* normalisation (dates, processes, rights): the share of identical results.
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import archive_image as aimg

HERE = Path(__file__).parent
REF = HERE / "r_reference"
IMAGES = sorted((HERE / "images").glob("*.jpg"))


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(REF / f"{name}.csv", keep_default_na=False, na_values=[""])


def compare(name: str, py: pd.DataFrame, r: pd.DataFrame) -> list[dict]:
    py = py.drop(columns=[c for c in ("file",) if c in py.columns])
    m = r.merge(py, on="photo_id", suffixes=("_r", "_py"))
    rows = []
    for c in r.columns:
        if c == "photo_id" or f"{c}_py" not in m.columns:
            continue
        a, b = m[f"{c}_r"], m[f"{c}_py"]
        num_a, num_b = pd.to_numeric(a, errors="coerce"), pd.to_numeric(b, errors="coerce")
        numeric = num_a.notna().mean() > 0.8 and num_b.notna().mean() > 0.8 and a.dtype != bool
        if c in ("palette", "palette_share", "harmony_hues", "tone_zones"):
            numeric = False
        row = {"group": name, "measure": c, "images": len(m)}
        if numeric:
            ok = num_a.notna() & num_b.notna()
            x, y = num_a[ok].to_numpy(float), num_b[ok].to_numpy(float)
            diff = np.abs(x - y)
            sd = np.std(x, ddof=1) if len(x) > 1 else np.nan
            row.update(
                kind="numeric",
                max_abs_diff=float(diff.max()),
                max_diff_sd=float(diff.max() / sd) if sd and sd > 0 else (0.0 if diff.max() == 0 else np.inf),
                pearson=float(np.corrcoef(x, y)[0, 1]) if np.std(x) > 0 and np.std(y) > 0 else np.nan,
                spearman=float(pd.Series(x).rank().corr(pd.Series(y).rank())) if len(x) > 2 else np.nan,
                identical_pct=100 * float((diff < 1e-9).mean()),
            )
        else:
            same = a.astype(str).str.upper().str.strip() == b.astype(str).str.upper().str.strip()
            row.update(kind="categorical", identical_pct=100 * float(same.mean()))
        rows.append(row)
    return rows


def main() -> int:
    if not REF.exists():
        print("Run validation/r_reference.R first.", file=sys.stderr)
        return 1
    warnings.simplefilter("ignore")
    files = [str(p) for p in IMAGES]
    rows: list[dict] = []
    for name, fn in (("features", aimg.features), ("qc", aimg.qc), ("vis", aimg.vis), ("photo", aimg.photo)):
        rows += compare(name, fn(files), _read(name))

    # Perceptual hashes, bit by bit.
    ref = pd.read_csv(REF / "dhash.csv", dtype=str)
    from archive_image.dedup import dhash_all, hash_hex

    same_bits = total = identical = 0
    for p in IMAGES:
        hs = dhash_all(str(p))
        for t, bits in hs.items():
            r_hex = ref.loc[(ref["photo_id"] == p.name) & (ref["transform"] == t), "hash"].iloc[0]
            r_bits = np.array([int(ch) for ch in bin(int(r_hex, 16))[2:].zfill(64)], dtype=bool)
            # R writes the 64 bits in column order, 4 per hex digit, as hash_hex does.
            same_bits += int((r_bits == bits).sum())
            total += 64
            identical += int(hash_hex(bits) == r_hex)
    rows.append(
        {
            "group": "duplicates",
            "measure": "dhash bits",
            "images": len(IMAGES),
            "kind": "hash",
            "identical_pct": 100 * same_bits / total,
        }
    )
    rows.append(
        {
            "group": "duplicates",
            "measure": "dhash (whole hashes)",
            "images": len(IMAGES),
            "kind": "hash",
            "identical_pct": 100 * identical / (len(IMAGES) * 8),
        }
    )
    pairs_r = {
        tuple(sorted(x)) for x in _read("duplicates")[["photo_id_a", "photo_id_b"]].itertuples(index=False)
    }
    d = aimg.duplicates(files)
    pairs_py = {tuple(sorted(x)) for x in d[["photo_id_a", "photo_id_b"]].itertuples(index=False)}
    rows.append(
        {
            "group": "duplicates",
            "measure": "pairs found (R / Python / both)",
            "images": len(IMAGES),
            "kind": "pairs",
            "identical_pct": 100 * len(pairs_r & pairs_py) / max(1, len(pairs_r | pairs_py)),
            "note": f"{len(pairs_r)} / {len(pairs_py)} / {len(pairs_r & pairs_py)}",
        }
    )

    # Normalisation.
    dates = _read("dates")
    py_dates = aimg.parse_dates([None if pd.isna(t) else t for t in dates["text"]])
    same = (
        (dates["start"].fillna(-1).to_numpy() == py_dates["start"].fillna(-1).to_numpy())
        & (dates["end"].fillna(-1).to_numpy() == py_dates["end"].fillna(-1).to_numpy())
        & (dates["precision"].fillna("").to_numpy() == py_dates["precision"].fillna("").to_numpy())
    )
    rows.append(
        {
            "group": "normalisation",
            "measure": "dates",
            "images": len(dates),
            "kind": "categorical",
            "identical_pct": 100 * float(same.mean()),
        }
    )
    proc = _read("processes")
    py_proc = aimg.classify_process([None if pd.isna(t) else t for t in proc["text"]])
    rows.append(
        {
            "group": "normalisation",
            "measure": "processes",
            "images": len(proc),
            "kind": "categorical",
            "identical_pct": 100
            * float(
                (proc["process"].fillna("").to_numpy() == py_proc["process"].fillna("").to_numpy()).mean()
            ),
        }
    )
    rig = _read("rights")
    py_rig = aimg.classify_rights([None if pd.isna(t) else t for t in rig["text"]])
    rows.append(
        {
            "group": "normalisation",
            "measure": "rights",
            "images": len(rig),
            "kind": "categorical",
            "identical_pct": 100
            * float(
                (
                    (rig["label"].fillna("").to_numpy() == py_rig["label"].fillna("").to_numpy())
                    & (rig["reuse"].to_numpy() == py_rig["reuse"].to_numpy())
                ).mean()
            ),
        }
    )

    out = pd.DataFrame(rows)
    out.to_csv(HERE / "cross_language.csv", index=False)
    with pd.option_context("display.max_rows", 200, "display.width", 200):
        print(out.round(4).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
