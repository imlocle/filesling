"""Keep PySide QObject wrappers alive until Qt destroys their native objects."""

from __future__ import annotations

from threading import Lock

from PySide6.QtCore import QObject

_qobject_lock = Lock()
_qobject_references: dict[int, QObject] = {}


def retain_qobject_until_destroyed(qobject: QObject) -> None:
    """Retain a Python wrapper until its native QObject emits ``destroyed``."""
    qobject_id = id(qobject)
    with _qobject_lock:
        _qobject_references[qobject_id] = qobject

    def release_reference(*_args: object) -> None:
        with _qobject_lock:
            _qobject_references.pop(qobject_id, None)

    qobject.destroyed.connect(release_reference)
