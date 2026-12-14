"""Read local exports first, then the optional public data CDN."""

import json
import os
from pathlib import Path, PureWindowsPath
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

DEFAULT_DATA_ROOT = Path(__file__).resolve().parent / "data"
_MAX_ENTRIES = 256
_cache = {}
_lock = Lock()


def clear_cache():
    with _lock:
        _cache.clear()


def _remote_json(url):
    try:
        ttl = int(os.environ.get("ARTHA_DATA_CACHE_TTL", "300"))
    except ValueError:
        ttl = 300
    with _lock:
        entry = _cache.get(url)
        if entry and monotonic() - entry[0] < ttl:
            return entry[1]

    with urlopen(url, timeout=5) as response:
        value = json.load(response)
    if ttl > 0:
        with _lock:
            _cache.pop(url, None)
            if len(_cache) >= _MAX_ENTRIES:
                del _cache[next(iter(_cache))]
            _cache[url] = monotonic(), value
    return value


def load_json(rel_path, default=None, *, data_root=None, raise_on_missing=False):
    rel = PureWindowsPath(rel_path)
    if not rel.parts or rel.anchor or ".." in rel.parts or ":" in str(rel):
        raise ValueError("Expected a relative data path")
    root = Path(data_root or DEFAULT_DATA_ROOT).resolve()
    path = root.joinpath(*rel.parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path escapes the data directory")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass

    base = os.environ.get("ARTHA_DATA_CDN_URL", "").strip().rstrip("/")
    if base:
        try:
            return _remote_json(f"{base}/{quote(rel.as_posix())}")
        except HTTPError as exc:
            if exc.code != 404:
                raise
    if raise_on_missing:
        raise FileNotFoundError(path)
    return default
