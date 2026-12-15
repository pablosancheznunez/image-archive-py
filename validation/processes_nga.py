"""Validate classify_process() against the techniques catalogued by the National Gallery of Art.

The National Gallery of Art (Washington) describes each photograph twice: a
free-text medium ("Gelatin silver print, printed 1970s") and a technique
term chosen by its cataloguers from a controlled list. classify_process()
reads only the free text; the catalogued technique is the reference.

    python validation/processes_nga.py FOLDER_WITH_NGA_FILES

FOLDER_WITH_NGA_FILES holds objects.csv and objects_terms.csv from
https://github.com/NationalGalleryOfArt/opendata. Results go to
validation/results/.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

import archive_image as aimg

HERE = Path(__file__).parent

# Catalogued technique -> accepted process identifiers of archive-image.
REFERENCE = {
    "gelatin silver print": {"gelatin_silver"},
    "inkjet print": {"inkjet"},
    "ink jet print": {"inkjet"},
    "albumen silver print": {"albumen"},
    "chromogenic print": {"chromogenic"},
    "collotype": {"collotype"},
    "platinum print": {"platinum"},
    "photogravure": {"photogravure"},
    "heliogravure": {"photogravure"},
    "palladium print": {"palladium"},
    "platinum/palladium print": {"platinum", "palladium"},
    "salted paper print": {"salted_paper"},
    "Polaroid": {"instant"},
    "Polacolor": {"instant"},
    "silver dye bleach print": {"silver_dye_bleach"},
    "daguerreotype": {"daguerreotype"},
    "dye imbibition print": {"dye_transfer"},
    "dye transfer print": {"dye_transfer"},
    "ambrotype": {"ambrotype"},
    "tintype": {"tintype"},
    "cyanotype": {"cyanotype"},
    "printed-out print": {"printing_out_paper"},
    "Autochrome": {"autochrome"},
    "carbon print": {"carbon", "carbro"},  # carbro is a carbon process
    "woodburytype": {"woodburytype"},
    "gum bichromate print": {"gum_bichromate"},
    "bromoil print": {"bromoil"},
}


def main() -> None:
    folder = Path(sys.argv[1])
    objects = pd.read_csv(folder / "objects.csv", dtype=str, usecols=["objectid", "classification", "medium"])
    objects = objects[objects["classification"] == "Photograph"]
    terms = pd.read_csv(folder / "objects_terms.csv", dtype=str)
    terms = terms[(terms["termtype"] == "Technique") & terms["objectid"].isin(objects["objectid"])]
    known = terms[terms["term"].isin(REFERENCE)]
    # Objects catalogued with exactly one technique that has a counterpart.
    single = known.groupby("objectid")["term"].agg(list)
    single = single[single.map(len) == 1].map(lambda x: x[0])
    d = objects.set_index("objectid").join(single.rename("technique"), how="inner")
    d["process"] = aimg.classify_process(d["medium"])["process"].to_numpy()
    d["recognised"] = d["process"].notna()
    d["correct"] = [p in REFERENCE[t] for p, t in zip(d["process"], d["technique"], strict=True)]

    rows = []
    for t, g in d.groupby("technique"):
        rec = g["recognised"]
        rows.append(
            {
                "technique": t,
                "photographs": len(g),
                "recognised_pct": round(100 * rec.mean(), 1),
                "correct_of_recognised_pct": round(100 * g.loc[rec, "correct"].mean(), 1)
                if rec.any()
                else None,
            }
        )
    per = pd.DataFrame(rows).sort_values("photographs", ascending=False)
    # Precision per predicted process: of the photographs given a process, how many are right.
    prec = (
        d[d["recognised"]]
        .groupby("process")["correct"]
        .agg(predicted="size", precision_pct=lambda s: round(100 * s.mean(), 1))
        .reset_index()
        .sort_values("predicted", ascending=False)
    )
    rec = d["recognised"]
    summary = pd.DataFrame(
        [
            {
                "photographs": len(d),
                "techniques": d["technique"].nunique(),
                "recognised_pct": round(100 * rec.mean(), 1),
                # "Contact sheet" names a format, not a process: leaving it unclassified is right.
                "recognised_without_contact_sheets_pct": round(
                    100 * rec[~d["medium"].str.contains("contact sheet", case=False, na=False)].mean(), 1
                ),
                "accuracy_of_recognised_pct": round(100 * d.loc[rec, "correct"].mean(), 1),
                "accuracy_overall_pct": round(100 * d["correct"].mean(), 1),
                "macro_recall_pct": round(float(d.groupby("technique")["correct"].mean().mean() * 100), 1),
            }
        ]
    )
    errors = d[rec & ~d["correct"]][["medium", "technique", "process"]]
    missed = d[~rec]["medium"].value_counts().head(30).rename_axis("medium").reset_index(name="n")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    summary.to_csv(out / "processes_nga_summary.csv", index=False, lineterminator="\n")
    per.to_csv(out / "processes_nga_by_technique.csv", index=False, lineterminator="\n")
    prec.to_csv(out / "processes_nga_precision.csv", index=False, lineterminator="\n")
    errors.value_counts().head(40).rename("n").reset_index().to_csv(
        out / "processes_nga_errors.csv", index=False, lineterminator="\n"
    )
    missed.to_csv(out / "processes_nga_missed.csv", index=False, lineterminator="\n")
    print(summary.to_string(index=False))
    print(per.to_string(index=False))
    print(prec.to_string(index=False))
    print(errors.value_counts().head(15).to_string())
    print(missed.head(15).to_string(index=False))


if __name__ == "__main__":
    main()
