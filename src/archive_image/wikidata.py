"""Link makers to Wikidata: identifiers, gender, nationality, life dates and ULAN.

Archives describe makers unevenly: one gives a nationality, another only a
name. Linking names to Wikidata fills these gaps in the same way for every
archive, which studies of representation need.

Matching is done in two steps so that it can be checked:

1. :func:`link_makers` proposes, for every distinct name, the best Wikidata
   person, with a score and the reasons for it, and marks each name as
   ``linked``, ``ambiguous`` or ``not found``;
2. :func:`fill_makers` copies the data of the linked makers into the empty
   fields of the table. Nothing recorded by the archive is overwritten.

Wikidata is edited by volunteers: its coverage of photographers is uneven
(better for well-known, Western and male photographers), and gender is
recorded as Wikidata records it. Report the share of makers linked, and check
a sample of links by hand.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import quote

import pandas as pd

from ._util import is_missing, progress
from .table import conform

__all__ = ["fill_makers", "link_makers"]

_API = "https://www.wikidata.org/w/api.php"
HUMAN = "Q5"
PHOTOGRAPHER = "Q33231"
ARTISTS = frozenset(
    {
        "Q483501",  # artist
        "Q1028181",  # painter
        "Q1281618",  # sculptor
        "Q644687",  # illustrator
        "Q329439",  # engraver
        "Q1930187",  # journalist
        "Q42973",  # architect
        "Q11774202",  # essayist
        "Q15296811",  # draughtsperson
        "Q3391743",  # visual artist
        "Q2526255",  # film director
    }
)
_ANONYMOUS = re.compile(
    r"^(unknown|anonymous|anon\.?|unidentified|desconocido|an[oó]nimo|inconnu|autor desconocido|n/a|none)\b",
    re.IGNORECASE,
)


def _fold(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def clean_name(name: str | None) -> tuple[str | None, int | None, int | None]:
    """Turn an archive's form of a name into ``(name, birth, death)``.

    ``"Williams, Byrd M. (Byrd Moore), 1872-1951"`` becomes
    ``("Byrd M. Williams", 1872, 1951)``; anonymous makers give ``None``.
    """
    if is_missing(name):
        return None, None, None
    s = str(name).split("\n")[0].strip()
    if not s or _ANONYMOUS.match(s):
        return None, None, None
    birth = death = None
    m = re.search(r",?\s*\(?(?:b\.\s*)?(\d{4})\s*[-–]\s*(\d{4})?\)?\s*\.?$", s)
    if m:
        birth = int(m.group(1))
        death = int(m.group(2)) if m.group(2) else None
        s = s[: m.start()].strip()
    s = re.sub(r"\([^)]*\)", "", s).strip(" ,.;")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if len(parts) == 2 and not re.search(
        r"\b(jr|sr|ii|iii|studio|company|co|inc)\b", parts[1], re.IGNORECASE
    ):
        s = f"{parts[1]} {parts[0]}"
    s = re.sub(r"\s+", " ", s).strip()
    return (s or None), birth, death


def _life_years(*texts: Any) -> tuple[int | None, int | None]:
    """Find life dates such as "1837-1921" or "(b. 1890)" in an archive's maker or biography text."""
    for text in texts:
        if is_missing(text):
            continue
        m = re.search(r"\b(1[5-9]\d\d|20[0-2]\d)\s*[-\u2013]\s*(1[5-9]\d\d|20[0-2]\d)\b", str(text))
        if m:
            return int(m.group(1)), int(m.group(2))
        m = re.search(r"\bb(?:orn|\.)\s*(1[5-9]\d\d|20[0-2]\d)\b", str(text), re.IGNORECASE)
        if m:
            return int(m.group(1)), None
    return None, None


