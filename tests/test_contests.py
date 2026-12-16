"""Photojournalism contests: World Press Photo archive, Pulitzer, Pictures of the Year, Getty Images."""

import json

import pandas as pd
import pytest

import image_archives as ia
from image_archives import contests
from image_archives.webpages import _wpp_label, wpp_parse_archive_detail, wpp_parse_archive_listing

WPP_ARCHIVE_LISTING = """
<div class="winners-teaser">
  <a href="/collection/photo-contest/1990/charlie-cole/1">
    <div class="winners-teaser__image" title="World Press Photo of the Year , Charlie Cole"></div>
  </a>
</div>
<div class="winners-grid__item">
  <a href="/collection/photo-contest/1990/david-turnley-gn/1">
    <div class="winners-grid__item-caption">
      <p class="winners-grid__item-prize">Singles - 1st prize</p>
      <p class="winners-grid__item-photographer">David Turnley</p>
    </div>
  </a>
</div>
<div class="swiper-slide"><a href="/collection/photo-contest/1990/david-turnley-gn/1"></a></div>
"""

WPP_ARCHIVE_DETAIL = """
<div style="background: url('/getmedia/aaa/1990-Charlie-Cole-WY?maxsidesize=1920')"></div>
<div class="photo-details">
 <div class="photo-details__fixed-column-content">
  <div class="photo-details__fixed-column-title">
   <h5 class="title">1990 Photo Contest - General News - 2nd prize</h5><h1 class="title">Tank Man</h1>
  </div>
  <div class="photo-details__fixed-column-photographer">
   <h5 class="title">Photographer</h5><h2 class="title">Charlie Cole</h2><p class="photo-details">Newsweek</p>
  </div>
 </div>
 <div class="photo-details__section photo-details__section--general-info">
  <p>05 June, 1989</p>
  <p>Original caption from World Press Photo (1990) A demonstrator confronts a line of tanks.</p>
  <p>The protests had lasted seven weeks.</p>
 </div>
 <div class="photo-details__photographer-bio">
  <p class="photo-details__photographer-name">Charlie Cole</p><p>American photographer (1955 - 2019).</p>
 </div>
 <div class="photo-details__feature"><div class="photo-details__feature-description">Camera</div>
  <div class="photo-details__feature-value">Nikon FM2</div></div>
 <div class="photo-details__feature"><div class="photo-details__feature-description">F-Stop</div>
  <div class="photo-details__feature-value">f/4</div></div>
</div>
"""


def test_wpp_archive_listing_and_detail():
    entries = wpp_parse_archive_listing(
        WPP_ARCHIVE_LISTING, "https://www.worldpressphoto.org/collection/photocontest/1990"
    )
    by = {e["url"].rsplit("/", 2)[-2]: e for e in entries}
    assert len(entries) == 2
    assert by["charlie-cole"]["label"] == "World Press Photo of the Year"
    assert by["charlie-cole"]["photographer"] == "Charlie Cole"
    assert by["david-turnley-gn"] == {
        **by["david-turnley-gn"],
        "label": "Singles - 1st prize",
        "photographer": "David Turnley",
    }

    d = wpp_parse_archive_detail(WPP_ARCHIVE_DETAIL)
    assert d["label"] == "1990 Photo Contest - General News - 2nd prize" and d["title"] == "Tank Man"
    assert d["agency"] == "Newsweek" and d["date_taken"] == "05 June, 1989"
    assert d["caption"] == "A demonstrator confronts a line of tanks."  # the archive's prefix is removed
    assert d["story"] == "The protests had lasted seven weeks."
    assert d["bio"] == "American photographer (1955 - 2019)."
    assert d["technical"] == {"Camera": "Nikon FM2", "Aperture": "f/4"}
    assert d["image"] == "https://www.worldpressphoto.org/getmedia/aaa/1990-Charlie-Cole-WY"
    placeholder = WPP_ARCHIVE_DETAIL.replace("1990-Charlie-Cole-WY", "WPP-Archive_Limited-access.png")
    assert "image" not in wpp_parse_archive_detail(placeholder)
    assert wpp_parse_archive_detail("<html></html>") == {}


def test_wpp_labels_of_both_eras():
    old = _wpp_label("1990 Photo Contest - General News - 2nd prize")
    assert (old["category"], old["prize"], old["region"]) == ("General News", "2nd prize", None)
    top = _wpp_label("1955 Photo Contest - World Press Photo of the Year")
    assert top["category"] == "World Press Photo of the Year" and top["prize"] is None
    new = _wpp_label("2025 Photo Contest - Europe - Singles")
    assert (new["region"], new["category"], new["prize"]) == ("Europe", "Singles", None)


