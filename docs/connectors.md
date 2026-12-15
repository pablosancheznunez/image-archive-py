# Writing a connector

archive-image reads any IIIF manifest, any OAI-PMH repository and any folder
of images, and searches six APIs. For another archive with its own API, a
connector of a few lines makes it searchable with `search()`.

## A connector is a function

It receives the query and any of the options `max_results`, `object_type`,
`open_only`, `date_from`, `date_to`, `key` and `delay` (only those it
declares are passed), and returns rows with columns of the
[schema](reference.md). `source_id` is required; `date_text`, `rights_text`,
`process_text` and the maker fields are normalised by archive-image.

```python
import archive_image as aimg
from urllib.parse import quote


def search_my_museum(query, max_results=100, key="", delay=0.5):
    url = f"https://api.example.org/objects?q={quote(query or '')}&size={max_results}&apikey={key}"
    data = aimg.http.get_json(url, delay=delay)
    for r in data["items"]:
        yield {
            "source_id": r["id"],
            "title": r.get("title"),
            "photographer": r.get("maker"),
            "date_text": r.get("date"),
            "process_text": r.get("medium"),
            "rights_text": r.get("licence"),
            "image_url": r.get("image"),
            "url": r.get("webpage"),
            "institution": "My Museum",
            "source_record": r,  # the original record, kept as JSON
        }


aimg.register_source(
    id="mymuseum",
    search=search_my_museum,
    name="My Museum",
    key_variable="MYMUSEUM_API_KEY",
    homepage="https://api.example.org",
)
photos = aimg.search("mymuseum", "harbour")
```

Use `aimg.http.get_json()` or `aimg.http.get()` for requests: they identify
the researcher, space requests to each host, honour `Retry-After`, cache, and
can be replaced by recorded responses in tests with
`aimg.http.use_transport()`.

## Sharing it as a package

Put the connector in a package and declare it as an entry point:

```toml
# pyproject.toml
[project]
name = "archive-image-mymuseum"
dependencies = ["archive-image"]

[project.entry-points."archive_image.sources"]
mymuseum = "archive_image_mymuseum:connector"
```

```python
# archive_image_mymuseum/__init__.py
import archive_image as aimg

connector = aimg.Connector(id="mymuseum", search=search_my_museum, name="My Museum")
```

Once the package is installed, `aimg.search("mymuseum", ...)` works and
`aimg.sources()` lists it with status `plugin`. A connector that fails to load
gives a warning and does not affect the others.

## A good connector

- Returns open images as `reuse == "open"`: pass the archive's licence text
  or URL in `rights_text`.
- Keeps the archive's own words (`date_text`, `process_text`) and lets
  archive-image normalise them.
- Respects the archive's terms, rate limits and robots.txt
  (`aimg.site_policy()`).
- Comes with tests that use recorded responses, not the live API.
