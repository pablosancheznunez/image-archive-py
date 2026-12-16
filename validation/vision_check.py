"""Check the vision functions on real, openly licensed photographs.

``detect_objects()``, ``tag()``, ``date_model()`` and ``ocr()`` depend on
models and programs that the tests replace with fakes. This script runs them
for real on public-domain photographs from the Art Institute of Chicago and
Wikimedia Commons and
checks that the results are sensible. It runs on GitHub Actions (workflow
"Vision check"); run it by hand with

    pip install "image-archives[embeddings,ocr]" torchvision
    python validation/vision_check.py [REPORT.md]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import image_archives as ia

CONTACT = "https://github.com/pablosancheznunez/image-archives-py"


def main(report: str | None = None) -> int:
    ia.configure(contact=CONTACT)
    lines = ["# Vision check", ""]
    failures = 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal failures
        failures += not ok
        lines.append(f"- {'ok' if ok else 'FAILED'}: **{name}**: {detail}")
        print(lines[-1], flush=True)

    street = ia.combine(
        *[ia.search("aic", q, max_results=40, open_only=True) for q in ("street", "crowd", "market")]
    )
    street = street[street["image_url"].notna()].drop_duplicates("photo_id").head(12)
    check("Art Institute photographs", len(street) >= 8, f"{len(street)} open photographs with images")

    t = time.time()
    found = ia.detect_objects(street)
    people = found[found["label"].eq("person")]["photo_id"].nunique()
    check(
        "detect_objects",
        people >= 3
        and found["score"].between(0, 1).all()
        and found[["x0", "x1"]].stack().between(0, 1).all(),
        f"{len(found)} detections in {found['photo_id'].nunique()} images, people in {people}; "
        f"labels {found['label'].value_counts().head(5).to_dict()}; {time.time() - t:.0f} s",
    )

    emb = ia.embed(street)
    tags = ia.tag(street, embeddings=emb, top=3)
    first = tags[tags["photo_id"].eq(tags["photo_id"].iloc[0])]
    check(
        "tag",
        tags["photo_id"].nunique() == len(street) and tags["score"].between(0, 1).all(),
        "first image: " + ", ".join(f"{r.label} ({r.score:.2f})" for r in first.itertuples()),
    )

    dated = ia.search("aic", "photograph", max_results=300, open_only=True)
    dated = dated[dated["image_url"].notna() & dated["date_start"].notna()].head(60)
    if len(dated) >= 30:
        model = ia.date_model(ia.embed(dated), dated, folds=3)
        s = model.summary
        check(
            "date_model",
            s["mae"] <= s["baseline_mae"] * 1.1,
            f"{len(dated)} photographs; MAE {s['mae']:.1f} years, baseline {s['baseline_mae']:.1f}",
        )
    else:
        check("date_model", False, f"only {len(dated)} dated photographs found")

    posters = ia.search("commons", "WPA poster", max_results=10, open_only=True).head(3)
    text = ia.ocr(posters)
    check(
        "ocr",
        int(text["words"].sum()) >= 10,
        f"{int(text['words'].sum())} words in {len(posters)} posters, e.g. "
        + repr((text["text"].dropna().iloc[0] if text["text"].notna().any() else "")[:80]),
    )

    if report:
        Path(report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
