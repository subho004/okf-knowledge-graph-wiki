"""MarkItDown adapter: PDF/DOCX/PPTX/XLSX/HTML -> Markdown."""

from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from markitdown import MarkItDown

from app.core.logging import get_logger
from app.pipeline.types import SourceDocument

logger = get_logger(__name__)

_EXT_TO_TYPE: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".html": "html",
    ".htm": "html",
}


@lru_cache(maxsize=1)
def _converter() -> MarkItDown:
    return MarkItDown()


class MarkItDownAdapter:
    source_type = "document"

    def matches(self, filename: str) -> bool:
        return filename.lower().endswith(tuple(_EXT_TO_TYPE))

    async def parse(self, path: Path) -> list[SourceDocument]:
        result = await asyncio.to_thread(_converter().convert, str(path))
        text = result.text_content or ""
        source_type = _EXT_TO_TYPE.get(path.suffix.lower(), self.source_type)
        return [
            SourceDocument(
                id=str(uuid4()),
                source_type=source_type,
                filename=path.name,
                raw_content=text,
                metadata={"chars": len(text)},
            )
        ]


__all__ = ["MarkItDownAdapter"]
