# Rights and responsible use

Studying images at scale raises questions of copyright, of the terms of each
archive, and of what computational measures can and cannot say.
`archive-image` makes these questions explicit instead of hiding them.

## Reuse categories

Each record's rights statement (a Creative Commons or RightsStatements.org
URI, or free text in several languages) is classified as:

| `reuse` | Meaning |
| --- | --- |
| `open` | Public domain, CC0, no known copyright |
| `attribution` | CC BY, CC BY-SA |
| `non_commercial` | CC BY-NC and similar |
| `restricted` | In copyright, all rights reserved |
| `unknown` | Not stated or not recognised |

## The rights gate

Analyses read images in memory and keep nothing. Even so, images that are not
`open`, `attribution` or `non_commercial` are skipped with a warning unless
you give a legal basis:

```python
feats = aimg.features(table, legal_basis="Text and data mining for research (EU Directive 2019/790, art. 3)")
```

`download()` saves only reusable images. With `research_cache=True` and a
`legal_basis`, protected images go to a separate `research-cache` folder with
a notice not to redistribute them, and `manifest.csv` records the basis for
each file.

!!! note
    The legal basis is your responsibility. The text and data mining exception
    of EU law, fair use in the United States, or a licence from the archive
    are different things; ask your institution when in doubt.

## Public domain that is not open

`openness()` estimates which images are probably in the public domain (the
maker died more than 70 years ago, or an anonymous image is more than 120
years old) but are not marked open. This is a screening rule for research on
open access policies, not legal advice.

## Websites

Before collecting from a website, check what it allows:

```python
aimg.site_policy("https://www.example.org/collection/123")
```

reads robots.txt (RFC 9309) and text and data mining reservations
(TDMRep: `/.well-known/tdmrep.json` and the `tdm-reservation` header).

## What measures mean

Brightness or sharpness are physical properties. Saliency, harmony,
"complexity" or a depth-of-field class are computational proxies inspired by
the literature on visual perception; they describe, they do not judge.
Embeddings reflect the data their model was trained on, which
under-represents many places, periods and communities. Report them as proxies
and check them against the images.
