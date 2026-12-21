import io
import zipfile

import pandas as pd
import pytest

import image_archive as ia
from image_archive.studio.methods import METHODS, REFERENCES, methods_text
from image_archive.studio.recipes import RECIPES, results_pack, run_recipe, tables_of


def test_every_method_cites_known_references() -> None:
    for name, (es, en, refs) in METHODS.items():
        assert callable(getattr(ia, name)), name
        assert es and en and set(refs) <= set(REFERENCES), name


def test_methods_text() -> None:
    code = ["table = ia.example()", "o = ia.openness(table)", "f = ia.features(table)"]
    en = methods_text(code, ia.example(), lang="en")
    assert en.startswith("## Methods") and "20 photographs" in en and "[@" not in en
    assert "Hasler, D." in en and ia.__version__ in en
    assert methods_text(code, lang="es").startswith("## Métodos")


@pytest.mark.parametrize("recipe", list(RECIPES.values()), ids=list(RECIPES))
def test_recipes_answer_on_the_example(recipe) -> None:
    table = ia.example()
    results, skipped = run_recipe(recipe, table)
    assert not skipped
    assert set(results) == {s.name for s in recipe.steps} - {"table"}
    code = ["table = ia.example()"] + [s.code for s in recipe.steps]
    pytest.importorskip("openpyxl")
    pack = zipfile.ZipFile(io.BytesIO(results_pack(recipe, table, results, code, lang="es", paper=False)))
    assert {"report.html", "tables.xlsx", "analysis.py", "methods.md", "references.bib"} <= set(
        pack.namelist()
    )
    assert recipe.title[0] in pack.read("report.html").decode()
    space: dict = {}
    exec(pack.read("analysis.py").decode(), space)  # the code repeats the analysis
    mine, theirs = tables_of(results), tables_of({k: space[k] for k in results})
    for name, value in mine.items():
        pd.testing.assert_frame_equal(theirs[name], value, check_dtype=False)


def test_recipe_skips_what_the_data_lack() -> None:
    table = ia.example().drop(columns=["reuse"])
    results, skipped = run_recipe(RECIPES["reuse"], table)
    assert {s.name for s in skipped} == {"openness", "rights"} and not results
