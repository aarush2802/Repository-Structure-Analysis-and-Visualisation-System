"""
cache.py
--------
A tiny on-disk cache for AI-generated file summaries.

Design goal (per the project spec): "use a local cache for AI summaries
so that a file is only re-analyzed if its contents change." We key the
cache by a hash of the file's *content*, not its path — so if you edit a
file, the cache key changes automatically and a fresh summary gets
generated, while an unchanged file (even if you restart the server) keeps
hitting the cache and never re-spends API tokens.

Storage is a single JSON file on disk. That's intentionally simple for a
project like this — no database needed for a cache that just maps
hash -> summary text.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Optional

CACHE_FILE = Path(__file__).parent / ".summary_cache.json"

_lock = threading.Lock()


def hash_content(content: str) -> str:
    """Stable content hash used as the cache key."""
    return hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()


def _load_cache() -> dict:
    if not CACHE_FILE.exists():
        return {}
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # Corrupt or unreadable cache file shouldn't crash the app — just
        # start fresh. Better to re-spend a few API calls than to 500.
        return {}


def _save_cache(cache: dict) -> None:
    try:
        CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except OSError:
        pass  # caching is a nice-to-have; a failed write shouldn't break a request


def get_cached_summary(content_hash: str) -> Optional[str]:
    with _lock:
        cache = _load_cache()
        entry = cache.get(content_hash)
        return entry["summary"] if entry else None


def store_summary(content_hash: str, file_path: str, summary: str) -> None:
    with _lock:
        cache = _load_cache()
        cache[content_hash] = {"path": file_path, "summary": summary}
        _save_cache(cache)
