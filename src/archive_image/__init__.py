"""archive-image: images across digital archives.

Access, harmonisation, rights and analysis of the images of museums,
libraries and archives. Records from IIIF, OAI-PMH, museum APIs and local
folders are brought into one schema, shared with the R package
*photoarchive*; rights are made explicit; images are analysed in memory.

Examples
--------
>>> import archive_image as aimg
>>> ex = aimg.example()
>>> ex[["title", "process", "reuse"]].head(3)  # doctest: +SKIP
>>> feats = aimg.features(ex)  # doctest: +SKIP

"""

from __future__ import annotations

from . import analysis, apis, dedup, files, http, iiif, images, local, normalise, oai, policy, table, visual
from ._version import __version__
from .analysis import (
    Analysis,
    analysis_table,
    compare_features,
    composition,
    decade,
    openness,
    representation,
)
from .apis import SOURCES, search
from .dedup import duplicates
from .embeddings import Embeddings, embed
from .example import example, sources
from .files import dictionary, export, read_table
from .http import ArchiveError, configure
from .iiif import build_manifest, iiif_image_url, parse_manifest, read_annotations, read_iiif
from .images import ImageAccessWarning, read_image
from .local import download, embedded_metadata, fill_from_embedded, read_folder
from .normalise import classify_process, classify_rights, parse_dates, processes
from .oai import harvest, parse_oai
from .policy import site_policy
from .table import COLUMNS, combine, conform, measures, new_table, schema
from .visual import (
    features,
    photo,
    photo_dof,
    photo_tone,
    qc,
    qc_exposure,
    qc_focus,
    qc_metadata,
    vis,
    vis_balance,
    vis_clutter,
    vis_harmony,
    vis_saliency,
)

__all__ = [
    "COLUMNS",
    "SOURCES",
    "Analysis",
    "ArchiveError",
    "Embeddings",
    "ImageAccessWarning",
    "__version__",
    "analysis",
    "analysis_table",
    "apis",
    "build_manifest",
    "classify_process",
    "classify_rights",
    "combine",
    "compare_features",
    "composition",
    "configure",
    "conform",
    "decade",
    "dedup",
    "dictionary",
    "download",
    "duplicates",
    "embed",
    "embedded_metadata",
    "example",
    "export",
    "features",
    "files",
    "fill_from_embedded",
    "harvest",
    "http",
    "iiif",
    "iiif_image_url",
    "images",
    "local",
    "measures",
    "new_table",
    "normalise",
    "oai",
    "openness",
    "parse_dates",
    "parse_manifest",
    "parse_oai",
    "photo",
    "photo_dof",
    "photo_tone",
    "policy",
    "processes",
    "qc",
    "qc_exposure",
    "qc_focus",
    "qc_metadata",
    "read_annotations",
    "read_folder",
    "read_iiif",
    "read_image",
    "read_table",
    "representation",
    "schema",
    "search",
    "site_policy",
    "sources",
    "table",
    "vis",
    "vis_balance",
    "vis_clutter",
    "vis_harmony",
    "vis_saliency",
    "visual",
]
