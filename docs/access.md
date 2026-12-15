# Getting images

Every way in returns the same kind of table: one row per image, the 82
columns of `aimg.schema()`, and the original record in `source_record`. Tables
from different archives can be stacked with `aimg.combine()`.

Identify yourself first; archives ask for it and it is polite:

```python
import archive_image as aimg
aimg.configure(contact="you@example.org", cache="~/.cache/archive-image")
```

## IIIF

[IIIF](https://iiif.io/) is how most libraries and museums publish images.
`read_iiif()` reads Presentation API 2 and 3 manifests (one row per canvas)
and collections.

```python
album = aimg.read_iiif("https://iiif.example.org/album/manifest.json", annotations=True)
listing = aimg.read_iiif("https://iiif.example.org/collection.json")          # what it holds
everything = aimg.read_iiif("https://iiif.example.org/collection.json", follow=True, max_manifests=50)
```

Images are then requested from the IIIF Image API at the size each analysis
needs, never larger.

## OAI-PMH

Repositories (DSpace, Omeka, CONTENTdm, Islandora...) expose Dublin Core
records through OAI-PMH. `harvest()` follows resumption tokens and, by
default, keeps records whose type or format looks like an image.

```python
records = aimg.harvest("https://repository.example.org/oai", set="fotografia", from_="2020-01-01")
```

## Museum and aggregator APIs

```python
aimg.sources()                                       # what is supported, keys, licences
met = aimg.search("met", "street", max_results=100)
aic = aimg.search("aic", "portrait", open_only=True, date_from=1850, date_to=1900)
paintings = aimg.search("cma", "harbour", object_type=None)   # any kind of object, not only photographs
eu = aimg.search("europeana", "fotografía", key="...")      # or EUROPEANA_API_KEY
```

## Local folders

```python
mine = aimg.read_folder("scans/", metadata="scans/metadata.csv")
mine = aimg.fill_from_embedded(mine, aimg.embedded_metadata(mine))   # IPTC and XMP captions, credits, places
```

The metadata CSV has a `file` column and any columns of the schema
(`title`, `photographer`, `date_text`, `rights_text`...).
