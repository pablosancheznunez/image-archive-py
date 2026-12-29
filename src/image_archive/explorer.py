"""An interactive map of a collection, in one HTML file.

Photographs that look alike end up close together: the map is a principal
component projection of their measures (tone, colour, sharpness,
composition...) or of their CLIP embeddings. Reusable images held locally
appear as thumbnails; the rest as dots, coloured by a column of your
choice. Hovering shows the record; clicking opens it at the archive.
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ._util import is_missing
from .images import REUSABLE
from .table import conform

__all__ = ["explore"]

_PALETTE = ["#4269d0", "#efb118", "#ff725c", "#6cc5b0", "#3ca951", "#ff8ab7", "#a463f2", "#97bbf5", "#9c6b4e"]


def _layout(values: np.ndarray) -> np.ndarray:
    """Project rows onto their first two principal components, scaled to [0, 1]."""
    x = np.asarray(values, dtype=float)
    x = np.where(np.isnan(x), np.nanmean(x, axis=0), x)
    x = np.nan_to_num(x)
    sd = x.std(axis=0)
    x = (x - x.mean(axis=0)) / np.where(sd > 0, sd, 1)
    if x.shape[0] < 2 or x.shape[1] == 0:
        return np.full((x.shape[0], 2), 0.5)
    _, _, vt = np.linalg.svd(x, full_matrices=False)
    xy = x @ vt[:2].T
    if xy.shape[1] == 1:
        xy = np.column_stack([xy[:, 0], np.zeros(len(xy))])
    # A few outliers would squeeze everything else into a corner: scale on the 2nd-98th percentiles.
    lo, hi = np.percentile(xy, 2, axis=0), np.percentile(xy, 98, axis=0)
    return np.clip((xy - lo) / np.where(hi > lo, hi - lo, 1), -0.03, 1.03)


def _thumb(path: str, side: int) -> str | None:
    from PIL import Image, ImageOps

    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((side, side))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
    except Exception:  # unreadable files are shown as dots
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def explore(
    table: pd.DataFrame,
    file: str | os.PathLike[str],
    *,
    measures: Any = None,
    colour_by: str = "source",
    title: str = "A map of the collection",
    thumb: int = 72,
) -> Path:
    """Write an interactive map of a collection, as one self-contained HTML file.

    Parameters
    ----------
    table
        An image table.
    file
        The HTML file to write.
    measures
        What places the photographs: the result of ``features()`` (or any
        table with ``photo_id`` and numeric columns), or of ``embed()``.
        Without it, the map uses the date and size of each photograph.
    colour_by
        Column that colours the dots and the frames: ``"source"``,
        ``"process"``, ``"decade"``...
    title
        Title of the page.
    thumb
        Size of the thumbnails in pixels.

    Returns
    -------
    pathlib.Path
        The path of the page.

    """
    t = conform(table).reset_index(drop=True)
    if measures is not None and hasattr(measures, "vectors") and hasattr(measures, "ids"):
        m = pd.DataFrame(measures.vectors, index=list(measures.ids))
        how = f"CLIP embeddings ({getattr(measures, 'model', 'model')})"
    elif measures is not None:
        df = measures.drop_duplicates("photo_id").set_index("photo_id")
        m = df.select_dtypes("number").drop(columns=["width_px", "height_px"], errors="ignore")
        how = "measures: " + ", ".join(map(str, m.columns[:8])) + ("..." if m.shape[1] > 8 else "")
    else:
        m = t.set_index("photo_id")[["date_start", "height_cm", "width_cm"]].apply(
            pd.to_numeric, errors="coerce"
        )
        how = "date and size"
    keep = t["photo_id"].isin(m.index)
    t = t[keep].reset_index(drop=True)
    if t.empty:
        raise ValueError("No photograph of the table has measures to place it on the map.")
    xy = _layout(m.loc[t["photo_id"]].to_numpy())
    if colour_by == "decade":
        from .analysis import decade

        groups = decade(t).astype(object)
    elif colour_by == "process":
        from .normalise import processes

        names = processes().set_index("id")["en"]
        groups = t["process"].map(lambda v: names.get(v, v)).astype(object)
    elif colour_by in t.columns:
        groups = t[colour_by].astype(object)
    else:
        raise ValueError(f"No column {colour_by!r} to colour by.")
    groups = groups.where(groups.notna(), "(unknown)").astype(str)
    order = groups.value_counts().index.tolist()
    colours = {g: _PALETTE[i] if i < len(_PALETTE) else "#9a9a9a" for i, g in enumerate(order)}

    points = []
    for i, r in enumerate(t.to_dict("records")):
        local = r.get("image_local")
        img = (
            _thumb(str(local), thumb)
            if r.get("reuse") in REUSABLE and not is_missing(local) and Path(str(local)).exists()
            else None
        )
        points.append(
            {
                "x": round(float(xy[i, 0]), 4),
                "y": round(float(xy[i, 1]), 4),
                "g": groups.iloc[i],
                "img": img,
                "url": None if is_missing(r.get("url")) else str(r["url"]),
                "tip": " · ".join(
                    str(r[c])
                    for c in ("title", "photographer", "date_text", "institution")
                    if not is_missing(r.get(c))
                ),
            }
        )
    legend = "".join(
        f'<span><i style="background:{colours[g]}"></i>{html.escape(g)} ({int((groups == g).sum())})</span>'
        for g in order
    )
    data = json.dumps({"points": points, "colours": colours, "thumb": thumb}, ensure_ascii=False)
    data = data.replace("</", "<\\/")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
:root{{--ink:#1d1d1b;--muted:#64625d;--bg:#faf9f6;--card:#fff;--line:#e5e2db}}
@media (prefers-color-scheme:dark){{:root{{--ink:#ecebe7;--muted:#aaa69e;--bg:#151412;--card:#1f1d1a;--line:#35322d}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
header{{padding:16px 20px 8px}}h1{{font-family:Georgia,serif;font-weight:normal;margin:0;font-size:1.6em}}
.muted{{color:var(--muted);font-size:.9em}}.legend{{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:.85em}}
.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}}
#map{{position:relative;margin:8px 20px 20px;height:calc(100vh - 150px);min-height:420px;background:var(--card);
border:1px solid var(--line);border-radius:8px;overflow:hidden;cursor:grab}}
#inner{{position:absolute;inset:0;transform-origin:0 0}}
.p{{position:absolute;transform:translate(-50%,-50%);border-radius:50%;width:9px;height:9px;opacity:.85}}
.p.img{{border-radius:3px;width:auto;height:auto;opacity:1;border:2px solid;background:var(--card)}}
.p img{{display:block;max-width:var(--t);max-height:var(--t)}}.p:hover{{z-index:10;outline:2px solid var(--ink)}}
#tip{{position:fixed;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:6px 9px;font-size:.85em;max-width:340px;display:none;z-index:20;box-shadow:0 2px 8px rgba(0,0,0,.15)}}
</style></head><body>
<header><h1>{html.escape(title)}</h1>
<div class="muted">{len(points)} photographs placed by {html.escape(how)}; near means alike. Scroll to zoom,
drag to move, click a photograph to open its record.</div><div class="legend">{legend}</div></header>
<div id="map"><div id="inner"></div></div><div id="tip"></div>
<script>
const D={data};
const map=document.getElementById('map'),inner=document.getElementById('inner'),tip=document.getElementById('tip');
inner.style.setProperty('--t',D.thumb+'px');
for(const p of D.points){{
  const el=document.createElement(p.url?'a':'div');
  el.className='p'+(p.img?' img':'');
  const pad=D.thumb/2+8;
  el.style.left=`calc(${{pad}}px + (100% - ${{2*pad}}px) * ${{p.x}})`;
  el.style.top=`calc(${{pad}}px + (100% - ${{2*pad}}px) * ${{1-p.y}})`;
  if(p.img){{const im=document.createElement('img');im.src=p.img;im.alt=p.tip;el.appendChild(im);
    el.style.borderColor=D.colours[p.g];}} else el.style.background=D.colours[p.g];
  if(p.url){{el.href=p.url;el.target='_blank';el.rel='noopener';}}
  el.addEventListener('mousemove',e=>{{tip.textContent=p.tip+' — '+p.g;tip.style.display='block';
    tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';}});
  el.addEventListener('mouseleave',()=>tip.style.display='none');
  inner.appendChild(el);
}}
let s=1,tx=0,ty=0,drag=null;
const apply=()=>inner.style.transform=`translate(${{tx}}px,${{ty}}px) scale(${{s}})`;
map.addEventListener('wheel',e=>{{e.preventDefault();const r=map.getBoundingClientRect();
  const mx=e.clientX-r.left,my=e.clientY-r.top,k=e.deltaY<0?1.2:1/1.2,ns=Math.min(20,Math.max(1,s*k));
  tx=mx-(mx-tx)*ns/s;ty=my-(my-ty)*ns/s;s=ns;if(s===1){{tx=0;ty=0;}}apply();}},{{passive:false}});
map.addEventListener('mousedown',e=>{{drag=[e.clientX-tx,e.clientY-ty];map.style.cursor='grabbing';}});
addEventListener('mouseup',()=>{{drag=null;map.style.cursor='grab';}});
addEventListener('mousemove',e=>{{if(drag){{tx=e.clientX-drag[0];ty=e.clientY-drag[1];apply();}}}});
</script></body></html>
"""
    out = Path(file).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out.resolve()
