"""Keep PySide worker wrappers alive until Qt destroys their native objects."""

from __future__ import annotations

from threading import Lock

from PySide6.QtCore import QObject

_worker_lock = Lock()
_worker_references: dict[int, QObject] = {}


def retain_worker_until_destroyed(worker: QObject) -> None:
    """Retain a worker's Python wrapper until its C++ ``destroyed`` signal."""
    worker_id = id(worker)
    with _worker_lock:
        _worker_references[worker_id] = worker

    def release_reference(*_args: object) -> None:
        with _worker_lock:
            _worker_references.pop(worker_id, None)

    worker.destroyed.connect(release_reference)
