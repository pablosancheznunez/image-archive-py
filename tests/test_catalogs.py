import pandas as pd
import pytest

import image_archive as ia
from image_archive.catalogs import CATALOGS
from image_archive.http import use_transport

URL = "https://raw.githubusercontent.com/pablosancheznunez/image-archive-py/main/src/image_archive/data/"


@pytest.fixture(autouse=True)
def _data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGE_ARCHIVE_DATA", str(tmp_path))
    return tmp_path


def test_shipped_tables_are_used_by_default():
    info = ia.catalog_info()
    assert set(info["catalog"]) == set(CATALOGS)
    assert (info["source"] == "shipped").all()
    assert (info["rows"] > 0).all()


def test_update_replaces_a_table_and_reset_restores_it(_data_dir):
    shipped = ia.read_catalog("themes.csv")
    newer = pd.concat([shipped, pd.DataFrame([{"theme": "sport", "lang": "en", "term": "stadium"}])])
    with use_transport({URL + "themes.csv": newer.to_csv(index=False)}):
        out = ia.update_catalogs("themes.csv")
    assert out.loc[0, "status"] == "updated"
    assert len(ia.read_catalog("themes.csv")) == len(shipped) + 1
    info = ia.catalog_info().set_index("catalog")
    assert info.loc["themes.csv", "source"] == "updated"
    assert info.loc["themes.csv", "ref"] == "main"
    ia.reset_catalogs()
    assert len(ia.read_catalog("themes.csv")) == len(shipped)
    assert not (_data_dir / "themes.csv").exists()


def test_update_refuses_tables_with_other_columns():
    with use_transport({URL + "rights.csv": "pattern,label\nx,y\n"}):
        out = ia.update_catalogs("rights.csv")
    assert out.loc[0, "status"].startswith("not updated: its columns differ")
    assert ia.catalog_info().set_index("catalog").loc["rights.csv", "source"] == "shipped"


def test_update_reports_unreachable_tables():
    with use_transport({}):
        out = ia.update_catalogs(["sources.csv"])
    assert out.loc[0, "status"].startswith("not updated")


def test_unknown_catalog():
    with pytest.raises(ValueError, match="Unknown catalog"):
        ia.read_catalog("nope.csv")


def test_the_default_model_is_a_table(monkeypatch):
    monkeypatch.delenv("IMAGE_ARCHIVE_MODEL", raising=False)
    shipped = ia.default_model()
    with use_transport({URL + "models.csv": "provider,model\nanthropic,claude-next\n"}):
        assert ia.update_catalogs("models.csv").loc[0, "status"] == "updated"
    assert ia.default_model() == "claude-next"
    ia.reset_catalogs()
    assert ia.default_model() == shipped
