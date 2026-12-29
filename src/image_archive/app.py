"""image-archive studio: the package with a web interface, for people who do not program.

Start it with ``image-archive app`` (needs ``pip install "image-archive[app]"``).
The studio follows four steps, Gather, Look, Analyse and Export, and records
every step as Python code, so a study made with the mouse can be saved,
shared and run again as a script.
"""

from __future__ import annotations

import io
import tempfile
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

import altair as alt
import pandas as pd
import streamlit as st

import image_archive as ia
from image_archive.columns import read_spreadsheet
from image_archive.studio import charts
from image_archive.studio.exports import (
    flat,
    load_project,
    save_project,
    script,
    to_excel,
    wall_html,
    zip_folder,
)
from image_archive.studio.methods import methods_text
from image_archive.studio.recipes import RECIPES, results_pack, run_recipe, tables_of
from image_archive.studio.theme import CSS, altair_theme

warnings.filterwarnings("ignore", category=ia.ImageAccessWarning)
st.set_page_config(page_title="image-archive studio", page_icon=":material/photo_library:", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)
alt.theme.register("image_archive", enable=True)(altair_theme)  # type: ignore[arg-type]

STATE: dict[str, Any] = {"lang": "en", "table": None, "code": [], "results": {}, "label": "", "cache": {}}
for key, value in STATE.items():
    if key not in st.session_state:
        st.session_state[key] = value if not isinstance(value, list | dict) else type(value)()
S = st.session_state

SEARCHABLE = [
    "met",
    "aic",
    "cma",
    "getty",
    "rijksmuseum",
    "commons",
    "internet_archive",
    "europeana",
    "smithsonian",
    "dpla",
]


def T(es: str, en: str) -> str:  # noqa: N802
    """Return the text in the language chosen in the sidebar."""
    return es if S.lang == "es" else en


def record(line: str) -> None:
    """Add a line to the Python code of the session (once)."""
    if line not in S.code:
        S.code.append(line)


def load(table: pd.DataFrame, label: str, code: list[str], *, add: bool = False) -> None:
    """Make ``table`` the data of the session, or add it to the images already there."""
    if add and S.table is not None:
        table = ia.combine(S.table, table)
        code = [
            *S.code,
            *[c.replace("table = ", "new = ", 1) for c in code],
            "table = ia.combine(table, new)",
        ]
        label = f"{S.label} + {label}"
    S.table, S.label, S.results, S.cache = table, label, {}, {}
    S.code = list(code)


def compute(name: str, code: str, fn: Callable[[], Any]) -> Any:
    """Run an analysis once per data and settings, keep its tables for export and record its code."""
    if code not in S.cache:
        S.cache[code] = fn()
    result = S.cache[code]
    if isinstance(result, pd.DataFrame | pd.Series):
        S.results[name] = result
    elif isinstance(result, ia.Analysis):
        for k, v in result.tables.items():
            S.results[f"{name}_{k}"] = v
    record(code)
    about(code, result)
    return result


def about(code: str, result: Any = None) -> None:
    """Explain a result: what it measures, a sentence to report it, its limits and what to watch in these data."""
    from image_archive.paper import warnings as data_warnings
    from image_archive.studio.explain import EXPLAIN, function_of, measure_for, summarise

    fn = function_of(code)
    e = EXPLAIN.get(fn or "")
    notes: list[str] = []
    if isinstance(result, pd.DataFrame | pd.Series) and len(result):
        try:
            notes = data_warnings(summarise(fn, result), S.lang, measure=measure_for(fn))
        except Exception:  # a warning must never break the page
            notes = []
    if e is None and not notes:
        return
    with st.popover(
        T("Qué significa y cómo contarlo", "What it means and how to report it"), icon=":material/help:"
    ):
        if e is not None:
            st.markdown(f"**{e.get('title', S.lang)}.** {e.get('what', S.lang)}")
            st.markdown(f"**{T('En el artículo', 'In the paper')}:** {e.get('report', S.lang)}")
            st.markdown(f"**{T('Limitaciones', 'Limitations')}:** {e.get('limits', S.lang)}")
        for note in notes:
            st.warning(note, icon=":material/warning:")


def table(df: pd.DataFrame | pd.Series, height: int | None = None) -> None:
    """Show a table with lists as text and decimals rounded."""
    df = flat(df)
    floats = df.select_dtypes("float").columns
    df[floats] = df[floats].round(3)
    if height and len(df) > 8:
        st.dataframe(df, hide_index=True, height=height)
    else:
        st.dataframe(df, hide_index=True)


def pick_columns(frame: pd.DataFrame, roles: list[Any]) -> dict[str, str | None] | None:
    """Ask which column of someone's spreadsheet is which; return the choice, or None while a required one is missing."""
    from image_archive.columns import apply_columns, guess_columns

    guesses = guess_columns(frame, roles)
    st.markdown(T("**¿Qué columna es cada cosa?** Lo he adivinado por los nombres y los valores; corrígelo si hace falta.",
                  "**Which column is which?** Guessed from the names and values; correct it if needed."))  # fmt: skip
    none = T("(ninguna)", "(none)")
    options = [none, *map(str, frame.columns)]
    mapping: dict[str, str | None] = {}
    cells = st.columns(3)
    for k, role in enumerate(roles):
        guess = guesses.get(role.name)
        label = T(*role.description).split(". ")[0].rstrip(".") + (" *" if role.required else "")
        choice = cells[k % 3].selectbox(label, options, index=options.index(guess) if guess in options else 0,
                                        key=f"column:{role.name}", help=T(*role.description))  # fmt: skip
        mapping[role.name] = None if choice == none else choice
    chosen = [r.name for r in roles if mapping[r.name]]
    if chosen:
        st.caption(T("Así se leerán las primeras filas:", "This is how the first rows will be read:"))
        st.dataframe(apply_columns(frame.head(5), mapping)[chosen], hide_index=True)
    missing = [
        T(*r.description).split(". ")[0].rstrip(".") for r in roles if r.required and not mapping[r.name]
    ]
    if missing:
        st.warning(T("Falta indicar: ", "Still needed: ") + ", ".join(missing))
        return None
    return mapping


def fail(where: str, error: Exception, *, source: bool = False) -> NoReturn:
    """Say what went wrong and stop this page; with ``source``, that a site did not answer."""
    if source:
        source_failed(where, error)
    else:
        st.error(f"{where}: {error}")
    st.stop()
    raise AssertionError  # st.stop() does not return


def with_decade(t: pd.DataFrame) -> pd.DataFrame:
    """Return the table with a ``decade`` column."""
    return t.assign(decade=ia.decade(t))


WORDS = {
    "es": {
        "open": "reutilizable",
        "restricted": "con restricciones",
        "unknown": "derechos sin aclarar",
        "untitled": "Sin título",
        "anonymous": "Autor desconocido",
        "no_image": "sin imagen",
    },
    "en": {},
}


