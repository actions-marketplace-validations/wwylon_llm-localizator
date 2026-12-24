"""The editor's list of messages, kept equal to the files on disk (code health D1, D9).

A list is built once and patched after every save. Each list remembers the date and size of the files it was read
from, so an edit from outside (a git pull, an editor, a queued job) is noticed on the next request.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..catalog.mutation_lock import project_mutation_lock
from .index import MessageIndex, index_cache_key
from .server_logic import _INDEX_CACHE_CAP, _WRITE_LOCK, AppState, invalidate_caches

__all__ = ["file_stamps", "message_index", "restamp", "web_write"]

Stamps = dict[Path, tuple[int, int] | None]

_BUILD_LOCKS: OrderedDict[tuple, threading.Lock] = OrderedDict()
_BUILD_LOCKS_GUARD = threading.Lock()


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def file_stamps(st: AppState, locales: list[str], namespaces: list[str]) -> Stamps:
    """Date and size of every file a list over *locales* and *namespaces* is read from."""
    paths = {st.catalog.path_for(loc, ns) for loc in (st.cfg.source_locale, *locales) for ns in namespaces}
    for loc in locales:
        if st.store is not None:
            paths.add(st.store.path_for(loc))
        paths.add(st.scores_store().path_for(loc))
    return {path: _stamp(path) for path in paths}


def _scope(st: AppState, key: tuple[tuple[str, ...], str]) -> tuple[list[str], list[str]]:
    locales, namespace = key
    return list(locales or st.cfg.targets[:1]), st.namespaces() if namespace == "__all__" else [namespace]


def _cached(st: AppState, key: tuple[tuple[str, ...], str]) -> MessageIndex | None:
    """The stored list when its files are unchanged. A changed file drops every cached value of the project."""
    with st.cache_lock:
        hit = (st._message_index_cache or {}).get(key)
    if hit is None:
        return None
    if hit.stamps != file_stamps(st, *_scope(st, key)):
        with st.cache_lock:
            # A save may have patched and re-stamped the list while the files were being read.
            if (st._message_index_cache or {}).get(key) is hit and hit.stamps != file_stamps(st, *_scope(st, key)):
                invalidate_caches(st)
                return None
    with st.cache_lock:
        if st._message_index_cache is not None and key in st._message_index_cache:
            st._message_index_cache.move_to_end(key)
    return hit


def message_index(st: AppState, locales: list[str], namespace: str) -> MessageIndex:
    """The list for one scope. It is built outside ``cache_lock``, so a slow build does not stall other readers."""
    from .cache_bounds import LOCK_MAP_CAP, bounded_lock

    key = index_cache_key(locales, namespace)
    hit = _cached(st, key)
    if hit is not None:
        return hit
    with bounded_lock(_BUILD_LOCKS, key, guard=_BUILD_LOCKS_GUARD, cap=LOCK_MAP_CAP):
        hit = _cached(st, key)
        if hit is not None:
            return hit
        with st.cache_lock:
            gen = st._cache_gen
        stamps = file_stamps(st, *_scope(st, key))  # before the read: a change during the build is seen next time
        built = MessageIndex.build(st, locales, namespace)
        built.stamps = stamps
        with st.cache_lock:
            if st._cache_gen == gen:  # a save during the build is not in this list, so it is not kept
                if st._message_index_cache is None:
                    st._message_index_cache = OrderedDict()
                st._message_index_cache[key] = built
                while len(st._message_index_cache) > _INDEX_CACHE_CAP:
                    st._message_index_cache.popitem(last=False)
        return built


def restamp(st: AppState, index: MessageIndex, locale: str, namespace: str) -> None:
    """After our own save: the list was patched, so the files that save wrote count as read."""
    own = file_stamps(st, [locale], [namespace])
    index.stamps.update({path: stamp for path, stamp in own.items() if path in index.stamps})


@contextmanager
def web_write(st: AppState) -> Iterator[None]:
    """Both locks for a save from the page, with outdated lists dropped first.

    Without that check the save would mark the files as read, and an outside edit made just before would stay hidden.
    """
    with _WRITE_LOCK, project_mutation_lock(st.cfg):
        with st.cache_lock:
            for key, index in list((st._message_index_cache or {}).items()):
                if index.stamps != file_stamps(st, *_scope(st, key)):
                    invalidate_caches(st)
                    break
        yield
