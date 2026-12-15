import numpy as np
import pytest

import archive_image as aimg


@pytest.fixture(scope="module")
def study():
    ex = aimg.example()
    return aimg.analysis_table(ex, aimg.features(ex))


def test_montage_orders_and_sizes(study):
    m = aimg.montage(study, sort_by="brightness", columns=5, thumb=40, gap=2)
    assert m.size == (5 * 42 + 2, 4 * 42 + 2)
    dark, light = m.getpixel((22, 22)), m.getpixel((22 + 4 * 42, 22 + 3 * 42))
    assert sum(dark) < sum(light)
    files = aimg.example()["image_local"].head(3).tolist()
    assert aimg.montage(files, thumb=30, square=False).size == (3 * 32 + 2, 34)
    with pytest.raises(ValueError, match="sort by"):
        aimg.montage(study, sort_by="nothing")


def test_montage_respects_rights(study):
    closed = study.head(2).assign(
        reuse="restricted", image_local=None
    )  # remote only: local files are the user's
    with pytest.warns(aimg.ImageAccessWarning), pytest.raises(ValueError, match="No images"):
        aimg.montage(closed)
    assert aimg.montage(closed, legal_basis="research exception", thumb=20).size == (2 * 22 + 2, 24)


def test_image_plot(study):
    p = aimg.image_plot(study, "date_start", "brightness", width=500, height=300, thumb=30)
    assert p.size == (500, 300)
    assert len(np.unique(np.asarray(p).reshape(-1, 3), axis=0)) > 100  # images were drawn
    with pytest.raises(ValueError, match="No column"):
        aimg.image_plot(study, "date_start", "nothing")
    with pytest.raises(ValueError, match="No images"):
        aimg.image_plot(study.assign(brightness=None), "date_start", "brightness")


def test_palette_strip(study):
    s = aimg.palette_strip(study, sort_by="date_start", width=100, row=5)
    assert s.size == (100, 5 * study["palette"].notna().sum())
    with pytest.raises(ValueError, match="features"):
        aimg.palette_strip(aimg.example())


def test_timeline(study):
    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    ax = aimg.timeline(study, by="process", top=5)
    assert len(ax.get_yticklabels()) == 5
    with pytest.raises(ValueError, match="No column"):
        aimg.timeline(study, by="nothing")
    with pytest.raises(ValueError, match="No dated"):
        aimg.timeline(study.assign(date_start=None, date_end=None))
    mpl.pyplot.close("all")


def test_show_grid(study, monkeypatch):
    import builtins

    real = builtins.__import__

    def no_ipython(name, *args, **kwargs):
        if name.startswith("IPython"):
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_ipython)
    out = aimg.show_grid(study.head(3), caption=("title",))
    assert out.count("<figure") == 3 and "<a href=" in out
    assert aimg.show_grid(study.head(3).assign(reuse="restricted")).count("<figure") == 0
