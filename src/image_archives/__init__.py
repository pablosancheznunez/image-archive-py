"""image-archives: images across digital archives.

Access, harmonisation, rights and analysis of the images of museums,
libraries and archives. Records from IIIF, OAI-PMH, museum APIs and local
folders are brought into one schema, shared with the R package
*photoarchive*; rights are made explicit; images are analysed in memory.

Examples
--------
>>> import image_archives as ia
>>> ex = ia.example()
>>> ex[["title", "process", "reuse"]].head(3)  # doctest: +SKIP
>>> feats = ia.features(ex)  # doctest: +SKIP

"""

from __future__ import annotations

from . import (
    analysis,
    apis,
    bulkfiles,
    coding,
    contests,
    database,
    dedup,
    files,
    http,
    iiif,
    images,
    linked,
    local,
    manuscript,
    normalise,
    oai,
    packages,
    people,
    places,
    plots,
    plugins,
    policy,
    reports,
    stats,
    table,
    texts,
    vision,
    visual,
    webpages,
    wikidata,
)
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
from .bulkfiles import bulk
from .coding import (
    Codebook,
    code_clip,
    code_model,
    codebook,
    coding_sheet,
    compare_coders,
    krippendorff_alpha,
    label_studio,
    read_codes,
    reliability,
)
from .contests import CONTESTS, contest_summary, normalise_outlet, outlet_type, winners, winners_from_table
from .database import sql, to_duckdb
from .dedup import duplicates
from .embeddings import Embeddings, embed
from .example import example, sources
from .explorer import explore
from .files import dictionary, export, read_table
from .http import ArchiveError, configure
from .iiif import build_manifest, iiif_image_url, iiif_region, parse_manifest, read_annotations, read_iiif
from .images import ImageAccessWarning, read_image
from .linked import sparql
from .local import download, embedded_metadata, fill_from_embedded, read_folder
from .manuscript import (
    bibliography,
    credit_line,
    figure_style,
    methods_text,
    permissions,
    plate,
    quarto_project,
    save_figure,
)
from .normalise import classify_process, classify_rights, parse_dates, processes
from .oai import harvest, parse_oai
from .packages import package
from .people import photo_people
from .places import country_code, fill_places, geocode
from .plots import image_plot, montage, palette_strip, show_grid, timeline
from .plugins import Connector, connectors, register_source
from .policy import site_policy
from .reports import report
from .stats import (
    adjust_pvalues,
    change_points,
    cohens_d,
    cramers_v,
    diversity,
    mann_kendall,
    mixed_model,
    regress,
    representativeness,
    stratified_sample,
)
from .table import COLUMNS, combine, conform, measures, new_table, schema
from .texts import text, themes
from .vision import (
    SCENES,
    DateModel,
    circulation,
    date_model,
    describe,
    detect_objects,
    ocr,
    tag,
)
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
from .webpages import page_metadata, recipes, web
from .wikidata import AGENCIES, AWARDS, awards, fill_makers, link_makers, members

__all__ = [
    "AGENCIES",
    "AWARDS",
    "COLUMNS",
    "CONTESTS",
    "SCENES",
    "SOURCES",
    "Analysis",
    "ArchiveError",
    "Codebook",
    "Connector",
    "DateModel",
    "Embeddings",
    "ImageAccessWarning",
    "__version__",
    "adjust_pvalues",
    "analysis",
    "analysis_table",
    "apis",
    "awards",
    "bibliography",
    "build_manifest",
    "bulk",
    "bulkfiles",
    "change_points",
    "circulation",
    "classify_process",
    "classify_rights",
    "code_clip",
    "code_model",
    "codebook",
    "coding",
    "coding_sheet",
    "cohens_d",
    "combine",
    "compare_coders",
    "compare_features",
    "composition",
    "configure",
    "conform",
    "connectors",
    "contest_summary",
    "contests",
    "country_code",
    "cramers_v",
    "credit_line",
    "database",
    "date_model",
    "decade",
    "dedup",
    "describe",
    "detect_objects",
    "dictionary",
    "diversity",
    "download",
    "duplicates",
    "embed",
    "embedded_metadata",
    "example",
    "explore",
    "explorer",
    "export",
    "features",
    "figure_style",
    "files",
    "fill_from_embedded",
    "fill_makers",
    "fill_places",
    "geocode",
    "harvest",
    "http",
    "iiif",
    "iiif_image_url",
    "iiif_region",
    "image_plot",
    "images",
    "krippendorff_alpha",
    "label_studio",
    "link_makers",
    "linked",
    "local",
    "mann_kendall",
    "manuscript",
    "measures",
    "members",
    "methods_text",
    "mixed_model",
    "montage",
    "new_table",
    "normalise",
    "normalise_outlet",
    "oai",
    "ocr",
    "openness",
    "outlet_type",
    "package",
    "packages",
    "page_metadata",
    "palette_strip",
    "parse_dates",
    "parse_manifest",
    "parse_oai",
    "people",
    "permissions",
    "photo",
    "photo_dof",
    "photo_people",
    "photo_tone",
    "places",
    "plate",
    "plots",
    "plugins",
    "policy",
    "processes",
    "qc",
    "qc_exposure",
    "qc_focus",
    "qc_metadata",
    "quarto_project",
    "read_annotations",
    "read_codes",
    "read_folder",
    "read_iiif",
    "read_image",
    "read_table",
    "recipes",
    "register_source",
    "regress",
    "reliability",
    "report",
    "reports",
    "representation",
    "representativeness",
    "save_figure",
    "schema",
    "search",
    "show_grid",
    "site_policy",
    "sources",
    "sparql",
    "sql",
    "stats",
    "stratified_sample",
    "table",
    "tag",
    "text",
    "texts",
    "themes",
    "timeline",
    "to_duckdb",
    "vis",
    "vis_balance",
    "vis_clutter",
    "vis_harmony",
    "vis_saliency",
    "vision",
    "visual",
    "web",
    "webpages",
    "wikidata",
    "winners",
    "winners_from_table",
]
