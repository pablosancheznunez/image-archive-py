# Command line

```text
archive-image [--contact EMAIL] <command> ...

search SOURCE [QUERY]    met, aic, cma, europeana, smithsonian, commons
iiif URL                 a IIIF manifest or collection (--follow, --annotations)
oai ENDPOINT             an OAI-PMH repository (--set, --from, --until)
folder PATH              a folder of images (--metadata file.csv)
features | qc | vis | photo | duplicates TABLE
policy URL               robots.txt and TDM reservations
sources | schema
```

Every command that produces a table writes CSV to standard output, or to
`-o FILE` (CSV, TSV, JSON or Parquet by extension).

```bash
archive-image --contact you@example.org search aic street --max 100 -o street.csv
archive-image features street.csv -o street_features.csv
```
