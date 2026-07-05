"""Offline unit tests for the source adapters (no LLM, no network)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from app.adapters.markdown_adapter import MarkdownAdapter
from app.adapters.sql_adapter import SqlAdapter
from app.adapters.swagger_adapter import SwaggerAdapter
from app.adapters.zip_adapter import is_zip, safe_extract


@pytest.mark.asyncio
async def test_markdown_adapter_passthrough(tmp_path: Path) -> None:
    path = tmp_path / "note.md"
    path.write_text("# Title\n\nBody", encoding="utf-8")

    docs = await MarkdownAdapter().parse(path)

    assert len(docs) == 1
    assert docs[0].source_type == "markdown"
    assert "# Title" in docs[0].raw_content


@pytest.mark.asyncio
async def test_sql_adapter_extracts_table(tmp_path: Path) -> None:
    path = tmp_path / "schema.sql"
    path.write_text(
        "CREATE TABLE orders (id TEXT PRIMARY KEY, total REAL, PRIMARY KEY (id));",
        encoding="utf-8",
    )

    docs = await SqlAdapter().parse(path)

    assert len(docs) == 1
    assert docs[0].source_type == "database"
    assert docs[0].metadata["table"] == "orders"
    # Constraint clauses are not treated as columns.
    assert docs[0].metadata["columns"] == ["id", "total"]


@pytest.mark.asyncio
async def test_swagger_adapter_splits_paths_and_schemas(tmp_path: Path) -> None:
    path = tmp_path / "api.json"
    path.write_text(
        '{"openapi":"3.0.0","info":{"title":"Orders"},'
        '"paths":{"/orders":{"get":{"summary":"List"}}},'
        '"components":{"schemas":{"Order":{"type":"object",'
        '"properties":{"id":{"type":"string"}}}}}}',
        encoding="utf-8",
    )

    docs = await SwaggerAdapter().parse(path)
    types = {d.source_type for d in docs}

    assert "api" in types
    assert "schema" in types


@pytest.mark.asyncio
async def test_swagger_adapter_non_spec_passthrough(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"just": "config"}', encoding="utf-8")

    docs = await SwaggerAdapter().parse(path)

    assert len(docs) == 1
    assert docs[0].source_type == "json"


def test_zip_safe_extract_skips_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("inner/notes.md", "# Inner")
        zf.writestr("../evil.md", "malicious")

    dest = tmp_path / "out"
    dest.mkdir()
    extracted = safe_extract(archive, dest)

    assert is_zip("bundle.zip")
    names = [p.name for p in extracted]
    assert "notes.md" in names
    assert "evil.md" not in names  # zip-slip member skipped
