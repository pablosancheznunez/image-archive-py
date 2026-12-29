# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [0.9.0] - 2026-12-29

### Removed

- `search()` no longer includes Europeana, the Digital Public Library of America and Getty Images,
  nor `normalise_europeana()`, `normalise_dpla()` and `normalise_getty_images()`: they only work
  with a key, and now no source asks for an account or a key. To keep them, stay on 0.8.0 or add
  them with a connector.

### Changed

- The Smithsonian is read without a key of yours. It takes about 10 requests an hour, of 100
  records each; if the limit comes halfway, `search()` returns what it had read, with a warning.

## [0.8.0] - 2026-12-29

### Changed

- Nothing is left on the computer unless you ask. Pages already read were kept in the temporary
  folder, and collection files (up to 340 MB) in `~/.cache/image-archive`; now pages stay in memory
  and files in a temporary folder that is deleted when Python closes. To keep them between
  sessions, as before: `ia.configure(cache="~/.cache/image-archive")`. The old folders can be
  deleted.
- Images uploaded to the web interface are deleted when it closes.

## [0.7.3] - 2026-12-29

### Fixed

- A source that asks to wait more than a minute, as when a daily quota is spent, is reported at
  once instead of waiting up to five minutes.
- Images of 10, 12 or 14 bits saved in files of 16, as some scanners do, were read as almost
  black. Measure those images again; other files do not change.
- The thumbnails of images of 16 bits were white in reports, maps and the studio.

### Changed

- The website has its own front page.

## [0.7.2] - 2026-12-29

### Fixed

- Smithsonian: images with usage conditions were marked as open because their record is CC0.
  Check the ones you downloaded.
- Transparent areas count as white and photographs are turned upright before measuring them;
  measures of such images change.
- Countries: South Sudan, Papua New Guinea, Equatorial Guinea and Guinea-Bissau are no longer
  read as Sudan or Guinea. In World Press Photo, the caption goes before the story.
- Met open access file: gender, nationality and death are those of the first maker.
- Wikidata: names in other scripts are compared, and a century is not taken as a year.
- Art Institute of Chicago: searches stop at its limit of 1,000 results, with a warning,
  instead of failing.
- Pages in Latin-1 are read with their accents, and `robots.txt` is asked for once per site.
- IIIF: "Creator" is no longer read as a date.
- Files with the same name in different folders keep different ids.
- `methods_text()` in Spanish keeps "0,667"; it and `report()` explain that a table is empty.
- `save_figure("figure_2.1")` keeps the name; "figure_2.2" overwrote it.
- Titles with quotes in `quarto_project()`, tabs in TSV files, repeated records in
  `date_model()`, and text in any script on the Windows command line.
- `download()` gave one file to several images when their ids were in non-Latin scripts, or
  differed only in a symbol ("a/1" and "a_1"). Download those collections again; their files
  have new names.
- `regress()` and `mixed_model()` took a column of numbers with blanks as categories, and say
  clearly when a model cannot be fitted. Check earlier results with such columns.
- `analysis_table()` and `compare_features()` match numeric ids read from a CSV file.
- Bibliography keys of archives named in other scripts are no longer repeated.
- Empty tables, missing data and repeated records work in `decade()`, `bibliography()`,
  `stratified_sample()`, `fill_makers()`, `methods_text()` and `tag()`.
- Excel files are written whatever characters or time zones the table has.
- Codebooks and tables saved by Excel, as a workbook or with semicolons, and tables in UTF-16
  are read; a file that is not one is said to be so.
- The studio no longer stops with one image or none, records without date of access, codes
  that it cannot read or a plate whose image does not answer.
- It needs pandas 2.0 or later.
- An answer of an archive that is not the one expected is reported as such, not as a Python error.

## [0.7.1] - 2026-12-28

### Fixed

- Full dates such as 1905-07-01 were read as ranges of years (1905-1907); now they give
  one year. Check the results if your collection has dates like these.
- Coding sheets saved by Excel keep the categories "None" and "NA", and CSV files saved
  by Excel in Spanish (semicolons, Windows accents) can be read.
- Error messages no longer show API keys.
- `stratified_sample()` gives the right size when the table has repeated row labels.
- Ready for Python 3.16.
- The live and dependency checks on GitHub Actions run on request, not every week.

## [0.7.0] - 2026-12-22

### Changed

