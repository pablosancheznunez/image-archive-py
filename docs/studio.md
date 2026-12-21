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

Or, with [uv](https://docs.astral.sh/uv/), in one line and without installing
anything permanently:

```bash
uvx --from "image-archive[app]" image-archive app
```

Without a terminal: download the installer for
[Windows](https://github.com/pablosancheznunez/image-archive-py/releases/latest/download/install-image-archive-windows.bat) or
[macOS](https://github.com/pablosancheznunez/image-archive-py/releases/latest/download/install-image-archive-mac.command) and double-click it. It installs
what is needed and opens the studio; run it again to open the studio another
day.

The studio opens in the browser, in English (Spanish is in the sidebar). It looks like a study room: the photographs hang as prints in
white mounts, each with a museum label that says what it is, who made it,
where it is held and whether it can be reused.

## 1. Gather

* **Example**: 20 public-domain photographs from three museums, with their
  images, that work offline ([`example()`](reference.md)).
* **Search a museum**: The Met, the Art Institute of Chicago, the Cleveland
  Museum of Art, the Getty, the Rijksmuseum, Wikimedia Commons, the Internet
  Archive, Europeana, the Smithsonian and the Digital Public Library of
  America (the last three need a free API key, which is not written into the
  code).
* **IIIF**: a manifest or a collection.
* **OAI-PMH**: the records of a repository, optionally of one set.
* **My images**: image files from this computer, with their embedded
  metadata. They are copied to a temporary folder and do not leave the
  computer.
* **My own catalogue (spreadsheet)**: any table of photographs (Excel or CSV,
  any separator or encoding). Download the template or upload your own; the
  studio guesses which column is the title, photographer, date, technique,
  rights…, you check it, and dates, processes and rights are normalised
  ([`read_spreadsheet()`](reference.md)).
* **Saved table** written by image-archive, or **a project** saved in step 4.

Tick *Add to the images I have* to put several archives together.

## 2. Look

The photographs as prints, with figures for the collection and filters by
archive, process and reuse, which can replace the data with the photographs
that pass.

## 3. Analyse

### Answer a question

At the top of the page, three ready questions run every analysis that answers
them in one click:

| Question | What it runs |
|---|---|
| What can be reused? | Reuse per archive, the public-domain gap, completeness of records, mix of rights |
| Who and what is represented? | Gender and nationality of the makers, diversity of processes, composition of the collection, terms and themes of the texts |
| What are the images like, and how do they change? | Visual features, quality control, repeated images, visual features per decade |

**Download the answer** gives one zip with a report (HTML), every table
(Excel), the Python code that repeats it, a draft of the data and methods
section and its references in BibTeX, the collections included. In Python the
engine is `image_archive.studio.recipes`.

### The tabs

| Tab | What it shows | Functions |
|---|---|---|
| Rights | Reuse per archive, the public-domain gap, completeness of records | `openness()` |
| Time and technique | Photographs per decade by process, archive or reuse; diversity of processes | `decade()`, `diversity()` |
| Makers | Nationality or gender of the photographers, with confidence intervals | `representation()` |
| Images | Tone, colour, focus and exposure, palettes, repeated images | `features()`, `qc()`, `duplicates()`, `palette_strip()` |
| Texts | Frequent terms and themes of titles, captions and descriptions | `text()` |
| Sample and code | A stratified random sample with the sentence that reports it; coding its images here, one at a time, with a codebook built in a table; Krippendorff's alpha between coders | `stratified_sample()`, `codebook()`, `reliability()` |

Under every result, *What it means and how to report it* explains the measure
in plain words, gives a sentence to adapt for the paper and names its
limitations.

## 4. Export

* **Plate for the paper**: choose up to 12 photographs and the studio lays
  them out with a letter each, and writes their captions with title, maker,
  date, institution, accession and rights; images that are not open are
  flagged as needing permission ([`plate()`](reference.md)).
* **Paper draft (Word)**: the collection and the methods with their
  references, a sentence, an APA table and a figure for each result,
  limitations and data availability; figures as PNG (300 dpi) and SVG.

* **Excel** with the image table and every table computed, **CSV** of the
  images, and a **permissions** tracker of what each image needs before it is
  published ([`permissions()`](reference.md)).
* **HTML report** ([`report()`](reference.md)) and **interactive map** where
  similar photographs sit close together ([`explore()`](reference.md)).
* **Data package** (Frictionless and RO-Crate, with a datasheet), ready to
  deposit with a paper ([`package()`](reference.md)).
* **Methods text**: a draft of the data and methods section of your paper,
  written from the collection and from what you did
  ([`methods_text()`](reference.md) and
  `image_archive.studio.methods.methods_text`), and its **references** in
  BibTeX, with one entry per collection ([`bibliography()`](reference.md)).
* **Python code** of everything done, and a **project file** to carry on
  another day. Projects keep the addresses of the images, not the images.

## Online

The repository has what [Streamlit Community Cloud](https://streamlit.io/cloud)
needs to host the studio (`streamlit_app.py`, `requirements.txt` and
`.streamlit/config.toml`); it always installs the version released on PyPI.
A hosted studio suits teaching and public collections; for your own images,
run it on your computer, where they do not leave it.

## Through an AI assistant

`image-archive mcp` (with `pip install "image-archive[mcp]"`) serves the same
ready questions to Claude and other assistants through the Model Context
Protocol; see [AI assistants](assistants.md).
