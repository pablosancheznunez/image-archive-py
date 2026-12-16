# Reading what images show

These functions describe images: the text in them, what they show, the
objects in them, when they were taken, and whether the same photograph
circulated in several places. They are aids to research; check a sample of
their results before relying on them.

## Text in images

```python
ia.ocr(photos, lang="eng+spa")      # captions, signs, stamps; needs Tesseract and "image-archives[ocr]"
```

## Descriptions and tags

```python
ia.describe(photos, legal_basis=basis)          # a description by a vision-language model
ia.tag(photos, labels=ia.vision.SCENES)         # zero-shot tags with CLIP, offline
```

`describe()` asks for what is visible only: it does not name people unless
the record does, and does not guess anyone's gender, race, ethnicity or age.

## Objects

```python
ia.detect_objects(photos, threshold=0.6)         # people, vehicles, animals... (torchvision)
```

## Dating

```python
model = ia.date_model(embeddings, dated)        # learns dates from dated images (CLIP embeddings)
model.summary                                   # cross-validated error (MAE, within 5 and 10 years) and a baseline
model.predict(undated_embeddings)
```

## Circulation

```python
ia.circulation(photos, ia.duplicates(photos))   # groups of the same photograph across archives
```
