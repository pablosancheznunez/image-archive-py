"""A methods section drafted from what was done in the studio.

The first paragraph describes the corpus (:func:`image_archive.methods_text`);
the next turns each function in the recorded code into a sentence, in
Spanish or English, with the references the method needs. The text is a
draft: read it, correct it and add what only the authors know.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

import pandas as pd

from .. import __version__
from ..manuscript import methods_text as corpus_text

__all__ = ["BIBTEX_KEYS", "METHODS", "REFERENCES", "methods_text"]

#: Sentence for each function, in Spanish and English, and the references it cites.
METHODS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "read_spreadsheet": (
        "El catálogo propio se importó de una hoja de cálculo, indicando qué columna contenía cada dato, y sus "
        "fechas, procesos y derechos se normalizaron como los de los archivos.",
        "The authors' own catalogue was imported from a spreadsheet, stating which column held each field, and "
        "its dates, processes and rights were normalised as those of the archives.",
        (),
    ),
    "openness": (
        "Los derechos de cada registro se clasificaron como de reutilización abierta, con restricciones o "
        "desconocidos, a partir de la declaración de derechos del archivo, y se estimó qué obras deberían "
        "estar ya en dominio público (70 años tras la muerte del autor; 120 desde la creación si es anónima).",
        "The rights of each record were classified as open reuse, restricted or unknown from the archive's "
        "rights statement, and the works that should already be in the public domain were estimated (70 "
        "years after the maker's death; 120 years after creation when anonymous).",
        ("rightsstatements",),
    ),
    "diversity": (
        "La diversidad se midió con el número efectivo de categorías (exponencial de la entropía de "
        "Shannon), el índice de Gini y el peso de la categoría más frecuente.",
        "Diversity was measured with the effective number of categories (exponential of Shannon entropy), "
        "the Gini index and the share of the most common category.",
        ("shannon", "jost"),
    ),
    "representation": (
        "Se describió la representación de los autores por género y nacionalidad, tomados de Wikidata y "
        "ULAN cuando el archivo no los da.",
        "The representation of makers by gender and nationality was described, taken from Wikidata and "
        "ULAN when the archive does not give them.",
        ("wikidata",),
    ),
    "composition": (
        "Se describió la composición de la colección por periodo, proceso, color, autor y lugar, con la "
        "concentración de autores (curva de Lorenz y Gini).",
        "The composition of the collection was described by period, process, colour, maker and place, "
        "with the concentration of makers (Lorenz curve and Gini).",
        (),
    ),
    "text": (
        "Los títulos, pies y descripciones se analizaron por frecuencia de términos y por temas de un "
        "diccionario.",
        "Titles, captions and descriptions were analysed by term frequency and dictionary themes.",
        (),
    ),
    "decade": ("Las fechas se agruparon por décadas.", "Dates were grouped by decade.", ()),
    "features": (
        "De cada imagen se midieron brillo, contraste, saturación, colorido (Hasler y Süsstrunk, 2003), "
        "nitidez, entropía, densidad de bordes, simetría y paleta de color.",
        "Brightness, contrast, saturation, colourfulness (Hasler & Süsstrunk, 2003), sharpness, entropy, "
        "edge density, symmetry and colour palette were measured on each image.",
        ("hasler", "manovich2020"),
    ),
    "qc": (
        "Se señalaron las imágenes desenfocadas, movidas, subexpuestas o sobreexpuestas.",
        "Blurred, shaken, underexposed and overexposed images were flagged.",
        (),
    ),
    "duplicates": (
        "Las imágenes repetidas entre archivos se encontraron con hashes perceptuales.",
        "Images repeated across archives were found with perceptual hashes.",
        (),
    ),
    "compare_features": (
        "Los rasgos visuales se compararon entre décadas con medias e intervalos de confianza y tamaños de "
        "efecto (g de Hedges).",
        "Visual features were compared between decades with means, confidence intervals and effect sizes "
        "(Hedges' g).",
        ("hedges1981",),
    ),
    "mann_kendall": (
        "Las tendencias se contrastaron con la prueba de Mann-Kendall y la pendiente de Sen.",
        "Trends were tested with the Mann-Kendall test and Sen's slope.",
        ("mann1945", "kendall1975", "sen1968"),
    ),
    "stratified_sample": (
        "Para la codificación manual se extrajo una muestra aleatoria estratificada (Cochran, 1977); los estratos, "
        "el reparto y la semilla figuran en el código.",
        "For manual coding, a stratified random sample was drawn (Cochran, 1977); the strata, allocation and seed "
        "are given in the code.",
        ("cochran1977",),
    ),
    "reliability": (
        "La fiabilidad entre codificadores se midió con el alfa de Krippendorff.",
        "Intercoder reliability was measured with Krippendorff's alpha.",
        ("krippendorff2004",),
    ),
}

#: References in plain text; keys found in :data:`image_archive.manuscript.METHOD_REFERENCES` also go to BibTeX.
REFERENCES: dict[str, str] = {
    "cochran1977": "Cochran, W. G. (1977). Sampling techniques (3rd ed.). Wiley.",
    "rightsstatements": "RightsStatements.org (2016). Rights statements for cultural heritage. https://rightsstatements.org",
    "shannon": "Shannon, C. E. (1948). A mathematical theory of communication. Bell System Technical Journal, 27(3), 379-423.",
    "jost": "Jost, L. (2006). Entropy and diversity. Oikos, 113(2), 363-375.",
    "wikidata": "Vrandečić, D., & Krötzsch, M. (2014). Wikidata: A free collaborative knowledgebase. Communications of the ACM, 57(10), 78-85.",
    "hasler": "Hasler, D., & Süsstrunk, S. (2003). Measuring colourfulness in natural images. Proceedings of SPIE, 5007, 87-95.",
    "manovich2020": "Manovich, L. (2020). Cultural analytics. MIT Press.",
    "hedges1981": "Hedges, L. V. (1981). Distribution theory for Glass's estimator of effect size and related estimators. Journal of Educational Statistics, 6(2), 107-128.",
    "mann1945": "Mann, H. B. (1945). Nonparametric tests against trend. Econometrica, 13(3), 245-259.",
    "kendall1975": "Kendall, M. G. (1975). Rank correlation methods (4th ed.). Griffin.",
    "sen1968": "Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau. Journal of the American Statistical Association, 63(324), 1379-1389.",
    "krippendorff2004": "Krippendorff, K. (2004). Content analysis: An introduction to its methodology (2nd ed.). Sage.",
}

#: Keys that :func:`image_archive.bibliography` can write as BibTeX.
BIBTEX_KEYS = ("hedges1981", "mann1945", "kendall1975", "sen1968", "krippendorff2004", "manovich2020")

CITATION = (
    f"Sánchez-Núñez, P. (2026). image-archive: Images across digital archives: access, harmonisation, "
    f"rights and analysis (Version {__version__}) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25274619"
)

_CALL = re.compile(r"\bia\.([a-z_]+)\(")


def used(code: Iterable[str], methods: Mapping[str, object] = METHODS) -> list[str]:
    """Return the functions of :data:`METHODS` that ``code`` calls, in order."""
    seen: list[str] = []
    for line in code:
        for name in _CALL.findall(line):
            if name in methods and name not in seen:
                seen.append(name)
    return seen


def methods_text(code: Iterable[str], table: pd.DataFrame | None = None, *, lang: str = "en") -> str:
    """Draft the methods section (Markdown) of what the recorded ``code`` did, with its references."""
    es = lang == "es"
    lines = ["## Métodos" if es else "## Methods", ""]
    if table is not None and len(table):
        corpus = corpus_text(table, language=lang, cite="plain").replace(" [@image_archive]", "")
        lines += [corpus.strip(), ""]
    keys: list[str] = []
    sentences = []
    for name in used(code):
        sentence_es, sentence_en, refs = METHODS[name]
        sentences.append(sentence_es if es else sentence_en)
        keys += [k for k in refs if k not in keys]
    if sentences:
        lines += [" ".join(sentences), ""]
    lines += [
        "El código que reproduce el análisis se publica como material complementario."
        if es
        else "The code that reproduces the analysis is published as supplementary material.",
        "",
        "## Referencias" if es else "## References",
        "",
    ]
    lines += [f"- {r}" for r in sorted([REFERENCES[k] for k in keys] + [CITATION])]
    return "\n".join(lines) + "\n"
