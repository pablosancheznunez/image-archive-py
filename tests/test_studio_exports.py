import io
import zipfile

import pandas as pd

import image_archive as ia
from image_archive.studio.exports import (
    flat,
    load_project,
    save_project,
    script,
    thumbnail,
    wall_html,
    zip_folder,
)


def test_wall_shows_prints_with_labels() -> None:
    ex = ia.example()
    html = wall_html(ex, limit=5, labels={"open": "reutilizable"})
    assert html.count('class="ia-print"') == 5
    assert html.count("data:image/jpeg;base64,") == 5  # local images are embedded
    assert "reutilizable" in html and "<script" not in html
    assert thumbnail(ex["image_local"][0], side=64).startswith("data:image/jpeg")


def test_project_round_trip_and_script(tmp_path) -> None:
    ex = ia.example()
    code = ["table = ia.example()", "table = table[table['source'] == 'aic']"]
    back, code_back, meta = load_project(save_project(ex, code, settings={"lang": "en"}))
    assert len(back) == 20 and code_back == code and meta["settings"]["lang"] == "en"
    namespace: dict = {}
    exec(script(code), namespace)
    assert set(namespace["table"]["source"]) == {"aic"}
    assert flat(pd.DataFrame({"a": [[1, 2]]}))["a"][0] == "1; 2"
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "x.txt").write_text("x")
    with zipfile.ZipFile(io.BytesIO(zip_folder(tmp_path))) as zf:
        assert zf.namelist() == ["sub/x.txt"]
