"""Plain Markdown / text pass-through adapter."""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

from app.pipeline.types import SourceDocument

_EXTENSIONS = (".md", ".markdown", ".txt", ".rst")


class MarkdownAdapter:
    source_type = "markdown"

    def matches(self, filename: str) -> bool:
        return filename.lower().endswith(_EXTENSIONS)

    async def parse(self, path: Path) -> list[SourceDocument]:
        text = await asyncio.to_thread(
            path.read_text, encoding="utf-8", errors="replace"
        )
        return [
            SourceDocument(
                id=str(uuid4()),
                source_type=self.source_type,
                filename=path.name,
                raw_content=text,
                metadata={"chars": len(text)},
            )
        ]


__all__ = ["MarkdownAdapter"]
