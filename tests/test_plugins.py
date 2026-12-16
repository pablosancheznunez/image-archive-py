import pandas as pd
import pytest

import image_archives as ia
from image_archives import plugins as conn


@pytest.fixture(autouse=True)
def _clean_registry(monkeypatch):
    monkeypatch.setattr(conn, "_REGISTRY", {})
    monkeypatch.setattr(conn, "_LOADED_ENTRY_POINTS", True)


def rows(query, max_results, open_only=False):
    data = [
        {"source_id": str(i), "title": f"{query} {i}", "date_text": f"ca. 19{i}0", "rights_text": "CC0"}
        for i in range(1, 6)
    ]
    return data[:max_results]


def test_registered_connector_is_searched_like_a_built_in():
    ia.register_source(id="mymuseum", search=rows, name="My Museum", description="Test archive")
    t = ia.search("mymuseum", "street", max_results=3, date_from=1920)
    assert t["photo_id"].tolist() == ["mymuseum:2", "mymuseum:3"]
    assert (t["reuse"] == "open").all() and t.loc[0, "date_start"] == 1918
    s = ia.sources()
    assert s.iloc[-1]["id"] == "mymuseum" and s.iloc[-1]["status"] == "plugin"
    assert "mymuseum" in ia.connectors()


def test_connector_may_return_a_dataframe_and_get_keys(monkeypatch):
    seen = {}

    def search(query, **options):
        seen.update(options)
        return pd.DataFrame({"source_id": ["a"], "source": [None], "title": ["x"]})

    monkeypatch.setenv("MYKEY", "secret")
    ia.register_source(ia.Connector(id="other-museum", search=search, key_variable="MYKEY"))
    t = ia.search("other-museum", "x")
    assert t.loc[0, "source"] == "other-museum" and seen["key"] == "secret"
    assert set(seen) >= {"max_results", "object_type", "open_only", "delay"}


def test_bad_ids_and_built_ins_are_refused():
    with pytest.raises(ValueError, match="built-in"):
        ia.register_source(id="met", search=rows)
    with pytest.raises(ValueError, match="short names"):
        ia.register_source(id="my museum", search=rows)
    with pytest.raises(ValueError, match="Unknown source"):
        ia.search("nowhere", "x")


def test_entry_points_are_loaded_and_broken_ones_warned(monkeypatch):
    class EP:
        def __init__(self, name, obj):
            self.name, self.value, self._obj = name, f"pkg:{name}", obj

        def load(self):
            if isinstance(self._obj, Exception):
                raise self._obj
            return self._obj

    eps = [EP("plugged", rows), EP("broken", ImportError("missing dependency"))]
    monkeypatch.setattr(conn, "entry_points", lambda group: eps)
    monkeypatch.setattr(conn, "_LOADED_ENTRY_POINTS", False)
    with pytest.warns(UserWarning, match="broken"):
        found = ia.connectors()
    assert list(found) == ["plugged"]
    assert len(ia.search("plugged", "q", max_results=2)) == 2
