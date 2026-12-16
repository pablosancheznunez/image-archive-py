"""Write the example notebooks from the cells below.

Run ``python notebooks/make_notebooks.py`` after changing a cell, then run the
notebooks (``pytest --nbmake notebooks`` or by hand) before committing.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
REPO = "pablosancheznunez/image-archives-py"
INSTALL = (
    "# On Colab or a fresh environment: install image-archives with the notebook extras.\n"
    '%pip install -q "image-archives[notebook]"'
)
SETUP = (
    "import image_archives as ia\n"
    "\n"
    "# Archives ask harvesters to say who they are: put your e-mail or web page here.\n"
    'ia.configure(contact=None, cache="~/.cache/image-archives", workers=4)'
)


def badge(name: str) -> str:
    url = f"https://colab.research.google.com/github/{REPO}/blob/main/notebooks/{name}"
    return f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})"


NOTEBOOKS: dict[str, list[tuple[str, str]]] = {
    "01_first_steps.ipynb": [
        (
            "md",
            "# First steps with image-archives\n\n{badge}\n\n"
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
            'photos = ia.example()\nphotos[["photo_id", "title", "date_text", "date_start", "process", '
            '"reuse"]].head()',
        ),
        ("code", "ia.show_grid(photos, n=20)"),
        (
            "md",
            "## Visual measures\n\n`features()` reads every image once and computes tone, colour, "
            "composition and quality measures. Images whose rights are unclear are read only in memory, and "
            "only with a `legal_basis`.",
        ),
        (
            "code",
            "measures = ia.features(photos)\nstudy = ia.analysis_table(photos, measures)\n"
            'study[["photo_id", "process", "brightness", "contrast", "colourfulness", "colour_mode"]].head()',
        ),
        (
            "md",
            "## Looking at the whole collection\n\nA montage ordered by date, and an *image plot* where each "
            "photograph is placed by its date and brightness.",
        ),
        ("code", 'ia.montage(study, sort_by="date_start", columns=10, thumb=96)'),
        ("code", 'ia.image_plot(study, "date_start", "brightness", width=1100, height=600)'),
        ("code", 'ia.timeline(photos, by="process");'),
        ("code", 'ia.palette_strip(study, sort_by="date_start", width=500, row=14)'),
        ("md", "## Comparing groups\n\nMeans and spreads of the measures by period, process or source."),
        ("code", 'ia.compare_features(photos, measures, by="process").round(2)'),
        (
            "md",
            "## Saving\n\nThe table, the measures and a data dictionary, ready for R, SPSS or a repository.",
        ),
        ("code", 'ia.export(study, "first_steps.csv")'),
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
            'tables = [ia.search(s, query, max_results=60) for s in ("met", "aic", "cma")]\n'
            "photos = ia.combine(*tables)\n"
            'photos.groupby("source").size()',
        ),
        ("md", "## What each museum holds\n\nPeriods, processes and makers, by source."),
        ("code", 'comp = ia.composition(photos, by="source")\ncomp'),
        ("code", "comp.processes"),
        ("code", 'ia.timeline(photos, by="source");'),
        (
            "md",
            "## Openness\n\nWhich images can be reused, and which are probably in the public domain but "
            "not shared as such.",
        ),
        ("code", 'ia.openness(photos, by="source").reuse'),
        (
            "md",
            "## Visual measures\n\nOnly open images are analysed here; to include others, pass a "
            "`legal_basis` (for example the text-and-data-mining exception that applies to you).",
        ),
        (
            "code",
            'measures = ia.features(photos)\nia.compare_features(photos, measures, by="source").round(2)',
        ),
        (
            "code",
            "study = ia.analysis_table(photos, measures)\n"
            'ia.montage(study, sort_by="brightness", columns=15, thumb=72)',
        ),
        ("code", 'ia.image_plot(study, "date_start", "colourfulness", width=1100, height=600)'),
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
            'photos = ia.combine(\n    ia.search("met", "street", max_results=80),\n'
            '    ia.search("aic", "street", max_results=80),\n)\n'
            'photos["photographer"].value_counts().head(10)',
        ),
        (
            "md",
            "## Proposing links\n\nEvery distinct name gets the best Wikidata person, with a score and the "
            "reasons for it. Names are `linked`, `ambiguous` or `not found`.",
        ),
        ("code", 'links = ia.link_makers(photos)\nlinks["status"].value_counts()'),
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
            "photos = ia.fill_makers(photos, links)\n"
            'rep = ia.representation(photos, by="source", attribute="gender")\nrep',
        ),
        ("code", "rep.by_group"),
        ("code", 'ia.representation(photos, by="decade", attribute="nationality")'),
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
            'photos = ia.combine(*[ia.search(s, query, max_results=50) for s in ("met", "aic", "cma")])\n'
            'photos.groupby("source").size()',
        ),
        (
            "md",
            "`robust=True` also finds copies that are cropped or framed by a margin; `verify=True` compares "
            "each pair pixel by pixel and drops different photographs whose hashes happen to be close. In the "
            "validation (2,000 images of the National Gallery of Art) this finds 84% of altered copies with 6 "
            "false pairs per million, against 69% and 1,344 with the hash alone.",
        ),
        ("code", "pairs = ia.duplicates(photos, robust=True, verify=True)\npairs.head(20)"),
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
            'ia.montage(side_by_side.reset_index(), columns=2, thumb=150) if len(order) else "No copies found"',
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
            "## Award winners\n\n`ia.AWARDS` lists the awards that can be named; any Wikidata identifier works too.",
        ),
        ("code", "sorted(ia.AWARDS)"),
        (
            "code",
            "import pandas as pd\n\n"
            'names = ["world_press_photo", "international_photography_awards", "pulitzer_feature_photography",\n'
            '         "robert_capa_gold_medal", "hasselblad", "premio_nacional_fotografia"]\n'
            "winners = pd.concat([ia.awards(a) for a in names], ignore_index=True)\n"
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
            'magnum = ia.members("magnum")\n'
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
            'found = ia.combine(*[ia.search(s, name, max_results=10) for s in ("getty", "met")\n'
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
            'wpp = ia.web("world_press_photo", years=[2025], max_results=12,\n'
            '               contact="https://github.com/pablosancheznunez/image-archives-py", legal_basis=basis)\n'
            'wpp[["title", "photographer", "award", "country", "camera"]]',
        ),
        (
            "code",
            "# The World Press Photo region, from the award\n"
            'wpp["region"] = wpp["award"].str.extract(r"Contest - (.+?)(?: - (?:Singles|Stories|Long-Term Projects|Open Format))?$",\n'
            "                                     expand=False)\n"
            "measures = ia.features(wpp, legal_basis=basis)  # in memory only\n"
            "# Few photographs per region: the bootstrap gives intervals within the values observed\n"
            'ia.compare_features(wpp, measures, by="region", variables=["brightness", "colourfulness"],\n'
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
            'words = ia.text(wpp, by="region")\n'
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
            'nga = ia.bulk("nga")\n'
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
            "comp = ia.composition(nga)\ncomp.process_timeline.head(15)",
        ),
        ("code", 'ia.timeline(nga, by="process")'),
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
            'rep = ia.representation(nga, attribute="nationality")\nprint(rep.notes)\nrep.overall.head(10)',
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
            'open_["decade"] = ia.decade(open_)\n'
            'sample = open_.groupby("decade", group_keys=False).apply(lambda g: g.sample(min(len(g), 20), random_state=1))\n'
            "measures = ia.features(sample)\n"
            'ia.compare_features(sample, measures, by="decade", variables=["brightness", "colourfulness"],\n'
            '                      ci="bootstrap", min_n=5).round(2)',
        ),
        ("code", 'ia.image_plot(sample.merge(measures, on="photo_id"), "date_start", "brightness")'),
        (
            "md",
            "## 5. The same image twice?\n\nMuseums often hold several prints of one negative. Pairs that "
            "pass the pixel check are worth a look.",
        ),
        ("code", "ia.duplicates(sample, robust=True, verify=True)"),
        (
            "md",
            "## 6. Share the study\n\nA map of the sample, and a data package with a datasheet, ready to "
            "deposit with the paper.",
        ),
        (
            "code",
            'ia.explore(sample, "nga_map.html", measures=measures, colour_by="process",\n'
            '             title="Open photographs of the National Gallery of Art")',
        ),
        (
            "code",
            "ia.package(\n"
            '    nga, "nga_processes",\n'
            '    title="Photographic processes at the National Gallery of Art",\n'
            '    description="All photographs of the NGA, with tone and colour measured on a sample of open images.",\n'
            "    analyses=[comp, rep],\n"
            "    measures=measures,\n"
            ")",
        ),
    ],
    "08_a_study_of_photojournalism_contests.ipynb": [
        (
            "md",
            "# A study of photojournalism contests\n\n{badge}\n\n"
            "A complete study, from data to manuscript: who wins the Pulitzer Prizes for photography and "
            "Pictures of the Year, how concentrated the prizes are among outlets and agencies, whether that "
            "changed over time, and what the World Press Photo winners show, coded with a codebook by two "
            "coders and checked for reliability. Every step writes what an article needs: the sample, the "
            "tests, the reliability and the methods section with its references.",
        ),
        ("code", INSTALL.replace("[notebook]", "[notebook,stats]")),
        ("code", SETUP),
        (
            "md",
            "## 1. The awards\n\n`winners()` reads the list of winners of each contest, one row per award, with "
            "the photographer, the outlet and the citation. The Pulitzer lists come from Wikipedia's tables, "
            "Pictures of the Year from its own archive.",
        ),
        ("code", "ia.CONTESTS"),
        (
            "code",
            "import pandas as pd\n\n"
            'pulitzer = pd.concat([ia.winners(c) for c in ("pulitzer_photography", "pulitzer_feature_photography",\n'
            '                                               "pulitzer_breaking_news_photography")], ignore_index=True)\n'
            'poy = ia.winners("pictures_of_the_year", years=range(2020, 2024))  # the years poy.org lists\n'
            'pulitzer.groupby("contest")["year"].agg(["min", "max", "size"])',
        ),
        (
            "md",
            "## 2. Who wins?\n\n`contest_summary()` measures concentration among outlets (Herfindahl-Hirschman "
            "index, 0-10,000), the share of the leading outlet, of agencies, of awards to a whole staff, and of "
            "photographers who win more than once.",
        ),
        (
            "code",
            'by_decade = ia.contest_summary(pulitzer, by="decade")\n'
            'by_decade[["contest", "decade", "awards", "hhi_outlets", "agency_share", "staff_share", "repeat_share"]]',
        ),
        ("code", 'ia.contest_summary(poy, by="category").sort_values("awards", ascending=False).head(10)'),
        (
            "md",
            "## 3. Did it change?\n\nThe share of awards that go to news agencies, year by year: Mann-Kendall test "
            "for a monotonic trend (with Sen's slope) and change points chosen by BIC.",
        ),
        (
            "code",
            'yearly = (pulitzer.assign(agency=pulitzer["outlet_type"].eq("agency"))\n'
            '          .groupby("year")["agency"].mean())\n'
            "ia.mann_kendall(yearly)",
        ),
        ("code", "ia.change_points(yearly, max_points=2, min_size=8)"),
        (
            "code",
            "# Is the type of outlet associated with the category? Cramer's V with Bergsma's correction\n"
            'recent = pulitzer[pulitzer["year"] >= 1968]\n'
            'ia.cramers_v(recent["contest"], recent["outlet_type"].fillna("unknown"))',
        ),
        (
            "md",
            "## 4. The World Press Photo winners\n\nThe contest's site gives the winning photographs since 2022. "
            "They are in copyright: `web()` checks robots.txt and text and data mining reservations, identifies "
            "you, and the images are analysed only with a legal basis, in memory.",
        ),
        (
            "code",
            'basis = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"\n'
            'wpp = ia.web("world_press_photo", years=[2023, 2024, 2025],\n'
            '             contact="https://github.com/pablosancheznunez/image-archives-py", legal_basis=basis)\n'
            'wpp["region"] = wpp["award"].str.extract(r"Contest - (.+?)(?: - (?:Singles|Stories|Long-Term Projects|Open Format))?$",\n'
            "                                     expand=False)\n"
            'wpp.groupby("region").size()',
        ),
        (
            "md",
            "## 5. A sample to code\n\nA stratified sample by region, with the same number per region so that "
            "small regions can be compared; `weight` restores the population's proportions in estimates.",
        ),
        (
            "code",
            'sample = ia.stratified_sample(wpp, by="region", n=36, allocation="equal", minimum=3)\n'
            'ia.representativeness(sample, wpp, "region", weight="weight")',
        ),
        (
            "md",
            "## 6. A codebook\n\nEach variable has a definition and values. The same codebook makes the coding "
            "sheets, checks the codes and writes the prompt for a model.",
        ),
        (
            "code",
            "book = ia.codebook({\n"
            '    "scene": {"question": "What kind of scene is mainly shown?",\n'
            '              "categories": ["conflict", "protest", "disaster", "migration", "daily life",\n'
            '                             "portrait", "nature", "other"]},\n'
            '    "people": {"question": "How many people are clearly visible?",\n'
            '               "categories": ["none", "one", "two to five", "more than five"], "level": "ordinal"},\n'
            '    "victim": {"question": "Is someone shown injured, dead or grieving?", "categories": ["yes", "no"]},\n'
            '    "distance": {"question": "Shot scale of the main subject",\n'
            '                 "categories": {"close": "head and shoulders or closer", "medium": "waist up to full body",\n'
            '                                "wide": "people small in their surroundings"}, "level": "ordinal"},\n'
            '}, title="World Press Photo winners", version="1")\n'
            "book.to_frame()",
        ),
        (
            "code",
            "# One sheet per coder, in a different order each; CSV opens in Excel or LibreOffice (.xlsx needs openpyxl)\n"
            'ia.coding_sheet(sample, book, "coding/coder_a.csv", coder="A", seed=1)\n'
            'ia.coding_sheet(sample, book, "coding/coder_b.csv", coder="B", seed=2)',
        ),
        (
            "md",
            "## 7. Reliability\n\nOnce both sheets are filled in, `read_codes()` reads them, checks every value "
            "against the codebook, and `reliability()` gives Krippendorff's alpha with a bootstrap interval "
            "for each variable (0.80 or more: reliable; 0.667 to 0.80: tentative).",
        ),
        (
            "code",
            'codes = ia.read_codes(["coding/coder_a.csv", "coding/coder_b.csv"], book=book)\n'
            "rel = ia.reliability(codes, book=book)\n"
            "rel",
        ),
        (
            "md",
            "Optionally, a model can code the same images as a third coder; `compare_coders()` says how far it "
            'agrees with the people. It needs `pip install "image-archives[models]"` and an Anthropic key, and '
            "is a check, not a replacement for the coders.",
        ),
        (
            "code",
            "# model = ia.code_model(sample, book, legal_basis=basis)\n"
            '# ia.compare_coders(pd.concat([codes, model]), candidate="claude-opus-5-5", reference=["A", "B"])',
        ),
        (
            "md",
            "## 8. Methods and references\n\n`methods_text()` writes the methods section from what was done: "
            "sources, dates, sample, reliability, rights. `bibliography()` writes the BibTeX for the methods "
            "and for every source.",
        ),
        ("code", "print(ia.methods_text(wpp, sample=sample, reliability=rel, width=90))"),
        (
            "code",
            'print(ia.bibliography(wpp, uses=["reliability", "trend", "change_points", "effect_sizes"])[:1200])',
        ),
    ],
    "05_write_a_connector.ipynb": [
        (
            "md",
            "# Adding an archive: writing a connector\n\n{badge}\n\n"
            "image-archives reads any IIIF manifest, any OAI-PMH repository and any folder of images. For an "
            "archive with its own API, a connector of a few lines makes it searchable with `search()` like "
            "the built-in ones. Share it as a package and other researchers get it with `pip install`.",
        ),
        ("code", INSTALL),
        ("code", SETUP),
        (
            "md",
            "## A connector is a function\n\nIt takes the query and some options and returns rows with "
            "columns of the schema. `source_id` is required; `date_text`, `rights_text` and "
            "`process_text` are normalised for you. Requests go through `ia.http.get_json`, which "
            "identifies you, spaces requests to each host, caches and retries.",
        ),
        (
            "code",
            "from urllib.parse import quote\n\n\ndef search_cma_prints(query, max_results=100, delay=0.5):\n"
            '    url = (\n        "https://openaccess-api.clevelandart.org/api/artworks/"\n'
            "        f\"?type=Print&has_image=1&limit={max_results}&q={quote(query or '')}\"\n    )\n"
            "    data = ia.http.get_json(url, delay=delay)\n"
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
            'ia.register_source(id="cma-prints", search=search_cma_prints, name="Cleveland prints")\n'
            'ia.search("cma-prints", "harbour", max_results=10)[["photo_id", "title", "date_start", '
            '"reuse"]]',
        ),
        (
            "md",
            "## Sharing it\n\nPut the function in a package and declare it in its `pyproject.toml`:\n\n"
            '```toml\n[project.entry-points."image_archives.sources"]\n'
            'cma-prints = "my_package:connector"\n```\n\n'
            'where `connector = ia.Connector(id="cma-prints", search=search_cma_prints, name=...)`. '
            'After `pip install my-package`, `ia.search("cma-prints", ...)` works everywhere and '
            "`ia.sources()` lists it. See *Writing a connector* in the documentation.",
        ),
        ("code", "ia.sources().tail(3)"),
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
