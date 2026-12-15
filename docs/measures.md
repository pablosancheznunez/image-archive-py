# Measuring images

All measures take a table, a file, a URL or a list of them, and return one row
per image keyed by `photo_id`. `aimg.measures()` describes every column.

| Function | Measures |
| --- | --- |
| `features()` | size and orientation; brightness, contrast, dynamic range, clipped shadows and highlights; colour mode (bw, toned, colour), saturation, colourfulness, dominant hue, warmth, a five-colour palette; sharpness, edge density, entropy; centre of mass, distance to the thirds, symmetry, negative space, complexity |
| `qc()` | focus (variance of the Laplacian), Tenengrad, motion blur, clipping, under- and overexposure |
| `qc_metadata()` | how many of the 15 Dublin Core elements each record fills |
| `vis()` | the three most salient points and how concentrated saliency is; visual balance; clutter; colour harmony |
| `photo()` | tonal key and Ansel Adams' zones, noise; sharp share, centre-border sharpness and subject isolation as a proxy of depth of field |
| `duplicates()` | pairs of images whose difference hashes differ by at most `threshold` bits, in any of eight rotations and mirrors; `robust=True` also finds cropped and framed copies, `verify=True` checks each pair pixel by pixel |
| `photo_people()` | faces detected (never identified), size of the largest, shot scale (close-up, medium, long), spacing between faces |
| `embed()` | CLIP embeddings; `similar()`, `search("text")`, `cluster()` |

```python
f = aimg.features(photos)
q = aimg.qc(photos)
study = aimg.analysis_table(photos, f, q)       # one row per image, ready for statistics
```

The algorithms are the same as in the R package photoarchive and give the
same numbers; the [validation](validation.md) also checks them against
reference data: processes against 21,105 catalogued photographs, duplicates
against 1,800 altered copies, measures against controlled changes.

## Duplicates

```python
pairs = aimg.duplicates(photos, robust=True, verify=True)
```

The defaults give the pairs of photoarchive. For research, `robust=True,
verify=True` finds 84% of altered copies (cropped, framed, recompressed,
rotated...) with 6 false pairs per million, against 69% and 1,344 with the
hash alone. `similarity` is the correlation of the two images once aligned.

## People

```bash
pip install "archive-image[people]"
```

```python
people = aimg.photo_people(photos)      # faces, largest face, shot scale, spacing
```

Faces are detected, never recognised. The default detector is OpenCV's YuNet
network (its 230 KB model is downloaded once and checked); `method="haar"`
uses the classic detector of photoarchive, which misses many faces in old
photographs. Detectors miss faces in profile, tiny or blurred: treat counts as
lower bounds and check a sample.

## Embeddings

```bash
pip install "archive-image[embeddings]"
```

```python
e = aimg.embed(photos)                 # CLIP ViT-B-32 by default
e.search("a crowded street at night", k=10)
e.similar(photos.photo_id[0])
e.cluster(k=8)
```

Any model can be used by passing `encoder=` (a function from a list of RGB
arrays to vectors).
