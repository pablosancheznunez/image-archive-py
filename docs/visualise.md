# Seeing collections

Looking at many images at once, ordered by a date or a measure, is often the
quickest way to understand a collection and to check what the measures say.
These functions follow the *media visualisation* approach of Cultural
Analytics: the images themselves are the marks.

```python
import archive_image as aimg

photos = aimg.example()
study = aimg.analysis_table(photos, aimg.features(photos))

aimg.montage(study, sort_by="date_start", columns=10).save("montage.jpg")
aimg.image_plot(study, "date_start", "brightness").save("brightness.jpg")
aimg.palette_strip(study, sort_by="date_start").save("palettes.png")
aimg.timeline(photos, by="process")          # needs matplotlib
aimg.show_grid(photos)                       # thumbnails with captions, in Jupyter
```

| Function | Shows |
|---|---|
| `montage()` | Every image in a grid, ordered by any column (date, brightness, colourfulness, cluster...). |
| `image_plot()` | Each image placed by two columns, such as year and brightness. |
| `palette_strip()` | The dominant colours of every image as one bar per image. |
| `timeline()` | When each process, source or maker appears: range, middle half and median year. |
| `show_grid()` | A browsable grid of thumbnails with titles, makers and dates, linked to the archive. |

`montage()`, `image_plot()` and `palette_strip()` return Pillow images and need
no other package; `timeline()` needs matplotlib
(`pip install "archive-image[plot]"`).

!!! warning "Rights"
    Montages and image plots follow the same rights gate as every analysis:
    images that are not open are drawn only with a `legal_basis`, in memory.
    Such figures are for research; publish them only if the images allow it.
