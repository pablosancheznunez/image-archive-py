"""Validate link_makers() against the Wikidata links made by National Gallery of Art curators.

The National Gallery of Art (Washington) publishes, for many of its
photographers, the Wikidata item its staff linked them to. These links were
made independently of image-archives, so they are a reference to measure how
often link_makers() proposes the right person.

    python validation/makers_nga.py FOLDER_WITH_NGA_FILES [N]

FOLDER_WITH_NGA_FILES holds objects.csv, objects_constituents.csv and
constituents.csv (image_archives.bulk("nga") downloads them). N photographers
are sampled at random (seed 1, default 200) and linked twice: with the life
dates the museum gives, and with the name alone. Results go to
validation/results/.
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pandas as pd

import image_archives as ia

HERE = Path(__file__).parent
CONTACT = "https://github.com/pablosancheznunez/image-archives-py"


def reference(folder: Path, n: int) -> pd.DataFrame:
    objects = pd.read_csv(folder / "objects.csv", dtype=str, usecols=["objectid", "classification"])
    photos = set(objects.loc[objects["classification"] == "Photograph", "objectid"])
    links = pd.read_csv(folder / "objects_constituents.csv", dtype=str)
    makers = set(links.loc[links["objectid"].isin(photos) & (links["roletype"] == "artist"), "constituentid"])
    people = pd.read_csv(folder / "constituents.csv", dtype=str)
    people = people[
        people["constituentid"].isin(makers)
        & people["wikidataid"].notna()
        & (people["constituenttype"] == "individual")
    ]
    people = people.drop_duplicates("forwarddisplayname")
    sample = people.sample(n=min(n, len(people)), random_state=1)
    return pd.DataFrame(
        {
            "photographer": sample["forwarddisplayname"].to_numpy(),
            "photographer_birth": pd.to_numeric(sample["beginyear"], errors="coerce").to_numpy(),
            "photographer_death": pd.to_numeric(sample["endyear"], errors="coerce").to_numpy(),
            "truth": sample["wikidataid"].str.extract(r"(Q\d+)", expand=False).to_numpy(),
            "source": "nga",
        }
    )


def evaluate(links: pd.DataFrame, truth: pd.Series) -> pd.DataFrame:
    d = links.merge(truth.rename("truth"), left_on="photographer", right_index=True)
    rows = []
    for min_score in (0.5, 0.6, 0.7, 0.8, 0.9):
        for margin in (0.0, 0.15):
            second = d["second_best"].fillna(0).astype(float)
            score = d["score"].astype(float)
            ok = d["score"].notna() & (score >= min_score) & (score - second >= margin)
            right = ok & (d["wikidata"] == d["truth"])
            rows.append(
                {
                    "min_score": min_score,
                    "margin": margin,
                    "names": len(d),
                    "linked_pct": round(100 * ok.mean(), 1),
                    "precision_pct": round(100 * right.sum() / max(ok.sum(), 1), 1),
                    "recall_pct": round(100 * right.mean(), 1),
                    "wrong": int((ok & ~right).sum()),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    folder = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    ia.configure(contact=CONTACT, progress=False)
    warnings.simplefilter("ignore")
    ref = reference(folder, n)
    truth = ref.set_index("photographer")["truth"]
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    summaries = []
    for condition, table in (
        ("name and life dates", ref),
        ("name only", ref.assign(photographer_birth=None, photographer_death=None)),
    ):
        links = ia.link_makers(table.drop(columns="truth"))
        tag = "dates" if "dates" in condition else "name"
        detail = links.merge(truth.rename("truth"), left_on="photographer", right_index=True)
        detail["correct"] = detail["wikidata"] == detail["truth"]
        detail.drop(columns=[c for c in detail.columns if c.startswith("_")]).to_csv(
            out / f"makers_nga_{tag}.csv", index=False, lineterminator="\n"
        )
        s = evaluate(links, truth)
        s.insert(0, "condition", condition)
        summaries.append(s)
        print(condition)
        print(s.to_string(index=False))
    pd.concat(summaries).to_csv(out / "makers_nga_summary.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