def reference_section() -> None:
    """Show which reference tables are in use and let the person update them, without a new release."""
    with st.expander(T("Datos de referencia", "Reference data")):
        info = ia.catalog_info()
        dates = info.loc[info["source"] == "updated", "retrieved"].dropna()
        newest = str(dates.max())[:10]
        st.caption(
            T(
                "Las tablas que usa image-archive: los archivos, los derechos, las técnicas y los países.",
                "The tables image-archive uses: archives, rights, processes and countries.",
            )
            + " "
            + (
                T(f"Actualizadas el {newest}.", f"Updated on {newest}.")
                if len(dates)
                else T(
                    "Son las que vinieron con el programa.", "They are the ones that came with the program."
                )
            )
        )
        if st.button(T("Actualizar", "Update"), key="reference_update"):
            with st.spinner(T("Descargando las tablas…", "Downloading the tables…")):
                S.reference = ia.update_catalogs()["status"].tolist()
            if "updated" in S.reference:
                S.cache = {}
            st.rerun()
        if len(dates) and st.button(
            T("Volver a las originales", "Go back to the originals"), key="reference_reset"
        ):
            ia.reset_catalogs()
            S.cache, S.reference = {}, None
            st.rerun()
        status = S.get("reference")
        if not status:
            return
        if any("differ" in s for s in status):
            st.warning(
                T(
                    "Las tablas nuevas necesitan una versión más reciente de image-archive: abre otra vez el instalador.",
                    "The new tables need a newer version of image-archive: run the installer again.",
                )
            )
        elif any(s.startswith("not updated") for s in status):
            st.warning(
                T(
                    "No se han podido descargar todas las tablas. Las que tenías siguen en uso; prueba más tarde.",
                    "Not every table could be downloaded. The ones you had are still in use; try again later.",
                )
            )
        elif "updated" in status:
            st.success(T("Tablas actualizadas.", "Tables updated."))
        else:
            st.success(T("Ya tenías las últimas.", "You already had the latest."))


def reference_note() -> str:
    """Return the paragraph of the methods that says which updated tables were used (empty if none)."""
    info = ia.catalog_info()
    info = info[info["source"] == "updated"]
    if info.empty:
        return ""
    rows = info[["catalog", "retrieved", "sha256"]].astype(str).to_numpy().tolist()
    names = "; ".join(f"{name} ({day[:10]}, SHA-256 {digest[:12]})" for name, day, digest in rows)
    title = T("Datos de referencia", "Reference data")
    text = T(
        "Tablas de referencia de image-archive actualizadas: ", "Updated reference tables of image-archive: "
    )
    return f"\n\n## {title}\n\n{text}{names}.\n"


def source_failed(where: str, error: Exception) -> None:
    """Say that a source did not answer and that the rest still works."""
    st.error(f"{where}: {error}")
    st.info(T(
        "Lo que ya tenías sigue aquí. Puede ser un fallo pasajero de esta fuente: prueba dentro de un rato o usa otra.",
        "What you already had is still here. This source may be down for a while: try again later or use another one.",
    ))  # fmt: skip


# -- sidebar ---------------------------------------------------------------------------------------

with st.sidebar:
    st.title("image-archive studio")
    S.lang = {"Español": "es", "English": "en"}[
        st.selectbox("Language · Idioma", ["English", "Español"], index=0 if S.lang == "en" else 1)
        or "English"
    ]
    steps = [
        T("1. Reunir", "1. Gather"),
        T("2. Mirar", "2. Look"),
        T("3. Analizar", "3. Analyse"),
        T("4. Exportar", "4. Export"),
    ]
    step = steps.index(st.radio(T("Paso", "Step"), steps, label_visibility="collapsed") or steps[0])
    if S.table is not None:
        st.success(T(f"{len(S.table):,} imágenes", f"{len(S.table):,} images"))
        st.caption(S.label)
    else:
        st.info(T("Empieza reuniendo imágenes.", "Start by gathering images."))
    st.divider()
    reference_section()
    st.caption(
        T(
            "image-archive reúne las fotografías de museos, bibliotecas y archivos en una tabla, con sus "
            "derechos claros. Cada paso queda escrito como código Python.",
            "image-archive brings the photographs of museums, libraries and archives into one table, with "
            "their rights made clear. Every step is written down as Python code.",
        )
    )


# -- 1. gather -------------------------------------------------------------------------------------


def own_spreadsheet(add: bool) -> None:
    """Read someone's own catalogue of images, with the columns they name."""
    from image_archive.columns import template
    from image_archive.studio.roles import ROLES

    st.caption(
        T(
            "El inventario de tu archivo o colección en Excel, CSV, JSON o Parquet, una fila por imagen. Las fechas, "
            "técnicas y derechos se normalizan como los de los archivos, para poder compararlos.",
            "The inventory of your archive or collection in Excel, CSV, JSON or Parquet, one row per image. Dates, "
            "techniques and rights are normalised as the archives' are, so they can be compared.",
        )
    )
    st.download_button(
        T("Plantilla vacía (Excel)", "Empty template (Excel)"),
        template(ROLES, S.lang),
        "image_archive_template.xlsx",
    )
    upload = st.file_uploader(
        T("Tu hoja de cálculo", "Your spreadsheet"),
        type=["xlsx", "xls", "csv", "tsv", "txt", "json", "jsonl", "parquet"],
    )
    if upload is None:
        return
    try:
        frame = read_spreadsheet(upload.getvalue(), upload.name)
    except Exception as e:
        fail(T("Lectura", "Reading"), e)
    mapping = pick_columns(frame, ROLES)
    if mapping is None:
        return
    source = st.text_input(
        T("Nombre corto de la colección", "Short name of the collection"), "own", max_chars=40
    )
    if not st.button(T("Leer", "Read"), type="primary"):
        return
    columns = {column: role for role, column in mapping.items() if column and column != role}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / upload.name
        path.write_bytes(upload.getvalue())
        try:
            found = ia.read_spreadsheet(path, columns, source=source or "own")
        except Exception as e:
            fail(T("Tabla", "Table"), e)
    code = [f"table = ia.read_spreadsheet({upload.name!r}, {columns!r}, source={source or 'own'!r})"]
    load(found, upload.name, code, add=add)
    st.rerun()


