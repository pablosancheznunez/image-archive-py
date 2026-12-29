import pytest

import image_archive as ia
from image_archive import http
from image_archive.http import Response


def test_user_agent_names_package_and_contact():
    http.configure(contact="me@example.org")
    try:
        ua = http.user_agent()
        assert ua.startswith(f"image-archive/{ia.__version__}") and "me@example.org" in ua
        assert "other" in http.user_agent("other")
    finally:
        http.configure(contact="")
    assert ";" not in http.user_agent()


def test_mapping_transport_json_text_bytes_prefix_and_404():
    responses = {
        "https://a.org/x.json": {"a": 1},
        "https://a.org/t": "texto",
        "https://a.org/b": b"\x00\x01",
        "https://a.org/prefix/": "by prefix",
        "https://a.org/r": Response("https://a.org/r", 500),
    }
    with http.use_transport(responses):
        assert http.get_json("https://a.org/x.json") == {"a": 1}
        assert http.get_text("https://a.org/t") == "texto"
        assert http.get_bytes("https://a.org/b") == b"\x00\x01"
        assert http.get_text("https://a.org/prefix/deep?q=1") == "by prefix"
        assert http.get("https://a.org/missing").status == 404
        with pytest.raises(http.ArchiveError, match="HTTP 500"):
            http.get_text("https://a.org/r")


def test_errors_hide_api_keys():
    with http.use_transport({}), pytest.raises(http.ArchiveError) as e:
        http.get_json("https://api.example.org/search?wskey=SECRET&q=1")
    assert "SECRET" not in str(e.value) and "wskey=***" in str(e.value)


def test_invalid_json_raises():
    with http.use_transport({"https://a.org/": "not json"}), pytest.raises(http.ArchiveError, match="JSON"):
        http.get_json("https://a.org/")


def test_headers_sent_and_aic_identification():
    seen = {}

    def transport(url, headers, timeout):
        seen[url] = dict(headers)
        return Response(url, 200, b"{}")

    with http.use_transport(transport):
        http.get("https://api.artic.edu/api/v1/x", headers={"X-Test": "1"})
        http.get("https://example.org/")
    assert seen["https://api.artic.edu/api/v1/x"]["AIC-User-Agent"].startswith("image-archive/")
    assert seen["https://api.artic.edu/api/v1/x"]["X-Test"] == "1"
    assert "AIC-User-Agent" not in seen["https://example.org/"]


def test_disk_cache(tmp_path):
    http.configure(cache=tmp_path / "c")
    calls = []

    def transport(url, headers, timeout):
        calls.append(url)
        return Response(url, 200, b"body")

    with http.use_transport(transport):
        assert http.get("https://a.org/1", cache=True).body == b"body"
        second = http.get("https://a.org/1", cache=True)
    assert second.cached and second.body == b"body" and calls == ["https://a.org/1"]
    assert http.cache_dir() == tmp_path / "c"


def test_response_header_is_case_insensitive():
    r = Response("u", 200, b"", {"Retry-After": "5"})
    assert r.header("retry-after") == "5" and r.header("x") is None and r.ok


def test_long_waits_are_reported_at_once(monkeypatch):
    calls, waits = [], []

    def busy(url, headers, timeout):
        calls.append(url)
        return Response(url, 429, b"", {"Retry-After": "7200"})

    monkeypatch.setattr(http, "_requests_transport", busy)
    monkeypatch.setattr(http.time, "sleep", waits.append)
    r = http.get("https://quota.example.org/a", delay=0)
    assert len(calls) == 1 and not any(w > 1 for w in waits)
    assert "2 h 0 min" in r.error


def test_retry_after_parsing():
    assert http._retry_after(Response("u", 429, b"", {"Retry-After": "7"}), 10) == 7
    assert http._retry_after(Response("u", 429, b"", {}), 10) == 10
    assert http._retry_after(Response("u", 429, b"", {"Retry-After": "soon"}), 3) == 3
    assert (
        http._retry_after(Response("u", 429, b"", {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}), 3) == 0
    )


def test_real_transport_retries_once_after_429(monkeypatch):
    calls = []

    def fake(url, headers, timeout):
        calls.append(url)
        return Response(url, 429 if len(calls) == 1 else 200, b"ok", {"Retry-After": "0"})

    monkeypatch.setattr(http, "_requests_transport", fake)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    assert http.get("https://slow.example.org/", delay=0).body == b"ok"
    assert len(calls) == 2


def test_requests_are_spaced_per_host(monkeypatch):
    waits = []
    monkeypatch.setattr(http.time, "sleep", waits.append)
    monkeypatch.setattr(http, "_requests_transport", lambda url, h, t: Response(url, 200, b""))
    http._last_request.clear()
    http.get("https://spaced.example.org/a", delay=2)
    http.get("https://spaced.example.org/b", delay=2)
    http.get("https://other.example.org/", delay=2)
    assert len(waits) == 1 and 0 < waits[0] <= 2


def test_requests_transport_reports_errors(monkeypatch):
    import requests
    from conftest import ORIGINAL_TRANSPORT

    def boom(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "get", boom)
    r = ORIGINAL_TRANSPORT("https://x.org", {}, 1)
    assert r.status is None and "ConnectionError" in r.error


def test_requests_transport_returns_responses(monkeypatch):
    import requests
    from conftest import ORIGINAL_TRANSPORT

    class Fake:
        status_code = 200
        content = b"ok"
        headers = {"Content-Type": "text/plain"}  # noqa: RUF012

    monkeypatch.setattr(requests, "get", lambda *a, **k: Fake())
    r = ORIGINAL_TRANSPORT("https://x.org", {}, 1)
    assert r.ok and r.body == b"ok" and r.header("content-type") == "text/plain"


def test_keys_do_not_reach_error_messages(monkeypatch):
    import requests
    from conftest import ORIGINAL_TRANSPORT

    def fail(url, **kwargs):
        raise requests.ConnectionError(f"Max retries exceeded with url: {url} (Caused by timeout)")

    monkeypatch.setattr(http, "_requests_transport", ORIGINAL_TRANSPORT)
    monkeypatch.setattr(requests, "get", fail)
    with pytest.raises(http.ArchiveError) as e:
        http.get_json("https://keys.example.org/s?q=a&wskey=SECRET")
    assert "SECRET" not in str(e.value) and "Caused by timeout" in str(e.value)
