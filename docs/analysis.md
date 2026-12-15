# Analysing collections

Analyses return an `Analysis`: a set of tables, with notes on how they were
made. Tables are attributes (`a.processes`) and items (`a["processes"]`).

```python
c = aimg.composition(table, by="decade")        # periods, processes, colour, makers, places
c.process_timeline                           # first, median and last year of each process
r = aimg.representation(table, attribute="gender")
r.by_group                                   # shares with 95% Wilson intervals
o = aimg.openness(table)
o.public_domain_gap                          # probably public domain, not marked open
aimg.compare_features(table, aimg.features(table), by="process")   # means with 95% t intervals
```

Export everything for R, Stata, SPSS or a spreadsheet:

```python
aimg.export(c, "results/composition")          # one CSV per table, plus notes.json
aimg.export(study, "results/study.parquet")    # with a CSV data dictionary
```

Tables written by `export()` have the same columns as those of the R package
photoarchive, so a study can move between the two languages.
