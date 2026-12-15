# imagearchive

[![CI](https://github.com/pablosancheznunez/imagearchive/actions/workflows/ci.yml/badge.svg)](https://github.com/pablosancheznunez/imagearchive/actions/workflows/ci.yml)
[![Docs](https://github.com/pablosancheznunez/imagearchive/actions/workflows/docs.yml/badge.svg)](https://pablosancheznunez.github.io/imagearchive/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/pablosancheznunez/imagearchive/blob/main/LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%E2%80%933.14-blue)](https://github.com/pablosancheznunez/imagearchive/blob/main/pyproject.toml)

**Images across digital archives: access, harmonisation, rights and analysis.**

`imagearchive` brings images from museums, libraries and archives into one
table, makes their rights explicit and measures what they look like, so that
collections can be studied at scale: how photographic processes changed over
time, who is represented and who is missing, how open each archive is, or how
the visual style of an archive evolved.

It is the Python companion of the R package
[photoarchive](https://github.com/pablosancheznunez/photoarchive): both use
the same schema of 82 columns, and their image measures give the same numbers
on the same images (see [Validation](#validation)).

## What it does

| Step | Functions |
| --- | --- |
| **Access** | `read_iiif()` (IIIF Presentation 2 and 3, collections and annotations), `harvest()` (OAI-PMH), `search()` (The Met, Art Institute of Chicago, Cleveland Museum of Art, Europeana, Smithsonian, Wikimedia Commons), `read_folder()` (local images with EXIF and a metadata CSV) |
| **Harmonise** | One schema (`schema()`); dates such as *ca. 1936*, *1930s* or *s. XIX* parsed to year ranges; 27 photographic processes linked to the Getty AAT; rights statements classified as open, attribution, non-commercial, restricted or unknown |
| **Respect rights** | Images that are not open are analysed only with an explicit `legal_basis`, and only in memory; robots.txt and TDM reservations (`site_policy()`); polite, identified requests |
| **Measure images** | `features()` (tone, colour, palette, sharpness, composition), `qc()` (focus, motion blur, clipping), `vis()` (saliency, balance, clutter, colour harmony), `photo()` (tonal key, zones, depth of field), `duplicates()` (perceptual hashes across rotations and mirrors), `embed()` (CLIP embeddings: search by text, similar images, clusters) |
| **Analyse** | `composition()`, `representation()` (with Wilson confidence intervals), `openness()` (including public-domain works that are not marked open), `compare_features()`, `analysis_table()` |
| **Share** | `export()` to CSV, TSV, JSON or Parquet with a data dictionary; `build_manifest()` writes a IIIF manifest of a selection |

## Installation

```bash
pip install git+https://github.com/pablosancheznunez/imagearchive
# optional extras
pip install "imagearchive[parquet,embeddings] @ git+https://github.com/pablosancheznunez/imagearchive"
```

Python 3.10 or later. The core needs only numpy, pandas, Pillow and requests.

## Example

```python
import imagearchive as ia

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

# From real archives
aic = ia.search("aic", "street", max_results=50)
album = ia.read_iiif("https://iiif.example.org/album/manifest.json")
oai = ia.harvest("https://repository.example.org/oai", set="photographs")
table = ia.combine(aic, album, oai)

ia.export(ia.analysis_table(table, ia.features(table), ia.qc(table)), "study.csv")
```

The same from the command line:

```bash
imagearchive search aic street --max 50 -o street.csv
imagearchive features street.csv -o street_features.csv
imagearchive policy https://www.example.org/collection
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
  spaced per host, honour `Retry-After`, and can be cached on disk.
  `site_policy()` reads robots.txt (RFC 9309) and TDM reservations (TDMRep).
* **Measures are proxies.** Saliency, harmony or "complexity" are
  computational descriptions, not judgements of quality. Embeddings carry the
  biases of the data the model was trained on. Report them as such.

## Validation

`imagearchive` re-implements the image measures of the R package
photoarchive, so that studies can move between languages. The folder
[`validation/`](https://github.com/pablosancheznunez/imagearchive/tree/main/validation) runs both packages on the same 24 images (20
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

## Citation

If you use `imagearchive`, please cite it (see [`CITATION.cff`](https://github.com/pablosancheznunez/imagearchive/blob/main/CITATION.cff)):

> Sánchez-Núñez, P. (2026). *imagearchive: Images across digital archives:
> access, harmonisation, rights and analysis* (Version 0.1.0) [Computer
> software]. https://github.com/pablosancheznunez/imagearchive

## Contributing

Issues and pull requests are welcome, in particular connectors to new
archives. Please run `pytest`, `ruff check .` and `mypy src` before opening a
pull request. Tests never reach the network: archives are simulated with
`imagearchive.http.use_transport()`.

## License

MIT. The example images are public domain (CC0) from the Art Institute of
Chicago, the Cleveland Museum of Art and The Metropolitan Museum of Art.