def test_wpp_web_reads_archive_years(monkeypatch):
    pages = {
        "https://www.worldpressphoto.org/collection/photocontest/1990": WPP_ARCHIVE_LISTING,
        "https://www.worldpressphoto.org/collection/photo-contest/1990/charlie-cole/1": WPP_ARCHIVE_DETAIL,
        "https://www.worldpressphoto.org/collection/photo-contest/1990/david-turnley-gn/1": "<html></html>",
    }

    def transport(url, headers, timeout):
        if url.endswith("robots.txt"):
            return ia.http.Response(url, 200, b"User-agent: *\nAllow: /\n")
        if url in pages:
            return ia.http.Response(url, 200, pages[url].encode())
        return ia.http.Response(url, 404, b"")

    monkeypatch.setattr(ia.http, "_last_request", {}, raising=False)
    with ia.http.use_transport(transport):
        t = ia.web("world_press_photo", years=[1990], contact="test", legal_basis="research", delay=0)
    assert len(t) == 2
    cole = t[t["photographer"] == "Charlie Cole"].iloc[0]
    assert cole["award"] == "1990 Photo Contest - General News - 2nd prize" and cole["agency"] == "Newsweek"
    turnley = t[t["photographer"] == "David Turnley"].iloc[0]
    assert (
        turnley["award"] == "1990 Photo Contest - Singles - 1st prize"
    )  # label from the listing, year added
    w = ia.winners_from_table(t)
    assert set(w["prize"]) == {"2nd prize", "1st prize"} and w["outlet_type"].tolist().count("magazine") == 1


WIKI = """
<table class="wikitable"><tr><th>Year</th><th>Image</th><th>Name(s)</th><th>Publication</th><th>Rationale</th></tr>
<tr><th>1943</th><td></td><td>Frank Noel</td><td>Associated Press</td><td>"for his photo entitled, 'Water!'"[1]</td></tr>
<tr><th rowspan="2">1944</th><td></td><td>Earle Bunker</td><td>Omaha World-Herald</td><td>"for 'Homecoming.'"</td></tr>
<tr><td></td><td>Frank Filan</td><td>AP</td><td>"for 'Tarawa Island.'"</td></tr>
<tr><th>2002</th><td></td><td>Staff</td><td>The New York Times</td><td>"for its coverage"</td></tr>
</table>
<ul><li>1968 : Rocco Morabito , Jacksonville Journal , for his photograph, " The Kiss of Life ".</li></ul>
"""


def wiki_transport(url, headers, timeout):
    body = json.dumps({"parse": {"text": WIKI}}).encode()
    return ia.http.Response(url, 200, body)


def test_pulitzer_from_wikipedia():
    with ia.http.use_transport(wiki_transport):
        w = ia.winners("pulitzer_photography")
        spot = ia.winners("pulitzer_breaking_news_photography", years=[1968])
    assert w["year"].tolist() == [1943, 1944, 1944, 2002]
    assert w["photographer"].tolist()[:3] == [
        "Frank Noel",
        "Earle Bunker",
        "Frank Filan",
    ]  # row span filled in
    assert w["outlet"].tolist()[2] == "Associated Press"  # "AP" normalised
    assert w["title"].tolist()[:2] == ["Water!", "Homecoming"]
    assert w["staff"].tolist() == [False, False, False, True] and pd.isna(w["photographer"].iloc[3])
    assert w["citation"].iloc[0] == "for his photo entitled, 'Water!'"  # footnote removed
    assert len(spot) == 1 and spot.iloc[0]["outlet"] == "Jacksonville Journal"
    assert spot.iloc[0]["title"] == "The Kiss of Life" and spot.iloc[0]["category"] == "Spot News Photography"


POY_NEW = """
<h2 id="news">NEWS DIVISION</h2>
<table><tr><td colspan="2"><strong><a href="4.html">SPOT NEWS</a></strong></td></tr>
<tr><td class="place01">First Place</td><td>Gabrielle Lurie, San Francisco Chronicle, “Overdose”</td></tr>
<tr><td class="place01">Finalist</td><td>Luis Acosta, Agence France-Presse</td></tr>
<tr><td class="place01">Award of Excellence</td><td>Brent Stirton, Independent, Untitled</td></tr></table>
"""
POY_OLD = """
<table><tr><td colspan="2"><strong>Science and Natural History — Singles</strong></td></tr>
<tr><td id="place01">First Place</td><td><a href="/77/01/">Alain Schroeder</a> / Freelance</td></tr></table>
"""


def test_pictures_of_the_year_both_layouts():
    new = contests.poy_parse_winners(POY_NEW, 2023, "u")
    assert [r["prize"] for r in new] == ["First Place", "Finalist", "Award of Excellence"]
    assert new[0] | {} == {**new[0], "photographer": "Gabrielle Lurie", "outlet": "San Francisco Chronicle"}
    assert new[0]["title"] == "Overdose" and new[0]["category"] == "News Division - Spot News"
    assert new[2]["outlet"] == "Independent" and new[2]["title"] == "Untitled"
    old = contests.poy_parse_winners(POY_OLD, 2020, "u")
    assert old[0]["photographer"] == "Alain Schroeder" and old[0]["outlet"] == "Freelance"
    assert old[0]["url"] == "https://poy.org/77/01/"


