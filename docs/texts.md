# Texts, places and reports

Photographs come with words: titles, captions, the stories of press photo
contests, jury comments, museum labels, keywords. image-archives reads them
together, adds countries and continents to the places the records name, and
writes a report of a whole collection in a single HTML file.

All three give the same results as the R package photoarchive (`pa_text()`,
`pa_enrich(what = "places")`, `pa_report()`); the test suite checks this on
the example collection.

## What the texts say

```python
import image_archives as ia

photos = ia.example()
words = ia.text(photos, by="source")
words.terms            # most frequent words, without stop words
words.keyness          # words that characterise each group, with G2
words.themes_by_group  # % of photographs per group that mention each theme
words.themes_by_photo  # which photographs mention each theme
words.save("results")  # every table as CSV, ready as supplementary material
```

`by` takes `"decade"`, `"year"` or any column: `"source"`, `"award"`,
`"photographer_gender"`, or one you add yourself.

**Keyness** compares how often a word appears in one group with how often it
appears in the others, using the log-likelihood statistic G2 (Dunning, 1993).
Values above 3.84 correspond to p < 0.05 and above 10.83 to p < 0.001 for a
single word; with many words, read them as a ranking rather than as tests.

**Themes** come from a small dictionary: conflict,
migration, protest, climate, health, children, death, work, religion, city,
landscape, portrait, women and sport, in English, Spanish, French, German,
Italian and Portuguese (`lang=["fr", "it"]`; English and Spanish by default,
as in photoarchive). See it with `ia.themes()`, and pass your own:

```python
mine = ia.themes()
mine = mine[mine["theme"] != "sport"]
extra = pd.DataFrame({"theme": "colonial", "lang": "en",
                      "term": ["colony", "colonial", "empire", "missionary"]})
ia.text(photos, dictionary=pd.concat([mine, extra]), lang=["en"])
```

!!! warning "Dictionaries count words, they do not read"
    "Shot" can be a photograph or a gunshot; a story about the end of a war
    mentions war. Read a sample of the texts behind each theme
    (`themes_by_photo`) before drawing conclusions, and report the
    dictionary you used.

## Places

```python
placed = ia.fill_places(photos)
placed[["place_text", "country", "country_iso2", "continent"]]
ia.country_code("Ceylon")         # 'LK'
ia.country_code("Lagos, Nigeria") # 'NG'
```

The country is taken from `country` when the archive gives one, and looked
for in `place_text` otherwise. Historical names (Ceylon, Persia, Prussia,
the Soviet Union) are mapped to today's country, which is what most
comparisons need; keep `place_text` when the historical name matters.

## Coordinates

```python
located = ia.geocode(photos)                    # lat and lon from the place's Wikidata item or its name
located[["place_text", "lat", "lon", "geo_source", "geo_match"]]
```

Records that name a Wikidata place take its coordinates; the others are
searched in Wikidata by `place_text` ("Kamagasaki (Osaka)" tries the whole
text, then "Kamagasaki", then "Osaka"), each distinct place once.
`geo_source` says where the coordinates come from and `geo_match` which place
was found: check it, since "Paris" may be Paris, Texas. With
`nominatim="https://..."`, a Nominatim server of your own is tried when
Wikidata finds nothing (the public OpenStreetMap server's policy forbids bulk
geocoding). `explore()` then draws the map.

## Regions of images

`iiif_region()` downloads a part of each image through the IIIF Image API,
for instance to study inscriptions, faces or the corner of a mount without
downloading whole images:

```python
ia.iiif_region(photos, "details", region="pct:0,80,100,20", size="1200,")
```

`region` is `"full"`, `"square"`, `"x,y,w,h"` in pixels or `"pct:x,y,w,h"`
in percent. The rights gate of `download()` applies.

## A report of the collection

```python
measures = ia.features(photos)
ia.report(photos, "collection.html", features=measures, title="Early photography")
```

The report gathers the photographs by decade, processes and when each
appears, sources, photographers and how concentrated they are,
representation by gender and nationality (with missing data shown, not
hidden), places and continents, openness and rights, the public domain gap,
metadata completeness, the visual features by decade and a contact sheet.
It is a single file with no external resources: it opens offline, can be
sent by e-mail and archived with a paper. The contact sheet shows only images
whose rights allow reuse and that are held locally.

From the command line:

```bash
image-archives text photos.csv --by source -o results/
image-archives places photos.csv -o photos_places.csv
image-archives report photos.csv -o collection.html --features features.csv
```
