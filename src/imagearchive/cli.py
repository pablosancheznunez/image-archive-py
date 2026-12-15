"""Command line interface: ``imagearchive <command> ...``.

Every command that reads records writes an image table (CSV by default, or
TSV, JSON or Parquet by the extension of ``--out``); analysis commands read
such a table.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

import pandas as pd

from . import __version__, http


def _write(df: pd.DataFrame, out: str | None) -> None:
    from .files import export

    if out:
        files = export(df, out)
        print(f"Wrote {len(df)} rows to {files[0]}", file=sys.stderr)
    else:
        df.drop(columns=[c for c in ("source_record",) if c in df.columns]).to_csv(sys.stdout, index=False)


def _read(path: str) -> pd.DataFrame:
    from .files import read_table

    return read_table(path)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    p = argparse.ArgumentParser(
        prog="imagearchive",
        description="Images across digital archives: access, harmonisation, rights and analysis.",
    )
    p.add_argument("--version", action="version", version=f"imagearchive {__version__}")
    p.add_argument("--contact", help="e-mail or URL added to the user agent (or set IMAGEARCHIVE_CONTACT)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="search a museum or aggregator API")
    s.add_argument("source", choices=["met", "aic", "cma", "europeana", "smithsonian", "commons"])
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
    o.add_argument("--out", "-o")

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
    ):
        a = sub.add_parser(name, help=f"compute {helptext} of the images of a table")
        a.add_argument("table", help="an image table (CSV, TSV, JSON or Parquet)")
        a.add_argument("--legal-basis", help="legal basis to analyse images that are not open, in memory")
        a.add_argument("--out", "-o")

    pol = sub.add_parser("policy", help="check robots.txt and text and data mining reservations of a URL")
    pol.add_argument("url")

    sub.add_parser("sources", help="list the supported sources")
    sub.add_parser("schema", help="describe the columns of image tables")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface."""
    args = build_parser().parse_args(argv)
    if args.contact:
        http.configure(contact=args.contact)
    import imagearchive as ia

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
            )
            _write(df, args.out)
        elif args.command == "folder":
            _write(ia.read_folder(args.folder, metadata=args.metadata), args.out)
        elif args.command in ("features", "qc", "vis", "photo", "duplicates"):
            fn = {
                "features": ia.features,
                "qc": ia.qc,
                "vis": ia.vis,
                "photo": ia.photo,
                "duplicates": ia.duplicates,
            }[args.command]
            _write(fn(_read(args.table), legal_basis=args.legal_basis), args.out)
        elif args.command == "policy":
            for k, v in ia.site_policy(args.url).to_dict().items():
                print(f"{k}: {v}")
        elif args.command == "sources":
            print(ia.sources()[["id", "name", "modes", "key", "status"]].to_string(index=False))
        elif args.command == "schema":
            print(ia.schema().to_string(index=False))
    except (http.ArchiveError, ValueError, FileNotFoundError) as e:
        print(f"imagearchive: error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

__all__ = ["build_parser", "main"]