def test_outlets_and_summary():
    assert (
        ia.normalise_outlet("AP") == "Associated Press"
        and ia.normalise_outlet(" AFP ") == "Agence France-Presse"
    )
    assert ia.outlet_type("Getty Images") == "agency" and ia.outlet_type("MTI") == "agency"
    assert ia.outlet_type("The Denver Post") == "newspaper" and ia.outlet_type("Newsweek") == "magazine"
    assert ia.outlet_type("Freelance") == "independent" and ia.outlet_type(None) is None
    awards = contests._frame(
        [
            {"contest": "C", "year": 2001, "photographer": "A", "outlet": "AP"},
            {"contest": "C", "year": 2002, "photographer": "A", "outlet": "AP"},
            {"contest": "C", "year": 2011, "photographer": "B", "outlet": "The Denver Post"},
            {"contest": "C", "year": 2012, "photographer": "Staff", "outlet": "The Denver Post"},
        ]
    )
    s = ia.contest_summary(awards).iloc[0]
    assert s["awards"] == 4 and s["outlets"] == 2 and s["hhi_outlets"] == 5000.0
    assert (
        s["agency_share"] == 0.5
        and s["staff_share"] == 0.25
        and s["repeat_share"] == pytest.approx(2 / 3, abs=0.001)
    )
    by = ia.contest_summary(awards, by="decade")
    assert by["decade"].tolist() == [2000, 2010] and by["agency_share"].tolist() == [1.0, 0.0]
    with pytest.raises(ValueError, match="Unknown contest"):
        ia.winners("oscars")
    with pytest.raises(ValueError, match="contact"):
        ia.winners("world_press_photo")


def test_getty_images_api(monkeypatch):
    asked = []

    def transport(url, headers, timeout):
        asked.append((url, dict(headers)))
        body = {
            "result_count": 1,
            "images": [
                {
                    "id": "123",
                    "title": "Flood",
                    "caption": "Residents wade through water.",
                    "artist": "Spencer Platt",
                    "collection_name": "Getty Images News",
                    "date_created": "2022-03-01T10:00:00",
                    "editorial_segments": ["news"],
                    "keywords": [{"text": "flood"}, {"text": "climate"}],
                    "display_sizes": [{"name": "thumb", "uri": "https://media.gettyimages.com/t.jpg"}],
                    "max_dimensions": {"width": 5000, "height": 3000},
                }
            ],
        }
        return ia.http.Response(url, 200, json.dumps(body).encode())

    monkeypatch.delenv("GETTY_IMAGES_API_KEY", raising=False)
    with pytest.raises(ia.ArchiveError, match="API key"):
        ia.search("getty_images", "flood")
    with ia.http.use_transport(transport):
        t = ia.search("getty_images", "flood", key="secret", date_from=2022, delay=0)
    assert asked[0][1]["Api-Key"] == "secret" and "secret" not in asked[0][0]
    assert "date_from=2022-01-01" in asked[0][0]
    r = t.iloc[0]
    assert (
        r["photographer"] == "Spencer Platt" and r["agency"] == "Getty Images" and r["reuse"] == "restricted"
    )
    assert r["keywords"] == "flood; climate" and r["date_start"] == 2022 and "5000 x 3000" in r["notes"]
    assert pd.isna(r["image_url"]) and r["image_thumbnail"].endswith("t.jpg")


def test_freelancers_staff_and_more_newspapers():
    from image_archives.contests import _split_spot, outlet_type

    assert _split_spot(
        "Photo staff of the Oakland Tribune, California, for photographs of the earthquake"
    ) == (
        "staff",
        "Oakland Tribune",
        "for photographs of the earthquake",
    )
    assert outlet_type("a freelance photographer of Beverly Hills, California") == "independent"
    for paper in ["Hartford Courant", "Mainichi Shimbun", "USA Today", "The Clarion-Ledger", "La República"]:
        assert outlet_type(paper) == "newspaper", paper


def test_credits_naming_several_outlets():
    from image_archives.contests import normalise_outlet, outlet_type

    assert normalise_outlet("Panos Pictures, for NPR") == "Panos Pictures"
    assert normalise_outlet("for The New York Times") == "The New York Times"
    assert normalise_outlet("Pulitzer Center, New Zealand Geographic") == "New Zealand Geographic"
    assert normalise_outlet("Center for Contemporary Documentation, TIME") == "TIME"
    assert normalise_outlet("Ettela'at, United Press International") == "United Press International"
    assert normalise_outlet("Register, Santa Ana, California") == "Register"
    assert outlet_type("TASS Agency") == "agency" and outlet_type("Fondation Carmignac") == "other"