- **Reference data** in the studio's sidebar: update the reference tables with a
  button, without installing anything, and go back to the originals. The
  methods text names the updated tables, with their date and checksum.
- `update_catalogs()` and `reset_catalogs()` take effect at once, without
  restarting Python.
- The default vision model is a reference table (`models.csv`), so a retired model
  needs no new release.
- A source that does not answer no longer stops the studio: it says so and
  keeps your data.
- The installers use the versions of the dependencies that were tested
  (`install/constraints.txt`), and the latest ones if those do not suit.
- The weekly check of the sources asks twice and opens an issue only when one
  fails two weeks in a row.

## [0.6.0] - 2026-12-21

### Added

- **Paper draft (Word)** in the studio: the collection and the methods with
  references, a sentence, an APA table and a figure for each result,
  limitations and data availability; figures as PNG (300 dpi) and SVG. The
  ready questions' zip carries it too.
- **What it means and how to report it** under every result in the studio.
- **Own catalogues**: `read_spreadsheet()` reads any table of photographs, with
  the columns guessed and checked in the studio, and a template.
- Studio tab **Sample and code**: a stratified random sample with the sentence
  that reports it, coding its images one at a time with a codebook built in a
  table, and Krippendorff's alpha between coders.
- **Plates** in the studio, with a caption, credit and rights line per
  photograph.
- Installers for Windows and macOS are attached to every release.

### Changed

- The studio opens in English (Spanish stays in the sidebar).
- `plate()` does not blow up small images: cells shrink to the largest image.

## [0.5.0] - 2026-12-18

### Added

- **Ready questions** in the studio: *What can be reused?*, *Who and what is
  represented?* and *What are the images like, and how do they change?* run
  every analysis that answers them in one click and download as one results
  pack (HTML report, Excel, Python code, methods text, BibTeX). The engine is
  `image_archive.studio.recipes`.
- **Methods text** in the studio (`image_archive.studio.methods.methods_text`):
  the corpus paragraph of `methods_text()` plus one sentence per method used,
  with references; references download as BibTeX.
- The studio searches the Rijksmuseum, the Internet Archive and the Digital
  Public Library of America, and `sources()` lists them.
- **MCP server** (`image-archive mcp`, extra `mcp`): AI assistants gather
  photographs, answer the ready questions and save results packs, with every
  step recorded as code (`image_archive.mcp_server`).
- **Hosting**: `streamlit_app.py`, `requirements.txt` and
  `.streamlit/config.toml` let Streamlit Community Cloud host the studio.

## [0.4.0] - 2026-12-18

### Added

- **image-archive studio**, the web interface for people who do not program
  (`pip install "image-archive[app]"`, then `image-archive app`): gather
  photographs from museum APIs, IIIF, OAI-PMH, your own images, saved tables
  and projects; look at them as mounted prints with museum labels; analyse
  rights, decades and processes, makers, the images and their texts; and
  export to Excel, CSV, a permissions tracker, the HTML report, the
  interactive map, a data package and the Python code of every step. In
  Spanish and English.

### Removed

- The `image-archives` package, which only redirected to `image-archive`, is
  no longer on PyPI; install `image-archive` and `import image_archive`.

### Changed

- `dedup` and `embeddings` are copies of contentcoding, the core shared with
  scicomm, written by its `tools/sync.py`; a test fails if they are edited
  here instead.

## [0.3.0] - 2026-12-18

- **New name: image-archive.** The package is now `image-archive` on PyPI,
  `import image_archive`, the command `image-archive`, and the repository
  `image-archive-py`. The former `image-archives` gets a last version that
  only installs `image-archive` and keeps `import image_archives` working,
  with a warning. Environment variables are now `IMAGE_ARCHIVE_CONTACT` and
  `IMAGE_ARCHIVE_CACHE` (the older `ARCHIVE_IMAGE_*` still work); bulk files
  already downloaded to `~/.cache/image-archives` are still used; connectors
  declared in the entry point group `image_archives.sources` are still found
  (new ones use `image_archive.sources`).
- **Models chosen by setting**: `configure(model=...)` and the environment
  variable `IMAGE_ARCHIVE_MODEL` set the model `describe()` and
  `code_model()` use when they get no `model` or `ask`; `"openai:<model>"`
  and `"ollama:<model>"` choose the provider. New `default_model()`,
  `asker_for()` and `openai_asker()` (OpenAI and local servers such as
  Ollama, vLLM or LM Studio); `claude_asker()` is now exported.
