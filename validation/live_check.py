"""Check that every source still answers, and answers in the shape archive-image expects.

Archives change their APIs and pages without notice. This script makes one
small request to each source and checks that rows come back with the fields
that matter (title, link, rights, and an image where the source gives one).
It runs every week on GitHub Actions and opens an issue when something
breaks; run it by hand with

    python validation/live_check.py [REPORT.md]

Europeana and the Smithsonian are checked only when EUROPEANA_API_KEY and
SMITHSONIAN_API_KEY (or DATA_GOV_API_KEY) are set.
"""

from __future__ import annotations

import os
import sys
import time
import traceback
import warnings
from collections.abc import Callable
from pathlib import Path

import pandas as pd

import archive_image as aimg

CONTACT = "https://github.com/pablosancheznunez/archive-image"
GETTY_MANIFEST = "https://media.getty.edu/iiif/manifest/3/86799362-7307-44e9-a4c1-e6fead097465"
OAI = "https://digital.library.illinois.edu/oai-pmh"
BASIS = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"


def _search(source: str, query: str = "albumen") -> Callable[[], pd.DataFrame]:
    return lambda: aimg.search(source, query, max_results=3)


CHECKS: dict[str, tuple[Callable[[], pd.DataFrame], tuple[str, ...]]] = {
    "met": (_search("met"), ("title", "url", "reuse", "image_url")),
    "aic": (_search("aic"), ("title", "url", "reuse", "image_url")),
    "cma": (_search("cma"), ("title", "url", "reuse", "image_url")),
    "getty": (_search("getty", "carleton watkins"), ("title", "url", "reuse", "iiif_manifest")),
    "commons": (_search("commons"), ("title", "url", "reuse", "image_url")),
    "europeana": (_search("europeana"), ("title", "url", "reuse")),
    "smithsonian": (_search("smithsonian"), ("title", "url", "reuse")),
    "iiif (Getty manifest)": (lambda: aimg.read_iiif(GETTY_MANIFEST), ("title", "reuse", "iiif_service")),
    "oai (Illinois)": (lambda: aimg.harvest(OAI, max_records=10, max_pages=1), ("title", "url")),
    "world_press_photo": (
        lambda: aimg.web(
            "world_press_photo", years=[2024], max_results=1, contact=CONTACT, legal_basis=BASIS
        ),
        ("title", "photographer", "url", "image_url", "story"),
    ),
    "awards (Wikidata)": (lambda: aimg.awards("hasselblad"), ("person", "wikidata", "year")),
    "members (Wikidata)": (lambda: aimg.members("magnum"), ("person", "wikidata")),
    "sparql (Getty)": (
        lambda: aimg.sparql("SELECT ?s WHERE { ?s ?p ?o } LIMIT 1", aimg.linked.GETTY_MUSEUM),
        ("s",),
    ),
}

KEYS = {"europeana": ("EUROPEANA_API_KEY",), "smithsonian": ("SMITHSONIAN_API_KEY", "DATA_GOV_API_KEY")}


def run() -> pd.DataFrame:
    aimg.configure(contact=CONTACT, progress=False)
    rows = []
    for name, (fn, fields) in CHECKS.items():
        if name in KEYS and not any(os.environ.get(k) for k in KEYS[name]):
            skipped = {"source": name, "status": "skipped", "rows": 0, "seconds": 0, "problem": "no API key"}
            rows.append(skipped)
            continue
        start = time.monotonic()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                t = fn()
            empty = [f for f in fields if f not in t.columns or t[f].isna().all()]
            if t.empty:
                status, problem = "broken", "no rows"
            elif empty:
                status, problem = "changed", "empty: " + ", ".join(empty)
            else:
                status, problem = "ok", ""
            n = len(t)
        except Exception as e:  # report every failure, then carry on
            status, problem, n = "broken", f"{type(e).__name__}: {e}"[:300], 0
            traceback.print_exc()
        rows.append(
            {
                "source": name,
                "status": status,
                "rows": n,
                "seconds": round(time.monotonic() - start, 1),
                "problem": problem,
            }
        )
    return pd.DataFrame(rows)


def main() -> int:
    report = run()
    lines = [
        f"Live check of archive-image {aimg.__version__}",
        "",
        "| Source | Status | Rows | Seconds | Problem |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [
        f"| {r.source} | {r.status} | {r.rows} | {r.seconds} | {str(r.problem).replace('|', '/')} |"
        for r in report.itertuples(index=False)
    ]
    text = "\n".join(lines) + "\n"
    print(text)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    return 1 if report["status"].isin(["broken", "changed"]).any() else 0


if __name__ == "__main__":
    sys.exit(main())
