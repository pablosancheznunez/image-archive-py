# Contributing to image-archives

Thank you for helping. Bug reports, new connectors, corrections to the
vocabularies of processes and rights, and examples of use are all welcome.

## Reporting a problem

Open an issue with the code you ran, what you expected and what happened. For
problems with an archive, include the URL that failed (without API keys).

## Adding an archive

Most archives can be added without changing image-archives:

- IIIF manifests, OAI-PMH repositories and local folders already work.
- Archives with their own API can be added as a connector, in your own code
  or as a separate package (`image-archives-<archive>`). See
  [Writing a connector](https://pablosancheznunez.com/image-archives-py/connectors/).

A connector may become a built-in source when the archive is large, open and
stable. Open an issue first.

## Processes and rights

The vocabularies in `src/image_archives/data/processes.csv` and `rights.csv`
are shared with the R package
[photoarchive](https://github.com/pablosancheznunez/photoarchive). Changes
must be made to both, with the Getty AAT identifier of new processes and
examples of the text that should match.

## Development

```bash
git clone https://github.com/pablosancheznunez/image-archives-py
cd image-archives
python -m venv .venv && . .venv/bin/activate   # .venv\Scripts\activate on Windows
pip install -e ".[dev]"
pytest                      # tests never use the network
ruff check . && ruff format --check .
mypy src
mkdocs build --strict       # with pip install -e ".[docs]"
```

- Tests must not use the network: record responses in `tests/fixtures` and
  use `ia.http.use_transport()`.
- Image measures are ports of photoarchive: if you change one, change both
  and update `tests/parity` with the R reference values.
- Python 3.10 and the oldest dependencies in `pyproject.toml` must keep
  working (CI checks them).
- Notebooks are written by `notebooks/make_notebooks.py`: edit the cells
  there and run it.

## Conduct

Be kind and assume good faith. Harassment is not tolerated.

## Releasing

1. Update the version in `src/image_archives/_version.py`, `CITATION.cff` and
   `CHANGELOG.md`, and push.
2. On GitHub, publish a release with the tag `v` + version (for example
   `v0.1.0`). The `Release` workflow checks that the tag and the version
   match, builds the package and publishes it to PyPI through trusted
   publishing; no token is stored anywhere.
3. Zenodo archives the release and gives it a DOI, with the metadata in
   `.zenodo.json`. Add the DOI to `CITATION.cff` and the README.

Once only, before the first release: on pypi.org, add a pending trusted
publisher (project `image-archives`, owner `pablosancheznunez`, repository
`image-archives`, workflow `release.yml`, environment `pypi`), and switch the
repository on at zenodo.org/account/settings/github.
