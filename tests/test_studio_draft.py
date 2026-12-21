"""The Word draft of the paper: bundled results opened, per-image results summed up, tables and figures."""

import io
import zipfile

import pytest

import image_archive as ia
from image_archive.studio.draft import figures, paper_draft, results_of
from image_archive.studio.explain import summarise
from image_archive.studio.recipes import RECIPES, results_pack, run_recipe

docx = pytest.importorskip("docx")
pytest.importorskip("matplotlib")


@pytest.fixture(scope="module")
def answer() -> tuple:
    table = ia.example()
    recipe = RECIPES["representation"]
    results, _ = run_recipe(recipe, table)
    code = ["table = ia.example()"] + [s.code for s in recipe.steps if s.name in results]
    return table, recipe, results, code


def test_bundled_results_give_the_paper_tables(answer) -> None:
    _table, _recipe, results, code = answer
    names = [r.name for r in results_of(results, code)]
    assert "gender_overall" in names and "composition_processes" in names and "texts_terms" in names
    assert "composition_lorenz" not in names and "texts_themes_by_photo" not in names
    headings = [r.heading for r in results_of(results, code)]
    assert len(headings) == len(set(headings))


def test_per_image_results_are_summed_up() -> None:
    quality = summarise("qc", ia.qc(ia.example()))
    assert list(quality.columns) == ["flag", "images", "share"]


def test_draft_and_pack(answer) -> None:
    table, recipe, results, code = answer
    doc = docx.Document(io.BytesIO(paper_draft(results, code, table, title="Who made the photographs?")))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Who made the photographs?" in text and "The corpus comprises 20 photographs" in text
    assert "share of makers" in text and "The images are linked in their archive of origin." in text
    names = zipfile.ZipFile(io.BytesIO(results_pack(recipe, table, results, code))).namelist()
    assert (
        "paper.docx" in names and "references.bib" in names and any(n.startswith("figures/") for n in names)
    )
    assert figures(results, code)


def test_tables_kept_by_the_studio_under_split_names(answer) -> None:
    from image_archive.studio.recipes import tables_of

    _table, _recipe, results, code = answer
    split = results_of(tables_of(results), code)
    assert [r.name for r in split] == [r.name for r in results_of(results, code)]