- **Reference tables updated without a release**: `update_catalogs()`,
  `catalog_info()`, `reset_catalogs()` and `read_catalog()` for the sources,
  processes, rights, themes, countries and stop words.
- The contact can also be set with `IMAGE_ARCHIVE_CONTACT` (the older
  `ARCHIVE_IMAGE_CONTACT` still works).
- New page: Stability and updates (versions, deprecations, tables, models).

## [0.2.3] - 2026-12-16

- Author ORCID in the PyPI project links and the README; the README citation
  uses the Zenodo DOI.
- Documentation, docstrings and citation metadata describe the package on
  its own; the cross-language validation, rerun with this version, gives the
  same results as before.

## [0.2.2] - 2026-12-16

### Fixed

- Credits naming several outlets ("Panos Pictures, for NPR", "for The New
  York Times") give the news organisation; names with "agency" are agencies.
- `ocr()` finds Tesseract in its usual install folders or `TESSERACT_CMD`,
  and says which languages are installed when one is missing.
- `tag()` returns an empty table for no images.
- Notebooks: the World Press Photo region no longer includes the format and
  keeps "West, Central, and South Asia" whole.

### Added

- `validation/vision_check.py` and the "Vision check" workflow run object
  detection, CLIP tags, visual dating and OCR on real open photographs.

## [0.2.1] - 2026-12-16

- The package description is shorter.
- The import under the former name and its command are removed: use
  `import image_archives as ia` and `image-archives`.
- The citation of the package (`CITATION.cff`, `bibliography()`) gives its
  Zenodo DOI, 10.5281/zenodo.25274619.

## [0.2.0] - 2026-12-16

### Added

- Photojournalism contests: `winners()` for World Press Photo (contest
  archive 1955-2021 and the current site), the Pulitzer Prizes for
  photography (1942 onwards) and Pictures of the Year International
  (2020-2023); outlets standardised and classified (`normalise_outlet()`,
  `outlet_type()`); `contest_summary()` (concentration among outlets,
  agencies, staff awards, repeat winners). Getty Images editorial through its
  official API with a customer key (`search("getty_images")`).
- Content analysis: `codebook()`, `coding_sheet()`, `label_studio()`,
  `read_codes()` (checked against the codebook), `krippendorff_alpha()`,
  `reliability()` (alpha with bootstrap intervals, kappa, agreement),
  `code_clip()` and `code_model()` (Claude) as coders, `compare_coders()`.
- Sampling and statistics: `stratified_sample()` with design weights,
  `representativeness()`, `diversity()`, `mann_kendall()`, `change_points()`,
  `cohens_d()`, `cramers_v()`, `adjust_pvalues()`, `regress()` and
  `mixed_model()` (extra `stats`).
- Writing: `methods_text()` (English and Spanish, with citations),
  `bibliography()`, `figure_style()`, `save_figure()`, `plate()`,
  `credit_line()`, `permissions()`, `quarto_project()`.
- Reading images: `ocr()`, `describe()`, `tag()`, `detect_objects()`,
  `date_model()`, `circulation()` (extras `ocr`, `models`).
- Sources: Rijksmuseum (Linked Art), Internet Archive, DPLA; OAI-PMH
  endpoints by name (`harvest("bvpb")`).
- `geocode()`: coordinates from the place's Wikidata item or its name, with
  the match recorded for review; optionally a Nominatim server of one's own.
- `sql()` and `to_duckdb()`: SQL on tables, Parquet files and DuckDB
  databases (extra `duckdb`).
- Documentation pages on contests, reading images, coding, statistics and
  writing articles; the Spanish guide covers them; notebook 08, a study of
  photojournalism contests from the winners to the methods section.

### Fixed

- Pulitzer outlets: freelancers are `Independent`, staff awards keep their
  newspaper, and more newspaper names are recognised.

## [0.1.0] - 2026-12-15

First version.

### Added

- Common schema of 82 columns
  (`schema()`, `new_table()`, `conform()`, `combine()`).
- Access: IIIF Presentation 2 and 3 manifests, collections and annotations
  (`read_iiif()`); OAI-PMH harvesting (`harvest()`); search in The Met, the
  Art Institute of Chicago, the Cleveland Museum of Art, Europeana, the
  Smithsonian and Wikimedia Commons (`search()`); local folders with EXIF,
  IPTC and XMP (`read_folder()`, `embedded_metadata()`).
- Harmonisation of dates, photographic processes (Getty AAT) and rights.
- Rights gate: images that are not open are analysed only with a
  `legal_basis`, in memory; `download()` keeps protected images apart.
- Polite HTTP (identified user agent, per-host delay, `Retry-After`, disk
  cache) and `site_policy()` (robots.txt, TDMRep).
- Image measures: `features()`, `qc()`, `vis()`,
  `photo()`, `duplicates()`.
- CLIP embeddings with text search, similar images and clusters (`embed()`).
- Analyses: `composition()`, `representation()`, `openness()`,
  `compare_features()`, `analysis_table()`.
- Connectors to more archives: `register_source()`, `Connector`, and
  packages that declare an `image_archives.sources` entry point.
- Seeing collections: `montage()`, `image_plot()`, `palette_strip()`,
  `timeline()` and `show_grid()`.
- Makers linked to Wikidata with scores and reasons (`link_makers()`), and
  gender, nationality, life dates and ULAN filled from the reviewed links
  (`fill_makers()`).
- Large collections: images read, analysed and downloaded several at a time
  (`configure(workers=)`), progress bars, harvests that resume from a
  `checkpoint`, and downloads that resume where they stopped.
- More archives: the J. Paul Getty Museum (`search("getty")`); whole
  collection files of The Met, MoMA, Cleveland and the National Gallery of
  Art (`bulk()`); responsible
  web harvesting of World Press Photo and of any site with schema.org, Open
  Graph or Dublin Core metadata (`web()`); award winners (World Press Photo,
  IPA, Pulitzer, Capa, Hasselblad, Lucie, Sony, Niépce...) and members of
  agencies (Magnum, AP, AFP...) from Wikidata (`awards()`, `members()`);
  SPARQL to Wikidata and the Getty (`sparql()`).
- Texts: frequent terms, characteristic words per group (keyness, G2) and
  themes of titles, captions, stories and jury comments (`text()`,
  `themes()`); places with country codes and continents (`fill_places()`,
  `country_code()`); regions of images through IIIF (`iiif_region()`); a
  self-contained HTML report of a collection (`report()`).
- Every analysis can be saved as CSV files with its notes (`.save()`), and
  `compare_features()` and `composition()` group by any column.
- Validation against reference data of the National Gallery of Art:
  processes (99.4% correct on 21,105 catalogued photographs), makers linked
  to Wikidata (no wrong link among 200), duplicates (1,800 altered copies)
  and image measures (controlled changes).
- `duplicates(robust=True, verify=True)`: finds cropped and framed copies and
  checks each pair pixel by pixel (84% of copies found, 6 false pairs per
  million, against 69% and 1,344); comparisons vectorised.
- `photo_people()`: faces detected (never identified) with OpenCV's YuNet or
  OpenCV's classic detector, and the shot scale.
- `package()`: a data package to deposit, with Frictionless and RO-Crate
  metadata and a datasheet; `explore()`: an interactive map of a collection.
- `bulk("nga")`, `bulk(update=True)` and a cache of the tables read (0.7 s
  instead of 15 s for the National Gallery of Art).
- `compare_features(ci="bootstrap")` and a flag and warning for groups with
  fewer than 10 photographs.
- Themes and stop words in French, German, Italian and Portuguese.
- Getty search by photographer as well as by title; `link_makers()` carries
  on when Wikidata is busy or a request fails.
- A weekly live check of every source, and a release workflow for PyPI and
  Zenodo.
- The process is read from the medium before the title, so "La Soupe de
  Daguerre" (chromogenic prints) is no longer a daguerreotype.
- `bulk("nga")` dates photographs by the date the museum displays, not by
  its begin and end years, which are often a wide bracket (1819-1869 for a
  print of 1855).
- `python -m image_archives` runs the command line where the `image-archives`
  executable cannot run.
- A guide in Spanish.
- Seven notebooks that open in Colab, including a complete case study.
- Export to CSV, TSV, JSON and Parquet with a data dictionary; IIIF manifests
  of selections (`build_manifest()`).
- Command line interface (`image-archives`).
- Cross-language validation against an R implementation (`validation/`).