def _year(claims: Mapping[str, Any], prop: str) -> int | None:
    for c in claims.get(prop, []):
        t = (((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("time")
        if t:
            m = re.match(r"^([+-]\d+)-", t)
            if m:
                return int(m.group(1))
    return None


def _ids(claims: Mapping[str, Any], prop: str) -> list[str]:
    out = []
    for c in claims.get(prop, []):
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, Mapping) and v.get("id"):
            out.append(str(v["id"]))
        elif isinstance(v, str):
            out.append(v)
    return out


def _get(params: str, delay: float) -> Any:
    from .apis import _mediawiki_json

    return _mediawiki_json(f"{_API}?format=json&{params}", delay)


def _entities(ids: Iterable[str], props: str, language: str, delay: float) -> dict[str, Any]:
    ids = list(dict.fromkeys(ids))
    out: dict[str, Any] = {}
    for i in range(0, len(ids), 50):
        chunk = "|".join(ids[i : i + 50])
        res = _get(f"action=wbgetentities&ids={chunk}&props={props}&languages={language}|en", delay)
        out.update(res.get("entities") or {})
    return out


def _label(entity: Mapping[str, Any], language: str) -> str | None:
    labels = entity.get("labels") or {}
    for lang in (language, "en"):
        if lang in labels:
            return str(labels[lang]["value"])
    return None


def _score(
    name: str, entity: Mapping[str, Any], birth: int | None, death: int | None, language: str
) -> tuple[float, list[str]]:
    claims = entity.get("claims") or {}
    if HUMAN not in _ids(claims, "P31"):
        return 0.0, ["not a person"]
    names = {_fold(v["value"]) for v in (entity.get("labels") or {}).values()}
    names |= {_fold(a["value"]) for vs in (entity.get("aliases") or {}).values() for a in vs}
    want = _fold(name)
    reasons = []
    if want in names:
        score = 0.5
        reasons.append("same name")
    elif any(want in n or n in want for n in names if n):
        score = 0.25
        reasons.append("similar name")
    else:
        score = 0.1
        reasons.append("found by search")
    occupations = set(_ids(claims, "P106"))
    if PHOTOGRAPHER in occupations:
        score += 0.3
        reasons.append("photographer")
    elif occupations & ARTISTS:
        score += 0.15
        reasons.append("artist")
    b, d = _year(claims, "P569"), _year(claims, "P570")
    for want_year, got, what in ((birth, b, "birth"), (death, d, "death")):
        if want_year is not None and got is not None:
            if abs(want_year - got) <= 1:
                score += 0.2
                reasons.append(f"same {what} year")
            else:
                score -= 0.5
                reasons.append(f"different {what} year")
    return round(min(score, 1.0), 2), reasons


def link_makers(
    table: pd.DataFrame,
    *,
    language: str = "en",
    min_score: float = 0.7,
    margin: float = 0.15,
    candidates: int = 5,
    delay: float = 1.0,
) -> pd.DataFrame:
    """Propose a Wikidata person for every distinct maker of a table.

    Each name is searched in Wikidata, among all items and among people
    recorded as photographers; candidates who are people are scored
    by name (0.5 if the name or an alias is the same), occupation (+0.3 for
    photographers, +0.15 for other artists) and life dates when the archive
    gives them (+0.2 each when they agree, -0.5 when they do not). A name is
    ``linked`` when the best candidate scores at least ``min_score`` and
    ``margin`` more than the next one; ``ambiguous`` otherwise; or
    ``not found``. Makers that the archive already links to Wikidata are
    kept, with score 1.

    Parameters
    ----------
    table
        An image table.
    language
        Language of the labels returned (gender, nationality, descriptions).
    min_score, margin
        Thresholds for accepting a link.
    candidates
        Candidates looked at per name.
    delay
        Seconds between requests to Wikidata.

    Returns
    -------
    pandas.DataFrame
        One row per distinct name: ``photographer``, ``images``, ``status``,
        ``score``, ``reasons``, ``wikidata``, ``label``, ``description``,
        ``gender``, ``nationality``, ``birth``, ``death``, ``ulan`` and
        ``second_best`` (score of the next candidate). Review it, then pass it
        to :func:`fill_makers`.

    """
    t = conform(table)
    names = t["photographer"].dropna().astype(str)
    counts = names.value_counts()
    known = (
        t.dropna(subset=["photographer", "photographer_wikidata"])
        .drop_duplicates("photographer")
        .set_index("photographer")["photographer_wikidata"]
    )
    births = t.dropna(subset=["photographer"]).groupby("photographer")["photographer_birth"].first()
    deaths = t.dropna(subset=["photographer"]).groupby("photographer")["photographer_death"].first()
    bios = t.dropna(subset=["photographer"]).groupby("photographer")["photographer_bio"].first()

    proposals: dict[str, dict[str, Any]] = {}
    pending: dict[str, list[str]] = {}
    for raw in counts.index:
        row: dict[str, Any] = {"photographer": raw, "images": int(counts[raw])}
        if raw in known.index:
            proposals[raw] = {
                **row,
                "status": "linked",
                "score": 1.0,
                "reasons": "given by the archive",
                "wikidata": str(known[raw]),
            }
            pending[raw] = [str(known[raw])]
            continue
        name, b, d = clean_name(raw)
        if name is None:
            proposals[raw] = {**row, "status": "anonymous", "score": None, "reasons": None}
            continue
        b = b if b is not None else (None if is_missing(births.get(raw)) else int(births[raw]))
        d = d if d is not None else (None if is_missing(deaths.get(raw)) else int(deaths[raw]))
        if b is None and d is None:
            b, d = _life_years(raw, bios.get(raw))
        res = _get(
            f"action=wbsearchentities&type=item&limit={candidates}&language={language}"
            f"&uselang={language}&search={quote(name)}",
            delay,
        )
        ids = [r["id"] for r in res.get("search") or []]
        # Common names hide the photographer among namesakes: also search people recorded as photographers.
        photographers = _get(
            "action=query&list=search&srnamespace=0&srlimit=5"
            f"&srsearch={quote(name + ' haswbstatement:P106=' + PHOTOGRAPHER)}",
            delay,
        )
        found = [str(r["title"]) for r in (photographers.get("query") or {}).get("search") or []]
        ids = list(dict.fromkeys([*found, *ids]))
        proposals[raw] = {**row, "_name": name, "_birth": b, "_death": d}
        pending[raw] = ids

    all_ids = [i for ids in pending.values() for i in ids]
    entities = _entities(all_ids, "labels|aliases|descriptions|claims", language, delay) if all_ids else {}

    values: list[str] = []
    for raw in progress(list(proposals), total=len(proposals), desc="makers"):
        p = proposals[raw]
        ids = pending.get(raw, [])
        if p.get("status") == "linked":
            ent = entities.get(ids[0], {})
        else:
            if "_name" not in p:
                continue
            scored = sorted(
                (
                    (*_score(p["_name"], entities.get(i, {}), p["_birth"], p["_death"], language), i)
                    for i in ids
                ),
                key=lambda s: -s[0],
            )
            scored = [s for s in scored if s[0] > 0]
            if not scored:
                p.update(status="not found", score=None, reasons=None)
                continue
            best, reasons, qid = scored[0]
            second = scored[1][0] if len(scored) > 1 else None
            ok = best >= min_score and (second is None or best - second >= margin)
            p.update(
                status="linked" if ok else "ambiguous",
                score=best,
                reasons="; ".join(reasons),
                wikidata=qid,
                second_best=second,
            )
            ent = entities.get(qid, {})
        claims = ent.get("claims") or {}
        p.update(
            label=_label(ent, language),
            description=((ent.get("descriptions") or {}).get(language) or {}).get("value"),
            _gender=_ids(claims, "P21")[:1],
            _country=_ids(claims, "P27")[:1],
            birth=_year(claims, "P569"),
            death=_year(claims, "P570"),
            ulan=next(iter(_ids(claims, "P245")), None),
        )
        values += p["_gender"] + p["_country"]

    labels = _entities(values, "labels", language, delay) if values else {}
    rows = []
    for p in proposals.values():
        g, c = p.pop("_gender", []), p.pop("_country", [])
        p["gender"] = _label(labels.get(g[0], {}), language) if g else None
        p["nationality"] = _label(labels.get(c[0], {}), language) if c else None
        rows.append({k: v for k, v in p.items() if not k.startswith("_")})
    cols = [
        "photographer",
        "images",
        "status",
        "score",
        "reasons",
        "wikidata",
        "label",
        "description",
        "gender",
        "nationality",
        "birth",
        "death",
        "ulan",
        "second_best",
    ]
    return pd.DataFrame(rows).reindex(columns=cols)


def fill_makers(
    table: pd.DataFrame, links: pd.DataFrame, *, statuses: Iterable[str] = ("linked",)
) -> pd.DataFrame:
    """Fill empty maker fields of a table from the links of :func:`link_makers`.

    Only links whose ``status`` is in ``statuses`` are used (edit the status
    column after reviewing to accept or reject links). Values recorded by the
    archive are never replaced.
    """
    out = conform(table)
    use = links[links["status"].isin(list(statuses))].set_index("photographer")
    mapping = {
        "photographer_wikidata": "wikidata",
        "photographer_gender": "gender",
        "photographer_nationality": "nationality",
        "photographer_birth": "birth",
        "photographer_death": "death",
        "photographer_ulan": "ulan",
    }
    for col, src in mapping.items():
        value = out["photographer"].map(use[src]) if len(use) else pd.Series(None, index=out.index)
        empty = out[col].isna() | (out[col].astype(str).str.strip() == "")
        if col in ("photographer_birth", "photographer_death"):
            out.loc[empty, col] = pd.to_numeric(value[empty], errors="coerce")
        else:
            out[col] = out[col].astype(object)
            out.loc[empty, col] = value[empty].astype(object).where(value[empty].notna(), None)
    return out
