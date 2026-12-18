"""image-archive as an MCP server, so that an AI assistant can run studies with it.

Start it with ``image-archive mcp`` (needs ``pip install "image-archive[mcp]"``)
and add it to an assistant that speaks the Model Context Protocol, such as
Claude Desktop or Claude Code::

    {"mcpServers": {"image-archive": {"command": "image-archive", "args": ["mcp"]}}}

The server keeps one table of images in memory. The assistant gathers it (the
example, a museum or aggregator, a IIIF manifest, an OAI-PMH repository, a
folder or a saved table), asks one of the ready questions of the studio, and
saves the answer as a results pack. Every step is recorded as Python code,
so what the assistant did can be checked and run again without it. API keys
are read from the environment (``EUROPEANA_API_KEY``, ``SMITHSONIAN_API_KEY``,
``DPLA_API_KEY``), never passed through the conversation.

The tools are plain methods of :class:`Assistant`, usable and testable
without the MCP library.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

import image_archive as ia

from . import __version__
from .studio.exports import flat, script
from .studio.methods import methods_text
from .studio.recipes import RECIPES, Step, results_pack, run_recipe, tables_of

__all__ = ["Assistant", "build_server", "main"]

INSTRUCTIONS = (
    "image-archive gathers photographs from museums and digital archives into one table and studies "
    "them: reuse rights, makers, processes, places, texts and visual features. Gather images first "
    "(load_example, search_archive, read_iiif, harvest_oai, read_folder or read_table), then call "
    "questions and answer. Every step is recorded as Python code (script). Respect the rights of each "
    "image (the reuse column) and cite the archives and the package as the methods text does."
)


def _markdown(df: pd.DataFrame, rows: int = 10) -> str:
    table = flat(df).head(rows)
    floats = table.select_dtypes("float").columns
    table[floats] = table[floats].round(3)
    try:
        return str(table.to_markdown(index=False))
    except ImportError:  # tabulate is optional
        return table.to_csv(index=False)


class Assistant:
    """The state of one conversation: the images, the code that produced them and the last answer."""

    def __init__(self) -> None:
        """Start with no images."""
        self.table: pd.DataFrame | None = None
        self.code: list[str] = []
        self.label = ""
        self.answer: tuple[str, dict[str, Any], list[Step]] | None = None

    def _load(self, table: pd.DataFrame, label: str, code: list[str]) -> str:
        self.table, self.label, self.code, self.answer = table.reset_index(drop=True), label, code, None
        return self.summary()

    def _need(self) -> pd.DataFrame:
        if self.table is None:
            raise ValueError("No images loaded: call load_example, search_archive or another loader first.")
        return self.table

    # gathering -------------------------------------------------------------------------------------

    def load_example(self) -> str:
        """Load the example: 20 public-domain photographs from three museums, with reduced images."""
        return self._load(ia.example(), "Example: three museums", ["table = ia.example()"])

    def archives(self) -> str:
        """List the archives image-archive can read, how, and whether they need a key."""
        s = ia.sources()
        return "\n".join(f"- {r.id}: {r.name} ({r.modes}; key: {r.key})" for r in s.itertuples())

    def search_archive(
        self,
        source: str,
        query: str,
        max_results: int = 100,
        year_from: int = 1839,
        year_to: int = 2025,
        open_only: bool = False,
    ) -> str:
        """Search photographs in a museum or aggregator (``source`` from archives: met, aic, rijksmuseum...)."""
        found = ia.search(source, query or None, max_results=int(max_results), open_only=open_only,
                          date_from=int(year_from), date_to=int(year_to))  # fmt: skip
        args = f"{source!r}, {query or None!r}, max_results={int(max_results)}, date_from={int(year_from)}, date_to={int(year_to)}"
        if open_only:
            args += ", open_only=True"
        return self._load(found, f"{source}: {query}", [f"table = ia.search({args})"])

    def read_iiif(self, url: str) -> str:
        """Read the images of a IIIF manifest or collection."""
        return self._load(ia.read_iiif(url), f"IIIF {url}", [f"table = ia.read_iiif({url!r})"])

    def harvest_oai(self, endpoint: str, set_spec: str = "", max_records: int = 500) -> str:
        """Harvest image records from an OAI-PMH repository (a URL or a known name such as bvpb)."""
        kw = f", set={set_spec!r}" if set_spec else ""
        table = ia.harvest(endpoint, set=set_spec or None, max_records=int(max_records))
        return self._load(
            table,
            f"OAI-PMH {endpoint}",
            [f"table = ia.harvest({endpoint!r}{kw}, max_records={int(max_records)})"],
        )

    def read_folder(self, folder: str) -> str:
        """Read the images of a folder on this computer, with their embedded metadata."""
        return self._load(ia.read_folder(folder), Path(folder).name, [f"table = ia.read_folder({folder!r})"])

    def read_table(self, path: str) -> str:
        """Read a table saved by image-archive (CSV, Excel, Parquet)."""
        return self._load(ia.read_table(path), Path(path).name, [f"table = ia.read_table({path!r})"])

    # looking ---------------------------------------------------------------------------------------

    def summary(self) -> str:
        """Describe the images loaded: how many, from which archives and dates, and their reuse rights."""
        t = self._need()
        lines = [f"{len(t):,} images loaded ({self.label})."]
        if "source" in t:
            lines.append(
                "Archives: " + "; ".join(f"{k} ({v})" for k, v in t["source"].value_counts().items()) + "."
            )
        if "date_start" in t and t["date_start"].notna().any():
            lines.append(f"Dates: {int(t['date_start'].min())}-{int(t['date_start'].max())}.")
        if "reuse" in t:
            lines.append(
                "Reuse: " + "; ".join(f"{k} ({v})" for k, v in t["reuse"].value_counts().items()) + "."
            )
        lines.append("Ready questions: " + ", ".join(RECIPES) + " (see questions).")
        return "\n".join(lines)

    def questions(self) -> str:
        """List the ready research questions that ``answer`` can run."""
        return "\n".join(f"- {r.id}: {r.question[1]}" for r in RECIPES.values())

    def answer_question(self, question: str) -> str:
        """Run every analysis that answers a ready question and return its tables and methods text."""
        t = self._need()
        if question not in RECIPES:
            raise ValueError(f"Unknown question {question!r}; choose one of {', '.join(RECIPES)}.")
        recipe = RECIPES[question]
        results, skipped = run_recipe(recipe, t)
        for step in recipe.steps:
            if (step.name in results or step.name == "table") and step.code not in self.code:
                self.code.append(step.code)
        self.answer = (question, results, skipped)
        parts = [f"# {recipe.title[1]}", recipe.question[1], ""]
        headings = {s.name: s.heading[1] for s in recipe.steps}
        for name, value in results.items():
            parts.append(f"## {headings.get(name, name)}")
            for sub, df in tables_of({name: value}).items():
                if sub != name:
                    parts.append(f"### {sub.removeprefix(name + '_').replace('_', ' ')}")
                parts += [_markdown(df) if len(df) else "Nothing to report.", ""]
        if skipped:
            parts.append("Not computed with these data: " + ", ".join(s.heading[1] for s in skipped) + ".")
        parts.append(methods_text(self.code, t, lang="en"))
        return "\n".join(parts)

    def save_answer(self, path: str, language: str = "en") -> str:
        """Save the last answer as a zip: report (HTML), tables (Excel), code, methods and BibTeX."""
        if self.answer is None:
            raise ValueError("No answer yet: call answer first.")
        question, results, skipped = self.answer
        data = results_pack(
            RECIPES[question], self._need(), results, self.code, lang=language, skipped=skipped
        )
        out = Path(path).expanduser()
        if out.suffix != ".zip":
            out = out.with_suffix(".zip")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return f"Saved {out.resolve()} ({len(data):,} bytes)."

    def methods(self, language: str = "en") -> str:
        """Draft the data and methods section of what was done, with its references."""
        return methods_text(self.code, self.table, lang=language)

    def script(self) -> str:
        """Return the Python code of everything done so far; it repeats the analysis without the assistant."""
        return script(self.code, title=f"Analysis made with image-archive {__version__} through MCP")


TOOLS = ("load_example", "archives", "search_archive", "read_iiif", "harvest_oai", "read_folder", "read_table",
         "summary", "questions", "answer_question", "save_answer", "methods", "script")  # fmt: skip


def build_server(assistant: Assistant | None = None) -> Any:
    """Return the MCP server, with one tool per method of :class:`Assistant`."""
    try:  # mcp 2
        from mcp.server.mcpserver import MCPServer as Server
    except ImportError:  # mcp 1
        from mcp.server.fastmcp import FastMCP as Server  # type: ignore[no-redef,attr-defined,unused-ignore]

    helper = assistant or Assistant()
    server = Server("image-archive", instructions=INSTRUCTIONS)
    for name in TOOLS:
        server.tool(name=name.replace("answer_question", "answer"))(getattr(helper, name))
    return server


def main() -> int:
    """Run the server on standard input and output."""
    try:
        server = build_server()
    except ImportError:
        import sys

        print('The MCP server needs the mcp library: pip install "image-archive[mcp]"', file=sys.stderr)
        return 1
    server.run()
    return 0
