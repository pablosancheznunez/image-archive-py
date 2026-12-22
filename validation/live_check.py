"""Check that every source still answers, and answers in the shape image-archive expects.

Archives change their APIs and pages without notice. This script makes one
small request to each source and checks that rows come back with the fields
that matter (title, link, rights, and an image where the source gives one).
It runs every week on GitHub Actions and opens an issue when something
breaks; run it by hand with

    python validation/live_check.py [REPORT.md [STATE.json]]

Europeana and the Smithsonian are checked only when EUROPEANA_API_KEY and
SMITHSONIAN_API_KEY (or DATA_GOV_API_KEY) are set.

A source that fails is asked again a minute later. STATE.json keeps the names
that failed, and the script exits with 1 only when a source fails in two
checks in a row, so a site that is down for a day opens no issue.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
import warnings
from collections.abc import Callable
from pathlib import Path

import pandas as pd

import image_archive as ia

CONTACT = "https://github.com/pablosancheznunez/image-archive-py"
GETTY_MANIFEST = "https://media.getty.edu/iiif/manifest/3/86799362-7307-44e9-a4c1-e6fead097465"
OAI = "https://digital.library.illinois.edu/oai-pmh"
BASIS = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"


def _search(source: str, query: str = "albumen") -> Callable[[], pd.DataFrame]:
    return lambda: ia.search(source, query, max_results=3)


CHECKS: dict[str, tuple[Callable[[], pd.DataFrame], tuple[str, ...]]] = {
    "met": (_search("met"), ("title", "url", "reuse", "image_url")),
    "aic": (_search("aic"), ("title", "url", "reuse", "image_url")),
    "cma": (_search("cma"), ("title", "url", "reuse", "image_url")),
    "getty": (_search("getty", "carleton watkins"), ("title", "url", "reuse", "iiif_manifest")),
    "commons": (_search("commons"), ("title", "url", "reuse", "image_url")),
    "europeana": (_search("europeana"), ("title", "url", "reuse")),
    "smithsonian": (_search("smithsonian"), ("title", "url", "reuse")),
    "iiif (Getty manifest)": (lambda: ia.read_iiif(GETTY_MANIFEST), ("title", "reuse", "iiif_service")),
    "oai (Illinois)": (lambda: ia.harvest(OAI, max_records=10, max_pages=1), ("title", "url")),
    "world_press_photo": (
        lambda: ia.web("world_press_photo", years=[2024], max_results=1, contact=CONTACT, legal_basis=BASIS),
        ("title", "photographer", "url", "image_url", "story"),
    ),
    "awards (Wikidata)": (lambda: ia.awards("hasselblad"), ("person", "wikidata", "year")),
    "members (Wikidata)": (lambda: ia.members("magnum"), ("person", "wikidata")),
    "sparql (Getty)": (
        lambda: ia.sparql("SELECT ?s WHERE { ?s ?p ?o } LIMIT 1", ia.linked.GETTY_MUSEUM),
        ("s",),
    ),
}

BAD = ("broken", "changed")
KEYS = {"europeana": ("EUROPEANA_API_KEY",), "smithsonian": ("SMITHSONIAN_API_KEY", "DATA_GOV_API_KEY")}


def ask(name: str) -> dict[str, object]:
    """Ask one source and return its row of the report."""
    fn, fields = CHECKS[name]
    if name in KEYS and not any(os.environ.get(k) for k in KEYS[name]):
        return {"source": name, "status": "skipped", "rows": 0, "seconds": 0, "problem": "no API key"}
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
    seconds = round(time.monotonic() - start, 1)
    print(f"{name}: {status} ({n} rows, {seconds} s) {problem}", file=sys.stderr, flush=True)
    return {"source": name, "status": status, "rows": n, "seconds": seconds, "problem": problem}


def run(wait: float = 60) -> pd.DataFrame:
    """Ask every source, and once more (after ``wait`` seconds) those that failed."""
    ia.configure(contact=CONTACT, progress=False)
    rows = {name: ask(name) for name in CHECKS}
    failed = [name for name, row in rows.items() if row["status"] in BAD]
    if failed:
        time.sleep(wait)
        rows.update({name: ask(name) for name in failed})
    return pd.DataFrame(rows.values())


def compare(report: pd.DataFrame, before: list[str]) -> tuple[list[str], list[str]]:
    """Split the sources that fail now into those that also failed in the last check and the new ones."""
    failing = report.loc[report["status"].isin(BAD), "source"].tolist()
    return [s for s in failing if s in before], [s for s in failing if s not in before]


def main() -> int:
    """Write the report and the list of failures; return 1 only if a source fails twice in a row."""
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    state = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    before = json.loads(state.read_text(encoding="utf-8")) if state and state.is_file() else []
    report = run()
    lasting, recent = compare(report, before)
    first = report["source"].isin(lasting + recent)
    lines = [
        f"Live check of image-archive {ia.__version__}, {len(report)} sources.",
        "",
        f"Failing in two checks in a row: {', '.join(lasting) or 'none'}.",
        f"Failing only in this one (often passing): {', '.join(recent) or 'none'}.",
        "",
        "| Source | Status | Rows | Seconds | Problem |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [
        f"| {r.source} | {r.status} | {r.rows} | {r.seconds} | {str(r.problem).replace('|', '/')} |"
        for r in pd.concat([report[first], report[~first]]).itertuples(index=False)
    ]
    text = "\n".join(lines) + "\n"
    print(text)
    if out:
        out.write_text(text, encoding="utf-8")
    if state:
        state.write_text(json.dumps(lasting + recent), encoding="utf-8")
    return 1 if lasting else 0


if __name__ == "__main__":
    sys.exit(main())
