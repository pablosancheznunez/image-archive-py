import pytest
from conftest import load_text

import image_archives as ia

ENDPOINT = "https://repo.example.org/oai"


def test_parse_oai_page():
    page = ia.parse_oai(load_text("oai_listrecords.xml"))
    assert page.token == "token-page-2" and page.error is None
    assert page.records["oai_id"].tolist() == ["oai:example.org:1", "oai:example.org:2"]
    assert page.records.loc[0, "type"] == "Fotografía"


def test_parse_oai_reports_errors_and_handles_empty():
    xml = (
        '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><error code="badArgument">Bad</error>'
        "</OAI-PMH>"
    )
    page = ia.parse_oai(xml)
    assert page.error == "badArgument: Bad" and len(page.records) == 0


def test_harvest_follows_tokens_and_keeps_images():
    responses = {
        f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc&set=photos": load_text("oai_listrecords.xml"),
        f"{ENDPOINT}?verb=ListRecords&resumptionToken=token-page-2": load_text("oai_page2.xml"),
    }
    with ia.http.use_transport(responses):
        t = ia.harvest(ENDPOINT, set="photos", delay=0)
        everything = ia.harvest(ENDPOINT, set="photos", types=None, delay=0)
    assert "A book (synthetic)" not in t["title"].tolist()
    assert len(everything) > len(t) >= 1
    r = t.iloc[0]
    assert r["source"] == "oai" and r["access_mode"] == "oai"
    assert r["photo_id"].startswith("oai:")
    assert r["date_start"] == 1925 or r["date_text"]


def test_harvest_respects_max_records():
    responses = {f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc": load_text("oai_listrecords.xml")}
    with ia.http.use_transport(responses):
        t = ia.harvest(ENDPOINT, types=None, max_records=1, delay=0)
    assert len(t) == 1


def test_harvest_no_records_and_errors():
    none = (
        '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><error code="noRecordsMatch">-</error>'
        "</OAI-PMH>"
    )
    bad = (
        '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><error code="badArgument">Bad</error>'
        "</OAI-PMH>"
    )
    with ia.http.use_transport({f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc&from=2030-01-01": none}):
        assert len(ia.harvest(ENDPOINT, from_="2030-01-01", delay=0)) == 0
    with ia.http.use_transport({ENDPOINT: bad}), pytest.raises(ia.ArchiveError, match="badArgument"):
        ia.harvest(ENDPOINT, delay=0)


def test_harvest_stops_on_repeated_token():
    loop = load_text("oai_listrecords.xml")
    responses = {
        f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc": loop,
        f"{ENDPOINT}?verb=ListRecords&resumptionToken=token-page-2": loop,
    }
    with ia.http.use_transport(responses), pytest.warns(UserWarning, match="token"):
        t = ia.harvest(ENDPOINT, types=None, delay=0)
    assert len(t) == 2


def test_harvest_stops_after_max_pages():
    responses = {
        f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc": load_text("oai_listrecords.xml"),
        f"{ENDPOINT}?verb=ListRecords&resumptionToken=token-page-2": load_text("oai_page2.xml"),
    }
    with ia.http.use_transport(responses), pytest.warns(UserWarning, match="Stopped after 1 pages"):
        t = ia.harvest(ENDPOINT, types="no-such-type", max_pages=1, delay=0)
    assert len(t) == 0


def test_harvest_resumes_from_a_checkpoint(tmp_path):
    first = f"{ENDPOINT}?verb=ListRecords&metadataPrefix=oai_dc&set=photos"
    second = f"{ENDPOINT}?verb=ListRecords&resumptionToken=token-page-2"
    checkpoint = tmp_path / "harvest.json"
    with ia.http.use_transport({first: load_text("oai_listrecords.xml")}), pytest.warns(UserWarning):
        partial = ia.harvest(ENDPOINT, set="photos", types=None, delay=0, max_pages=1, checkpoint=checkpoint)
    assert checkpoint.exists() and not list(tmp_path.glob("*.tmp"))
    asked = []

    def rest(url, headers, timeout):
        asked.append(url)
        return ia.http.Response(url, 200, load_text("oai_page2.xml").encode())

    with ia.http.use_transport(rest):
        full = ia.harvest(ENDPOINT, set="photos", types=None, delay=0, checkpoint=checkpoint)
        again = ia.harvest(ENDPOINT, set="photos", types=None, delay=0, checkpoint=checkpoint)
    assert asked == [second]  # the first page was not requested again, and a finished harvest asks nothing
    assert len(full) > len(partial) and full["photo_id"].tolist() == again["photo_id"].tolist()
    with pytest.raises(ValueError, match="another harvest"):
        ia.harvest(ENDPOINT, set="other", checkpoint=checkpoint)


def test_html_instead_of_oai_is_a_clear_error():
    page = "<!DOCTYPE html><html><body><p>Maintenance<br></body></html>"
    with ia.http.use_transport({ENDPOINT: page}), pytest.raises(ia.ArchiveError, match="web page"):
        ia.harvest(ENDPOINT, delay=0)
