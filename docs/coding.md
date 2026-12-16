# Codebooks, coders and reliability

Content analysis needs a codebook, coders who apply it to the same images,
and a measure of how far they agree. image-archives keeps the three together.

## A codebook

```python
book = ia.codebook({
    "scene": {"question": "What kind of scene is mainly shown?",
              "categories": ["conflict", "protest", "disaster", "daily life", "portrait", "other"]},
    "people": {"question": "How many people are clearly visible?",
               "categories": ["none", "one", "two to five", "more than five"], "level": "ordinal"},
    "distance": {"question": "Shot scale of the main subject",
                 "categories": {"close": "head and shoulders or closer",
                                "medium": "waist up to full body",
                                "wide": "people small in their surroundings"},
                 "level": "ordinal"},
}, title="Press photographs", version="1")

book.to_frame()             # one row per category, for an appendix
book.save("codebook.csv")   # or .json; ia.codebook("codebook.csv") reads it back
```

Each variable has a question, its categories (with definitions if given),
a level of measurement (nominal, ordinal, interval or ratio) and optional
instructions.

## Coding

```python
ia.coding_sheet(sample, book, "coding/coder_a.csv", coder="A", seed=1)
ia.coding_sheet(sample, book, "coding/coder_b.csv", coder="B", seed=2)
```

Each coder gets the images in a different order, with a link to every image
and the codebook beside the sheet. Sheets can be `.csv` or `.xlsx` (with
openpyxl). For Label Studio, `ia.label_studio(sample, book, "project/")`
writes the labelling configuration and the tasks.

```python
codes = ia.read_codes(["coding/coder_a.csv", "coding/coder_b.csv"], book=book)
```

`read_codes()` reads sheets, long tables or Label Studio exports, and stops
on any value that is not in the codebook, saying where it is.

## Reliability

```python
ia.reliability(codes, book=book)
```

For every variable: Krippendorff's alpha at the variable's level, with a
bootstrap 95% interval, the mean pairwise Cohen's kappa, the percentage of
agreement and a reading (reliable at 0.80 or more, tentative from 0.667,
unreliable below). `ia.krippendorff_alpha()` computes alpha alone, with any
number of coders and missing codes.

## A model as a coder

```python
model = ia.code_model(sample, book, legal_basis=basis)            # Claude, with the codebook as prompt
ia.compare_coders(pd.concat([codes, model]), candidate="claude-opus-5-5", reference=["A", "B"])
clip = ia.code_clip(sample, book, embeddings=emb)                 # zero-shot with CLIP, offline
```

`code_model()` needs `pip install "image-archives[models]"` and an
Anthropic API key; it records refusals and invalid answers instead of
guessing. Compare a model with the people before using it, and report the
comparison: it is a check, not a replacement for coders.
