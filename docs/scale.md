# Large collections

archive-image is meant to be used on thousands of images, from many archives,
over days. Three settings help.

## Several images at a time

```python
aimg.configure(workers=8)     # 4 by default; 1 for one at a time
```

Measures (`features()`, `qc()`, `vis()`, `photo()`, `duplicates()`), montages
and `download()` read `workers` images at the same time. Requests to the same
archive are still spaced by its `delay`: more workers speed up collections
drawn from several archives, and the analysis of downloaded images, without
asking more of any one server. Progress bars are shown when `tqdm` is
installed (`aimg.configure(progress=False)` hides them).

## Harvests that can be resumed

```python
photos = aimg.harvest(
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

## A cache on disk

```python
aimg.configure(cache="~/.cache/archive-image")
```

API responses, manifests and OAI pages are kept on disk, so a notebook can be
run again, or a study reproduced, without asking the archives again. Remove
the folder to fetch everything anew.
