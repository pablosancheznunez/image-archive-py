"""Polite network access.

Every request identifies the package and, when given, the researcher's
contact; requests to the same host are spaced; ``429`` and ``503`` responses
are retried once after the delay the server asks for; responses can be kept
in memory, or in a folder if one is set. Tests and offline work replace the transport with
:func:`use_transport`.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ._version import __version__

__all__ = ["Response", "cache_dir", "configure", "get", "get_json", "get_text", "use_transport", "user_agent"]


@dataclass
class Response:
    """A response from an archive."""

    url: str
    status: int | None
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)
    error: str | None = None
    cached: bool = False

    @property
    def ok(self) -> bool:
        """Whether the request succeeded (status 200)."""
        return self.status == 200

    def header(self, name: str) -> str | None:
        """Return a header, ignoring case."""
        low = name.lower()
        for k, v in self.headers.items():
            if k.lower() == low:
                return v
        return None


Transport = Callable[[str, Mapping[str, str], float], Response]


@dataclass
class _Settings:
    contact: str | None = None
    cache: Path | None = None
    timeout: float = 30.0
    transport: Transport | None = None
    workers: int = 4
    progress: bool = True
    model: str | None = None


_settings = _Settings(
    contact=os.environ.get("IMAGE_ARCHIVE_CONTACT") or os.environ.get("ARCHIVE_IMAGE_CONTACT") or None,
    model=os.environ.get("IMAGE_ARCHIVE_MODEL") or None,
)
_last_request: dict[str, float] = {}
_lock = threading.Lock()


def configure(
    *,
    contact: str | None = None,
    cache: str | os.PathLike[str] | None = None,
    timeout: float | None = None,
    workers: int | None = None,
    progress: bool | None = None,
    model: str | None = None,
) -> None:
    """Set how image-archive identifies itself, where it caches responses and which model reads images.

    Parameters
    ----------
    contact
        An e-mail address or URL where archives can reach the researcher. It is
        added to the user agent of every request; some archives and the
        responsible harvesting of web pages require it. The environment
        variable ``IMAGE_ARCHIVE_CONTACT`` (or the older
        ``ARCHIVE_IMAGE_CONTACT``) is used when this is not set.
    cache
        Folder where pages, records and large files already read are kept for
        later sessions. By default nothing stays on disk: pages are kept in
        memory (up to 64 MB) and large files in a temporary folder, and both
        go when Python closes.
    timeout
        Seconds to wait for each response.
    workers
        Images read, analysed or downloaded at the same time (4 by default;
        1 for one at a time). Requests to the same archive are still spaced
        by its delay, so more workers speed up collections drawn from several
        archives and the analysis itself, not the pressure on any one server.
    progress
        Show progress bars for long tasks (needs the ``tqdm`` package).
    model
        The vision-language model used by :func:`describe` and
        :func:`code_model` when they are not given ``ask`` or ``model``: a
        Claude model (``"claude-opus-5-5"``), or a provider and model,
        ``"openai:gpt-5"`` or ``"ollama:qwen2.5vl:7b"``. The environment
        variable ``IMAGE_ARCHIVE_MODEL`` is used when this is not set, so a
        study can move to a newer or a local model without changing its code.

    """
    if contact is not None:
        _settings.contact = contact or None
    if cache is not None:
        _settings.cache = Path(cache).expanduser()
    if timeout is not None:
        _settings.timeout = float(timeout)
    if workers is not None:
        if workers < 1:
            raise ValueError("workers must be 1 or more.")
        _settings.workers = int(workers)
    if progress is not None:
        _settings.progress = bool(progress)
    if model is not None:
        _settings.model = model or None


def user_agent(contact: str | None = None) -> str:
    """Return the user agent sent with every request."""
    who = contact if contact is not None else _settings.contact
    base = f"image-archive/{__version__} (https://github.com/pablosancheznunez/image-archive-py"
    return base + (f"; {who})" if who else ")")


_session: list[tempfile.TemporaryDirectory[str]] = []


def session_folder() -> Path:
    """Return a temporary folder of this session, deleted when Python closes."""
    with _lock:
        if not _session:
            _session.append(tempfile.TemporaryDirectory(prefix="image-archive-", ignore_cleanup_errors=True))
        return Path(_session[0].name)


def persistent_cache() -> Path:
    """Return the folder for large files (bulk downloads, models).

    It is the folder given to :func:`configure`, else the environment
    variable ``IMAGE_ARCHIVE_CACHE`` (or the older ``ARCHIVE_IMAGE_CACHE``),
    else a temporary folder that is deleted when Python closes.
    """
    if _settings.cache is not None:
        return Path(_settings.cache).expanduser()
    env = os.environ.get("IMAGE_ARCHIVE_CACHE") or os.environ.get("ARCHIVE_IMAGE_CACHE")
    if env:
        return Path(env).expanduser()
    return session_folder()


def cache_dir() -> Path | None:
    """Return the folder given to :func:`configure` for cached responses, or ``None``: kept in memory."""
    if _settings.cache is not None:
        _settings.cache.mkdir(parents=True, exist_ok=True)
    return _settings.cache


@contextlib.contextmanager
def use_transport(transport: Transport | Mapping[str, Any]) -> Iterator[None]:
    """Replace network access inside a ``with`` block.

    ``transport`` is either a function ``(url, headers, timeout) -> Response``
    or a mapping from URLs (or URL prefixes) to bodies (``bytes``, ``str``,
    or objects serialised as JSON); unknown URLs give a 404. Useful for tests,
    for teaching and to replay recorded responses.

    Examples
    --------
    >>> import image_archive as ia
    >>> from image_archive.http import use_transport, get_json
    >>> with use_transport({"https://example.org/a.json": {"ok": True}}):
    ...     get_json("https://example.org/a.json")
    {'ok': True}

    """
    if isinstance(transport, Mapping):
        transport = _mapping_transport(transport)
    previous = _settings.transport
    _settings.transport = transport
    try:
        yield
    finally:
        _settings.transport = previous


def _mapping_transport(responses: Mapping[str, Any]) -> Transport:
    def fetch(url: str, headers: Mapping[str, str], timeout: float) -> Response:
        body: Any = responses.get(url)
        if body is None:
            matches = [k for k in responses if url.startswith(k)]
            if matches:
                body = responses[max(matches, key=len)]
        if body is None:
            return Response(url, 404, b"", {}, "Not found")
        if isinstance(body, Response):
            return body
        if isinstance(body, str):
            body = body.encode("utf-8")
        elif not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode("utf-8")
        return Response(url, 200, bytes(body), {})

    return fetch


def _requests_transport(url: str, headers: Mapping[str, str], timeout: float) -> Response:
    import requests

    try:
        r = requests.get(url, headers=dict(headers), timeout=timeout, allow_redirects=True)
    except requests.RequestException as e:
        return Response(url, None, b"", {}, _redact(f"{type(e).__name__}: {e}"))
    return Response(url, r.status_code, r.content, dict(r.headers))


def host_of(url: str) -> str:
    """Return the host of a URL."""
    return urlsplit(url).netloc.lower()


def _wait_for_host(host: str, delay: float) -> None:
    with _lock:
        last = _last_request.get(host)
        now = time.monotonic()
        wait = 0.0 if last is None else delay - (now - last)
        _last_request[host] = now + max(wait, 0.0)
    if wait > 0:
        time.sleep(wait)


#: Longest wait, in seconds, that a source can ask for before the request is given up.
LONGEST_WAIT = 60.0


def _duration(seconds: float) -> str:
    minutes = max(round(seconds / 60), 1)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60} min"


def _retry_after(r: Response, default: float) -> float:
    value = r.header("Retry-After")
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        try:
            from datetime import datetime, timezone

            when = parsedate_to_datetime(value)
            return max((when - datetime.now(timezone.utc)).total_seconds(), 0.0)
        except (TypeError, ValueError):
            return default


_MEMORY_LIMIT = 64 * 1024 * 1024
_memory: OrderedDict[str, bytes] = OrderedDict()


def _cached(url: str) -> bytes | None:
    """Return the stored answer of an address, from the cache folder if there is one or from memory."""
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    folder = cache_dir()
    if folder is not None:
        f = folder / "http" / f"{key}.bin"
        return f.read_bytes() if f.exists() else None
    with _lock:
        if key in _memory:
            _memory.move_to_end(key)
        return _memory.get(key)


def _store(url: str, body: bytes) -> None:
    """Keep an answer; in memory, the ones unused for longest leave when the limit is reached."""
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    folder = cache_dir()
    if folder is not None:
        f = folder / "http" / f"{key}.bin"
        f.parent.mkdir(parents=True, exist_ok=True)
        write_whole(f, body)
        return
    with _lock:
        _memory[key] = body
        _memory.move_to_end(key)
        size = sum(map(len, _memory.values()))
        while size > _MEMORY_LIMIT:
            size -= len(_memory.popitem(last=False)[1])


def get(
    url: str,
    *,
    delay: float = 1.0,
    cache: bool = False,
    headers: Mapping[str, str] | None = None,
    contact: str | None = None,
) -> Response:
    """Fetch a URL politely.

    Parameters
    ----------
    url
        Address to fetch.
    delay
        Minimum seconds between two requests to the same host.
    cache
        Keep the answer and reuse it: in memory, or in the folder given to
        :func:`configure`.
    headers
        Extra headers.
    contact
        Contact added to the user agent, instead of the one set with
        :func:`configure`.

    Returns
    -------
    Response
        Never raises for HTTP or network errors: check ``status`` and
        ``error``.

    """
    if cache:
        body = _cached(url)
        if body is not None:
            return Response(url, 200, body, {}, None, cached=True)
    h = {"User-Agent": user_agent(contact), "Accept-Encoding": "gzip, deflate"}
    # The Art Institute of Chicago asks API and IIIF clients to identify themselves.
    if host_of(url).endswith("artic.edu"):
        h["AIC-User-Agent"] = h["User-Agent"]
    if headers:
        h.update(headers)
    transport = _settings.transport
    if transport is None:
        _wait_for_host(host_of(url), delay)
        res = _requests_transport(url, h, _settings.timeout)
        if res.status in (429, 503):
            wait = _retry_after(res, max(delay * 4, 10.0))
            if wait > LONGEST_WAIT:  # a daily quota is spent: waiting here would look like a hang
                res.error = f"HTTP {res.status} (the source asks to wait {_duration(wait)})"
            else:
                time.sleep(wait)
                res = _requests_transport(url, h, _settings.timeout)
    else:
        res = transport(url, h, _settings.timeout)
    if cache and res.ok:
        _store(url, res.body)
    return res


def write_whole(path: Path, body: bytes) -> None:
    """Write a cached file in one step, so that an interrupted run never leaves half of it."""
    part = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.part")
    part.write_bytes(body)
    try:
        part.replace(path)
    except OSError:  # Windows: another thread is reading the same answer, already stored
        part.unlink(missing_ok=True)


class ArchiveError(RuntimeError):
    """An archive did not return what was asked for."""


def _check(res: Response) -> Response:
    if not res.ok:
        reason = res.error or f"HTTP {res.status}"
        raise ArchiveError(f"{reason} for {_redact(res.url)}")
    return res


def _redact(text: str) -> str:
    """Hide the keys in a URL, or in an error message that quotes one."""
    return re.sub(r"((?:api_?key|wskey|key|token)=)[^&\s]+", r"\1***", text, flags=re.IGNORECASE)


def get_json(url: str, **kwargs: Any) -> Any:
    """Fetch a URL and parse it as JSON; raise :class:`ArchiveError` on failure."""
    res = _check(get(url, **kwargs))
    try:
        return json.loads(res.body.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ArchiveError(f"{_redact(url)} did not return JSON: {e}") from e


def get_object(url: str, **kwargs: Any) -> dict[str, Any]:
    """Fetch a URL whose JSON must be an object; raise :class:`ArchiveError` if it is anything else."""
    data = get_json(url, **kwargs)
    if not isinstance(data, dict):
        raise ArchiveError(f"{_redact(url)} did not return the answer expected.")
    return data


_CHARSET = re.compile(rb"""(?:charset|encoding)\s*=\s*["']?\s*([\w.:-]+)""", re.IGNORECASE)


def decode(res: Response) -> str:
    """Return the text of a page in the encoding it declares, or in UTF-8.

    The encoding is looked for in the headers and at the top of the page (cached
    pages keep no headers); a page that is valid UTF-8 is always read as such.
    """
    try:
        return res.body.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    declared = _CHARSET.search((res.header("Content-Type") or "").encode("ascii", "ignore"))
    declared = declared or _CHARSET.search(res.body[:4096])
    name = declared.group(1).decode("ascii", "ignore").lower() if declared else "utf-8"
    if name in ("iso-8859-1", "latin-1", "latin1", "us-ascii", "ascii"):
        name = "cp1252"  # what browsers read under these names
    try:
        return res.body.decode(name, errors="replace")
    except LookupError:
        return res.body.decode("utf-8", errors="replace")


def get_text(url: str, **kwargs: Any) -> str:
    """Fetch a URL as text; raise :class:`ArchiveError` on failure."""
    return decode(_check(get(url, **kwargs)))


def get_bytes(url: str, **kwargs: Any) -> bytes:
    """Fetch a URL as bytes; raise :class:`ArchiveError` on failure."""
    return _check(get(url, **kwargs)).body
