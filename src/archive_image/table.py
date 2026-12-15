"""The common schema shared with the R package photoarchive.

Every function that reads images returns a :class:`pandas.DataFrame` with the
columns of :func:`schema`, whatever the archive, so that tables from different
sources can be combined with :func:`combine` and analysed with the same code.
The schema is identical to the one of the R package *photoarchive*, so a table
written by either package can be read by the other.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np
import pandas as pd

__all__ = ["COLUMNS", "NUMERIC_COLUMNS", "combine", "empty_table", "measures", "new_table", "schema"]

_SCHEMA: list[tuple[str, str, str]] = []


def _group(group: str, **columns: str) -> None:
    _SCHEMA.extend((name, group, description) for name, description in columns.items())


_group(
    "identity",
    photo_id="Identifier in the table: source and identifier in the source",
    source="Source (see sources())",
    source_id="Identifier of the record in the source",
    url="Page of the image in the source",
    title="Title",
)
_group(
    "authorship",
    photographer="Photographer, studio or maker; unknown authors are left empty",
    photographer_wikidata="Wikidata identifier of the maker",
    photographer_ulan="Getty ULAN identifier of the maker",
    photographer_nationality="Nationality or citizenship of the maker",
    photographer_gender="Gender of the maker, as recorded by the source or Wikidata",
    photographer_birth="Year of birth of the maker",
    photographer_death="Year of death of the maker",
    agency="Agency, studio or publication the maker worked for",
    role="Role of the person (artist, printer, ...)",
)
_group(
    "date",
    date_text="Date as written by the source",
    date_start="Earliest year",
    date_end="Latest year",
    date_precision="Precision of the date: year, decade, range, century or approximate",
)
_group(
    "process and format",
    medium="Medium or technique as written by the source",
    process="Photographic process (see processes())",
    process_aat="Getty AAT identifier of the process",
    colour="bw, toned or colour",
    classification="Classification in the source",
    format="Object type or format",
    dimensions="Dimensions as written by the source",
    width_cm="Width in centimetres",
    height_cm="Height in centimetres",
)
_group(
    "technical",
    camera="Camera",
    lens="Lens",
    exposure="Shutter speed",
    aperture="Aperture",
    iso="ISO sensitivity",
    focal_length="Focal length",
)
_group(
    "place",
    place_text="Place as written by the source",
    country="Country, as written or as an ISO code",
    place_wikidata="Wikidata identifier of the place",
    lat="Latitude",
    lon="Longitude",
)
_group(
    "content",
    description="Description of the image",
    caption="Caption written for the image",
    subjects="Subjects and depicted themes",
    keywords="Keywords, themes and styles",
    tags_aat="Getty AAT identifiers of the subjects",
    tags_wikidata="Wikidata identifiers of the subjects",
    language="Language of the record",
)
_group(
    "texts",
    story="Longer text about the image or the story it belongs to",
    jury_comment="Comment of a jury (awards and contests)",
    photographer_bio="Biography or note about the maker",
    notes="Notes by the maker, curators or educators",
    label_text="Text of the museum label or tombstone",
    inscriptions="Inscriptions, signatures and marks on the object",
    provenance_text="Ownership history",
    exhibitions="Exhibition history",
    bibliography="Publications and citations",
    conservation="Condition and conservation notes",
    transcription="Transcribed text from annotations (IIIF)",
    metadata_pairs="All label and value pairs given by the source (IIIF metadata), as JSON",
)
_group(
    "collection",
    institution="Institution that holds the object",
    collection="Collection or contest",
    department="Department or category",
    credit_line="Credit line",
    accession="Accession number",
    award="Award or contest category",
)
_group(
    "image",
    image_url="Image at the size used for analysis",
    image_thumbnail="Small image",
    iiif_service="IIIF Image API service",
    iiif_manifest="IIIF manifest of the object",
    iiif_canvas="IIIF canvas of the image",
    image_local="Local copy of the image",
)
_group(
    "rights",
    metadata_rights="Licence of the metadata",
    rights_text="Rights of the image as written by the source",
    rights_uri="Rights statement or licence URI",
    rights_label="Rights, normalised",
    reuse="open, attribution, non_commercial, restricted or unknown",
    attribution_text="Credit to use when reusing the image",
)
_group(
    "provenance",
    access_mode="How the record was obtained: api, bulk, sparql, iiif, oai, web or local",
    request_url="Request that returned the record",
    retrieved_at="Time of retrieval (UTC)",
    robots_status="robots.txt status for web harvesting",
    tdm_reservation="Text and data mining reservation found",
    legal_basis="Legal basis declared by the user",
)
_group("original record", source_record="Full original record as JSON")

COLUMNS: tuple[str, ...] = tuple(name for name, _, _ in _SCHEMA)
"""Names of the columns of every image table, in order."""

NUMERIC_COLUMNS: frozenset[str] = frozenset(
    {
        "date_start",
        "date_end",
        "photographer_birth",
        "photographer_death",
        "width_cm",
        "height_cm",
        "lat",
        "lon",
    }
)
"""Columns stored as floating point numbers; all the others are text."""

_MEASURES: list[tuple[str, str, str]] = []


def _measure(group: str, **columns: str) -> None:
    _MEASURES.extend((name, group, description) for name, description in columns.items())


_measure(
    "features",
    width_px="Width of the image file in pixels",
    height_px="Height of the image file in pixels",
    aspect="Width divided by height",
    orientation="landscape, portrait or square",
    brightness="Mean luminance (0-1)",
    contrast="Standard deviation of luminance",
    dynamic_range="Luminance from the 5th to the 95th percentile",
    shadows_pct="Pixels with luminance below 0.1 (%)",
    highlights_pct="Pixels with luminance above 0.9 (%)",
    colour_mode="bw, toned or colour",
    saturation="Mean saturation",
    colourfulness="Colourfulness (Hasler and Suesstrunk, 2003)",
    hue="Dominant hue (degrees)",
    warmth="Mean red minus blue",
    palette="Palette (hex colours)",
    palette_share="Share of each palette colour",
    sharpness="Variance of the Laplacian (x1000)",
    edge_density="Pixels on strong edges (%)",
    entropy="Entropy of luminance (bits)",
    centre_x="Visual centre of mass, horizontal (0-1)",
    centre_y="Visual centre of mass, vertical (0-1)",
    thirds_distance="Distance from the centre of mass to the nearest third intersection",
    symmetry_lr="Left-right symmetry (0-1)",
    symmetry_tb="Top-bottom symmetry (0-1)",
    negative_space_pct="Near-uniform areas (%)",
    complexity="JPEG bytes per pixel",
)
_measure(
    "quality",
    qc_focus="Variance of the Laplacian at 512 pixels (x1000)",
    qc_tenengrad="Mean squared gradient (x1000)",
    qc_blur="Much softer than the rest of the set (focus below blur_ratio times the median)",
    qc_motion_ratio="Ratio of the strongest to the weakest directional gradient energy",
    qc_motion="Probable motion blur",
    qc_clip_low_pct="Pixels at pure black (%)",
    qc_clip_high_pct="Pixels at pure white (%)",
    qc_clip_channel_pct="Largest share of clipped values in one colour channel (%)",
    qc_underexposed="Clipped shadows above the threshold",
    qc_overexposed="Clipped highlights above the threshold",
    dc_filled="Dublin Core elements filled (of 15)",
    dc_missing="Dublin Core elements missing",
)
_measure(
    "visual communication",
    sal_x1="Most salient region, horizontal (0-1)",
    sal_y1="Most salient region, vertical (0-1)",
    sal_x2="Second salient region, horizontal",
    sal_y2="Second salient region, vertical",
    sal_x3="Third salient region, horizontal",
    sal_y3="Third salient region, vertical",
    sal_concentration="Share of saliency in the top 10% of the image",
    sal_centre_x="Centre of saliency, horizontal",
    sal_centre_y="Centre of saliency, vertical",
    balance_offset="Distance from the visual centre of mass to the centre of the frame",
    balance_lr="Visual weight on the left half (0-1)",
    balance_tb="Visual weight on the top half (0-1)",
    clutter_edges="Pixels on edges (%)",
    clutter_orientation_entropy="Entropy of edge orientations (bits)",
    clutter_colour_spread="Spread of colours in CIELAB",
    clutter_colours="Colours covering at least 1% of the image",
    harmony="Colour scheme: achromatic, monochromatic, analogous, complementary, split_complementary, "
    "triadic or mixed",
    harmony_hues="Hues of the chromatic palette colours (degrees on the HSV colour wheel)",
    harmony_chroma="Mean chroma of the palette (CIELAB)",
    harmony_lightness_range="Lightness range of the palette (CIELAB L*)",
    harmony_warm_share="Share of the chromatic palette in warm hues",
)
_measure(
    "photographic technique",
    tone_key="high_key, low_key or middle_key",
    tone_median_l="Median lightness (CIELAB L*)",
    tone_range="Lightness from the 1st to the 99th percentile",
    tone_zone="Dominant zone of the Zone System (0-10)",
    tone_zones="Share of pixels in each zone, 0 to 10 (%)",
    tone_noise="Noise or grain level (Immerkaer, 1996), 0-255 scale",
    dof_sharp_share="Share of the image in sharp focus",
    dof_centre_border="Sharpness of the centre relative to the border",
    dof_isolation="Sharpest area relative to the median area",
    dof_class="shallow, deep or uncertain",
)
_measure(
    "embeddings",
    embedding_model="Model that produced the embedding",
)


def schema() -> pd.DataFrame:
    """Describe the columns of every image table.

    Returns
    -------
    pandas.DataFrame
        One row per column, with ``column``, ``group`` and ``description``.

    Examples
    --------
    >>> import archive_image as aimg
    >>> s = aimg.schema()
    >>> s.loc[s.column == "reuse", "description"].item()
    'open, attribution, non_commercial, restricted or unknown'

    """
    return pd.DataFrame(_SCHEMA, columns=["column", "group", "description"])


def measures() -> pd.DataFrame:
    """Describe the columns of the tables of measures (features, quality, ...).

    Returns
    -------
    pandas.DataFrame
        One row per measure, with ``column``, ``group`` and ``description``.

    """
    return pd.DataFrame(_MEASURES, columns=["column", "group", "description"])


def empty_table() -> pd.DataFrame:
    """Return an image table with no rows and every column of the schema."""
    return pd.DataFrame(
        {c: pd.Series(dtype="float64" if c in NUMERIC_COLUMNS else "object") for c in COLUMNS}
    )


def _first(value: Any) -> Any:
    """Return a scalar: the first element of a list, or the value itself."""
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _record(row: Mapping[str, Any]) -> Any:
    """Keep the original record as JSON text, whatever form it was given in."""
    value = row.get("source_record")
    if isinstance(value, (Mapping, list, tuple)):
        from ._util import to_json

        return to_json(value)
    return value


def new_table(rows: Iterable[Mapping[str, Any]], *, normalise: bool = True) -> pd.DataFrame:
    """Build an image table from records that follow the schema.

    Unknown keys are ignored, missing columns are filled with missing values,
    numeric columns are converted to numbers, and (unless ``normalise`` is
    false) dates, processes, rights and identifiers are normalised.

    Parameters
    ----------
    rows
        Records, each a mapping from column names to values.
    normalise
        Apply :func:`archive_image.normalise.normalise_table`.

    Returns
    -------
    pandas.DataFrame
        A table with the columns of :data:`COLUMNS`.

    """
    records = [{c: _first(r.get(c)) for c in COLUMNS} | {"source_record": _record(r)} for r in rows]
    if not records:
        return empty_table()
    df = pd.DataFrame.from_records(records, columns=list(COLUMNS))
    for c in COLUMNS:
        if c in NUMERIC_COLUMNS:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        else:
            df[c] = df[c].map(_as_text).astype("object")
    if normalise:
        from .normalise import normalise_table

        df = normalise_table(df)
    return df


def _as_text(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return str(value)


def conform(df: pd.DataFrame) -> pd.DataFrame:
    """Give any data frame the columns and types of the schema.

    Columns of the schema that are missing are added, extra columns are kept
    at the end, and numeric columns are converted to numbers. Useful to read
    a table written by *photoarchive* or by hand.
    """
    out = df.copy()
    for c in COLUMNS:
        if c not in out.columns:
            out[c] = np.nan if c in NUMERIC_COLUMNS else None
        if c in NUMERIC_COLUMNS:
            out[c] = pd.to_numeric(out[c], errors="coerce").astype("float64")
        else:
            out[c] = out[c].map(_as_text).astype("object")
    extra = [c for c in out.columns if c not in COLUMNS]
    return out[list(COLUMNS) + extra].reset_index(drop=True)


def combine(*tables: pd.DataFrame) -> pd.DataFrame:
    """Combine image tables from several sources.

    Repeats of the same record (same ``photo_id``) are removed, keeping the
    first one. To find the same image published by different archives, use
    :func:`archive_image.duplicates`.

    Examples
    --------
    >>> import archive_image as aimg
    >>> ex = aimg.example()
    >>> len(aimg.combine(ex, ex)) == len(ex)
    True

    """
    parts = [conform(t) for t in tables if isinstance(t, pd.DataFrame)]
    if not parts:
        return empty_table()
    out = pd.concat(parts, ignore_index=True)
    out = out.drop_duplicates(subset="photo_id", keep="first")
    return out.reset_index(drop=True)
