# Large collections

image-archive is meant to be used on thousands of images, from many archives,
over days. Three settings help.

## Several images at a time

```python
ia.configure(workers=8)     # 4 by default; 1 for one at a time
```

Measures (`features()`, `qc()`, `vis()`, `photo()`, `duplicates()`), montages
and `download()` read `workers` images at the same time. Requests to the same
archive are still spaced by its `delay`: more workers speed up collections
drawn from several archives, and the analysis of downloaded images, without
asking more of any one server. Progress bars are shown when `tqdm` is
installed (`ia.configure(progress=False)` hides them).

## Harvests that can be resumed

```python
photos = ia.harvest(
    "https://digital.library.unt.edu/oai/",
    set="collection:BYRDW",
    max_pages=500,
    checkpoint="byrd.json",
)
```

With a `checkpoint`, the harvest is saved after every page; if it stops, the
same call continues from the last page. `download()` resumes by itself:
images already in the folder are not requested again, files appear only when
complete, and `manifest.csv` grows image by image.

## Nothing stays on disk unless you ask

Pages already read are kept in memory and collection files in a temporary
folder; both go when Python closes. To keep them between sessions, give a
folder:

```python
ia.configure(cache="~/.cache/image-archive")
```

API responses, manifests and OAI pages are kept on disk, so a notebook can be
run again, or a study reproduced, without asking the archives again. Remove
the folder to fetch everything anew.

## Whole collections, once

With such a folder, `bulk()` downloads a museum's collection file once and
keeps it. The first read builds the table of photographs and keeps it too: reading the National
Gallery of Art's 23,301 photographs again takes 0.7 seconds instead of 15.
`bulk(..., update=True)` asks the museum (one HEAD request) whether the file
has changed and downloads it again only if so. Every row records when the
file was downloaded (`retrieved_at`).

## Duplicates in large collections

`duplicates()` compares every pair of images, but packs each hash into a
64-bit integer and compares one image with all the others at once: 2,000
images (two million pairs) take about a minute with `robust=True`.

## SQL on large tables

A study that brings together hundreds of thousands of records is easier to
query with SQL. With `pip install "image-archive[duckdb]"`:

```python
ia.sql("SELECT institution, count(*) AS n FROM photos GROUP BY 1", photos=photos)
ia.sql("SELECT decade, avg(colourfulness) FROM 'measures/*.parquet' GROUP BY 1")
ia.to_duckdb("study.duckdb", photos=photos, measures=measures)        # one file for the study
ia.sql("SELECT * FROM photos JOIN measures USING (photo_id) WHERE reuse = ?",
       database="study.duckdb", params=["open"])
```

DuckDB reads Parquet files (`ia.export(..., format="parquet")`) without
loading them into memory. Values given by users go in `params`, never pasted
into the query.
