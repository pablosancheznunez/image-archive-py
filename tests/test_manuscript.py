import re
import warnings

import pandas as pd
import pytest
from PIL import Image

import archive_image as aimg
from archive_image.manuscript import METHOD_REFERENCES, USES


def _corpus(tmp_path=None, n=4):
    rows = []
    for i in range(n):
        local = None
        if tmp_path is not None:
            local = str(tmp_path / f"p{i}.png")
            Image.new("RGB", (60 + 20 * i, 40), (40 * i, 90, 120)).save(local)
        rows.append(
            {
                "photo_id": f"p{i}",
                "source": "met" if i < 3 else "local",
                "institution": "The Metropolitan Museum of Art" if i < 3 else "Archivo & Co",
                "url": f"https://www.metmuseum.org/art/collection/search/{i}" if i < 3 else None,
                "title": f"Street {i}",
                "photographer": "Ana Pérez",
                "date_text": f"ca. 19{30 + i}",
                "date_start": 1930 + i,
                "accession": f"2020.{i}",
                "reuse": ["open", "open", "attribution", "restricted"][i % 4],
                "rights_label": None if i < 3 else "All rights reserved",
                "retrieved_at": f"2026-11-0{i + 1}T10:00:00Z",
                "legal_basis": None if i < 3 else "TDM for research (EU 2019/790, art. 3)",
                "image_local": local,
            }
        )
    return pd.DataFrame(rows)


def test_methods_text_english_and_spanish():
    corpus = _corpus()
    rel = pd.DataFrame(
        [
            {
                "variable": "violence",
                "coders": 2,
                "units": 120,
                "agreement": 0.9,
                "alpha": 0.81,
                "alpha_low": 0.7,
                "alpha_high": 0.9,
                "kappa": 0.8,
            }
        ]
    )
    sample = aimg.stratified_sample(corpus, "source", 2, allocation="equal")
    en = aimg.methods_text(corpus, sample=sample, reliability=rel)
    assert "4 photographs from 2 collections (The Metropolitan Museum of Art, 3; Archivo & Co, 1)" in en
    assert "between 2026-11-01 and 2026-11-04" in en
    assert "from 1930 to 1933" in en
    assert "75% of the images are openly reusable" in en
    assert "TDM for research" in en
    assert "by source with equal allocation (seed 1)" in en
    assert "violence α = 0.81 [0.70, 0.90], κ = 0.80" in en
    assert "[@archive_image]" in en and "[@krippendorff2004]" in en
    es = aimg.methods_text(corpus, reliability=rel, language="es", cite="none")
    assert "El corpus reúne 4 fotografías de 2 colecciones" in es
    assert "α = 0,81" in es and "[@" not in es
    assert all(len(line) <= 60 for line in aimg.methods_text(corpus, width=60).splitlines())
    with pytest.raises(ValueError):
        aimg.methods_text(corpus, language="fr")


def test_bibliography(tmp_path):
    bib = aimg.bibliography(_corpus(), uses=["reliability", "trend"], file=tmp_path / "refs.bib")
    keys = re.findall(r"@\w+\{([^,]+),", bib)
    assert keys[:6] == [
        "archive_image",
        "krippendorff2004",
        "cohen1960",
        "mann1945",
        "kendall1975",
        "sen1968",
    ]
    assert "src_the_metropolitan_museum_of_art" in keys and "src_archivo_co" in keys
    assert r"Archivo \& Co" in bib and "url = {https://www.metmuseum.org/}" in bib
    assert "urldate = {2026-11-03}" in bib
    assert (tmp_path / "refs.bib").read_text("utf-8") == bib
    # every reference a use points to exists, and braces balance
    for use in USES.values():
        for k in use:
            assert k in METHOD_REFERENCES
    for entry in METHOD_REFERENCES.values():
        assert entry.count("{") == entry.count("}")
    with pytest.raises(ValueError):
        aimg.bibliography(uses=["astrology"])


def test_credit_line_and_permissions(tmp_path):
    corpus = _corpus()
    assert (
        aimg.credit_line(corpus.iloc[0])
        == "Street 0, Ana Pérez, ca. 1930. The Metropolitan Museum of Art, 2020.0."
    )
    assert aimg.credit_line(corpus.iloc[3]).endswith("All rights reserved.")
    p = aimg.permissions(corpus, tmp_path / "permissions.csv")
    assert p["status"].tolist() == ["cleared", "cleared", "to do", "to do"]
    assert p.loc[3, "action"] == "request permission from the holder"
    assert p.loc[2, "action"] == "credit as stated"
    assert pd.read_csv(tmp_path / "permissions.csv").shape == (4, p.shape[1])


def test_plate(tmp_path):
    corpus = _corpus(tmp_path)
    corpus["image_local"] = corpus["image_local"].where(corpus["reuse"] != "restricted", None)
    corpus.loc[3, "image_url"] = "https://example.org/3.jpg"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pl = aimg.plate(corpus, columns=2, side=100, figure=3)
    assert pl.photo_ids == ["p0", "p1", "p2"]
    assert pl.captions[0].startswith("Figure 3a. Street 0")
    assert pl.image.size == (2 * 100 + 3 * 24, 2 * (100 + 100 // 12) + 3 * 24)
    out = pl.save(tmp_path / "plate.png")
    assert out.exists() and (tmp_path / "plate_captions.txt").read_text("utf-8").startswith("Figure 3a.")
    restricted = _corpus(tmp_path).iloc[[3]]
    shown = aimg.plate(restricted, side=80, legal_basis="TDM for research")
    assert shown.to_clear == ["p3"]
    assert "Permission needed" in (shown.save(tmp_path / "p2.png").with_name("p2_captions.txt")).read_text(
        "utf-8"
    )
    with pytest.raises(ValueError), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        aimg.plate(corpus.assign(image_local=None, image_url=None))


def test_figures(tmp_path):
    pytest.importorskip("matplotlib")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    size = aimg.figure_style("double", ratio=0.5)
    assert size == (7.2, 3.6)
    fig, ax = plt.subplots()
    ax.plot([1, 2], [3, 4])
    paths = aimg.save_figure(fig, tmp_path / "figs" / "trend", formats=("pdf", "png"), dpi=100)
    assert [p.suffix for p in paths] == [".pdf", ".png"] and all(p.exists() for p in paths)
    plt.close(fig)
    matplotlib.rcdefaults()


def test_quarto_project(tmp_path):
    root = aimg.quarto_project(tmp_path / "paper", title="Press photos", language="es", uses=["regression"])
    assert (root / "data").is_dir() and (root / "figures").is_dir()
    assert "lang: es" in (root / "_quarto.yml").read_text("utf-8")
    qmd = (root / "paper.qmd").read_text("utf-8")
    assert 'title: "Press photos"' in qmd and 'language="es"' in qmd and "```{python}" in qmd
    assert "cameron2015" in (root / "references.bib").read_text("utf-8")
    (root / "paper.qmd").write_text("mine", "utf-8")
    aimg.quarto_project(root)
    assert (root / "paper.qmd").read_text("utf-8") == "mine"
