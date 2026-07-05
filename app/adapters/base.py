"""Source-adapter protocol.

Each adapter converts one family of input files into a list of
``SourceDocument`` objects. Adapters are pure parsers — no DB, no HTTP,
no LLM calls (SoC). Stage 1 selects an adapter per file via ``matches``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from app.pipeline.types import SourceDocument


@runtime_checkable
class Adapter(Protocol):
    """Convert a supported file into normalised ``SourceDocument`` list."""

    source_type: str

    def matches(self, filename: str) -> bool:
        """Return True if this adapter can handle ``filename``."""

    async def parse(self, path: Path) -> list[SourceDocument]:
        """Parse ``path`` into one or more ``SourceDocument`` objects."""


__all__ = ["Adapter"]
