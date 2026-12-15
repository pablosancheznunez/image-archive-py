import ast
import json
import runpy
from pathlib import Path

import pytest

NOTEBOOKS = Path(__file__).parents[1] / "notebooks"


def test_notebooks_match_their_generator(tmp_path, monkeypatch):
    gen = runpy.run_path(str(NOTEBOOKS / "make_notebooks.py"))
    monkeypatch.setitem(gen["main"].__globals__, "HERE", tmp_path)
    gen["main"]()
    for made in tmp_path.glob("*.ipynb"):
        assert made.read_text(encoding="utf-8") == (NOTEBOOKS / made.name).read_text(encoding="utf-8"), (
            f"{made.name} is out of date: run python notebooks/make_notebooks.py"
        )
    assert len(list(tmp_path.glob("*.ipynb"))) == len(list(NOTEBOOKS.glob("*.ipynb"))) == 7


def test_first_notebook_runs_offline(tmp_path, monkeypatch):
    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    monkeypatch.chdir(tmp_path)
    nb = json.loads((NOTEBOOKS / "01_first_steps.ipynb").read_text(encoding="utf-8"))
    ns: dict = {}
    for c in nb["cells"]:
        src = "".join(c["source"])
        if c["cell_type"] != "code" or "%pip" in src:
            continue
        src = src.replace('cache="~/.cache/archive-image", ', "")  # keep the test's private cache
        exec(compile(ast.parse(src), "notebook", "exec"), ns)
    assert (tmp_path / "first_steps.csv").exists()
    mpl.pyplot.close("all")
    ns["aimg"].configure(workers=4)
