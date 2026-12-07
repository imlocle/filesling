"""Typed file information returned by the qBittorrent Web API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


def _as_integer(value: object) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _as_float(value: object) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


@dataclass(frozen=True)
class TorrentFile:
    """A single file included in a torrent job."""

    index: int
    name: str
    size: int
    progress: float
    priority: int

    @classmethod
    def from_api(cls, data: Mapping[str, object]) -> "TorrentFile":
        """Parse one file record from qBittorrent."""
        name = data.get("name")
        return cls(
            index=_as_integer(data.get("index")),
            name=name if isinstance(name, str) else "Unnamed file",
            size=_as_integer(data.get("size")),
            progress=_as_float(data.get("progress")),
            priority=_as_integer(data.get("priority")),
        )
