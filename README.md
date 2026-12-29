# image-archive

[![CI](https://github.com/pablosancheznunez/image-archive-py/actions/workflows/ci.yml/badge.svg)](https://github.com/pablosancheznunez/image-archive-py/actions/workflows/ci.yml)
[![Docs](https://github.com/pablosancheznunez/image-archive-py/actions/workflows/docs.yml/badge.svg)](https://pablosancheznunez.com/image-archive-py/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/pablosancheznunez/image-archive-py/blob/main/LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%E2%80%933.14-blue)](https://github.com/pablosancheznunez/image-archive-py/blob/main/pyproject.toml)
[![PyPI](https://img.shields.io/pypi/v/image-archive)](https://pypi.org/project/image-archive/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25274619.svg)](https://doi.org/10.5281/zenodo.25274619)
[![ORCID](https://img.shields.io/badge/ORCID-0000--0001--7845--9506-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0000-0001-7845-9506)

**Study photographs from many archives as one collection.**

Each museum describes its photographs in its own way. image-archive puts them in
one table, with the same dates, processes and rights for all, and measures what
the images look like. It is for historians, curators and anyone who studies
images in quantity.

```python
import image_archive as ia

photos = ia.example()     # twenty photographs from three museums, in the package
photos[["title", "photographer", "date_text", "date_start", "process", "reuse"]]   # three of the rows:
```

| title | photographer | date_text | date_start | process | reuse |
| --- | --- | --- | --- | --- | --- |
| Two Plant Specimens | William Henry Fox Talbot | 1839 | 1839 | salted_paper | open |
| Georgia O'Keeffe | Alfred Stieglitz | 1919/20 | 1919 | platinum | open |
| Krishna's Butter Ball, Mahabalipuram | | c. 1900s | 1900 | printing_out_paper | open |

**Without programming**: `uvx --from "image-archive[app]" image-archive app` opens
the same analyses in the browser, in English or Spanish.

> Formerly `image-archives`: `pip install image-archive` and `import image_archive`.

## What it does

| Step | Functions |
| --- | --- |
| **Access** | `read_iiif()` (IIIF Presentation 2 and 3, collections and annotations), `harvest()` (OAI-PMH, resumable), `search()` (The Met, Art Institute of Chicago, Cleveland Museum of Art, J. Paul Getty Museum, Europeana, Smithsonian, Wikimedia Commons, Rijksmuseum, Internet Archive, DPLA, and any archive added with a [connector](https://pablosancheznunez.com/image-archive-py/connectors/)), `bulk()` (whole collection files of The Met, MoMA, Cleveland and the National Gallery of Art), `web()` (World Press Photo and any site with schema.org or Open Graph, with robots.txt and TDM checks), `awards()` and `members()` (award winners and agency photographers, such as IPA or Magnum, from Wikidata), `read_folder()` (local images with EXIF and a metadata CSV), `iiif_region()` (details of images) |
| **Harmonise** | One schema (`schema()`); dates such as *ca. 1936*, *1930s* or *s. XIX* parsed to year ranges; 27 photographic processes linked to the Getty AAT; rights statements classified as open, attribution, non-commercial, restricted or unknown |
| **Respect rights** | Images that are not open are analysed only with an explicit `legal_basis`, and only in memory; robots.txt and TDM reservations (`site_policy()`); polite, identified requests |
| **Measure images** | `features()` (tone, colour, palette, sharpness, composition), `qc()` (focus, motion blur, clipping), `vis()` (saliency, balance, clutter, colour harmony), `photo()` (tonal key, zones, depth of field), `duplicates()` (perceptual hashes across rotations, mirrors, crops and margins, verified pixel by pixel), `photo_people()` (faces detected, never identified, and shot scale), `embed()` (CLIP embeddings: search by text, similar images, clusters) |
| **Link makers** | `link_makers()` proposes a Wikidata person for every maker, with a score and reasons; `fill_makers()` adds gender, nationality, life dates and ULAN from the reviewed links |
| **See** | `montage()` and `image_plot()` (collections ordered by date or by any measure), `palette_strip()`, `timeline()`, `show_grid()` |
| **Analyse** | `composition()`, `representation()` (with Wilson confidence intervals), `openness()` (including public-domain works that are not marked open), `compare_features()`, `analysis_table()`, `text()` (frequent terms, characteristic words and themes of captions, stories and jury comments), `fill_places()` (countries and continents), `geocode()` (coordinates from Wikidata) |
| **Contests** | `winners()` (World Press Photo, the Pulitzer Prizes for photography since 1942, Pictures of the Year International), with outlets standardised and classified; `contest_summary()` (concentration among outlets, agencies, staff awards, repeat winners) |
| **Read images** | `ocr()`, `describe()` (a vision-language model, told not to guess personal traits), `tag()` (CLIP, zero-shot), `detect_objects()`, `date_model()` (dating from embeddings, cross-validated), `circulation()` (the same photograph across archives) |
| **Code** | `codebook()`, `coding_sheet()` and `label_studio()` for coders, `read_codes()` checked against the codebook, `reliability()` (Krippendorff's alpha with bootstrap intervals, kappa), `code_model()` and `compare_coders()` to test a model against people |
| **Statistics** | `stratified_sample()` with design weights, `representativeness()`, `diversity()`, `mann_kendall()`, `change_points()`, `cohens_d()`, `cramers_v()`, `adjust_pvalues()`, `regress()` and `mixed_model()` |
| **Write** | `methods_text()` (the methods section, in English or Spanish, with citations), `bibliography()` (BibTeX for methods and sources), `figure_style()`, `save_figure()`, `plate()`, `credit_line()`, `permissions()`, `quarto_project()` |
| **Scale** | resumable harvests, a disk cache, parallel measures, and `sql()` / `to_duckdb()` to query large tables and Parquet files with DuckDB |
| **Share** | `package()` writes a data package to deposit (Frictionless, RO-Crate and a datasheet); `explore()` an interactive map of a collection; `report()` a self-contained HTML report; `export()` to CSV, TSV, JSON or Parquet with a data dictionary; `.save()` writes any analysis as CSV; `build_manifest()` writes a IIIF manifest of a selection |

## Without programming

`image-archive app` opens **image-archive studio** in the browser, in English
with Spanish (installers to double-click for
[Windows](https://github.com/pablosancheznunez/image-archive-py/releases/latest/download/install-image-archive-windows.bat) and
[macOS](https://github.com/pablosancheznunez/image-archive-py/releases/latest/download/install-image-archive-mac.command); in one line:
`uvx --from "image-archive[app]" image-archive app`): gather photographs
(museum APIs, IIIF, OAI-PMH, your own images or your own catalogue), look at
them as prints with their labels, answer ready research questions in one click,
analyse rights, decades and processes, makers, the images and their texts, draw
a stratified sample and code its images with several people, and export a
**Word draft of the paper** with APA tables and figures, plates with credit
lines, Excel, a report, an interactive map, a data package, a draft methods
section with BibTeX and the Python code of every step.

`image-archive mcp` serves the same questions to Claude and other AI assistants
through the Model Context Protocol.

## Installation

```bash
pip install image-archive
# optional extras
pip install "image-archive[notebook,people,parquet,embeddings]"
# image-archive studio, the web interface: image-archive app
pip install "image-archive[app]"
# for AI assistants: image-archive mcp
pip install "image-archive[mcp]"
# the development version
pip install git+https://github.com/pablosancheznunez/image-archive-py
```

Python 3.10 or later. The core needs only numpy, pandas, Pillow, requests and Beautiful Soup;
`[notebook]` adds matplotlib, tqdm and IPython; `[people]` OpenCV for faces;
`[parquet]` pyarrow; `[embeddings]` CLIP; `[stats]` statsmodels; `[models]` the
Anthropic SDK for `describe()` and `code_model()`; `[ocr]` pytesseract (with
Tesseract installed); `[duckdb]` DuckDB.

To start without installing anything, open the
[notebooks](https://pablosancheznunez.com/image-archive-py/notebooks/) in Colab:
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/pablosancheznunez/image-archive-py/blob/main/notebooks/01_first_steps.ipynb)

## Example

```python
import image_archive as ia

ia.configure(contact="you@example.org")   # identifies your requests to archives

# Twenty public-domain photographs (1839-1950) shipped with the package
photos = ia.example()
photos[["title", "photographer", "date_start", "process", "reuse"]].head()

# What the collection holds, and how its images look
ia.composition(photos).processes
feats = ia.features(photos)               # analysed in memory, nothing downloaded
ia.compare_features(photos, feats, by="process", variables=["brightness", "contrast"])

# The same image in several archives, even mirrored or rotated
ia.duplicates(photos)

# The whole collection at a glance, ordered by date or by any measure
study = ia.analysis_table(photos, feats)
ia.montage(study, sort_by="date_start").save("montage.jpg")
ia.image_plot(study, "date_start", "brightness").save("brightness.jpg")

# Who made the photographs, in the same terms for every archive
links = ia.link_makers(photos)            # review, then:
photos = ia.fill_makers(photos, links)

# From real archives
aic = ia.search("aic", "street", max_results=50)
album = ia.read_iiif("https://iiif.example.org/album/manifest.json")
oai = ia.harvest("https://repository.example.org/oai", set="photographs")
table = ia.combine(aic, album, oai)

ia.export(ia.analysis_table(table, ia.features(table), ia.qc(table)), "study.csv")
```

The same from the command line:

```bash
image-archive search aic street --max 50 -o street.csv
image-archive features street.csv -o street_features.csv
image-archive policy https://www.example.org/collection
```

## Responsible by design

* **Rights first.** Every record carries `rights_label` and `reuse`. Analyses
  skip images that are not open unless you state a `legal_basis` (for
  instance text and data mining for research under article 3 of EU Directive
  2019/790); those images are then read into memory and never stored.
  `download()` saves only reusable images, unless you ask for a separate,
  labelled research cache.
* **Provenance.** Every record keeps the request URL, the date of retrieval
  and the full original record (`source_record`). API keys are never stored.
* **Polite access.** Requests identify the package and your contact, are
  spaced per host, honour `Retry-After`, and are kept on disk only if you give a folder.
  `site_policy()` reads robots.txt (RFC 9309) and TDM reservations (TDMRep).
* **Measures are proxies.** Saliency, harmony or "complexity" are
  computational descriptions, not judgements of quality. Embeddings carry the
  biases of the data the model was trained on. Report them as such.

## Validation

The image measures were checked against an independent implementation in R.
The folder
[`validation/`](https://github.com/pablosancheznunez/image-archive-py/tree/main/validation) runs both on the same 24 images (20
photographs and four altered copies):

* Dates, processes and rights: identical results.
* Perceptual hashes: identical, bit for bit, on lossless images; 99.95% of
  bits on JPEG (the two libraries decode JPEG slightly differently).
* 47 of 53 numeric measures differ by less than 6% of their standard deviation
  across images, most by one unit in the last rounded digit; all categorical
  classifications (blur, exposure, tonal key, depth of field, harmony) agree.
* The colour palette differs, because R computes k-means with the
  Hartigan-Wong algorithm and Python with Lloyd's.

The parity tests in `tests/test_parity.py` keep the two packages in step.

It is also checked against reference data made independently of it, from the
open data of the National Gallery of Art:

* Processes: 99.4% correct against the techniques catalogued for 21,105
  photographs.
* Makers linked to Wikidata: no wrong link among 200 photographers; 91.5%
  linked when the archive gives life dates.
* Duplicates: 84% of 1,800 altered copies (cropped, framed, recompressed,
  rotated...) found with 6 false pairs per million (`robust=True, verify=True`).
* Image measures follow controlled changes of sharpness, brightness, contrast,
  saturation and noise in every image.

Every source is checked live each week.

Una [guía en español](https://pablosancheznunez.com/image-archive-py/es/) resume el paquete.

## Citation

Author: Pablo Sánchez-Núñez ([ORCID 0000-0001-7845-9506](https://orcid.org/0000-0001-7845-9506)).

If you use `image-archive`, please cite it (see [`CITATION.cff`](https://github.com/pablosancheznunez/image-archive-py/blob/main/CITATION.cff)):

> Sánchez-Núñez, P. (2026). *image-archive: Images across digital archives:
> access, harmonisation, rights and analysis* [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.25274619

## Contributing

Issues and pull requests are welcome, in particular connectors to new
archives, which can also be published as separate packages. See
[CONTRIBUTING.md](https://github.com/pablosancheznunez/image-archive-py/blob/main/CONTRIBUTING.md).

## License

MIT. The example images are public domain (CC0) from the Art Institute of
Chicago, the Cleveland Museum of Art and The Metropolitan Museum of Art.
