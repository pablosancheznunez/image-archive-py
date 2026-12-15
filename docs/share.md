# Sharing data and results

A study of photographs ends in a paper, but its data should outlive it:
reviewers want to check it, and other researchers to reuse it. archive-image
writes three things that need nothing else to be opened.

## A data package to deposit

```python
import archive_image as aimg

photos = aimg.bulk("nga")
measures = aimg.features(photos[photos["reuse"] == "open"])
aimg.package(
    photos,
    "nga-photographs",
    title="Photographs of the National Gallery of Art",
    description="All photographs of the NGA, with measures of the open images.",
    creators=["Your Name"],
    analyses=[aimg.composition(photos), aimg.text(photos, by="decade")],
    measures=measures,
)
```

The folder holds:

| File | What it is |
| --- | --- |
| `data/photos.csv` | One row per photograph, in the schema of archive-image |
| `data/dictionary.csv` | Meaning, type and completeness of every column |
| `data/measures.csv` | The image measures, if given |
| `analyses/` | Every analysis, one CSV per table, with its notes |
| `images/` | With `images=True`, local copies of reusable images only |
| `datapackage.json` | A [Frictionless Data Package](https://specs.frictionlessdata.io/data-package/): the schema of every file |
| `ro-crate-metadata.json` | An [RO-Crate](https://www.researchobject.org/ro-crate/) describing the dataset and the software that made it |
| `DATASHEET.md` | A datasheet (Gebru et al., 2021): composition, where and when the data were obtained, rights and legal basis, processing and gaps |

The datasheet is written from the data, and marks what only you can say
(purpose, licence, DOI) as *to complete*. Images that are not open are never
copied; their links point to the institutions that hold them.

Zenodo, Dryad, OSF and most institutional repositories accept the folder as
it is.

## A map of the collection

```python
aimg.explore(photos, "map.html", measures=measures, colour_by="process")
```

Photographs that look alike end up close together: the map is a projection
of their measures, or of their CLIP embeddings (`measures=aimg.embed(photos)`).
Reusable images held locally appear as thumbnails, the rest as dots. Scroll
to zoom, drag to move, hover for the record, click to open it at the
archive. The page is a single file that works offline.

## A report

`report()` writes the composition, processes, photographers, representation,
places, rights, completeness and visual features of a collection in one HTML
file; see [Texts, places and reports](texts.md#a-report-of-the-collection).

## From the command line

```bash
archive-image package photos.csv -o nga-photographs --title "NGA photographs" --creator "Your Name"
archive-image explore photos.csv -o map.html --measures features.csv --colour-by process
archive-image report photos.csv -o report.html --features features.csv
```
