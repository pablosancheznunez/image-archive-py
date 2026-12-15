import pandas as pd
import pytest

import archive_image as aimg
from archive_image import plugins as conn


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
    aimg.register_source(id="mymuseum", search=rows, name="My Museum", description="Test archive")
    t = aimg.search("mymuseum", "street", max_results=3, date_from=1920)
    assert t["photo_id"].tolist() == ["mymuseum:2", "mymuseum:3"]
    assert (t["reuse"] == "open").all() and t.loc[0, "date_start"] == 1918
    s = aimg.sources()
    assert s.iloc[-1]["id"] == "mymuseum" and s.iloc[-1]["status"] == "plugin"
    assert "mymuseum" in aimg.connectors()


def test_connector_may_return_a_dataframe_and_get_keys(monkeypatch):
    seen = {}

    def search(query, **options):
        seen.update(options)
        return pd.DataFrame({"source_id": ["a"], "source": [None], "title": ["x"]})

    monkeypatch.setenv("MYKEY", "secret")
    aimg.register_source(aimg.Connector(id="other-museum", search=search, key_variable="MYKEY"))
    t = aimg.search("other-museum", "x")
    assert t.loc[0, "source"] == "other-museum" and seen["key"] == "secret"
    assert set(seen) >= {"max_results", "object_type", "open_only", "delay"}


def test_bad_ids_and_built_ins_are_refused():
    with pytest.raises(ValueError, match="built-in"):
        aimg.register_source(id="met", search=rows)
    with pytest.raises(ValueError, match="short names"):
        aimg.register_source(id="my museum", search=rows)
    with pytest.raises(ValueError, match="Unknown source"):
        aimg.search("nowhere", "x")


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
        found = aimg.connectors()
    assert list(found) == ["plugged"]
    assert len(aimg.search("plugged", "q", max_results=2)) == 2
