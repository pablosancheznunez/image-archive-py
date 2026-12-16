# Getting images

Every way in returns the same kind of table: one row per image, the 82
columns of `ia.schema()`, and the original record in `source_record`. Tables
from different archives can be stacked with `ia.combine()`.

Identify yourself first; archives ask for it and it is polite:

```python
import image_archives as ia
ia.configure(contact="you@example.org", cache="~/.cache/image-archives")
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
getty = ia.search("getty", "carleton watkins")          # J. Paul Getty Museum: titles, then photographers
rijks = ia.search("rijksmuseum", "Ed van der Elsken")   # Rijksmuseum: Linked Art records, English or Dutch
books = ia.search("internet_archive", "daguerreotype")  # Internet Archive: thumbnails and IIIF manifests
dpla = ia.search("dpla", "lantern slide")               # Digital Public Library of America (DPLA_API_KEY)
```

Repositories can also be named: `ia.harvest("bvpb", set=...)` harvests the
Biblioteca Virtual del Patrimonio Bibliográfico (Spain).

## Whole collections in one file

The Met, MoMA, the Cleveland Museum of Art and the National Gallery of Art
(Washington) publish their whole collection as CSV files. `bulk()` downloads it once to the cache and keeps the
photographs: every photograph the museum holds, not only what a search
returns.

```python
moma = ia.bulk("moma")                  # Artworks.csv, about 73 MB
met = ia.bulk("met", max_results=5000)  # MetObjects.csv, about 340 MB
cma = ia.bulk("cma", "data.csv")        # a file you already have
nga = ia.bulk("nga")                    # National Gallery of Art: four files, joined
nga = ia.bulk("nga", update=True)       # download again if the museum has changed it
```

## Photojournalism contests

`winners()` gives one row per award of the World Press Photo contest, the
Pulitzer Prizes for photography and Pictures of the Year International, with
photographer, outlet, type of outlet and citation; see
[Photojournalism contests](contests.md).

## Websites without an API

`web()` reads public pages, responsibly: it checks `robots.txt` and text and
data mining reservations before reading, identifies you, waits at least a
second (five by default) between requests, caches every page, and records
the legal basis in every row. Pages are read for their metadata; images are
not downloaded.

```python
basis = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"

# World Press Photo contest winners, 2022 onwards, with captions, stories, camera data and jury comments
wpp = ia.web("world_press_photo", years=[2024, 2025], contact="you@university.edu", legal_basis=basis)

# Any site whose pages describe photographs with schema.org, Open Graph or Dublin Core
pages = ia.web("generic", sitemap="https://www.example.org/sitemap.xml", pattern="/photo/",
                 contact="you@university.edu", legal_basis=basis)
# ...or the images a site map declares, with title and caption
imgs = ia.web("generic", sitemap="https://www.example.org/sitemap.xml", images=True,
                contact="you@university.edu", legal_basis=basis)
```

!!! warning "Copyright"
    Images and texts from World Press Photo and most websites are protected
    by copyright. They are marked `restricted`: analyse them only with a
    `legal_basis`, keep them for your research and do not redistribute them.

## Awards and agencies

Wikidata records who won photography awards and who belonged to photo
agencies, with gender, citizenship and life dates, under CC0.

```python
ia.awards("world_press_photo")                    # World Press Photo of the Year
ia.awards("international_photography_awards")     # IPA
ia.awards("Q1503021")                             # any award by its Wikidata identifier
ia.members("magnum")                              # Magnum photographers and when they joined
ia.AWARDS, ia.AGENCIES                          # the names that can be used
ia.sparql("SELECT ...")                           # any query, to Wikidata or the Getty
```

Coverage is incomplete and uneven: compare it with the award's own lists and
report it.

## What is not included, and why

| Archive | Status |
|---|---|
| **Magnum Photos** | No public API, and its terms do not allow automated access. Its members are available through `members("magnum")`, and the work of many of them is in open museum collections (The Met, MoMA, the Getty). |
| **Getty Images** | A commercial image bank: its site is not read. Customers with an API key can search editorial metadata with `search("getty_images", ..., key=...)`. Not to be confused with the J. Paul Getty Museum (`search("getty", ...)`). |
| **International Photography Awards (IPA)** | No API; winners recorded in Wikidata through `awards("international_photography_awards")`. |
| **Library of Congress** | Its API answers automated clients with a Cloudflare challenge; not bypassed. Many of its photographs are in Wikimedia Commons and DPLA. |
| **Biblioteca Nacional de España (BNE)** | Its catalogue blocks automated clients (HTTP 403). The BNE's Biblioteca Digital Hispánica can be read with IIIF manifests when you have them. |
| **Trove, Flickr** | Their robots.txt disallow automated agents. |

Archives with an access agreement can be added with a
[connector](connectors.md).

## Local folders

```python
mine = ia.read_folder("scans/", metadata="scans/metadata.csv")
mine = ia.fill_from_embedded(mine, ia.embedded_metadata(mine))   # IPTC and XMP captions, credits, places
```

The metadata CSV has a `file` column and any columns of the schema
(`title`, `photographer`, `date_text`, `rights_text`...).
