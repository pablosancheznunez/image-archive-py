# Stability and updates

image-archive is meant to be used for years without being reinstalled for every
change in the world it reads. This page says what can change, how you will
hear about it, and what can be updated without a new release.

## Versions

The package follows [semantic versioning](https://semver.org/).

- **Before 1.0** (now), a minor version (0.x → 0.y) may change the public
  interface, but only after a deprecation period (below). Patch versions
  (0.x.y) only fix bugs.
- **From 1.0**, the functions, arguments and columns documented in the
  [reference](reference.md) are stable: they change only in a major version.

The public interface is what `import image_archive` exposes and the reference
documents. Names that start with an underscore, and the exact wording of
messages, are not part of it.

## Deprecations

A function, argument or column that is going to change keeps working for at
least two minor versions and six months, and raises a `DeprecationWarning`
that names its replacement. The [changelog](changelog.md) lists every
deprecation. To see them in your own code:

```python
import warnings
warnings.simplefilter("default", DeprecationWarning)
```

## Reference tables: updated without a new release

Archives change their terms, addresses and rights statements more often than
the package needs new code. The archives it knows (`sources.csv`), the
photographic processes and their Getty AAT terms, rights statements, themes,
countries and stop words are tables that can be updated on their own:

```python
import image_archive as ia

ia.update_catalogs()     # download the latest tables from the repository
ia.catalog_info()        # which copy of each table is in use, with its date and checksum
ia.reset_catalogs()      # go back to the tables shipped with the package
```

A downloaded table is kept only if it has exactly the columns (or fields) of
the shipped one, so an update can never break the code that reads it.
`update_catalogs(ref="v1.0.0")` takes the tables of a given release, for an
exact replication. Report `catalog_info()` in your methods or data package.
The tables are kept in your data folder (`IMAGE_ARCHIVE_DATA` sets another one).

## Vision-language models: chosen by setting, not by code

New models appear every few months. `describe()` and `code_model()` need no
new release to use one: the model is a setting.

```python
ia.configure(model="claude-opus-5-5")        # Claude (the default)
ia.configure(model="openai:gpt-5")           # OpenAI
ia.configure(model="ollama:qwen2.5vl:7b")    # a local model with Ollama: images never leave your computer
```

The environment variable `IMAGE_ARCHIVE_MODEL` does the same without
touching the code, and `ia.default_model()` says which model is in use. A
`model=` or `ask=` given to a function always wins.

## Sources that change

Archives change their APIs and pages without notice. Every week a live check
on GitHub Actions asks each source and opens an issue when one breaks.

