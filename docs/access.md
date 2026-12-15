# Getting images

Every way in returns the same kind of table: one row per image, the 82
columns of `ia.schema()`, and the original record in `source_record`. Tables
from different archives can be stacked with `ia.combine()`.

Identify yourself first; archives ask for it and it is polite:

```python
import imagearchive as ia
ia.configure(contact="you@example.org", cache="~/.cache/imagearchive")
```

## IIIF

[IIIF](https://iiif.io/) is how most libraries and museums publish images.
`read_iiif()` reads Presentation API 2 and 3 manifests (one row per canvas)
and collections.

```python
album = ia.read_iiif("https://iiif.example.org/album/manifest.json", annotations=True)
listing = ia.read_iiif("https://iiif.example.org/collection.json")          # what it holds
everything = ia.read_iiif("https://iiif.example.org/collection.json", follow=True, max_manifests=50)
```

Images are then requested from the IIIF Image API at the size each analysis
needs, never larger.

## OAI-PMH

Repositories (DSpace, Omeka, CONTENTdm, Islandora...) expose Dublin Core
records through OAI-PMH. `harvest()` follows resumption tokens and, by
default, keeps records whose type or format looks like an image.

```python
records = ia.harvest("https://repository.example.org/oai", set="fotografia", from_="2020-01-01")
```

## Museum and aggregator APIs

```python
ia.sources()                                       # what is supported, keys, licences
met = ia.search("met", "street", max_results=100)
aic = ia.search("aic", "portrait", open_only=True, date_from=1850, date_to=1900)
paintings = ia.search("cma", "harbour", object_type=None)   # any kind of object, not only photographs
eu = ia.search("europeana", "fotografía", key="...")      # or EUROPEANA_API_KEY
```

## Local folders

```python
mine = ia.read_folder("scans/", metadata="scans/metadata.csv")
mine = ia.fill_from_embedded(mine, ia.embedded_metadata(mine))   # IPTC and XMP captions, credits, places
```

The metadata CSV has a `file` column and any columns of the schema
(`title`, `photographer`, `date_text`, `rights_text`...).
