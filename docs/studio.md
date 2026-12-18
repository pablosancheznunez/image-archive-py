# image-archive studio: the web interface

image-archive studio runs the package from the browser, for people who do not
program: curators, archivists, historians of photography and students. It
gathers photographs, shows them, analyses the collection and exports it, and
it writes down each step as Python code. A study made with the mouse can
therefore be saved, shared and run again as a script.

```bash
pip install "image-archive[app]"
image-archive app
```

The studio opens in the browser, in Spanish or English (choose in the
sidebar). It looks like a study room: the photographs hang as prints in
white mounts, each with a museum label that says what it is, who made it,
where it is held and whether it can be reused.

## 1. Gather

* **Example**: 20 public-domain photographs from three museums, with their
  images, that work offline ([`example()`](reference.md)).
* **Search a museum**: The Met, the Art Institute of Chicago, the Cleveland
  Museum of Art, the Getty, Wikimedia Commons, Europeana and the Smithsonian
  (the last two need a free API key, which is not written into the code).
* **IIIF**: a manifest or a collection.
* **OAI-PMH**: the records of a repository, optionally of one set.
* **My images**: image files from this computer, with their embedded
  metadata. They are copied to a temporary folder and do not leave the
  computer.
* **Saved table** written by image-archive, or **a project** saved in step 4.

Tick *Add to the images I have* to put several archives together.

## 2. Look

The photographs as prints, with figures for the collection and filters by
archive, process and reuse, which can replace the data with the photographs
that pass.

## 3. Analyse

| Tab | What it shows | Functions |
|---|---|---|
| Rights | Reuse per archive, the public-domain gap, completeness of records | `openness()` |
| Time and technique | Photographs per decade by process, archive or reuse; diversity of processes | `decade()`, `diversity()` |
| Makers | Nationality or gender of the photographers, with confidence intervals | `representation()` |
| Images | Tone, colour, focus and exposure, palettes, repeated images | `features()`, `qc()`, `duplicates()`, `palette_strip()` |
| Texts | Frequent terms and themes of titles, captions and descriptions | `text()` |

## 4. Export

* **Excel** with the image table and every table computed, **CSV** of the
  images, and a **permissions** tracker of what each image needs before it is
  published ([`permissions()`](reference.md)).
* **HTML report** ([`report()`](reference.md)) and **interactive map** where
  similar photographs sit close together ([`explore()`](reference.md)).
* **Data package** (Frictionless and RO-Crate, with a datasheet), ready to
  deposit with a paper ([`package()`](reference.md)).
* **Python code** of everything done, and a **project file** to carry on
  another day. Projects keep the addresses of the images, not the images.
