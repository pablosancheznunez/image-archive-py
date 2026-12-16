# Command line

```text
image-archives [--contact EMAIL] [--workers N] <command> ...

Getting photographs
  search SOURCE [QUERY]    met, aic, cma, getty, europeana, smithsonian, commons
  iiif URL                 a IIIF manifest or collection (--follow, --annotations)
  oai ENDPOINT             an OAI-PMH repository (--set, --from, --until)
  bulk SOURCE              a whole collection file: met, moma, cma, nga
  web SITE                 world_press_photo or a generic site, responsibly
  awards AWARD             winners of a photography award, from Wikidata
  members AGENCY           photographers of an agency, from Wikidata
  folder PATH              a folder of images (--metadata file.csv)

Measuring and describing
  features | qc | vis | photo | duplicates | people TABLE
  text TABLE               frequent terms, characteristic words, themes
  places TABLE             country codes and continents

Sharing
  report TABLE -o FILE     a self-contained HTML report
  explore TABLE -o FILE    an interactive map of the collection
  package TABLE -o FOLDER  a data package with a datasheet, to deposit

Other
  policy URL               robots.txt and TDM reservations
  sources | schema
```

If your system does not let the `image-archives` executable run (managed
Windows computers sometimes block it), `python -m image_archives` does the
same.

Every command that produces a table writes CSV to standard output, or to
`-o FILE` (CSV, TSV, JSON or Parquet by extension).

```bash
image-archives --contact you@example.org search aic street --max 100 -o street.csv
image-archives features street.csv -o street_features.csv
```
