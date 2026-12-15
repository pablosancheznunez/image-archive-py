# Cross-language validation

`archive-image` (Python) re-implements the image measures of the R package
[photoarchive](https://github.com/pablosancheznunez/photoarchive). This folder
checks that both give the same results on the same images.

1. `make_images.py` copies the 20 example photographs into `images/` and adds
   four altered copies (rotated, mirrored, smaller, cropped), so that duplicate
   detection is tested too.
2. `r_reference.R` computes every measure with photoarchive 0.2.0 and writes
   them to `r_reference/`.
3. `cross_language.py` computes the same measures with archive-image and writes
   `cross_language.csv`: for each measure, the largest difference, that
   difference relative to the spread of the measure across images, the
   correlations and the share of identical values.

```bash
python validation/make_images.py
Rscript validation/r_reference.R validation/images validation/r_reference
python validation/cross_language.py
```

## Results (photoarchive 0.2.0, archive-image 0.1.0)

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
