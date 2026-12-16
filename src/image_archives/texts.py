"""Analyse the texts that describe photographs: titles, captions, stories, jury comments, labels.

The same method as ``pa_text()`` in the R package photoarchive, giving the
same results on the same table.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from functools import lru_cache
from importlib import resources

import pandas as pd

from ._util import is_missing
from .analysis import Analysis, _group
from .table import conform

__all__ = ["TEXT_FIELDS", "text", "themes"]

TEXT_FIELDS = (
    "title",
    "caption",
    "description",
    "story",
    "jury_comment",
    "notes",
    "label_text",
    "subjects",
    "keywords",
    "transcription",
)
"""Columns analysed by default."""

_WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|['-])*[^\W\d_]|[^\W\d_]")


def _data(name: str) -> pd.DataFrame:
    with resources.files("image_archives.data").joinpath(name).open("r", encoding="utf-8") as fh:
        return pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])


@lru_cache(maxsize=1)
def _stop_words() -> pd.DataFrame:
    return _data("stopwords.csv")


def themes() -> pd.DataFrame:
    """Return the dictionary of themes used by :func:`text`.

    In English, Spanish, French, German, Italian and Portuguese (``lang``
    ``en``, ``es``, ``fr``, ``de``, ``it``, ``pt``).

    Themes: conflict, migration, protest, climate, health, children, death,
    work, religion, city, landscape, portrait, women and sport. Columns
    ``theme``, ``lang`` and ``term``. Edit it, or pass your own, to suit your
    research.
    """
    return _data("themes.csv")


def text(
    table: pd.DataFrame,
    *,
    fields: Sequence[str] = TEXT_FIELDS,
    by: str | None = None,
    lang: Sequence[str] = ("en", "es"),
    dictionary: pd.DataFrame | None = None,
    top: int = 50,
) -> Analysis:
    """Analyse the texts that describe photographs.

    Titles, captions, descriptions, stories, jury comments, notes, labels,
    subjects, keywords and transcriptions are read together.

    Parameters
    ----------
    table
        An image table.
    fields
        Text columns to analyse.
    by
        Optional grouping: ``"decade"``, ``"year"`` or any column, such as
        ``"source"`` or ``"award"``.
    lang
        Languages of the stop words and themes: any of ``"en"``, ``"es"``,
        ``"fr"``, ``"de"``, ``"it"`` and ``"pt"``. The default, English and
        Spanish, gives the same results as the R package photoarchive.
    dictionary
        A theme dictionary like :func:`themes` (``theme``, ``lang``, ``term``).
    top
        Number of frequent terms to keep.

    Returns
    -------
    Analysis
        Tables ``terms`` (the most frequent words, without stop words, and in
        how many photographs they appear), ``keyness`` (the words most
        characteristic of each group, with the log-likelihood G2 against the
        other groups), ``themes_by_photo`` (which photographs mention each
        theme) and ``themes_by_group`` (the percentage of photographs per
        group).

    Notes
    -----
    Dictionaries count words; they do not understand them. Read a sample of
    the texts behind each theme before drawing conclusions.

    """
    t = conform(table)
    fields = [f for f in fields if f in t.columns]
    stop = set(_stop_words().loc[_stop_words()["lang"].isin(lang), "word"].str.lower())
    texts = [" ".join(str(v) for v in row if not is_missing(v)) for row in t[fields].itertuples(index=False)]
    tokens = [[w for w in _WORD.findall(s.lower()) if len(w) > 2 and w not in stop] for s in texts]

    group = pd.Series("all", index=t.index) if by is None else _group(t, by).astype(object)
    group = group.where(group.notna(), "(none)").astype(str)
    groups = sorted(group.unique())

    counts = Counter(w for tk in tokens for w in tk)
    docs = Counter(w for tk in tokens for w in set(tk))
    terms = pd.DataFrame(
        [
            {"term": w, "n": n, "photographs": docs[w]}
            for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
    ).head(top)
    if terms.empty:
        terms = pd.DataFrame(columns=["term", "n", "photographs"])

    keyness = pd.DataFrame(columns=["group", "term", "n", "n_other", "g2"])
    if by is not None and len(groups) > 1:
        total = sum(counts.values())
        parts = []
        for g in groups:
            inside = Counter(w for tk, gg in zip(tokens, group, strict=True) if gg == g for w in tk)
            n1 = sum(inside.values())
            if not n1:
                continue
            n2 = total - n1
            rows = []
            for w, o1 in inside.items():
                if o1 < 2:
                    continue
                o2 = counts[w] - o1
                e1 = n1 * (o1 + o2) / total
                e2 = n2 * (o1 + o2) / total
                g2 = 2 * (o1 * math.log(o1 / e1) + (o2 * math.log(o2 / e2) if o2 > 0 else 0))
                if o1 / n1 > o2 / max(n2, 1):
                    rows.append({"group": g, "term": w, "n": o1, "n_other": o2, "g2": round(g2, 2)})
            rows.sort(key=lambda r: (-r["g2"], r["term"]))
            parts.extend(rows[:15])
        if parts:
            keyness = pd.DataFrame(parts)

    dic = themes() if dictionary is None else dictionary
    dic = dic[dic["lang"].isin(lang)]
    names = sorted(dic["theme"].unique())
    by_photo = pd.DataFrame({"photo_id": t["photo_id"].to_numpy()})
    for name in names:
        words = set(dic.loc[dic["theme"] == name, "term"].str.lower())
        by_photo[name] = [bool(words.intersection(tk)) for tk in tokens]
    by_group = []
    for g in groups:
        mask = (group == g).to_numpy()
        row: dict[str, object] = {
            "group": g,
            "photographs": int(mask.sum()),
            "with_text": sum(1 for s, m in zip(texts, mask, strict=True) if m and s),
        }
        for name in names:
            row[name] = round(100 * float(by_photo.loc[mask, name].mean()), 1)
        by_group.append(row)

    return Analysis(
        name="text",
        tables={
            "terms": terms,
            "keyness": keyness,
            "themes_by_photo": by_photo,
            "themes_by_group": pd.DataFrame(by_group),
        },
        notes={"fields": ", ".join(fields), "photographs": len(t), "by": by or "all"},
    )
