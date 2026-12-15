from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import archive_image as aimg
from archive_image.cli import main


def colour_encoder(batch):
    """A tiny, deterministic image encoder: mean colour and its spread."""
    return np.array([[*img.reshape(-1, 3).mean(axis=0), *img.reshape(-1, 3).std(axis=0)] for img in batch])


def text_encoder(texts):
    table = {"red": [1, 0, 0, 0, 0, 0], "blue": [0, 0, 1, 0, 0, 0]}
    return np.array([table.get(t, [1, 1, 1, 0, 0, 0]) for t in texts], dtype=float)


def test_embeddings_similar_search_cluster(example):
    e = aimg.embed(
        example, encoder=colour_encoder, text_encoder=text_encoder, model_name="colour", batch_size=7
    )
    assert len(e) == 20 and e.vectors.shape == (20, 6)
    assert np.allclose(np.linalg.norm(e.vectors, axis=1), 1, atol=1e-5)
    s = e.similar(e.ids[0], k=3)
    assert len(s) == 3 and e.ids[0] not in s["photo_id"].tolist()
    assert s["similarity"].is_monotonic_decreasing
    assert len(e.search("red", k=5)) == 5
    c = e.cluster(k=3, seed=1)
    assert set(c["cluster"]) == {0, 1, 2}
    sizes = c["cluster"].value_counts().sort_index()
    assert sizes.is_monotonic_decreasing
    assert c.equals(e.cluster(k=3, seed=1))
    f = e.to_frame()
    assert f.shape == (20, 8) and (f["embedding_model"] == "colour").all()
    with pytest.raises(KeyError):
        e.similar("nope")


def test_embeddings_without_text_encoder(example_files):
    e = aimg.embed(example_files[:2], encoder=colour_encoder)
    assert e.model == "custom"
    with pytest.raises(ValueError, match="text encoder"):
        e.search("x")
    assert len(e.cluster(k=10)) == 2


def test_cli_schema_sources_and_folder(capsys, tmp_path, example):
    assert main(["schema"]) == 0 and "photo_id" in capsys.readouterr().out
    assert main(["sources"]) == 0 and "europeana" in capsys.readouterr().out
    folder = tmp_path / "imgs"
    folder.mkdir()
    for f in example["image_local"].head(3):
        (folder / f.replace("\\", "/").rsplit("/", 1)[1]).write_bytes(Path(f).read_bytes())
    out = tmp_path / "t.csv"
    assert main(["folder", str(folder), "-o", str(out)]) == 0
    assert len(pd.read_csv(out)) == 3
    assert main(["--workers", "2", "features", str(out), "-o", str(tmp_path / "f.csv")]) == 0
    aimg.configure(workers=4)
    assert len(pd.read_csv(tmp_path / "f.csv")) == 3
    assert main(["duplicates", str(out)]) == 0
    assert "photo_id_a" in capsys.readouterr().out


def test_cli_network_commands_and_errors(capsys, monkeypatch):
    from conftest import load_json, load_text

    responses = {
        "https://api.artic.edu/api/v1/artworks/search": load_json("aic_search.json"),
        "https://example.org/manifest.json": load_json("iiif_v3_manifest.json"),
        "https://repo.example.org/oai?verb=ListRecords&metadataPrefix=oai_dc": load_text("oai_page2.xml"),
        "https://x.org/robots.txt": "User-agent: *\nDisallow: /",
    }
    with aimg.http.use_transport(responses):
        assert main(["--contact", "me@example.org", "search", "aic", "york", "--max", "1"]) == 0
        assert "Fox Talbot" in capsys.readouterr().out
        assert main(["iiif", "https://example.org/manifest.json"]) == 0
        assert main(["oai", "https://repo.example.org/oai"]) == 0
        assert "Harbour" in capsys.readouterr().out
        assert main(["policy", "https://x.org/page"]) == 0
        assert "allowed: False" in capsys.readouterr().out
        monkeypatch.delenv("EUROPEANA_API_KEY", raising=False)
        assert main(["search", "europeana", "x"]) == 1
        assert "API key" in capsys.readouterr().err
    aimg.http.configure(contact="")
