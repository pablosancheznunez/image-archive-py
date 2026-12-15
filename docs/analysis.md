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

`compare_features()` flags groups with fewer than 10 photographs (column
`few`) and warns about them. With small groups, or bounded measures such as
colourfulness, use `ci="bootstrap"`: its intervals make no assumption of
normality and stay within the values observed (the t interval of a small
group can go below zero).

Every analysis can be saved as CSV files with its notes, for supplementary
material: `c.save("results")`. For a whole dataset ready to deposit, see
[Sharing data and results](share.md).

Export everything for R, Stata, SPSS or a spreadsheet:

```python
aimg.export(c, "results/composition")          # one CSV per table, plus notes.json
aimg.export(study, "results/study.parquet")    # with a CSV data dictionary
```

Tables written by `export()` have the same columns as those of the R package
photoarchive, so a study can move between the two languages.
