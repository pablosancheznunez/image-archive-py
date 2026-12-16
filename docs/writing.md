# Writing articles

## The methods section

```python
print(ia.methods_text(photos, sample=sample, reliability=rel))
print(ia.methods_text(photos, sample=sample, reliability=rel, language="es"))
```

`methods_text()` describes what was done from the tables themselves: the
sources and how many images each gave, the date of retrieval and the
version of image-archives, the span of dates, how many images are open and
the legal basis for the rest, the sample and its weights, and the
reliability of every coded variable. Citations are in Pandoc form
(`[@krippendorff2004]`), ready for Quarto or R Markdown; `cite="none"`
leaves them out.

## References

```python
ia.bibliography(photos, uses=["reliability", "trend", "regression"], file="references.bib")
```

BibTeX for image-archives, for the methods used (`ia.manuscript.USES`) and
one entry for every collection in the table, with its URL and date of
access.

## Figures and plates

```python
ia.figure_style()                                  # matplotlib settings for journals
ia.save_figure(fig, "figures/trend", formats=("pdf", "png"), dpi=600)
p = ia.plate(selected, columns=3, figure=2, legal_basis=basis)
p.save("figures/plate2.png")                       # images with letters; p.captions for the legend
ia.credit_line(row)                                # "Photographer, Title, date. Institution. Rights."
ia.permissions(selected)                           # what needs permission to be reproduced
```

## A project

```python
ia.quarto_project("my-article", title="A century of processes")
```

Writes a Quarto project: `paper.qmd`, `references.bib`, `_quarto.yml` and
folders for data and figures.
