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
- Export to CSV, TSV, JSON and Parquet with a data dictionary; IIIF manifests
  of selections (`build_manifest()`).
- Command line interface (`archive-image`).
- Cross-language validation against photoarchive (`validation/`).
