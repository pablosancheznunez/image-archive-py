"""Content analysis of photographs: codebooks, coders and reliability.

A study codes photographs with a :class:`Codebook` (variables, their
categories and definitions). Coders may be people, CLIP or a vision-language
model; every code is stored in the same long table (``photo_id``, ``coder``,
``variable``, ``value``), so that any two coders can be compared:

>>> import image_archive as ia
>>> book = ia.codebook({"violence": {"question": "Is violence visible?", "categories": ["yes", "no"]}})
>>> ia.coding_sheet(photos, book, "sheet_ana.csv")              # doctest: +SKIP
>>> humans = ia.read_codes(["sheet_ana.csv", "sheet_luis.csv"])  # doctest: +SKIP
>>> model = ia.code_model(photos, book)                           # doctest: +SKIP
>>> ia.reliability(pd.concat([humans, model]))                    # doctest: +SKIP

:func:`reliability` gives Krippendorff's alpha (Krippendorff, 2004), with
a bootstrap interval, Cohen's kappa and the percentage of agreement;
:func:`compare_coders` compares a coder (a model) with a reference (one
person, or the majority of several) with accuracy, kappa and precision and
recall per category. Krippendorff advises relying on variables with alpha
of at least 0.800 and drawing tentative conclusions from 0.667.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .catalogs import read_catalog
from .columns import excel_ready, read_spreadsheet, said
from .http import _settings
from .images import ImagesLike, image_inputs, read_image

__all__ = [
    "OLLAMA",
    "Codebook",
    "Variable",
    "asker_for",
    "claude_asker",
    "code_clip",
    "code_model",
    "codebook",
    "coding_sheet",
    "compare_coders",
    "default_model",
    "krippendorff_alpha",
    "label_studio",
    "openai_asker",
    "read_codes",
    "reliability",
]

DEFAULT_MODEL = "claude-opus-5-5"
"""The model used when neither ``configure(model=...)`` nor ``IMAGE_ARCHIVE_MODEL`` names one."""
OLLAMA = "http://localhost:11434/v1"
"""Address of a local Ollama server, for :func:`openai_asker`."""
CODE_COLUMNS = ["photo_id", "coder", "variable", "value"]


# Codebooks ------------------------------------------------------------------------------


@dataclass
class Variable:
    """A variable of a codebook: a question and its categories."""

    name: str
    question: str
    categories: list[str]
    definitions: dict[str, str] = field(default_factory=dict)
    level: str = "nominal"
    instructions: str | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.name):
            raise ValueError(f"Variable names must be identifiers (letters, digits, _): {self.name!r}")
        if len(self.categories) < 2:
            raise ValueError(f"{self.name}: a variable needs at least two categories")
        if self.level not in ("nominal", "ordinal", "interval", "ratio"):
            raise ValueError(f"{self.name}: level must be nominal, ordinal, interval or ratio")
        self.categories = [str(c) for c in self.categories]


@dataclass
class Codebook:
    """A set of variables to code, with a title and version recorded with every code."""

    variables: list[Variable]
    title: str = "Codebook"
    version: str = "1"

    def __getitem__(self, name: str) -> Variable:
        for v in self.variables:
            if v.name == name:
                return v
        raise KeyError(name)

    @property
    def names(self) -> list[str]:
        """Names of the variables."""
        return [v.name for v in self.variables]

    def to_frame(self) -> pd.DataFrame:
        """Return the codebook as a table, one row per category of each variable."""
        rows = []
        for v in self.variables:
            for i, c in enumerate(v.categories):
                rows.append(
                    {
                        "variable": v.name,
                        "question": v.question,
                        "level": v.level,
                        "order": i + 1,
                        "category": c,
                        "definition": v.definitions.get(c),
                        "instructions": v.instructions,
                    }
                )
        return pd.DataFrame(rows)

    def save(self, file: str | Path) -> Path:
        """Write the codebook as CSV (one row per category) or JSON, by extension."""
        path = Path(file)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".json":
            data = {
                "title": self.title,
                "version": self.version,
                "variables": [v.__dict__ for v in self.variables],
            }
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
        else:
            self.to_frame().to_csv(path, index=False, lineterminator="\n")
        return path

    def prompt(self) -> str:
        """Instructions for a coder, person or model: every variable, its categories and definitions."""
        out = [f"{self.title} (version {self.version})", ""]
        for v in self.variables:
            out.append(f"{v.name}: {v.question}")
            if v.instructions:
                out.append(f"  {v.instructions}")
            for c in v.categories:
                d = v.definitions.get(c)
                out.append(f"  - {c}" + (f": {d}" if d else ""))
            out.append("")
        return "\n".join(out).strip()


def codebook(
    variables: Mapping[str, Any] | pd.DataFrame | str | Path, *, title: str = "Codebook", version: str = "1"
) -> Codebook:
    """Create a codebook from a dictionary, a table or a file (CSV or JSON).

    Parameters
    ----------
    variables
        A dictionary ``{name: {"question": ..., "categories": [...] or
        {category: definition}, "level": ..., "instructions": ...}}``; a table
        with one row per category (columns ``variable``, ``question``,
        ``category`` and optionally ``definition``, ``level``, ``order``,
        ``instructions``), as :meth:`Codebook.save` writes; or the path of such
        a CSV or JSON file.
    title, version
        Recorded with every code, so that results say which codebook they used.

    """
    if isinstance(variables, str | Path):
        path = Path(variables)
        if path.suffix.lower() == ".json":
            try:
                data = json.loads(path.read_text("utf-8-sig"))
                found = [Variable(**v) for v in data["variables"]]
            except (ValueError, TypeError, KeyError) as e:
                raise ValueError(f"{path.name} is not a codebook written by Codebook.save()") from e
            return Codebook(
                found,
                title=data.get("title", title),
                version=str(data.get("version", version)),
            )
        rows: pd.DataFrame = read_spreadsheet(path).fillna("")  # also CSV files that Excel saved
        variables = rows
    if isinstance(variables, pd.DataFrame):
        d = variables.copy()
        lacking = [c for c in ("variable", "question", "category") if c not in d]
        if lacking:
            raise ValueError(f"A codebook needs variable, question and category; missing: {lacking}")
        if "order" in d:
            d = d.assign(_o=pd.to_numeric(d["order"], errors="coerce")).sort_values(["_o"], kind="stable")
        out = []
        for name, g in d.groupby("variable", sort=False):
            first = g.iloc[0]
            defs = {
                str(c): str(x)
                for c, x in zip(g["category"], g.get("definition", [None] * len(g)), strict=True)
                if x not in (None, "") and not (isinstance(x, float) and np.isnan(x))
            }
            inst = first.get("instructions") if "instructions" in g else None
            out.append(
                Variable(
                    str(name),
                    str(first["question"]),
                    [str(c) for c in g["category"]],
                    defs,
                    said(first.get("level")) or "nominal" if "level" in g else "nominal",
                    said(inst) or None,
                )
            )
        return Codebook(out, title=title, version=version)
    out = []
    for name, spec in variables.items():
        cats = spec["categories"]
        defs = dict(cats) if isinstance(cats, Mapping) else dict(spec.get("definitions") or {})
        out.append(
            Variable(
                name,
                spec.get("question", name),
                list(cats),
                {str(k): str(v) for k, v in defs.items()},
                spec.get("level", "nominal"),
                spec.get("instructions"),
            )
        )
    return Codebook(out, title=title, version=version)


# Human coding -----------------------------------------------------------------------------


def _link(row: Mapping[Any, Any]) -> str | None:
    for col in ("url", "image_url", "image_local"):
        v = row.get(col)
        if isinstance(v, str) and v:
            return v
    return None


def coding_sheet(
    table: pd.DataFrame,
    book: Codebook,
    file: str | Path,
    *,
    coder: str | None = None,
    shuffle: bool = True,
    seed: int = 1,
) -> Path:
    """Write a sheet for a person to code: one row per photograph, one empty column per variable.

    The order is shuffled (with ``seed``) so that coders do not all meet the
    photographs in the same order. The codebook is written beside the sheet
    (``*_codebook.csv``). Read the filled sheets with :func:`read_codes`.
    """
    rows = table.to_dict("records")
    if shuffle:
        order = np.random.default_rng(seed).permutation(len(rows))
        rows = [rows[i] for i in order]
    sheet = pd.DataFrame(
        {
            "photo_id": [r.get("photo_id") for r in rows],
            "coder": coder or "",
            "link": [_link(r) for r in rows],
            "title": [r.get("title") for r in rows],
            **{v: "" for v in book.names},
            "notes": "",
        }
    )
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in (".xlsx", ".xls"):
        excel_ready(sheet).to_excel(path, index=False)
    else:
        sheet.to_csv(path, index=False, lineterminator="\n")
    book.save(path.with_name(path.stem + "_codebook.csv"))
    return path


def label_studio(table: pd.DataFrame, book: Codebook, folder: str | Path) -> Path:
    """Write a Label Studio project: ``config.xml`` (the codebook) and ``tasks.json`` (the photographs).

    Import ``tasks.json`` into a project whose labelling interface is
    ``config.xml``; export the annotations as JSON and read them with
    :func:`read_codes`. Images must be reachable by the coders' browsers
    (``image_url``, or a local copy served by Label Studio).
    """
    from xml.sax.saxutils import quoteattr

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    parts = [
        "<View>",
        '  <Image name="image" value="$image" zoom="true"/>',
        '  <Text name="title" value="$title"/>',
    ]
    for v in book.variables:
        parts.append(f"  <Header value={quoteattr(v.question)}/>")
        parts.append(f'  <Choices name="{v.name}" toName="image" choice="single" required="true">')
        for c in v.categories:
            hint = v.definitions.get(c)
            extra = f" hint={quoteattr(hint)}" if hint else ""
            parts.append(f"    <Choice value={quoteattr(c)}{extra}/>")
        parts.append("  </Choices>")
    parts.append("</View>")
    (root / "config.xml").write_text("\n".join(parts) + "\n", "utf-8")
    tasks = [
        {
            "data": {
                "photo_id": r.get("photo_id"),
                "image": r.get("image_url") or r.get("image_thumbnail") or _link(r),
                "title": r.get("title") or "",
            }
        }
        for r in table.to_dict("records")
    ]
    (root / "tasks.json").write_text(json.dumps(tasks, indent=1, ensure_ascii=False) + "\n", "utf-8")
    return root


def _label_studio_codes(data: list[Mapping[str, Any]]) -> pd.DataFrame:
    rows = []
    for task in data:
        pid = (task.get("data") or {}).get("photo_id")
        for ann in task.get("annotations") or []:
            who = ann.get("completed_by")
            coder = who.get("email") if isinstance(who, Mapping) else who
            for res in ann.get("result") or []:
                choices = (res.get("value") or {}).get("choices") or []
                for ch in choices:
                    rows.append(
                        {"photo_id": pid, "coder": str(coder), "variable": res.get("from_name"), "value": ch}
                    )
    return pd.DataFrame(rows, columns=CODE_COLUMNS)


def read_codes(
    sources: str | Path | pd.DataFrame | Iterable[str | Path | pd.DataFrame],
    *,
    book: Codebook | None = None,
    coder: str | None = None,
) -> pd.DataFrame:
    """Read filled coding sheets (CSV, Excel) or Label Studio exports (JSON) into one long table.

    Parameters
    ----------
    sources
        Files or tables: sheets from :func:`coding_sheet` (one column per
        variable), long tables (``photo_id``, ``coder``, ``variable``,
        ``value``) or Label Studio JSON exports.
    book
        With a codebook, only its variables are read and values outside its
        categories raise an error (a typing mistake in a sheet).
    coder
        Coder name when a sheet has none; by default the file name.

    """
    if isinstance(sources, str | Path | pd.DataFrame):
        sources = [sources]
    frames = []
    for src in sources:
        name = coder
        if isinstance(src, pd.DataFrame):
            d = src
        else:
            path = Path(src)
            name = name or path.stem
            if path.suffix.lower() == ".json":
                try:
                    frames.append(_label_studio_codes(json.loads(path.read_text("utf-8-sig"))))
                except (ValueError, TypeError, AttributeError) as e:
                    raise ValueError(f"{path.name} is not an export of Label Studio") from e
                continue
            d = read_spreadsheet(path)  # also CSV files that Excel saved with semicolons
        if "photo_id" not in d:
            raise ValueError(f"{name or 'The table'}: codes need the column photo_id")
        if {"variable", "value"} <= set(d.columns):
            long = d[[c for c in CODE_COLUMNS if c in d.columns]].copy()
        else:
            names = (
                book.names
                if book
                else [c for c in d.columns if c not in ("photo_id", "coder", "link", "title", "notes")]
            )
            long = d.melt(
                id_vars=[c for c in ("photo_id", "coder") if c in d.columns],
                value_vars=names,
                var_name="variable",
                value_name="value",
            )
        if "coder" not in long or long["coder"].fillna("").eq("").all():
            long["coder"] = name or "coder"
        long["coder"] = long["coder"].fillna("").replace("", name or "coder")
        frames.append(long)
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=CODE_COLUMNS)
    out["value"] = out["value"].astype("object").where(out["value"].notna(), None)
    out["value"] = out["value"].map(lambda v: None if v is None or str(v).strip() == "" else str(v).strip())
    out = out[out["value"].notna()].reset_index(drop=True)
    if book is not None:
        out = out[out["variable"].isin(book.names)].reset_index(drop=True)
        for v in book.variables:
            bad = sorted(set(out.loc[out["variable"] == v.name, "value"]) - set(v.categories))
            if bad:
                raise ValueError(f"{v.name}: values not in the codebook: {bad}")
    return out


# Automatic coders ----------------------------------------------------------------------------


def code_clip(
    x: ImagesLike,
    book: Codebook,
    *,
    embeddings: Any = None,
    template: str = "a photograph of {}",
    legal_basis: str | None = None,
) -> pd.DataFrame:
    """Code photographs with CLIP, without training: each takes the category whose description is closest.

    Each category is described by its definition, or by ``template`` filled
    with its name. Give ``embeddings`` from :func:`embed` (with a text
    encoder) to reuse them; otherwise CLIP is loaded. Returns the long table
    of codes, with ``score`` (the probability CLIP gives the chosen category)
    and coder ``"clip:<model>"``. Zero-shot CLIP is a baseline: validate it
    against people with :func:`compare_coders` before relying on it.
    """
    from .embeddings import embed

    emb = embeddings if embeddings is not None else embed(x, legal_basis=legal_basis)
    if emb.text_encoder is None:
        raise ValueError("code_clip() needs embeddings with a text encoder (a CLIP model).")
    rows = []
    for v in book.variables:
        texts = [v.definitions.get(c) or template.format(c) for c in v.categories]
        t = np.asarray(emb.text_encoder(texts), dtype=np.float32)
        t = t / np.linalg.norm(t, axis=1, keepdims=True)
        logits = 100.0 * emb.vectors @ t.T
        p = np.exp(logits - logits.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        best = p.argmax(axis=1)
        for i, pid in enumerate(emb.ids):
            rows.append(
                {
                    "photo_id": pid,
                    "coder": f"clip:{emb.model}",
                    "variable": v.name,
                    "value": v.categories[int(best[i])],
                    "score": round(float(p[i, best[i]]), 4),
                }
            )
    return pd.DataFrame(rows)


Asker = Callable[[bytes, str, dict[str, Any]], Mapping[str, Any]]
"""A function ``(jpeg_bytes, prompt, json_schema) -> answer`` that asks a vision model."""


def _schema(book: Codebook) -> dict[str, Any]:
    props: dict[str, Any] = {}
    for v in book.variables:
        props[v.name] = {"type": "string", "enum": v.categories, "description": v.question}
    props["rationale"] = {
        "type": "string",
        "description": "One or two sentences on what in the image decided the codes.",
    }
    return {
        "type": "object",
        "properties": props,
        "required": [*book.names, "rationale"],
        "additionalProperties": False,
    }


def _jpeg(src: str, size: int) -> bytes:
    from PIL import Image

    a = read_image(src)
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    img.thumbnail((size, size))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def default_model() -> str:
    """Return the model used when a function is given neither ``ask`` nor ``model``.

    It is the one set with ``configure(model=...)``, else the environment
    variable ``IMAGE_ARCHIVE_MODEL``, else the one in the reference table
    ``models.csv``, which :func:`image_archive.update_catalogs` keeps up to
    date without a new release, else :data:`DEFAULT_MODEL`.
    """
    return _settings.model or os.environ.get("IMAGE_ARCHIVE_MODEL") or _suggested_model() or DEFAULT_MODEL


def _suggested_model() -> str | None:
    models = read_catalog("models.csv").set_index("provider")["model"]
    return str(models["anthropic"]) if "anthropic" in models.index else None


def asker_for(model: str | None = None, *, effort: str | None = None) -> Asker:
    """Return an :data:`Asker` from a model name.

    ``"ollama:<model>"`` uses a local Ollama server, ``"openai:<model>"`` the
    OpenAI API, and ``"anthropic:<model>"`` or a bare name Claude. With no
    name, :func:`default_model` decides.
    """
    provider, name = _split_model(model or default_model())
    if provider == "ollama":
        return openai_asker(name, base_url=OLLAMA)
    if provider == "openai":
        return openai_asker(name)
    return claude_asker(name, effort=effort)


def _split_model(spec: str) -> tuple[str, str]:
    head, sep, rest = spec.partition(":")
    if sep and head.lower() in {"ollama", "openai", "anthropic"}:
        return head.lower(), rest
    return "anthropic", spec


def _model_name(spec: str) -> str:
    provider, name = _split_model(spec)
    return name if provider == "anthropic" else f"{provider}:{name}"


def openai_asker(
    model: str,
    *,
    base_url: str = "https://api.openai.com/v1",
    api_key: str | None = None,
    temperature: float | None = 0.0,
    seed: int | None = None,
    strict_schema: bool = True,
    timeout: float = 300.0,
) -> Asker:
    """Return an :data:`Asker` for any server with the OpenAI chat completions interface.

    That covers OpenAI, and open-weight vision models served locally with
    Ollama (``base_url=OLLAMA``), vLLM, LM Studio or llama.cpp: images then
    never leave the researcher's computer, and the same model file gives the
    same codes years later.

    Parameters
    ----------
    model
        Model name on that server (``"gpt-5"``, ``"qwen2.5vl:7b"``...).
    base_url
        Server address, up to ``/v1``.
    api_key
        Key, if the server needs one; by default the ``OPENAI_API_KEY``
        environment variable (local servers need none).
    temperature, seed
        Sampling settings sent to the server (``None`` leaves the server's default).
    strict_schema
        Ask the server to constrain the answer to the codebook's JSON schema.
        Turn off for servers that do not support ``response_format``; the
        answer is then parsed from the text.
    timeout
        Seconds to wait for each answer.

    """
    key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY")
    url = base_url.rstrip("/") + "/chat/completions"

    def ask(image: bytes, prompt: str, schema: dict[str, Any]) -> Mapping[str, Any]:
        import requests

        text = prompt
        if not strict_schema:
            text += "\n\nAnswer only with a JSON object following this schema:\n" + json.dumps(schema)
        data = base64.standard_b64encode(image).decode("ascii")
        content = [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}},
        ]
        body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": content}]}
        if temperature is not None:
            body["temperature"] = temperature
        if seed is not None:
            body["seed"] = seed
        if strict_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": True},
            }
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            r = requests.post(url, json=body, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            return {"_status": f"error: {e}"}
        if r.status_code != 200:
            return {"_status": f"error: HTTP {r.status_code}"}
        res = r.json()
        choice = (res.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        if message.get("refusal"):
            return {"_status": "refused"}
        answer = message.get("content")
        if not answer:
            return {"_status": f"no answer ({choice.get('finish_reason')})"}
        found = re.search(r"\{.*\}", answer, re.S)
        if found is None:
            return {"_status": "no JSON in the answer"}
        try:
            out = json.loads(found.group(0))
        except json.JSONDecodeError:
            return {"_status": "no JSON in the answer"}
        if not isinstance(out, dict):
            return {"_status": "no JSON in the answer"}
        return {**out, "_model": res.get("model", model)}

    return ask


def claude_asker(
    model: str | None = None, *, effort: str | None = None, client: Any = None
) -> Asker:  # pragma: no cover - calls the API
    """Return an :data:`Asker` that codes with Claude, through the Anthropic API.

    Needs ``pip install anthropic`` and credentials (``ant auth login`` or
    ``ANTHROPIC_API_KEY``). Answers follow the codebook's JSON schema
    (structured outputs); a refusal is recorded as such.
    """
    try:
        import anthropic
    except ImportError as e:
        raise ImportError('code_model() with Claude needs: pip install "image-archive[models]"') from e
    api = client or anthropic.Anthropic()
    model = _split_model(model or default_model())[1]

    def ask(image: bytes, prompt: str, schema: dict[str, Any]) -> Mapping[str, Any]:
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": 16000,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64.standard_b64encode(image).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "output_config": {"format": {"type": "json_schema", "schema": schema}},
        }
        if effort:
            params["output_config"]["effort"] = effort
        res = api.beta.messages.create(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params
        )
        if res.stop_reason == "refusal":
            return {"_status": "refused"}
        text = next((b.text for b in res.content if b.type == "text"), None)
        if text is None:
            return {"_status": f"no answer ({res.stop_reason})"}
        return {**json.loads(text), "_model": res.model}

    return ask


_INSTRUCTIONS = (
    "You are coding a photograph for a content analysis study. Look only at what the image shows, "
    "together with the archival record given below; do not guess beyond them. Apply the codebook's "
    "definitions literally. Answer every variable with exactly one of its categories.\n\n"
)


def code_model(
    x: ImagesLike,
    book: Codebook,
    *,
    model: str | None = None,
    effort: str | None = None,
    ask: Asker | None = None,
    context: Sequence[str] = ("title", "caption", "date_text"),
    size: int = 1024,
    legal_basis: str | None = None,
) -> pd.DataFrame:
    """Code photographs with a vision-language model, following a codebook.

    Each photograph is sent, with the codebook and the record's ``context``
    columns, to the model, which answers with one category per variable and
    a short rationale, constrained to the codebook's categories.

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    book
        The codebook.
    model, effort
        Model (``"claude-opus-5-5"``, ``"openai:gpt-5"``,
        ``"ollama:qwen2.5vl:7b"``) and Claude effort; by default
        :func:`default_model`. Ignored with ``ask``.
    ask
        Another model: :func:`openai_asker`, :func:`claude_asker`, or a
        function ``(jpeg_bytes, prompt, json_schema) -> answer`` (see
        :data:`Asker`).
    context
        Record columns given to the model with the image.
    size
        Longest side, in pixels, of the image sent.
    legal_basis
        Needed for images that are not open. Sending an image to a model
        provider is a disclosure to a third party: check that your legal basis
        and the archive's terms allow it.

    Returns
    -------
    pandas.DataFrame
        The long table of codes (coder ``"model:<model>"``) with
        ``rationale`` and ``status`` (``ok``, ``refused`` or an error).

    """
    spec = model or default_model()
    asker = ask or asker_for(spec, effort=effort)
    name = f"model:{_model_name(spec)}" if ask is None else "model:custom"
    schema = _schema(book)
    base = _INSTRUCTIONS + book.prompt()
    records: dict[str, Any] = {}
    if isinstance(x, pd.DataFrame) and "photo_id" in x:
        records = {str(r["photo_id"]): r for r in x.to_dict("records")}
    rows = []
    for pid, src in image_inputs(x, legal_basis=legal_basis, size=size):
        rec = records.get(str(pid), {})
        facts = [f"{c}: {rec[c]}" for c in context if isinstance(rec.get(c), str) and rec[c].strip()]
        prompt = base + ("\n\nArchival record:\n" + "\n".join(facts) if facts else "")
        try:
            answer = dict(asker(_jpeg(src, size), prompt, schema))
            status = str(answer.pop("_status", "ok"))
        except Exception as e:  # one failure must not stop a study; it is recorded
            answer, status = {}, f"error: {type(e).__name__}: {e}"[:200]
        for v in book.variables:
            value = answer.get(v.name)
            if value is not None and value not in v.categories:
                value, st = None, f"invalid value {answer.get(v.name)!r}"
            else:
                st = status if value is not None or status != "ok" else "missing"
            rows.append(
                {
                    "photo_id": pid,
                    "coder": name,
                    "variable": v.name,
                    "value": value,
                    "rationale": answer.get("rationale"),
                    "status": st,
                    "codebook": f"{book.title} v{book.version}",
                }
            )
    if not rows:
        return pd.DataFrame(
            columns=["photo_id", "coder", "variable", "value", "rationale", "status", "codebook"]
        )
    return pd.DataFrame(rows)


# Reliability -------------------------------------------------------------------------------


def _delta(values: np.ndarray, n_c: np.ndarray, level: str) -> np.ndarray:
    c = values[:, None]
    k = values[None, :]
    if level == "nominal":
        return (c != k).astype(float)
    if level == "interval":
        return (c - k) ** 2
    if level == "ratio":
        s = c + k
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(s == 0, 0.0, ((c - k) / s) ** 2)
    # ordinal: ranks of the values
    cum = np.cumsum(n_c)
    m = len(values)
    d = np.zeros((m, m))
    for i in range(m):
        for j in range(m):
            lo, hi = min(i, j), max(i, j)
            s = cum[hi] - (cum[lo - 1] if lo > 0 else 0)
            d[i, j] = (s - (n_c[i] + n_c[j]) / 2) ** 2
    return d


def _label(v: Any) -> str:
    """Nominal value as text, so that 1 and 1.0 are the same category."""
    if isinstance(v, float | np.floating) and float(v).is_integer():
        return str(int(v))
    return str(v)


def krippendorff_alpha(data: Any, level: str = "nominal") -> float:
    """Krippendorff's alpha for a coders x units matrix (missing values as NaN or None).

    ``level`` is ``nominal``, ``ordinal``, ``interval`` or ``ratio``. Ordinal,
    interval and ratio need numeric values (ordinal: the order of categories).
    """
    m = pd.DataFrame(data)
    units = [col.dropna().tolist() for _, col in m.items()]
    units = [u for u in units if len(u) >= 2]
    if not units:
        return float("nan")
    if level == "nominal":
        units = [[_label(v) for v in u] for u in units]
        labels = sorted({v for u in units for v in u})
    else:
        units = [[float(v) for v in u] for u in units]
        labels = sorted({v for u in units for v in u})
    index = {v: i for i, v in enumerate(labels)}
    o = np.zeros((len(labels), len(labels)))
    for u in units:
        counts = np.zeros(len(labels))
        for v in u:
            counts[index[v]] += 1
        o += (np.outer(counts, counts) - np.diag(counts)) / (len(u) - 1)
    n_c = o.sum(axis=1)
    n = n_c.sum()
    vals = np.arange(len(labels), dtype=float) if level == "nominal" else np.asarray(labels, dtype=float)
    d = _delta(vals, n_c, level)
    d_o = (o * d).sum() / n
    d_e = (np.outer(n_c, n_c) * d).sum() / (n * (n - 1))
    if d_e == 0:
        return 1.0 if d_o == 0 else float("nan")
    return float(1 - d_o / d_e)


def _kappa(a: pd.Series, b: pd.Series) -> float:
    cats = sorted(set(a) | set(b))
    if len(a) == 0:
        return float("nan")
    p_o = float((a.to_numpy() == b.to_numpy()).mean())
    pa = a.value_counts(normalize=True)
    pb = b.value_counts(normalize=True)
    p_e = sum(float(pa.get(c, 0)) * float(pb.get(c, 0)) for c in cats)
    return float("nan") if p_e == 1 else (p_o - p_e) / (1 - p_e)


def reliability(
    codes: pd.DataFrame,
    *,
    book: Codebook | None = None,
    coders: Sequence[str] | None = None,
    level: str | None = None,
    resamples: int = 1000,
    seed: int = 1,
) -> pd.DataFrame:
    """Agreement between coders, one row per variable.

    Parameters
    ----------
    codes
        Long table of codes (from :func:`read_codes`, :func:`code_model`...).
    book
        The codebook, for the level of measurement and the order of ordinal
        categories.
    coders
        Coders to compare (by default all).
    level
        Level of measurement for every variable, overriding the codebook.
    resamples
        Bootstrap resamples of photographs for the interval of alpha (0 for none).
    seed
        Seed of the bootstrap.

    Returns
    -------
    pandas.DataFrame
        ``variable``, ``level``, ``coders``, ``units`` (photographs coded by
        at least two), ``agreement`` (share of pairs that agree),
        ``alpha`` with ``alpha_low`` and ``alpha_high`` (95% bootstrap),
        ``kappa`` (Cohen's, mean over pairs of coders) and ``reading``
        (``reliable`` from 0.800, ``tentative`` from 0.667, else ``unreliable``).

    """
    d = codes.dropna(subset=["value"])
    if coders is not None:
        d = d[d["coder"].isin(coders)]
    rng = np.random.default_rng(seed)
    rows = []
    for key, g in d.groupby("variable", sort=False):
        var = str(key)
        lev = level or (book[var].level if book is not None and var in book.names else "nominal")
        wide = g.pivot_table(index="coder", columns="photo_id", values="value", aggfunc="first")
        if lev != "nominal":
            order = book[var].categories if book is not None and var in book.names else None
            wide = wide.apply(
                lambda col, order=order: col.map(
                    lambda v: (
                        order.index(v) + 1 if order and v in order else pd.to_numeric(v, errors="coerce")
                    )
                )
            )
        wide = wide.loc[:, wide.notna().sum() >= 2]
        alpha = krippendorff_alpha(wide, lev)
        low = high = float("nan")
        if resamples and wide.shape[1] > 1:
            boots = []
            cols = wide.columns.to_numpy()
            for _ in range(resamples):
                pick = rng.choice(cols, size=len(cols), replace=True)
                sample = wide[pick]
                sample.columns = range(len(pick))
                boots.append(krippendorff_alpha(sample, lev))
            boots = [b for b in boots if np.isfinite(b)]
            if boots:
                low, high = (float(np.quantile(boots, q)) for q in (0.025, 0.975))
        agree, pairs, kappas = 0, 0, []
        names = list(wide.index)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                both = wide.loc[[names[i], names[j]]].dropna(axis=1)
                if both.shape[1] == 0:
                    continue
                a, b = both.iloc[0], both.iloc[1]
                agree += int((a.to_numpy() == b.to_numpy()).sum())
                pairs += both.shape[1]
                kappas.append(_kappa(a.astype(str), b.astype(str)))
        reading = "reliable" if alpha >= 0.8 else "tentative" if alpha >= 0.667 else "unreliable"
        rows.append(
            {
                "variable": var,
                "level": lev,
                "coders": len(names),
                "units": int(wide.shape[1]),
                "agreement": round(agree / pairs, 3) if pairs else np.nan,
                "alpha": round(alpha, 3),
                "alpha_low": round(low, 3),
                "alpha_high": round(high, 3),
                "kappa": round(float(np.nanmean(kappas)), 3) if kappas else np.nan,
                "reading": reading if np.isfinite(alpha) else None,
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=[
                "variable",
                "level",
                "coders",
                "units",
                "agreement",
                "alpha",
                "alpha_low",
                "alpha_high",
                "kappa",
                "reading",
            ]
        )
    return pd.DataFrame(rows)


def compare_coders(
    codes: pd.DataFrame, candidate: str, reference: str | Sequence[str], *, per_category: bool = False
) -> pd.DataFrame:
    """Compare a coder (a model) with a reference: one person, or the majority of several.

    Parameters
    ----------
    codes
        Long table of codes.
    candidate
        The coder to evaluate, such as ``"model:claude-opus-5-5"``.
    reference
        A coder, or several whose majority (ties left out) is the reference.
    per_category
        Return precision, recall and F1 per category instead of one row per variable.

    Returns
    -------
    pandas.DataFrame
        Per variable: ``units``, ``accuracy``, ``kappa`` and ``macro_f1``;
        or, per category, ``precision``, ``recall``, ``f1`` and ``support``.

    """
    refs = [reference] if isinstance(reference, str) else list(reference)
    d = codes.dropna(subset=["value"])
    ref = d[d["coder"].isin(refs)]
    maj = (
        ref.groupby(["variable", "photo_id"])["value"]
        .agg(lambda s: s.mode().iloc[0] if len(s.mode()) == 1 else None)
        .dropna()
        .rename("reference")
    )
    cand = d[d["coder"] == candidate].groupby(["variable", "photo_id"])["value"].first().rename("candidate")
    both = pd.concat([maj, cand], axis=1, join="inner").reset_index()
    rows = []
    for key, g in both.groupby("variable", sort=False):
        var = str(key)
        cats = sorted(set(g["reference"]) | set(g["candidate"]))
        f1s = []
        for c in cats:
            tp = int(((g["candidate"] == c) & (g["reference"] == c)).sum())
            fp = int(((g["candidate"] == c) & (g["reference"] != c)).sum())
            fn = int(((g["candidate"] != c) & (g["reference"] == c)).sum())
            p = tp / (tp + fp) if tp + fp else np.nan
            r = tp / (tp + fn) if tp + fn else np.nan
            f = 2 * p * r / (p + r) if p and r and np.isfinite(p) and np.isfinite(r) else 0.0
            f1s.append(f)
            if per_category:
                rows.append(
                    {
                        "variable": var,
                        "category": c,
                        "precision": round(p, 3) if np.isfinite(p) else np.nan,
                        "recall": round(r, 3) if np.isfinite(r) else np.nan,
                        "f1": round(f, 3),
                        "support": tp + fn,
                    }
                )
        if not per_category:
            rows.append(
                {
                    "variable": var,
                    "units": len(g),
                    "accuracy": round(float((g["candidate"] == g["reference"]).mean()), 3),
                    "kappa": round(_kappa(g["reference"], g["candidate"]), 3),
                    "macro_f1": round(float(np.mean(f1s)), 3),
                }
            )
    return pd.DataFrame(rows)
