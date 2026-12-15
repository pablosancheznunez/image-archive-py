# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [0.1.0] - unreleased

First version.

### Added

- Common schema of 82 columns, shared with the R package photoarchive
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
- Image measures ported from photoarchive: `features()`, `qc()`, `vis()`,
  `photo()`, `duplicates()`.
- CLIP embeddings with text search, similar images and clusters (`embed()`).
- Analyses: `composition()`, `representation()`, `openness()`,
  `compare_features()`, `analysis_table()`.
- Connectors to more archives: `register_source()`, `Connector`, and
  packages that declare an `archive_image.sources` entry point.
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
  self-contained HTML report of a collection (`report()`). Same results as
  photoarchive.
- Every analysis can be saved as CSV files with its notes (`.save()`), and
  `compare_features()` and `composition()` group by any column.
- Six notebooks that open in Colab.
- Export to CSV, TSV, JSON and Parquet with a data dictionary; IIIF manifests
  of selections (`build_manifest()`).
- Command line interface (`archive-image`).
- Cross-language validation against photoarchive (`validation/`).
