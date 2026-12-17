"""Bounded LRU retrieval cache keyed by firm|client|norm_q|doc_filter|index_rev|retriever_ver."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

from app.core.config import get_settings

settings = get_settings()

_lock = threading.Lock()
_store: OrderedDict[str, Tuple[float, Any]] = OrderedDict()
_hits = 0
_misses = 0


def make_key(
    firm_id: str,
    client_id: str,
    norm_q: str,
    doc_filter: str,
    index_rev: int,
    retriever_ver: str | None = None,
) -> str:
    ver = retriever_ver or settings.RETRIEVER_VERSION
    return f"{firm_id}|{client_id}|{norm_q}|{doc_filter}|{index_rev}|{ver}"


def normalize_query(q: str) -> str:
    return " ".join(q.lower().split())


def get(key: str) -> Optional[Any]:
    global _hits, _misses
    now = time.time()
    with _lock:
        item = _store.get(key)
        if item is None:
            _misses += 1
            return None
        ts, value = item
        if now - ts > settings.RETRIEVAL_CACHE_TTL_SECONDS:
            _store.pop(key, None)
            _misses += 1
            return None
        _store.move_to_end(key)
        _hits += 1
        return value


def set(key: str, value: Any) -> None:
    with _lock:
        if key in _store:
            _store.move_to_end(key)
        _store[key] = (time.time(), value)
        while len(_store) > settings.RETRIEVAL_CACHE_SIZE:
            _store.popitem(last=False)


def invalidate_prefix(prefix: str) -> int:
    with _lock:
        keys = [k for k in _store if k.startswith(prefix)]
        for k in keys:
            _store.pop(k, None)
        return len(keys)


def clear() -> None:
    with _lock:
        _store.clear()


def stats() -> Dict[str, Any]:
    with _lock:
        return {
            "size": len(_store),
            "max_size": settings.RETRIEVAL_CACHE_SIZE,
            "hits": _hits,
            "misses": _misses,
            "hit_rate": (_hits / (_hits + _misses)) if (_hits + _misses) else None,
        }
