# Cross-language validation

The image measures of image-archives were also implemented independently in
R. This folder checks that both implementations give the same results on the
same images.

1. `make_images.py` copies the 20 example photographs into `images/` and adds
   four altered copies (rotated, mirrored, smaller, cropped), so that duplicate
   detection is tested too.
2. `r_reference.R` computes every measure with the R implementation (version
   0.2.0) and writes them to `r_reference/`.
3. `cross_language.py` computes the same measures with image-archives and writes
   `cross_language.csv`: for each measure, the largest difference, that
   difference relative to the spread of the measure across images, the
   correlations and the share of identical values.

```bash
python validation/make_images.py
Rscript validation/r_reference.R validation/images validation/r_reference
python validation/cross_language.py
```

## Results (R implementation 0.2.0; image-archives 0.1.0, unchanged in 0.2.2)

* Dates, processes and rights: identical.
* Perceptual hashes: 99.95% of bits identical on JPEG, 100% on lossless PNG;
  the same pairs of duplicates found.
* Categorical classifications (orientation, colour mode, blur, motion, under-
  and overexposure, harmony, tonal key, depth of field): identical.
* 47 of 53 numeric measures differ by less than 6% of their standard deviation
  across images; most differences are one unit in the last rounded digit and
  come from how the two libraries decode JPEG (on lossless PNG copies only the
  k-means measures differ).
* The colour palette, its shares and the hue measures of harmony differ,
  because R computes k-means with the Hartigan-Wong algorithm and Python with
  Lloyd's, from the same initial centres.

The lossless subset in `tests/parity/` turns these results into tests.

# Validation against reference data

Agreeing with R shows that the two packages compute the same thing, not that
it is right. The scripts below compare image-archives with references made
independently of it, on public data of the National Gallery of Art,
Washington (NGA, [open data](https://github.com/NationalGalleryOfArt/opendata),
CC0). Each writes its tables to `results/`.

```bash
python validation/processes_nga.py NGA_FOLDER
python validation/makers_nga.py NGA_FOLDER 200
python validation/duplicates_nga.py NGA_FOLDER WORK_FOLDER 200
python validation/measures_controlled.py WORK_FOLDER/originals 60
```

`NGA_FOLDER` holds the NGA's `objects.csv`, `objects_terms.csv`,
`published_images.csv`, `objects_constituents.csv` and `constituents.csv`.

## Photographic processes

The NGA describes each photograph twice: a free-text medium and a technique
chosen by its cataloguers from a controlled list. `classify_process()` reads
only the free text; the catalogued technique is the reference (21,105
photographs with one technique that has a counterpart, 24 techniques).

| Measure | Result |
| --- | --- |
| Photographs given a process | 86.9% (99.8% leaving out the 2,742 "contact sheets", which are not a process) |
| Correct among those given a process | 99.4% |
| Mean recall across the 24 techniques | 96.0% |

Most remaining disagreements are between the museum's two fields (a medium
of "albumen silver print" catalogued as a salted paper print), not errors of
reading. The validation found three gaps in the vocabulary, now filled:
"gum dichromate", "collodion print" and the misspelling "gelatin sliver".

## Makers linked to Wikidata

The NGA links many of its photographers to Wikidata. For 200 photographers
taken at random (seed 1), `link_makers()` was run with the name and the life
dates the museum gives, and with the name alone.

| Information | Linked | Correct among linked | Wrong links |
| --- | --- | --- | --- |
| Name and life dates | 91.5% | 100% | 0 |
| Name only | 86.5% | 100% | 0 |

With the default thresholds (score 0.7, margin 0.15) no link was wrong; the
remaining names are left `ambiguous` for review rather than guessed. Lower
thresholds link more names at the cost of the first errors
(`results/makers_nga_summary.csv`).

## Duplicates

200 open photographs of the NGA were copied with nine alterations that
archives introduce (reduced, recompressed at JPEG quality 20, cropped 5%,
rotated, mirrored, brightened 20%, greyscale, framed by a white margin,
cropped 10% and reduced): 1,800 copies to find among 1,990,000 pairs of
different photographs, which include series by the same photographer.

| Setting | Copies found | False pairs | Per million pairs |
| --- | --- | --- | --- |
| Default (as in R) | 68.7% | 2,675 | 1,344 |
| `verify=True` | 66.4% | 4 | 2.0 |
| `robust=True, verify=True` | **83.7%** | 12 | 6.0 |
| `robust=True, verify=True, threshold=10` | 86.9% | 35 | 17.6 |

The perceptual hash finds reduced, recompressed, rotated, mirrored,
brightened and greyscale copies (98.5-100%) but not cropped or framed ones
(3-12.5%). `robust=True` raises copies with a white margin to 91.5% and 5%
crops to 60%; `verify=True` removes almost all pairs of different
photographs whose hashes happen to be close. For research, use
`duplicates(photos, robust=True, verify=True)`; the defaults remain those of
the R implementation for comparability.

## Image measures

There are no public human ratings of these measures for historical
photographs, so they were checked against changes whose direction is known.
Sixty open NGA photographs were blurred, brightened, contrasted, saturated
and given noise at five increasing levels; for each image, the Spearman
correlation between the level and the measure was computed.

| Change | Measure | Images that follow it (rho >= 0.9) | Median rho |
| --- | --- | --- | --- |
| Blur | `sharpness` | 100% | 1.0 |
| Blur | `qc_focus` | 100% | 1.0 |
| Brightness | `brightness` | 100% | 1.0 |
| Contrast | `contrast` | 100% | 1.0 |
| Noise | `entropy` | 100% | 1.0 |
| Saturation (colour images) | `colourfulness` | 100% | 1.0 |
| Saturation (colour images) | `saturation` | 100% | 1.0 |

Measures follow their changes without exception. This shows that they
measure what they name; whether they match what viewers perceive, and how
they relate to aesthetic or historical judgements, needs human ratings,
which are planned.
