"""Write the example notebooks from the cells below.

Run ``python notebooks/make_notebooks.py`` after changing a cell, then run the
notebooks (``pytest --nbmake notebooks`` or by hand) before committing.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
REPO = "pablosancheznunez/archive-image"
INSTALL = (
    "# On Colab or a fresh environment: install archive-image with the notebook extras.\n"
    f'%pip install -q "archive-image[notebook] @ git+https://github.com/{REPO}"'
)
SETUP = (
    "import archive_image as aimg\n"
    "\n"
    "# Archives ask harvesters to say who they are: put your e-mail or web page here.\n"
    'aimg.configure(contact=None, cache="~/.cache/archive-image", workers=4)'
)


def badge(name: str) -> str:
    url = f"https://colab.research.google.com/github/{REPO}/blob/main/notebooks/{name}"
    return f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})"


NOTEBOOKS: dict[str, list[tuple[str, str]]] = {
    "01_first_steps.ipynb": [
        (
            "md",
            "# First steps with archive-image\n\n{badge}\n\n"
            "This notebook uses the 20 public-domain photographs that come with the package, so it works "
            "offline. It shows the common table, the visual measures and the ways of looking at a collection.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "md",
            "## The common table\n\nEvery source, whether an API, a IIIF manifest, an OAI-PMH repository or "
            "a folder, gives the same 82 columns. Dates, processes and rights are normalised; the original "
            "text is kept next to them.",
        ),
        (
            "code",
            'photos = aimg.example()\nphotos[["photo_id", "title", "date_text", "date_start", "process", '
            '"reuse"]].head()',
        ),
        ("code", "aimg.show_grid(photos, n=20)"),
        (
            "md",
            "## Visual measures\n\n`features()` reads every image once and computes tone, colour, "
            "composition and quality measures. Images whose rights are unclear are read only in memory, and "
            "only with a `legal_basis`.",
        ),
        (
            "code",
            "measures = aimg.features(photos)\nstudy = aimg.analysis_table(photos, measures)\n"
            'study[["photo_id", "process", "brightness", "contrast", "colourfulness", "colour_mode"]].head()',
        ),
        (
            "md",
            "## Looking at the whole collection\n\nA montage ordered by date, and an *image plot* where each "
            "photograph is placed by its date and brightness.",
        ),
        ("code", 'aimg.montage(study, sort_by="date_start", columns=10, thumb=96)'),
        ("code", 'aimg.image_plot(study, "date_start", "brightness", width=1100, height=600)'),
        ("code", 'aimg.timeline(photos, by="process");'),
        ("code", 'aimg.palette_strip(study, sort_by="date_start", width=500, row=14)'),
        ("md", "## Comparing groups\n\nMeans and spreads of the measures by period, process or source."),
        ("code", 'aimg.compare_features(photos, measures, by="process").round(2)'),
        (
            "md",
            "## Saving\n\nThe table, the measures and a data dictionary, ready for R, SPSS or a repository.",
        ),
        ("code", 'aimg.export(study, "first_steps.csv")'),
    ],
    "02_compare_museums.ipynb": [
        (
            "md",
            "# Comparing museum collections\n\n{badge}\n\n"
            "How do the photographs that three museums share openly differ? This notebook searches the "
            "Metropolitan Museum of Art, the Art Institute of Chicago and the Cleveland Museum of Art "
            "through their public APIs, puts the results in one table and compares them.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "md",
            "## Searching\n\nThe same query in three archives. `search()` asks for photographs where the "
            "API allows it and keeps the full original record in `source_record`.",
        ),
        (
            "code",
            'query = "portrait"\n'
            'tables = [aimg.search(s, query, max_results=60) for s in ("met", "aic", "cma")]\n'
            "photos = aimg.combine(*tables)\n"
            'photos.groupby("source").size()',
        ),
        ("md", "## What each museum holds\n\nPeriods, processes and makers, by source."),
        ("code", 'comp = aimg.composition(photos, by="source")\ncomp'),
        ("code", "comp.processes"),
        ("code", 'aimg.timeline(photos, by="source");'),
        (
            "md",
            "## Openness\n\nWhich images can be reused, and which are probably in the public domain but "
            "not shared as such.",
        ),
        ("code", 'aimg.openness(photos, by="source").reuse'),
        (
            "md",
            "## Visual measures\n\nOnly open images are analysed here; to include others, pass a "
            "`legal_basis` (for example the text-and-data-mining exception that applies to you).",
        ),
        (
            "code",
            'measures = aimg.features(photos)\naimg.compare_features(photos, measures, by="source").round(2)',
        ),
        (
            "code",
            "study = aimg.analysis_table(photos, measures)\n"
            'aimg.montage(study, sort_by="brightness", columns=15, thumb=72)',
        ),
        ("code", 'aimg.image_plot(study, "date_start", "colourfulness", width=1100, height=600)'),
    ],
    "03_who_made_the_photographs.ipynb": [
        (
            "md",
            "# Who made the photographs? Linking makers to Wikidata\n\n{badge}\n\n"
            "Archives describe photographers unevenly. Linking names to Wikidata gives gender, nationality "
            "and life dates in the same form for every archive, which studies of representation need.\n\n"
            "Wikidata is edited by volunteers and covers some photographers much better than others. "
            "Report the share of makers that could be linked, and check a sample of links by hand.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "code",
            'photos = aimg.combine(\n    aimg.search("met", "street", max_results=80),\n'
            '    aimg.search("aic", "street", max_results=80),\n)\n'
            'photos["photographer"].value_counts().head(10)',
        ),
        (
            "md",
            "## Proposing links\n\nEvery distinct name gets the best Wikidata person, with a score and the "
            "reasons for it. Names are `linked`, `ambiguous` or `not found`.",
        ),
        ("code", 'links = aimg.link_makers(photos)\nlinks["status"].value_counts()'),
        ("code", 'links.sort_values("images", ascending=False).head(15)'),
        (
            "md",
            "## Reviewing\n\nLook at the ambiguous names; accept a link by setting its status to "
            "`linked`, or reject one by setting it to anything else. Keep the reviewed table with your "
            "data.",
        ),
        ("code", 'links[links["status"] == "ambiguous"].head(10)'),
        (
            "code",
            '# links.loc[links["photographer"] == "...", "status"] = "linked"\n'
            'links.to_csv("maker_links.csv", index=False)',
        ),
        ("md", "## Filling the table\n\nOnly empty fields are filled: what the archive recorded is kept."),
        (
            "code",
            "photos = aimg.fill_makers(photos, links)\n"
            'rep = aimg.representation(photos, by="source", attribute="gender")\nrep',
        ),
        ("code", "rep.by_group"),
        ("code", 'aimg.representation(photos, by="decade", attribute="nationality")'),
    ],
    "04_same_image_in_several_archives.ipynb": [
        (
            "md",
            "# The same image in several archives\n\n{badge}\n\n"
            "Famous photographs are held, and published, by many institutions, often as different prints. "
            "Perceptual hashes find copies even when they were scanned, cropped or resized differently.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "code",
            'query = "Julia Margaret Cameron"\n'
            'photos = aimg.combine(*[aimg.search(s, query, max_results=50) for s in ("met", "aic", "cma")])\n'
            'photos.groupby("source").size()',
        ),
        (
            "md",
            "`robust=True` also finds copies that are cropped or framed by a margin; `verify=True` compares "
            "each pair pixel by pixel and drops different photographs whose hashes happen to be close. In the "
            "validation (2,000 images of the National Gallery of Art) this finds 84% of altered copies with 6 "
            "false pairs per million, against 69% and 1,344 with the hash alone.",
        ),
        ("code", "pairs = aimg.duplicates(photos, robust=True, verify=True)\npairs.head(20)"),
        (
            "md",
            "## Looking at the pairs\n\nEach row shows one pair, closest first. `distance` counts the bits (of 64) "
            "in which the two hashes differ, and `similarity` is the correlation of the two images once "
            "aligned (1 is identical). Pairs near the thresholds are worth checking by eye.",
        ),
        (
            "code",
            'order = pairs.sort_values("distance")\n'
            'by_id = photos.set_index("photo_id")\n'
            "side_by_side = by_id.loc[\n"
            '    [i for a, b in zip(order["photo_id_a"], order["photo_id_b"], strict=True) for i in (a, b)]\n'
            "]\n"
            'aimg.montage(side_by_side.reset_index(), columns=2, thumb=150) if len(order) else "No copies found"',
        ),
        ("code", 'close = pairs[pairs["distance"] <= 4]\nclose'),
        (
            "md",
            "## What the archives say about the same image\n\nDates, titles, processes and rights for the "
            "same photograph often disagree. Here are the records of each close pair.",
        ),
        (
            "code",
            'cols = ["photo_id", "title", "date_text", "process", "rights_label"]\n'
            'for a, b in zip(close["photo_id_a"], close["photo_id_b"], strict=True):\n'
            "    display(by_id.loc[[a, b], cols[1:]])",
        ),
    ],
    "06_awards_agencies_and_press_photography.ipynb": [
        (
            "md",
            "# Awards, agencies and press photography\n\n{badge}\n\n"
            "Who wins photography awards, and who belongs to the great agencies? Wikidata records award "
            "winners and agency members, with gender, citizenship and life dates. This notebook compares "
            "them, and then reads the World Press Photo contest itself, responsibly.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "md",
            "## Award winners\n\n`aimg.AWARDS` lists the awards that can be named; any Wikidata identifier works too.",
        ),
        ("code", "sorted(aimg.AWARDS)"),
        (
            "code",
            "import pandas as pd\n\n"
            'names = ["world_press_photo", "international_photography_awards", "pulitzer_feature_photography",\n'
            '         "robert_capa_gold_medal", "hasselblad", "premio_nacional_fotografia"]\n'
            "winners = pd.concat([aimg.awards(a) for a in names], ignore_index=True)\n"
            'winners.groupby("award").size()',
        ),
        (
            "md",
            "## Who wins?\n\nShare of women among winners by award and decade. Wikidata's coverage is uneven, so "
            "read these as the record of what Wikidata knows, and report it so.",
        ),
        (
            "code",
            'winners["decade"] = (winners["year"] // 10 * 10).astype("Int64")\n'
            'share = (winners.assign(woman=winners["gender"].eq("female"))\n'
            '         .groupby(["award", "decade"])["woman"].agg(["mean", "size"]).round(2))\n'
            "share",
        ),
        (
            "md",
            "## Members of agencies\n\nMagnum keeps its archive closed to automated access, but who joined, and when, is public.",
        ),
        (
            "code",
            'magnum = aimg.members("magnum")\n'
            'magnum[["person", "start", "gender", "citizenship", "birth"]].head(20)',
        ),
        (
            "code",
            'magnum.assign(decade=magnum["start"] // 10 * 10).groupby("decade")["gender"].value_counts().unstack(fill_value=0)',
        ),
        (
            "md",
            "## Their work in open collections\n\nMany agency photographers are in museum collections. "
            "Searching the Getty and the Met for a few of them gives images that can be analysed.",
        ),
        (
            "code",
            'found = aimg.combine(*[aimg.search(s, name, max_results=10) for s in ("getty", "met")\n'
            '                       for name in magnum["person"].head(3)])\n'
            'found[["photo_id", "title", "photographer", "date_text", "reuse"]]',
        ),
        (
            "md",
            "## The World Press Photo contest\n\nThe contest's own site lists the winners since 2022, with "
            "captions, stories and camera data. `web()` reads it responsibly: it checks robots.txt and text "
            "and data mining reservations, identifies you, waits five seconds between pages, and records your "
            "legal basis in every row. Images are in copyright: they are analysed only with a legal basis, in "
            "memory.",
        ),
        (
            "code",
            'basis = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"\n'
            "# contact: your e-mail or web page (required)\n"
            'wpp = aimg.web("world_press_photo", years=[2025], max_results=12,\n'
            '               contact="https://github.com/pablosancheznunez/archive-image", legal_basis=basis)\n'
            'wpp[["title", "photographer", "award", "country", "camera"]]',
        ),
        (
            "code",
            "# The World Press Photo region, from the award\n"
            'wpp["region"] = wpp["award"].str.extract(r"Contest - ([^,]+)", expand=False)\n'
            "measures = aimg.features(wpp, legal_basis=basis)  # in memory only\n"
            "# Few photographs per region: the bootstrap gives intervals within the values observed\n"
            'aimg.compare_features(wpp, measures, by="region", variables=["brightness", "colourfulness"],\n'
            '                      ci="bootstrap").round(2)',
        ),
        (
            "md",
            "## What the stories talk about\n\n"
            "Captions, stories and jury comments are text. `text()` finds the most frequent terms, the words that "
            "characterise each group (log-likelihood G2) and the share of photographs that mention each theme "
            "(conflict, migration, protest, climate...). Dictionaries count words; read a sample before "
            "concluding anything.",
        ),
        (
            "code",
            'words = aimg.text(wpp, by="region")\n'
            'words.themes_by_group[["group", "photographs", "conflict", "migration", "protest", "climate", "children"]]',
        ),
        ("code", "words.terms.head(15)"),
    ],
    "07_case_study_a_century_of_processes.ipynb": [
        (
            "md",
            "# Case study: a century of photographic processes at the National Gallery of Art\n\n{badge}\n\n"
            "A complete study, from question to deposited data. **Question:** when did each photographic "
            "process appear and fade in a national collection, and did prints become lighter and more "
            "colourful over time? The National Gallery of Art in Washington publishes its whole collection "
            "as open data (CC0): about 23,000 photographs, 2,800 of them with open images.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        ("md", "## 1. The collection\n\nThe four open data files (220 MB) are downloaded once and joined."),
        (
            "code",
            'nga = aimg.bulk("nga")\n'
            'print(len(nga), "photographs;", (nga["reuse"] == "open").sum(), "with open images")\n'
            'nga[["title", "photographer", "date_text", "process", "reuse"]].sample(5, random_state=1)',
        ),
        (
            "md",
            "## 2. Processes over time\n\nThe process is read from the museum's description of the medium "
            "(99.4% correct against its own catalogued techniques; see the validation page).",
        ),
        (
            "code",
            "comp = aimg.composition(nga)\ncomp.process_timeline.head(15)",
        ),
        ("code", 'aimg.timeline(nga, by="process")'),
        (
            "md",
            "Read `first` and `last` with care: a few artists still make daguerreotypes and ambrotypes today, "
            "so the median says more about when a process flourished. Records are the museum's own; it "
            "classifies a handful of other objects (a painting, a watercolour) as photographs, which "
            "`classify_process()` leaves without a process.",
        ),
        (
            "md",
            "## 3. Who are the photographers?\n\nThe museum links many photographers to Wikidata; "
            "`representation()` shows what is known and how much is missing.",
        ),
        (
            "code",
            'rep = aimg.representation(nga, attribute="nationality")\nprint(rep.notes)\nrep.overall.head(10)',
        ),
        (
            "md",
            "## 4. Tone and colour of the open images\n\nA sample of open images, at most 20 per decade, is "
            "measured. Groups are small, so the intervals are bootstrapped; groups under five photographs are "
            "flagged in `few` and should not be compared.",
        ),
        (
            "code",
            'open_ = nga[(nga["reuse"] == "open") & nga["date_start"].notna()].copy()\n'
            'open_["decade"] = aimg.decade(open_)\n'
            'sample = open_.groupby("decade", group_keys=False).apply(lambda g: g.sample(min(len(g), 20), random_state=1))\n'
            "measures = aimg.features(sample)\n"
            'aimg.compare_features(sample, measures, by="decade", variables=["brightness", "colourfulness"],\n'
            '                      ci="bootstrap", min_n=5).round(2)',
        ),
        ("code", 'aimg.image_plot(sample.merge(measures, on="photo_id"), "date_start", "brightness")'),
        (
            "md",
            "## 5. The same image twice?\n\nMuseums often hold several prints of one negative. Pairs that "
            "pass the pixel check are worth a look.",
        ),
        ("code", "aimg.duplicates(sample, robust=True, verify=True)"),
        (
            "md",
            "## 6. Share the study\n\nA map of the sample, and a data package with a datasheet, ready to "
            "deposit with the paper.",
        ),
        (
            "code",
            'aimg.explore(sample, "nga_map.html", measures=measures, colour_by="process",\n'
            '             title="Open photographs of the National Gallery of Art")',
        ),
        (
            "code",
            "aimg.package(\n"
            '    nga, "nga_processes",\n'
            '    title="Photographic processes at the National Gallery of Art",\n'
            '    description="All photographs of the NGA, with tone and colour measured on a sample of open images.",\n'
            "    analyses=[comp, rep],\n"
            "    measures=measures,\n"
            ")",
        ),
    ],
    "05_write_a_connector.ipynb": [
        (
            "md",
            "# Adding an archive: writing a connector\n\n{badge}\n\n"
            "archive-image reads any IIIF manifest, any OAI-PMH repository and any folder of images. For an "
            "archive with its own API, a connector of a few lines makes it searchable with `search()` like "
            "the built-in ones. Share it as a package and other researchers get it with `pip install`.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "md",
            "## A connector is a function\n\nIt takes the query and some options and returns rows with "
            "columns of the schema. `source_id` is required; `date_text`, `rights_text` and "
            "`process_text` are normalised for you. Requests go through `aimg.http.get_json`, which "
            "identifies you, spaces requests to each host, caches and retries.",
        ),
        (
            "code",
            "from urllib.parse import quote\n\n\ndef search_cma_prints(query, max_results=100, delay=0.5):\n"
            '    url = (\n        "https://openaccess-api.clevelandart.org/api/artworks/"\n'
            "        f\"?type=Print&has_image=1&limit={max_results}&q={quote(query or '')}\"\n    )\n"
            "    data = aimg.http.get_json(url, delay=delay)\n"
            '    for r in data.get("data", []):\n'
            '        images = r.get("images") or {}\n'
            "        yield {\n"
            '            "source_id": str(r["id"]),\n'
            '            "title": r.get("title"),\n'
            '            "date_text": r.get("creation_date"),\n'
            '            "rights_text": r.get("share_license_status"),\n'
            '            "process_text": r.get("technique"),\n'
            '            "url": r.get("url"),\n'
            '            "image_url": (images.get("web") or {}).get("url"),\n'
            '            "institution": "Cleveland Museum of Art",\n'
            "        }\n\n\n"
            'aimg.register_source(id="cma-prints", search=search_cma_prints, name="Cleveland prints")\n'
            'aimg.search("cma-prints", "harbour", max_results=10)[["photo_id", "title", "date_start", '
            '"reuse"]]',
        ),
        (
            "md",
            "## Sharing it\n\nPut the function in a package and declare it in its `pyproject.toml`:\n\n"
            '```toml\n[project.entry-points."archive_image.sources"]\n'
            'cma-prints = "my_package:connector"\n```\n\n'
            'where `connector = aimg.Connector(id="cma-prints", search=search_cma_prints, name=...)`. '
            'After `pip install my-package`, `aimg.search("cma-prints", ...)` works everywhere and '
            "`aimg.sources()` lists it. See *Writing a connector* in the documentation.",
        ),
        ("code", "aimg.sources().tail(3)"),
    ],
}


def cell(kind: str, text: str, name: str) -> dict:
    lines = text.replace("{badge}", badge(name)).splitlines(keepends=True)
    if kind == "md":
        return {"cell_type": "markdown", "metadata": {}, "source": lines}
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines}


def main() -> None:
    for name, cells in NOTEBOOKS.items():
        nb = {
            "cells": [cell(k, t, name) for k, t in cells],
            "metadata": {
                "colab": {"provenance": []},
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "language_info": {"name": "python"},
            },
            "nbformat": 4,
            "nbformat_minor": 5,
        }
        for i, c in enumerate(nb["cells"]):
            c["id"] = f"c{i:02d}"
        (HERE / name).write_text(
            json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
        print("wrote", name)


if __name__ == "__main__":
    main()
