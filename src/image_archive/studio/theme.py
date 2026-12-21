"""Visual identity of image-archive studio: prints mounted in a study room.

Sepia ink on grey mat board, prints in white mounts with museum labels,
Archivo for the room's signage and Source Serif 4 for the labels. The one
red is the darkroom's safelight, kept for actions. Rights have their own
colours: open, restricted and unknown. metascience and scicomm have
identities of their own.
"""

from __future__ import annotations

from typing import Any

__all__ = ["COLOURS", "CSS", "PALETTE", "REUSE_COLOURS", "STREAMLIT_FLAGS", "altair_theme"]

COLOURS = {
    "mat": "#E9E7E3",
    "board": "#DCD8D1",
    "mount": "#FFFFFF",
    "sepia": "#3B2A20",
    "silver": "#B9B5AE",
    "safelight": "#A8231A",
    "faded": "#7A6E66",
}

#: Colours of reuse rights, the same in every label and chart.
REUSE_COLOURS = {"open": "#3E7A4C", "restricted": "#6E3B5C", "unknown": "#8F8880"}

#: Categorical colours: the tones of photographic processes (sepia, cyanotype, platinum, albumen...).
PALETTE = ["#6B4A35", "#2F5F8F", "#8C8B87", "#C29A5B", "#3E3B39", "#5E8A4F", "#A8543A", "#7A6A9A"]

#: Options for ``streamlit run`` that set the base theme before any CSS loads.
STREAMLIT_FLAGS = [
    "--theme.base=light",
    f"--theme.primaryColor={COLOURS['safelight']}",
    f"--theme.backgroundColor={COLOURS['mat']}",
    f"--theme.secondaryBackgroundColor={COLOURS['board']}",
    f"--theme.textColor={COLOURS['sepia']}",
    "--server.showEmailPrompt=false",
    "--browser.gatherUsageStats=false",
]

_FONTS = (
    "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800"
    "&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap"
)

CSS = f"""
<style>
@import url('{_FONTS}');

.stApp *:not([data-testid="stIconMaterial"]):not(code):not(pre *) {{
  font-family: "Archivo", "Arial Narrow", system-ui, sans-serif;
}}
.stApp [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stCaptionContainer"] p {{
  font-family: "Source Serif 4", Georgia, serif;
  line-height: 1.6;
}}
.stApp h1, .stApp h2, .stApp h3, .stApp h1 *, .stApp h2 *, .stApp h3 * {{
  font-family: "Archivo", "Arial Narrow", sans-serif !important;
  font-stretch: 70%;
  color: {COLOURS["sepia"]};
  letter-spacing: 0;
}}
.stApp h2 {{
  font-weight: 800;
  font-size: 2.6rem;
  line-height: 1;
  padding-bottom: 0.4rem;
  border-bottom: 3px solid {COLOURS["sepia"]};
  margin-bottom: 1rem;
}}
.stApp h3 {{ font-weight: 700; font-size: 1.35rem; }}
.stApp h2 [data-testid="stHeaderActionElements"] {{ display: none; }}

[data-testid="stSidebar"] {{ background: {COLOURS["board"]}; border-right: 1px solid {COLOURS["silver"]}; }}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h1 * {{
  font-stretch: 70%; font-weight: 800; font-size: 1.9rem;
}}
[data-testid="stSidebar"] [data-testid="stAlert"] > div {{
  background: {COLOURS["mount"]}; border-left: 4px solid {COLOURS["sepia"]}; border-radius: 0;
}}
[data-testid="stSidebar"] [data-testid="stAlert"] * {{
  color: {COLOURS["sepia"]} !important; font-weight: 600;
}}
.block-container {{ max-width: 1200px; }}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{
  font-stretch: 75%; font-weight: 700; color: {COLOURS["sepia"]};
}}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {{ color: {COLOURS["faded"]}; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 700; font-stretch: 85%; }}

/* The one memorable thing: the collection, as prints mounted with their labels. */
.ia-wall {{
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 1.6rem 1.3rem;
  margin: 0.5rem 0 1.5rem;
}}
.ia-print {{ margin: 0; }}
.ia-mount {{
  background: {COLOURS["mount"]};
  padding: 14px 14px 22px;
  box-shadow: 0 1px 0 {COLOURS["silver"]}, 0 0 0 1px #D6D2CB;
  aspect-ratio: 4 / 5;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.ia-mount img {{ max-width: 100%; max-height: 100%; object-fit: contain; display: block; }}
.ia-mount .none {{ color: {COLOURS["faded"]}; font-size: 0.8rem; text-align: center; }}
.ia-label {{
  font-family: "Source Serif 4", Georgia, serif !important;
  font-size: 0.82rem;
  line-height: 1.35;
  color: {COLOURS["sepia"]};
  margin-top: 0.55rem;
}}
.ia-label * {{ font-family: "Source Serif 4", Georgia, serif !important; }}
.ia-label .t {{ font-style: italic; }}
.ia-label .m {{ color: {COLOURS["faded"]}; }}
.ia-reuse {{
  display: inline-block;
  font-family: "Archivo", sans-serif !important;
  font-stretch: 80%;
  font-size: 0.72rem;
  font-weight: 700;
  color: #FFFFFF;
  background: var(--r);
  padding: 0 0.4rem;
  margin-top: 0.25rem;
}}
.ia-label a {{ color: inherit; }}
:focus-visible {{ outline: 3px solid {COLOURS["safelight"]} !important; outline-offset: 2px; }}
</style>
"""


def altair_theme() -> dict[str, Any]:
    """Return the Altair theme of the studio: process tones, quiet axes, Archivo."""
    font = "Archivo, Arial Narrow, sans-serif"
    return {
        "config": {
            "background": COLOURS["mount"],
            "font": font,
            "padding": 12,
            "range": {"category": PALETTE},
            "mark": {"color": COLOURS["sepia"]},
            "bar": {"color": "#6B4A35"},
            "axis": {
                "labelColor": COLOURS["sepia"],
                "titleColor": COLOURS["faded"],
                "domainColor": COLOURS["sepia"],
                "gridColor": "#ECE9E4",
                "tickColor": COLOURS["sepia"],
                "labelFontSize": 11,
                "titleFontWeight": "normal",
            },
            "legend": {"labelColor": COLOURS["sepia"], "titleColor": COLOURS["faded"], "orient": "top"},
            "title": {
                "font": font,
                "color": COLOURS["sepia"],
                "fontSize": 15,
                "fontWeight": 700,
                "anchor": "start",
            },
            "view": {"stroke": None},
        }
    }
