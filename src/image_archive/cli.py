"""Command line interface: ``image-archive <command> ...``.

Every command that reads records writes an image table (CSV by default, or
TSV, JSON or Parquet by the extension of ``--out``); analysis commands read
such a table.
"""

from __future__ import annotations

import argparse
import io
import sys
from collections.abc import Callable, Sequence
from typing import Any, cast

import pandas as pd

from . import __version__, http


def _write(df: pd.DataFrame, out: str | None) -> None:
    from .files import export

    if out:
        files = export(df, out)
        print(f"Wrote {len(df)} rows to {files[0]}", file=sys.stderr)
    else:
        df.drop(columns=[c for c in ("source_record",) if c in df.columns]).to_csv(
            sys.stdout, index=False, lineterminator="\n"
        )


def _read(path: str) -> pd.DataFrame:
    from .files import read_table

    return read_table(path)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    p = argparse.ArgumentParser(
        prog="image-archive",
        description="Images across digital archives: access, harmonisation, rights and analysis.",
    )
    p.add_argument("--version", action="version", version=f"image-archive {__version__}")
    p.add_argument("--contact", help="e-mail or URL added to the user agent (or set IMAGE_ARCHIVE_CONTACT)")
    p.add_argument("--workers", type=int, help="images processed at the same time (default 4)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="search a museum or aggregator API")
    s.add_argument(
        "source",
        help="met, aic, cma, getty, rijksmuseum, smithsonian, commons, internet_archive or a connector",
    )
    s.add_argument("query", nargs="?")
    s.add_argument("--max", type=int, default=100, dest="max_results")
    s.add_argument(
        "--any-type", action="store_true", help="search every type of object, not only photographs"
    )
    s.add_argument("--open-only", action="store_true")
    s.add_argument("--from", type=int, dest="date_from")
    s.add_argument("--to", type=int, dest="date_to")
    s.add_argument("--out", "-o")

    i = sub.add_parser("iiif", help="read a IIIF manifest or collection")
    i.add_argument("url")
    i.add_argument("--follow", action="store_true", help="read every manifest of a collection")
    i.add_argument("--annotations", action="store_true")
    i.add_argument("--max", type=int, default=50, dest="max_manifests")
    i.add_argument("--out", "-o")

    o = sub.add_parser("oai", help="harvest an OAI-PMH repository")
    o.add_argument("endpoint")
    o.add_argument("--set", dest="set_")
    o.add_argument("--from", dest="from_")
    o.add_argument("--until")
    o.add_argument("--all-types", action="store_true", help="keep every record, not only images")
    o.add_argument("--max", type=int, default=1000, dest="max_records")
    o.add_argument("--max-pages", type=int, default=50)
    o.add_argument("--checkpoint", help="JSON file to save progress to and resume from")
    o.add_argument("--out", "-o")

    b = sub.add_parser("bulk", help="read the photographs of a collection file (met, moma, cma, nga)")
    b.add_argument("source", choices=["met", "moma", "cma", "nga"])
    b.add_argument("--file", help="a file already downloaded (otherwise it is downloaded once to the cache)")
    b.add_argument("--max", type=int, dest="max_results")
    b.add_argument("--out", "-o")

    w = sub.add_parser("web", help="harvest a website responsibly (world_press_photo, generic)")
    w.add_argument("recipe", choices=["world_press_photo", "generic"])
    w.add_argument("--legal-basis", required=True, help="legal basis of your use, recorded in every row")
    w.add_argument("--year", type=int, action="append", dest="years", help="contest year (repeatable)")
    w.add_argument("--url", action="append", dest="urls", help="page to read (generic; repeatable)")
    w.add_argument("--sitemap", help="site map whose pages are read (generic)")
    w.add_argument("--pattern", help="regular expression the URLs of the site map must match")
    w.add_argument("--images", action="store_true", help="list the images of the site map (generic)")
    w.add_argument("--no-details", action="store_true", help="read only the listings (world_press_photo)")
    w.add_argument("--delay", type=float, default=5.0)
    w.add_argument("--max", type=int, dest="max_results")
    w.add_argument("--out", "-o")

    wn = sub.add_parser("winners", help="awards of a photojournalism contest, one row per award")
    wn.add_argument(
        "contest", help="pulitzer_feature_photography, pictures_of_the_year, world_press_photo..."
    )
    wn.add_argument("--years", type=int, nargs="*")
    wn.add_argument("--legal-basis", help="needed for world_press_photo")
    wn.add_argument("--summary", action="store_true", help="write the summary of who wins instead")
    wn.add_argument("--out", "-o")

    aw = sub.add_parser("awards", help="winners of a photography award, from Wikidata")
    aw.add_argument(
        "award", nargs="?", default="world_press_photo", help="a name from AWARDS or a Wikidata Q-id"
    )
    aw.add_argument("--out", "-o")

    mb = sub.add_parser("members", help="photographers of a photo agency, from Wikidata")
    mb.add_argument("agency", nargs="?", default="magnum", help="a name from AGENCIES or a Wikidata Q-id")
    mb.add_argument("--out", "-o")

    f = sub.add_parser("folder", help="read a folder of images")
    f.add_argument("folder")
    f.add_argument("--metadata", help="CSV with a 'file' column and columns of the schema")
    f.add_argument("--out", "-o")

    for name, helptext in (
        ("features", "visual features"),
        ("qc", "quality control"),
        ("vis", "visual communication"),
        ("photo", "photographic technique"),
        ("duplicates", "the same image across archives"),
        ("people", "faces and shot scale"),
    ):
        a = sub.add_parser(name, help=f"compute {helptext} of the images of a table")
        a.add_argument("table", help="an image table (CSV, TSV, JSON or Parquet)")
        a.add_argument("--legal-basis", help="legal basis to analyse images that are not open, in memory")
        a.add_argument("--out", "-o")

    tx = sub.add_parser("text", help="frequent terms, characteristic words and themes of the texts")
    tx.add_argument("table")
    tx.add_argument("--by", help="grouping: decade, year or a column such as source")
    tx.add_argument("--out", "-o", help="folder for the result tables (CSV)")

    pl = sub.add_parser("places", help="add country codes and continents to a table")
    pl.add_argument("table")
    pl.add_argument("--out", "-o")

    rp = sub.add_parser("report", help="write a self-contained HTML report of a table")
    rp.add_argument("table")
    rp.add_argument("--out", "-o", required=True, help="HTML file to write")
    rp.add_argument("--title", default="Photographs across archives")
    rp.add_argument("--features", help="a table of features from 'image-archive features'")

    ex = sub.add_parser("explore", help="write an interactive map of a collection (HTML)")
    ex.add_argument("table")
    ex.add_argument("--out", "-o", required=True, help="HTML file to write")
    ex.add_argument("--measures", help="a table of measures that places the photographs")
    ex.add_argument("--colour-by", default="source")
    ex.add_argument("--title", default="A map of the collection")

    pk = sub.add_parser("package", help="write a reproducible data package with a datasheet")
    pk.add_argument("table")
    pk.add_argument("--out", "-o", required=True, help="folder to write")
    pk.add_argument("--title", default="Photographs across archives")
    pk.add_argument("--description")
    pk.add_argument("--creator", action="append", default=[], help="a creator's name (repeat for several)")
    pk.add_argument("--legal-basis", help="legal basis under which images that are not open were analysed")
    pk.add_argument("--measures", help="a table of measures to include")
    pk.add_argument("--images", action="store_true", help="copy reusable local images")

    pol = sub.add_parser("policy", help="check robots.txt and text and data mining reservations of a URL")
    pol.add_argument("url")

    sub.add_parser("app", help="open image-archive studio, the web interface, in the browser")
    sub.add_parser("mcp", help="serve image-archive to AI assistants over MCP (needs image-archive[mcp])")
    sub.add_parser("sources", help="list the supported sources")
    sub.add_parser("schema", help="describe the columns of image tables")
    return p


def _run_app() -> int:
    import importlib.util
    import subprocess
    from pathlib import Path

    if importlib.util.find_spec("streamlit") is None:
        print('The studio needs Streamlit: pip install "image-archive[app]"', file=sys.stderr)
        return 1
    from .studio.theme import STREAMLIT_FLAGS

    app = Path(__file__).with_name("app.py")
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app), *STREAMLIT_FLAGS])


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface."""
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows writes files in its own code page otherwise
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.contact:
        http.configure(contact=args.contact)
    if args.workers:
        http.configure(workers=args.workers)
    if args.command == "app":
        return _run_app()
    if args.command == "mcp":
        from .mcp_server import main as serve

        return serve()
    import image_archive as ia

    try:
        if args.command == "search":
            df = ia.search(
                args.source,
                args.query,
                max_results=args.max_results,
                object_type=None if args.any_type else "photograph",
                open_only=args.open_only,
                date_from=args.date_from,
                date_to=args.date_to,
            )
            _write(df, args.out)
        elif args.command == "iiif":
            df = ia.read_iiif(
                args.url, follow=args.follow, annotations=args.annotations, max_manifests=args.max_manifests
            )
            _write(df, args.out)
        elif args.command == "oai":
            df = ia.harvest(
                args.endpoint,
                set=args.set_,
                from_=args.from_,
                until=args.until,
                types=None if args.all_types else ia.oai.DEFAULT_TYPES,
                max_records=args.max_records,
                max_pages=args.max_pages,
                checkpoint=args.checkpoint,
            )
            _write(df, args.out)
        elif args.command == "bulk":
            _write(ia.bulk(args.source, args.file, max_results=args.max_results), args.out)
        elif args.command == "web":
            contact = args.contact or http._settings.contact
            if not contact:
                raise ValueError(
                    "web needs --contact (or IMAGE_ARCHIVE_CONTACT): sites must be able to reach you."
                )
            df = ia.web(
                args.recipe,
                contact=contact,
                legal_basis=args.legal_basis,
                years=args.years,
                delay=args.delay,
                details=not args.no_details,
                max_results=args.max_results,
                urls=args.urls,
                sitemap=args.sitemap,
                pattern=args.pattern,
                images=args.images,
            )
            _write(df, args.out)
        elif args.command == "winners":
            got = ia.winners(
                args.contest, years=args.years, contact=args.contact, legal_basis=args.legal_basis
            )
            _write(ia.contest_summary(got) if args.summary else got, args.out)
        elif args.command == "awards":
            _write(ia.awards(args.award), args.out)
        elif args.command == "members":
            _write(ia.members(args.agency), args.out)
        elif args.command == "folder":
            _write(ia.read_folder(args.folder, metadata=args.metadata), args.out)
        elif args.command in ("features", "qc", "vis", "photo", "duplicates", "people"):
            commands = {
                "features": ia.features,
                "qc": ia.qc,
                "vis": ia.vis,
                "photo": ia.photo,
                "duplicates": ia.duplicates,
                "people": ia.photo_people,
            }
            fn = cast(Callable[..., Any], commands[args.command])
            _write(fn(_read(args.table), legal_basis=args.legal_basis), args.out)
        elif args.command == "text":
            result = ia.text(_read(args.table), by=args.by)
            if args.out:
                written = result.save(args.out)
                print(f"Wrote {len(written)} tables to {args.out}")
            else:
                print(result.terms.head(20).to_string(index=False))
                if not result.keyness.empty:
                    print()
                    print(result.keyness.to_string(index=False))
        elif args.command == "places":
            _write(ia.fill_places(_read(args.table)), args.out)
        elif args.command == "report":
            feats = _read(args.features) if args.features else None
            print(ia.report(_read(args.table), args.out, features=feats, title=args.title))
        elif args.command == "explore":
            print(
                ia.explore(
                    _read(args.table),
                    args.out,
                    measures=_read(args.measures) if args.measures else None,
                    colour_by=args.colour_by,
                    title=args.title,
                )
            )
        elif args.command == "package":
            root = ia.package(
                _read(args.table),
                args.out,
                title=args.title,
                description=args.description,
                creators=args.creator,
                legal_basis=args.legal_basis,
                measures=_read(args.measures) if args.measures else None,
                images=args.images,
            )
            print(root)
        elif args.command == "policy":
            for k, v in ia.site_policy(args.url).to_dict().items():
                print(f"{k}: {v}")
        elif args.command == "sources":
            print(ia.sources()[["id", "name", "modes", "key", "status"]].to_string(index=False))
        elif args.command == "schema":
            print(ia.schema().to_string(index=False))
    except (http.ArchiveError, ValueError, OSError) as e:
        print(f"image-archive: error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

__all__ = ["build_parser", "main"]
