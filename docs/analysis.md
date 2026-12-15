# Analysing collections

Analyses return an `Analysis`: a set of tables, with notes on how they were
made. Tables are attributes (`a.processes`) and items (`a["processes"]`).

```python
c = ia.composition(table, by="decade")        # periods, processes, colour, makers, places
c.process_timeline                           # first, median and last year of each process
r = ia.representation(table, attribute="gender")
r.by_group                                   # shares with 95% Wilson intervals
o = ia.openness(table)
o.public_domain_gap                          # probably public domain, not marked open
ia.compare_features(table, ia.features(table), by="process")   # means with 95% t intervals
```

Export everything for R, Stata, SPSS or a spreadsheet:

```python
ia.export(c, "results/composition")          # one CSV per table, plus notes.json
ia.export(study, "results/study.parquet")    # with a CSV data dictionary
```

Tables written by `export()` have the same columns as those of the R package
photoarchive, so a study can move between the two languages.
