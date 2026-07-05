"""Stage 1 — Source Adapter.

Normalise heterogeneous uploaded files into a flat list of
``SourceDocument`` objects by dispatching each file to the first matching
adapter. ZIP archives are extracted to a temp dir and their contents are
parsed recursively.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.adapters.base import Adapter
from app.adapters.markdown_adapter import MarkdownAdapter
from app.adapters.markitdown_adapter import MarkItDownAdapter
from app.adapters.sql_adapter import SqlAdapter
from app.adapters.swagger_adapter import SwaggerAdapter
from app.adapters.zip_adapter import is_zip, safe_extract
from app.core.logging import get_logger
from app.pipeline.types import SourceDocument

logger = get_logger(__name__)

# Order matters: more specific adapters (json/yaml, sql) before MarkItDown,
# with the plain-text pass-through last.
_ADAPTERS: tuple[Adapter, ...] = (
    SwaggerAdapter(),
    SqlAdapter(),
    MarkItDownAdapter(),
    MarkdownAdapter(),
)


async def _parse_file(path: Path) -> list[SourceDocument]:
    for adapter in _ADAPTERS:
        if adapter.matches(path.name):
            try:
                return await adapter.parse(path)
            except Exception:
                logger.exception("Adapter %s failed on %s", adapter.source_type, path.name)
                return []
    logger.warning("No adapter for %s — skipped", path.name)
    return []


async def run(project_id: str, upload_paths: list[Path]) -> list[SourceDocument]:
    """Return all SourceDocuments parsed from the uploaded files."""

    documents: list[SourceDocument] = []
    for path in upload_paths:
        if is_zip(path.name):
            with tempfile.TemporaryDirectory(prefix="okf_zip_") as tmp:
                for inner in safe_extract(path, Path(tmp)):
                    documents.extend(await _parse_file(inner))
        else:
            documents.extend(await _parse_file(path))
    logger.info(
        "Stage 1 produced %d documents for project %s", len(documents), project_id
    )
    return documents


__all__ = ["run"]