def page_gather() -> None:
    """Load images from the example, a museum, IIIF, OAI-PMH, a folder, a table or a project."""
    st.header(T("Reunir imágenes", "Gather images"))
    st.write(
        T(
            "Elige de dónde vienen las fotografías. Puedes juntar varios archivos: marca «Añadir a las que "
            "ya tengo».",
            "Choose where the photographs come from. You can put several archives together: tick “Add to "
            "the images I have”.",
        )
    )
    options = [
        T("Ejemplo", "Example"),
        T("Buscar en un museo", "Search a museum"),
        "IIIF",
        "OAI-PMH",
        T("Mis imágenes", "My images"),
        T("Tabla guardada", "Saved table"),
        T("Abrir un proyecto", "Open a project"),
    ]
    source = options.index(st.radio(T("Origen", "Source"), options, horizontal=True) or options[0])
    add = False
    if S.table is not None and source not in (0, 6):
        add = st.checkbox(T("Añadir a las que ya tengo", "Add to the images I have"))

    if source == 0:
        st.write(
            T(
                "20 fotografías de dominio público (CC0) del Metropolitan Museum of Art, el Art Institute of "
                "Chicago y el Cleveland Museum of Art, del daguerrotipo a la gelatina de plata, con sus "
                "imágenes reducidas. Funcionan sin conexión.",
                "20 public-domain (CC0) photographs from The Metropolitan Museum of Art, the Art Institute of "
                "Chicago and the Cleveland Museum of Art, from the daguerreotype to the gelatin silver print, "
                "with reduced images. They work offline.",
            )
        )
        if st.button(T("Cargar el ejemplo", "Load the example"), type="primary"):
            load(ia.example(), T("Ejemplo: tres museos", "Example: three museums"), ["table = ia.example()"])
            st.rerun()

    elif source == 1:
        names = ia.sources().set_index("id")["name"].to_dict()
        with st.form("search"):
            where = st.selectbox(
                T("Museo o agregador", "Museum or aggregator"),
                SEARCHABLE,
                format_func=lambda s: names.get(s, s),
            )
            query = st.text_input(T("Búsqueda", "Search"), placeholder="Paris")
            c1, c2, c3 = st.columns(3)
            start = c1.number_input(T("Desde el año", "From year"), 1820, 2100, 1839)
            end = c2.number_input(T("Hasta el año", "To year"), 1820, 2100, 2025)
            limit = c3.number_input(T("Máximo", "Maximum"), 10, 5000, 100, step=50)
            open_only = st.checkbox(T("Solo imágenes reutilizables", "Reusable images only"))
            key = st.text_input(
                T("Clave de API (Europeana, Smithsonian, DPLA)", "API key (Europeana, Smithsonian, DPLA)"),
                type="password",
                help=T("No se escribe en el código.", "It is not written into the code."),
            )
            go = st.form_submit_button(T("Buscar", "Search"), type="primary")
        if go:
            where = where or SEARCHABLE[0]
            q = query.strip() or None
            args = f"{where!r}, {q!r}, max_results={int(limit)}, date_from={int(start)}, date_to={int(end)}"
            if open_only:
                args += ", open_only=True"
            with st.spinner(
                T(f"Buscando en {names.get(where, where)}…", f"Searching {names.get(where, where)}…")
            ):
                try:
                    found = ia.search(
                        where,
                        q,
                        max_results=int(limit),
                        open_only=open_only,
                        date_from=int(start),
                        date_to=int(end),
                        key=key or None,
                    )
                except Exception as e:
                    fail(names.get(where, where), e, source=True)
            if found.empty:
                st.warning(
                    T(
                        "No hay resultados. Prueba otra búsqueda o más años.",
                        "No results. Try another search or more years.",
                    )
                )
                return
            load(found, f"{names.get(where, where)}: {q or '*'}", [f"table = ia.search({args})"], add=add)
            st.rerun()

    elif source == 2:
        with st.form("iiif"):
            url = st.text_input(
                T("Dirección del manifiesto o colección IIIF", "Address of the IIIF manifest or collection")
            )
            follow = st.checkbox(
                T("Seguir los manifiestos de una colección", "Follow the manifests of a collection"),
                value=True,
            )
            limit = st.number_input(T("Máximo de manifiestos", "Maximum manifests"), 1, 2000, 50)
            go = st.form_submit_button(T("Leer", "Read"), type="primary")
        if go:
            if not url.strip():
                st.error(T("Escribe una dirección.", "Give an address."))
                return
            with st.spinner("IIIF…"):
                try:
                    found = ia.read_iiif(url.strip(), follow=follow, max_manifests=int(limit))
                except Exception as e:
                    fail("IIIF", e, source=True)
            call = f"ia.read_iiif({url.strip()!r}, follow={follow}, max_manifests={int(limit)})"
            load(found, "IIIF", [f"table = {call}"], add=add)
            st.rerun()

    elif source == 3:
        with st.form("oai"):
            endpoint = st.text_input(T("Dirección OAI-PMH", "OAI-PMH address"))
            c1, c2 = st.columns(2)
            subset = c1.text_input(T("Conjunto (set), opcional", "Set, optional"))
            limit = c2.number_input(T("Máximo de registros", "Maximum records"), 10, 100_000, 1000, step=500)
            go = st.form_submit_button(T("Recolectar", "Harvest"), type="primary")
        if go:
            if not endpoint.strip():
                st.error(T("Escribe una dirección.", "Give an address."))
                return
            with st.spinner("OAI-PMH…"):
                try:
                    found = ia.harvest(endpoint.strip(), set=subset.strip() or None, max_records=int(limit))
                except Exception as e:
                    fail("OAI-PMH", e, source=True)
            call = (
                f"ia.harvest({endpoint.strip()!r}, set={subset.strip() or None!r}, max_records={int(limit)})"
            )
            load(found, "OAI-PMH", [f"table = {call}"], add=add)
            st.rerun()

    elif source == 4:
        st.caption(
            T(
                "Se leen los metadatos incrustados (EXIF). Las imágenes se copian a una carpeta temporal de este "
                "ordenador y no salen de él.",
                "Embedded metadata (EXIF) is read. The images are copied to a temporary folder on this computer "
                "and do not leave it.",
            )
        )
        files = st.file_uploader(
            T("Imágenes (JPEG, PNG, TIFF)", "Images (JPEG, PNG, TIFF)"),
            type=["jpg", "jpeg", "png", "tif", "tiff", "webp"],
            accept_multiple_files=True,
        )
        if files and st.button(T("Leer las imágenes", "Read the images"), type="primary"):
            folder = Path(tempfile.mkdtemp(prefix="image_archive_studio_"))
            for f in files:
                (folder / Path(f.name).name).write_bytes(f.getvalue())
            try:
                found = ia.read_folder(folder)
            except Exception as e:
                fail(T("Imágenes", "Images"), e)
            load(
                found,
                T(f"{len(files)} imágenes propias", f"{len(files)} own images"),
                ['table = ia.read_folder("images")'],
                add=add,
            )
            st.rerun()

    elif source == 5:
        kinds = [
            T("Mi propio catálogo (hoja de cálculo)", "My own catalogue (spreadsheet)"),
            T("Tabla de image-archive", "image-archive table"),
        ]
        if (
            kinds.index(st.radio(T("Tipo de tabla", "Kind of table"), kinds, horizontal=True) or kinds[0])
            == 0
        ):
            own_spreadsheet(add)
            return
        upload = st.file_uploader(
            T(
                "Tabla escrita por image-archive (CSV, JSON, Parquet)",
                "Table written by image-archive (CSV, JSON, Parquet)",
            ),
            type=["csv", "json", "jsonl", "parquet"],
        )
        if upload is not None and st.button(T("Leer la tabla", "Read the table"), type="primary"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / upload.name
                path.write_bytes(upload.getvalue())
                try:
                    found = ia.read_table(path)
                except Exception as e:
                    fail(T("Tabla", "Table"), e)
            load(found, upload.name, [f"table = ia.read_table({upload.name!r})"], add=add)
            st.rerun()

    else:
        project = st.file_uploader(T("Proyecto (.zip)", "Project (.zip)"), type="zip")
        if project is not None and st.button(T("Abrir", "Open"), type="primary"):
            try:
                found, code, meta = load_project(project.getvalue())
            except Exception as e:
                fail(T("Proyecto", "Project"), e)
            load(found, project.name, code)
            S.lang = meta.get("settings", {}).get("lang", S.lang)
            st.rerun()


# -- 2. look ---------------------------------------------------------------------------------------


def page_look() -> None:
    """Show the photographs as prints on a wall, with filters."""
    t = with_decade(S.table)
    st.header(T("Mirar la colección", "Look at the collection"))
    c = st.columns(4)
    c[0].metric(T("Imágenes", "Images"), f"{len(t):,}")
    c[1].metric(T("Archivos", "Archives"), t["source"].nunique())
    c[2].metric(T("Fotógrafos", "Photographers"), t["photographer"].nunique())
    c[3].metric(T("Reutilizables", "Reusable"), f"{(t['reuse'] == 'open').mean():.0%}")

    f1, f2 = st.columns(2)
    f3, f4 = st.columns(2)
    sources = sorted(t["source"].dropna().unique())
    processes = sorted(t["process"].dropna().unique())
    chosen_sources = f1.multiselect(T("Archivos", "Archives"), sources, default=sources)
    chosen_processes = f2.multiselect(T("Procesos", "Processes"), processes, default=processes)
    only_open = f3.checkbox(T("Solo reutilizables", "Reusable only"))
    order = f4.selectbox(
        T("Orden", "Order"),
        [T("Fecha", "Date"), T("Título", "Title"), T("Archivo", "Archive")],
    )
    view = t[t["source"].isin(chosen_sources)]
    if processes and len(chosen_processes) < len(processes):
        view = view[view["process"].isin(chosen_processes)]
    if only_open:
        view = view[view["reuse"] == "open"]
    column = {
        T("Fecha", "Date"): "date_start",
        T("Título", "Title"): "title",
        T("Archivo", "Archive"): "source",
    }[order or T("Fecha", "Date")]
    view = view.sort_values(column, na_position="last")
    shown = min(len(view), 48)
    st.caption(
        T(
            f"{len(view):,} de {len(t):,} imágenes; se muestran {shown}.",
            f"{len(view):,} of {len(t):,} images; {shown} are shown.",
        )
    )
    st.markdown(wall_html(view, limit=48, labels=WORDS[S.lang]), unsafe_allow_html=True)
    if len(view) < len(t) and st.button(T("Quedarme solo con estas", "Keep only these")):
        code = [f"table = table[table['source'].isin({chosen_sources!r})]"]
        if processes and len(chosen_processes) < len(processes):
            code.append(f"table = table[table['process'].isin({chosen_processes!r})]")
        if only_open:
            code.append("table = table[table['reuse'] == 'open']")
        load(
            view.drop(columns=["decade"]).reset_index(drop=True),
            S.label + T(" (filtrado)", " (filtered)"),
            [*S.code, *code],
        )
        st.rerun()


# -- 3. analyse ------------------------------------------------------------------------------------


def tab_rights(t: pd.DataFrame) -> None:
    """Show how open the collection is, the public-domain gap and the completeness of records."""
    st.subheader(T("¿Se pueden reutilizar?", "Can they be reused?"))
    st.altair_chart(charts.reuse(t, x_title=T("proporción", "share"), labels=WORDS[S.lang]), width="stretch")
    result = compute("openness", "openness = ia.openness(table)", lambda: ia.openness(t))
    st.caption(
        T(
            "Probablemente en dominio público: el autor murió hace más de 70 años, o la obra tiene más de 120 "
            "si el autor es desconocido. La brecha son las que lo estarían pero no se ofrecen abiertas.",
            "Likely public domain: the maker died more than 70 years ago, or the work is over 120 years old if "
            "the maker is unknown. The gap is those that would be but are not offered openly.",
        )
    )
    table(result["public_domain_gap"])
    st.subheader(T("Registros completos", "Complete records"))
    st.caption(
        T(
            "Porcentaje de registros con cada dato, por archivo.",
            "Share of records with each field, per archive.",
        )
    )
    table(result["completeness"])


def tab_time(t: pd.DataFrame) -> None:
    """Show photographs per decade and process, and the diversity of processes."""
    st.subheader(T("Décadas y procesos", "Decades and processes"))
    colour = st.radio(T("Color", "Colour"), ["process", "source", "reuse"], horizontal=True) or "process"
    st.altair_chart(charts.by_decade(t, colour, y_title=T("fotografías", "photographs")), width="stretch")
    div = compute(
        "diversity_process",
        "diversity = ia.diversity(table, 'process', by='source')",
        lambda: ia.diversity(t, "process", by="source"),
    )
    st.caption(
        T(
            "Diversidad de procesos por archivo: número efectivo, Shannon, Gini y peso del más frecuente.",
            "Diversity of processes per archive: effective number, Shannon, Gini and share of the most common.",
        )
    )
    table(div)


def tab_makers(t: pd.DataFrame) -> None:
    """Show who made the photographs: nationality and gender of the makers."""
    st.subheader(T("Quién hizo las fotografías", "Who made the photographs"))
    choices = {T("nacionalidad", "nationality"): "nationality", T("género", "gender"): "gender"}
    attribute = choices[
        st.radio(T("Atributo", "Attribute"), list(choices), horizontal=True) or next(iter(choices))
    ]
    result = compute(
        f"representation_{attribute}",
        f"representation = ia.representation(table, by='source', attribute={attribute!r})",
        lambda: ia.representation(t, by="source", attribute=attribute),
    )
    missing = result.notes.get("missing_pct")
    if missing is not None:
        st.caption(
            T(
                f"Sin dato en el {missing:.0f} % de las fotografías. Se puede completar con ia.fill_makers(), "
                "que consulta Wikidata.",
                f"Unknown for {missing:.0f} % of the photographs. ia.fill_makers() can complete it from Wikidata.",
            )
        )
    overall = result["overall"]
    st.altair_chart(
        charts.bars(overall, "n", attribute, x_title=T("fotografías", "photographs")), width="stretch"
    )
    table(result["by_group"], height=300)


def tab_images(t: pd.DataFrame) -> None:
    """Measure the images: tone, colour, focus and exposure, and repeated images."""
    st.subheader(T("Lo que se ve en las imágenes", "What the images show"))
    st.caption(
        T(
            "Brillo, contraste, saturación, colorido, nitidez y exposición de cada imagen, y las imágenes "
            "repetidas entre archivos. Las imágenes se analizan en memoria; si no están en este ordenador se "
            "descargan una vez.",
            "Brightness, contrast, saturation, colourfulness, focus and exposure of each image, and images "
            "repeated across archives. Images are analysed in memory; those not on this computer are "
            "downloaded once.",
        )
    )
    key = "features = ia.features(table)"
    if key not in S.cache and not st.button(T("Medir las imágenes", "Measure the images"), type="primary"):
        return
    with st.spinner(T("Midiendo las imágenes…", "Measuring the images…")):
        try:
            feats = compute("features", key, lambda: ia.features(t))
            quality = compute("quality", "quality = ia.qc(table)", lambda: ia.qc(t))
            dups = compute("duplicates", "duplicates = ia.duplicates(table)", lambda: ia.duplicates(t))
        except Exception as e:
            fail(T("Imágenes", "Images"), e)
    merged = t.merge(feats, on="photo_id", how="inner")
    measures = [
        c
        for c in ("brightness", "contrast", "saturation", "colourfulness", "warmth", "sharpness")
        if c in merged
    ]
    c1, c2 = st.columns(2)
    x = c1.selectbox(T("Eje horizontal", "Horizontal axis"), measures, index=0) or measures[0]
    y = (
        c2.selectbox(T("Eje vertical", "Vertical axis"), measures, index=min(3, len(measures) - 1))
        or measures[-1]
    )
    st.altair_chart(charts.scatter(merged, x, y), width="stretch")
    try:
        strip = ia.palette_strip(feats, sort_by="date_start" if "date_start" in feats else None)
        st.image(strip, caption=T("Paletas de color de cada imagen", "Colour palette of each image"))
    except Exception:  # the palettes illustrate; they are not a result
        pass
    flags = quality[
        [c for c in ("qc_blur", "qc_motion", "qc_underexposed", "qc_overexposed") if c in quality]
    ].sum()
    st.write(
        T(
            f"Control de calidad: {int(flags.get('qc_blur', 0))} desenfocadas, "
            f"{int(flags.get('qc_underexposed', 0))} subexpuestas, {int(flags.get('qc_overexposed', 0))} sobreexpuestas.",
            f"Quality control: {int(flags.get('qc_blur', 0))} out of focus, "
            f"{int(flags.get('qc_underexposed', 0))} underexposed, {int(flags.get('qc_overexposed', 0))} overexposed.",
        )
    )
    st.write(
        T(f"Imágenes repetidas: {len(dups)} pares.", f"Repeated images: {len(dups)} pairs.")
        if len(dups)
        else T("No hay imágenes repetidas.", "No image appears twice.")
    )
    if len(dups):
        table(dups)


def tab_texts(t: pd.DataFrame) -> None:
    """Show frequent terms and themes in titles, captions and descriptions."""
    st.subheader(T("Lo que dicen los textos", "What the texts say"))
    result = compute("text", "texts = ia.text(table)", lambda: ia.text(t))
    terms = result["terms"].head(25)
    if terms.empty:
        st.write(T("Los registros no tienen textos.", "The records have no texts."))
        return
    st.altair_chart(charts.bars(terms, "n", "term", x_title=T("apariciones", "occurrences")), width="stretch")
    st.caption(
        T(
            "Temas (retrato, ciudad, trabajo, conflicto…) por porcentaje de fotografías cuyo texto los nombra.",
            "Themes (portrait, city, work, conflict…) by share of photographs whose text names them.",
        )
    )
    table(result["themes_by_group"])


def ready_question(t: pd.DataFrame) -> None:
    """One click runs every analysis that answers a research question."""
    st.subheader(T("Responder una pregunta", "Answer a question"))
    recipes = {T(*r.title): r for r in RECIPES.values()}
    recipe = recipes[
        st.selectbox(T("Pregunta", "Question"), list(recipes), key="recipe") or next(iter(recipes))
    ]
    st.caption(T(*recipe.question))
    key = f"recipe:{recipe.id}"
    if st.button(T("Responder", "Answer"), type="primary"):
        with st.spinner(T("Calculando…", "Computing…")):
            S.cache[key] = run_recipe(recipe, t)
    if key not in S.cache:
        return
    results, skipped = S.cache[key]
    for step in recipe.steps:
        if step.name in results or step.name == "table":
            record(step.code)
    S.results.update(tables_of(results))
    st.success(
        T(
            f"Hecho: {len(results)} análisis. Míralos aquí o descárgalos juntos.",
            f"Done: {len(results)} analyses. See them here or download them together.",
        )
    )
    if skipped:
        st.caption(T("Sin datos para: ", "No data for: ") + ", ".join(T(*s.heading) for s in skipped))
    headings = {s.name: T(*s.heading) for s in recipe.steps}
    codes = {s.name: s.code for s in recipe.steps}
    for name, value in results.items():
        with st.expander(headings.get(name, name)):
            about(codes.get(name, ""), value)
            for sub, df in tables_of({name: value}).items():
                if len(tables_of({name: value})) > 1:
                    st.caption(sub.removeprefix(f"{name}_").replace("_", " "))
                if len(df):
                    table(df, height=300)
                else:
                    st.caption(T("Nada que señalar con estos datos.", "Nothing to report with these data."))
    packed = f"{key}:pack:{S.lang}"
    if packed not in S.cache:
        with st.spinner(T("Escribiendo el borrador del artículo…", "Writing the paper draft…")):
            S.cache[packed] = results_pack(recipe, t, results, S.code, lang=S.lang, skipped=skipped)
    st.download_button(
        T(
            "Descargar la respuesta (informe, tablas, código, métodos y borrador en Word)",
            "Download the answer (report, tables, code, methods and Word draft)",
        ),
        S.cache[packed],
        f"{recipe.id}.zip",
        key="recipe_pack",
    )
    st.divider()


ALLOCATIONS = {
    "proportional": (
        "Proporcional (cada estrato según su tamaño)",
        "Proportional (each stratum by its size)",
    ),
    "equal": (
        "Igual (el mismo número por estrato, para compararlos)",
        "Equal (the same number per stratum, to compare them)",
    ),
    "sqrt": ("Raíz cuadrada (un término medio)", "Square root (a compromise)"),
}
LEVELS = ["nominal", "ordinal", "interval", "ratio"]


def sampling_sentence(
    sample: pd.DataFrame, by: list[str], allocation: str, seed: int, population: int
) -> str:
    """Write the sentence that reports the sample in the methods section."""
    strata = sample["stratum"].nunique()
    how = {"proportional": T("con asignación proporcional", "with proportional allocation"),
           "equal": T("con el mismo número de fotografías por estrato", "with the same number of photographs per stratum"),
           "sqrt": T("con asignación proporcional a la raíz cuadrada del tamaño", "with allocation proportional to the square root of stratum size")}[allocation]  # fmt: skip
    names = ", ".join(by)
    return T(
        f"Se extrajo una muestra aleatoria estratificada de {len(sample)} fotografías de un total de {population}, "
        f"con {strata} estratos definidos por {names}, {how} (semilla {seed}). Las estimaciones para el conjunto se "
        "ponderaron por la inversa de la probabilidad de inclusión.",
        f"A stratified random sample of {len(sample)} photographs was drawn from {population}, with {strata} strata "
        f"defined by {names}, {how} (seed {seed}). Estimates for the whole collection were weighted by the inverse "
        "of the inclusion probability.",
    )


def tab_sample_code(t: pd.DataFrame) -> None:
    """Draw a stratified sample, code its images here, and measure the agreement between coders."""
    st.subheader(T("1. Una muestra", "1. A sample"))
    st.caption(T(
        "Para codificar a mano no hace falta ver toda la colección: basta una muestra aleatoria. Estratifica por "
        "lo que quieras comparar (década, institución, técnica…) para que ningún grupo quede fuera.",
        "To code by hand you need not see the whole collection: a random sample is enough. Stratify by what you "
        "want to compare (decade, institution, process…) so that no group is left out.",
    ))  # fmt: skip
    candidates = [c for c in ("decade", "institution", "source", "process", "reuse", "country", "photographer_gender")
                  if c in t and t[c].notna().any()]  # fmt: skip
    c1, c2, c3, c4 = st.columns([2, 1, 2, 1])
    by = c1.multiselect(T("Estratos", "Strata"), candidates, default=candidates[:1], key="sample_by")
    n = int(
        c2.number_input(T("Tamaño", "Size"), min(2, len(t)), max(2, len(t)), min(30, len(t)), key="sample_n")
    )
    labels = {T(*v): k for k, v in ALLOCATIONS.items()}
    allocation = labels[
        c3.selectbox(T("Reparto", "Allocation"), list(labels), key="sample_alloc") or next(iter(labels))
    ]
    seed = int(c4.number_input(T("Semilla", "Seed"), 1, 10_000, 1, key="sample_seed"))
    if not by:
        st.info(T("Elige al menos un estrato.", "Choose at least one stratum."))
        return
    sample = compute("sample", f"sample = ia.stratified_sample(table.assign(decade=ia.decade(table)), {by!r}, n={n}, "
                               f"allocation={allocation!r}, seed={seed})",
                     lambda: ia.stratified_sample(t, by, n, allocation=allocation, seed=seed))  # fmt: skip
    sentence = sampling_sentence(sample, by, allocation, seed, len(t))
    st.info(sentence)
    table(sample[[c for c in ("photo_id", "title", *by, "stratum_size", "stratum_n", "weight") if c in sample]],
          height=220)  # fmt: skip

    st.subheader(T("2. Codificar las imágenes aquí", "2. Code the images here"))
    built = image_codebook()
    if built is None:
        return
    book, make = built
    store: dict[tuple[str, str, str, str], str] = st.session_state.setdefault("image_codes", {})
    coder = st.text_input(T("Tu nombre o iniciales", "Your name or initials"), key="image_coder").strip()
    if coder:
        code_images_here(sample, book, coder, store)
    codes = pd.DataFrame([{"photo_id": u, "coder": c, "variable": v, "value": x}
                          for (title, c, u, v), x in store.items() if title == book.title and v in book.names],
                         columns=["photo_id", "coder", "variable", "value"])  # fmt: skip
    if coder and len(codes[codes["coder"] == coder]):
        mine = codes[codes["coder"] == coder]
        st.download_button(T("Descargar mis códigos (CSV)", "Download my codes (CSV)"),
                           mine.to_csv(index=False).encode("utf-8"), f"codes_{coder}.csv")  # fmt: skip

    st.subheader(T("3. Acuerdo entre codificadores", "3. Agreement between coders"))
    uploaded = st.file_uploader(T("Códigos de otras personas (CSV descargados aquí)", "Other people's codes (CSV downloaded here)"),
                                type=["csv"], accept_multiple_files=True, key="image_codes_files")  # fmt: skip
    try:
        others = [
            ia.read_codes(read_spreadsheet(f.getvalue(), f.name), coder=Path(f.name).stem)
            for f in uploaded or []
        ]
    except ValueError as e:
        fail(T("Códigos", "Codes"), e)
    every = pd.concat([codes, *others], ignore_index=True)
    if every["coder"].nunique() < 2:
        st.caption(T("Hacen falta al menos dos personas que hayan codificado la misma muestra.",
                     "At least two people who coded the same sample are needed."))  # fmt: skip
        return
    record(make)
    files = [f"codes_{c}.csv" for c in sorted(every["coder"].unique())]
    record(f"codes = ia.read_codes({files!r})  # the codes each person downloaded")
    agreement = compute("agreement", "agreement = ia.reliability(codes, book=book)",
                        lambda: ia.reliability(every, book=book))  # fmt: skip
    S.results["image_codes"] = every
    st.caption(T("Alfa de Krippendorff por variable: desde 0,80 es fiable; entre 0,67 y 0,80, provisional.",
                 "Krippendorff's alpha per variable: 0.80 or more is reliable; 0.67 to 0.80, tentative."))  # fmt: skip
    table(agreement)


def image_codebook() -> tuple[Any, str] | None:
    """Build the codebook for coding images, in a table; return it and the code that makes it."""
    st.caption(T(
        "Una fila por variable: un nombre corto (letras, números y _), la pregunta y sus categorías separadas por comas.",
        "One row per variable: a short name (letters, digits and _), the question and its categories separated by commas.",
    ))  # fmt: skip
    title = st.text_input(T("Título del libro de códigos", "Codebook title"), T("Mi libro de códigos", "My codebook"),
                          key="image_book_title")  # fmt: skip
    start = pd.DataFrame([
        {"variable": "people", "question": T("¿Aparecen personas?", "Are there people?"),
         "categories": T("ninguna, una, varias, multitud", "none, one, several, crowd"), "level": "ordinal"},
        {"variable": "setting", "question": T("¿Dónde transcurre la escena?", "Where is the scene?"),
         "categories": T("interior, exterior urbano, exterior rural, no se sabe", "indoors, urban outdoors, rural outdoors, cannot tell"),
         "level": "nominal"},
    ])  # fmt: skip
    rows = st.data_editor(start, num_rows="dynamic", hide_index=True, key="image_book_rows",
                          column_config={"level": st.column_config.SelectboxColumn(options=LEVELS)})  # fmt: skip
    spec: dict[str, Any] = {}
    for r in rows.dropna(subset=["variable"]).to_dict("records"):
        name = str(r["variable"]).strip()
        if name:
            spec[name] = {"question": str(r.get("question") or name),
                          "categories": [c.strip() for c in str(r.get("categories") or "").split(",") if c.strip()],
                          "level": r.get("level") or "nominal"}  # fmt: skip
    if not spec:
        st.info(T("Añade al menos una variable.", "Add at least one variable."))
        return None
    try:
        book = ia.codebook(spec, title=title)
    except ValueError as e:
        st.error(str(e))
        return None
    return book, f"book = ia.codebook({spec!r}, title={title!r})"


def code_images_here(
    sample: pd.DataFrame, book: Any, coder: str, store: dict[tuple[str, str, str, str], str]
) -> None:
    """Show the sample one image at a time with the codebook's questions."""
    ids = [str(p) for p in sample["photo_id"]]
    done = {u for (title, c, u, _v) in store if title == book.title and c == coder}
    pos_key = f"image_pos:{book.title}:{coder}:{','.join(ids)}"
    if pos_key not in st.session_state:
        st.session_state[pos_key] = next((i for i, u in enumerate(ids) if u not in done), len(ids))
    i = st.session_state[pos_key]
    coded = sum(u in done for u in ids)
    st.progress(coded / len(ids), T(f"{coded} de {len(ids)} codificadas", f"{coded} of {len(ids)} coded"))
    if i >= len(ids):
        st.success(T("Has codificado toda la muestra.", "You have coded the whole sample."))
        return
    row = sample.iloc[i]
    left, right = st.columns([3, 2])
    from image_archive.images import image_inputs

    sources = dict(image_inputs(sample.iloc[[i]], legal_basis="research", size=900))
    with left:
        if ids[i] in sources:
            st.image(sources[ids[i]], width="stretch")
        else:
            st.warning(T("No hay imagen para esta fotografía.", "There is no image for this photograph."))
    with right:
        st.caption(T(f"Imagen {i + 1} de {len(ids)}", f"Image {i + 1} of {len(ids)}"))
        st.markdown(f"**{row.get('title') or ids[i]}**")
        st.caption(ia.credit_line(row))
        answers = {}
        for v in book.variables:
            saved = store.get((book.title, coder, ids[i], v.name))
            answers[v.name] = st.radio(v.question, v.categories,
                                       index=v.categories.index(saved) if saved in v.categories else None,
                                       key=f"image:{book.title}:{coder}:{ids[i]}:{v.name}")  # fmt: skip
        b1, b2 = st.columns(2)
        if b1.button(T("Guardar y seguir", "Save and next"), type="primary", key="image_next"):
            if any(a is None for a in answers.values()):
                st.warning(T("Responde a todas las preguntas.", "Answer every question."))
            else:
                for name, value in answers.items():
                    store[(book.title, coder, ids[i], name)] = str(value)
                st.session_state[pos_key] = i + 1
                st.rerun()
        if i > 0 and b2.button(T("Anterior", "Back"), key="image_back"):
            st.session_state[pos_key] = i - 1
            st.rerun()


def page_analyse() -> None:
    """Analyse rights, time and processes, makers, the images and their texts."""
    t = with_decade(S.table)
    st.header(T("Analizar", "Analyse"))
    ready_question(S.table)
    tabs = st.tabs(
        [
            T("Derechos", "Rights"),
            T("Tiempo y técnica", "Time and technique"),
            T("Autores", "Makers"),
            T("Imágenes", "Images"),
            T("Textos", "Texts"),
            T("Muestra y codificación", "Sample and code"),
        ]
    )
    with tabs[0]:
        tab_rights(t)
    with tabs[1]:
        tab_time(t)
    with tabs[2]:
        tab_makers(t)
    with tabs[3]:
        tab_images(t)
    with tabs[4]:
        tab_texts(t)
    with tabs[5]:
        tab_sample_code(t)


# -- 4. export -------------------------------------------------------------------------------------


def plate_section(t: pd.DataFrame) -> None:
    """Offer a plate of photographs for the paper, with a letter, caption, credit and rights line for each."""
    st.subheader(T("Lámina para el artículo", "Plate for the paper"))
    st.caption(T(
        "Elige hasta 12 fotografías: se componen en una lámina con una letra cada una, y sus pies de foto llevan "
        "título, autor, fecha, institución, signatura y derechos. Las que no son abiertas se marcan: publicarlas "
        "requiere el permiso del titular.",
        "Choose up to 12 photographs: they are laid out on a plate with a letter each, and their captions give "
        "title, maker, date, institution, accession and rights. Those that are not open are flagged: publishing "
        "them needs the holder's permission.",
    ))  # fmt: skip
    names = {
        str(r.photo_id): f"{r.title or r.photo_id} ({r.photo_id})"
        for r in t[["photo_id", "title"]].itertuples()
    }
    picked = st.multiselect(T("Fotografías", "Photographs"), list(names), format_func=lambda k: names.get(k, k),
                            max_selections=12, key="plate_ids")  # fmt: skip
    if not picked:
        return
    c1, c2, c3 = st.columns(3)
    columns = int(c1.number_input(T("Columnas", "Columns"), 1, 6, min(3, len(picked)), key="plate_cols"))
    figure = c2.text_input(T("Número de figura", "Figure number"), "1", key="plate_fig")
    research = c3.checkbox(T("Incluir las no abiertas (uso en investigación)", "Include those not open (research use)"),
                           key="plate_research")  # fmt: skip
    if not st.button(T("Componer la lámina", "Lay out the plate"), type="primary", key="plate_go"):
        return
    rows = t[t["photo_id"].astype(str).isin(picked)].set_index("photo_id", drop=False).loc[picked]
    try:
        with st.spinner(T("Componiendo…", "Laying out…")):
            made = ia.plate(rows, columns=columns, figure=figure or None,
                            legal_basis="research" if research else None)  # fmt: skip
    except (ValueError, OSError, RuntimeError) as e:  # an image may no longer be there
        st.error(str(e))
        return
    record(
        f"plate = ia.plate(table[table['photo_id'].isin({picked!r})], columns={columns}, figure={figure!r})"
    )
    record("plate.save('plate.png')")
    buffer = io.BytesIO()
    made.image.save(buffer, format="PNG", dpi=(300, 300))
    st.image(buffer.getvalue())
    captions = "\n".join(made.captions)
    if made.to_clear:
        st.warning(
            T("Necesitan permiso antes de publicarse: ", "Need permission before publication: ")
            + ", ".join(made.to_clear)
        )
        captions += (
            "\n\n"
            + T("Necesitan permiso antes de publicarse: ", "Permission needed before publication: ")
            + ", ".join(made.to_clear)
        )
    st.text(captions)
    d1, d2 = st.columns(2)
    d1.download_button(
        T("Lámina (PNG, 300 ppp)", "Plate (PNG, 300 dpi)"), buffer.getvalue(), "plate.png", type="primary"
    )
    d2.download_button(
        T("Pies de foto (texto)", "Captions (text)"), captions.encode("utf-8"), "plate_captions.txt"
    )


def paper_section(t: pd.DataFrame) -> None:
    """Offer the Word draft of the paper and its figures, written on request (it takes a few seconds)."""
    st.subheader(T("Borrador del artículo", "Paper draft"))
    st.caption(
        T(
            "Un documento de Word con la colección y el método, sus referencias, una frase, una tabla APA y una "
            "figura para cada resultado, las limitaciones y la disponibilidad de datos. Ábrelo, corrígelo y "
            "escribe lo que falta.",
            "A Word document with the collection and the method, their references, a sentence, an APA table and "
            "a figure for each result, the limitations and the data availability statement. Open it, correct it "
            "and write what is missing.",
        )
    )
    if not S.results:
        st.caption(
            T(
                "Analiza algo en los pasos anteriores para tener resultados que contar.",
                "Analyse something in the earlier steps to have results to report.",
            )
        )
        return
    title = st.text_input(T("Título provisional", "Working title"), S.label or "", key="paper_title")
    key = f"paper:{S.lang}:{title}:{len(S.code)}:{','.join(S.results)}"
    if key not in S.cache and st.button(T("Escribir el borrador", "Write the draft"), type="primary"):
        from image_archive.studio.draft import figures_zip, paper_draft

        with st.spinner(
            T("Escribiendo el borrador, las tablas y las figuras…", "Writing the draft, tables and figures…")
        ):
            S.cache[key] = (
                paper_draft(S.results, S.code, t, lang=S.lang, title=title or None),
                figures_zip(S.results, S.code, lang=S.lang),
            )
    if key in S.cache:
        doc, figs = S.cache[key]
        name = (S.label or "image-archive").replace(" ", "_")[:40]
        d1, d2 = st.columns(2)
        d1.download_button(T("Borrador (Word)", "Draft (Word)"), doc, f"{name}_paper.docx", type="primary")
        d2.download_button(T("Figuras (PNG y SVG)", "Figures (PNG and SVG)"), figs, f"{name}_figures.zip")


def page_export() -> None:
    """Download the table, every result, a report, a map, a data package, the code and the project."""
    t = S.table
    st.header(T("Exportar", "Export"))
    st.write(
        T(
            f"La tabla de imágenes y las {len(S.results)} tablas calculadas en los pasos anteriores.",
            f"The image table and the {len(S.results)} tables computed in the earlier steps.",
        )
    )
    c1, c2, c3 = st.columns(3)
    c1.download_button("Excel", to_excel({"images": t, **S.results}), "image_archive.xlsx", type="primary")
    c2.download_button("CSV", flat(t).to_csv(index=False).encode("utf-8"), "images.csv")
    c3.download_button(
        T("Permisos", "Permissions"),
        to_excel({"permissions": ia.permissions(t)}),
        "permissions.xlsx",
        help=T(
            "Qué necesita cada imagen para publicarse, con columnas para anotar las solicitudes.",
            "What each image needs to be published, with columns to track requests.",
        ),
        on_click=lambda: record("ia.permissions(table, 'permissions.csv')"),
    )

    st.subheader(T("Páginas", "Pages"))
    st.caption(
        T(
            "Un informe de la colección y un mapa interactivo donde las fotografías parecidas quedan cerca. "
            "Son archivos HTML que se abren sin conexión.",
            "A report of the collection and an interactive map where similar photographs sit close together. "
            "They are HTML files that open offline.",
        )
    )
    feats = S.cache.get("features = ia.features(table)")
    p1, p2, p3 = st.columns(3)
    if p1.button(T("Preparar el informe", "Prepare the report")):
        with tempfile.TemporaryDirectory() as tmp:
            path = ia.report(t, Path(tmp) / "report.html", features=feats, title=S.label or "image-archive")
            S.report = Path(path).read_bytes()
        record("ia.report(table, 'report.html')")
    if S.get("report"):
        p1.download_button(
            T("Descargar el informe", "Download the report"), S.report, "report.html", "text/html"
        )
    if p2.button(T("Preparar el mapa", "Prepare the map")):
        with (
            st.spinner(T("Midiendo las imágenes…", "Measuring the images…")),
            tempfile.TemporaryDirectory() as tmp,
        ):
            path = ia.explore(t, Path(tmp) / "map.html", measures=feats, title=S.label or "image-archive")
            S.map = Path(path).read_bytes()
        record("ia.explore(table, 'map.html')")
    if S.get("map"):
        p2.download_button(T("Descargar el mapa", "Download the map"), S.map, "map.html", "text/html")
    if p3.button(T("Preparar el paquete", "Prepare the package")):
        with tempfile.TemporaryDirectory() as tmp:
            folder = ia.package(
                t, Path(tmp) / "package", title=S.label or "Photographs across archives", measures=feats
            )
            S.package = zip_folder(folder)
        record("ia.package(table, 'package')")
    if S.get("package"):
        p3.download_button(
            T("Descargar el paquete", "Download the package"), S.package, "package.zip", "application/zip"
        )
    st.caption(
        T(
            "El paquete de datos (Frictionless y RO-Crate, con una ficha descriptiva) está listo para depositar con "
            "un artículo, en Zenodo por ejemplo.",
            "The data package (Frictionless and RO-Crate, with a datasheet) is ready to deposit with a paper, "
            "for example in Zenodo.",
        )
    )

    plate_section(S.table)
    paper_section(t)

    st.subheader(T("Texto de métodos", "Methods text"))
    st.caption(
        T(
            "Un borrador de la sección de datos y métodos de tu artículo, escrito a partir de la colección y de "
            "lo que has hecho, con sus referencias. Revísalo y añade lo que solo tú sabes.",
            "A draft of your paper's data and methods section, written from the collection and from what you "
            "did, with its references. Check it and add what only you know.",
        )
    )
    methods = methods_text(S.code, t, lang=S.lang) + reference_note()
    with st.container(border=True, height=420):
        st.markdown(methods.replace("## ", "##### "))
    m1, m2 = st.columns(2)
    m1.download_button(T("Métodos (Markdown)", "Methods (Markdown)"), methods, "methods.md", "text/markdown")
    m2.download_button(T("Referencias (BibTeX)", "References (BibTeX)"), ia.bibliography(t), "references.bib")

    st.subheader(T("Código", "Code"))
    st.caption(
        T(
            "Todo lo que has hecho, como un programa de Python que da los mismos resultados.",
            "Everything you did, as a Python program that gives the same results.",
        )
    )
    code = script(S.code)
    st.code(code, language="python")
    st.download_button(T("Descargar el código", "Download the code"), code, "analysis.py", "text/x-python")

    st.subheader(T("Proyecto", "Project"))
    st.caption(
        T(
            "Guarda la tabla y el código para seguir otro día (Reunir > Abrir un proyecto). Las imágenes no se "
            "guardan: la tabla conserva sus direcciones.",
            "Save the table and the code to carry on another day (Gather > Open a project). The images are not "
            "saved: the table keeps their addresses.",
        )
    )
    st.download_button(
        T("Guardar el proyecto", "Save the project"),
        save_project(t, S.code, settings={"lang": S.lang}),
        "image_archive_project.zip",
        "application/zip",
    )


if step == 0 or S.table is None:
    if step != 0:
        st.info(T("Primero reúne imágenes.", "Gather images first."))
    page_gather()
elif S.table.empty:
    st.info(T("No hay ninguna imagen: cambia la búsqueda o elige otros datos en el paso 1.",
              "There are no images: change the search or choose other data in step 1."))  # fmt: skip
else:
    [page_gather, page_look, page_analyse, page_export][step]()
