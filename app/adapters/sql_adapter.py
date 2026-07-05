"""SQL DDL parser: CREATE TABLE statements -> one SourceDocument per table."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from uuid import uuid4

from app.pipeline.types import SourceDocument

_EXTENSIONS = (".sql", ".ddl")

# CREATE TABLE [IF NOT EXISTS] <name> ( <body> ) ;  — body captured non-greedily.
_CREATE_TABLE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?"
    r"[`\"\[]?(?P<name>[\w.]+)[`\"\]]?\s*\((?P<body>.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)


class SqlAdapter:
    source_type = "sql"

    def matches(self, filename: str) -> bool:
        return filename.lower().endswith(_EXTENSIONS)

    async def parse(self, path: Path) -> list[SourceDocument]:
        raw = await asyncio.to_thread(
            path.read_text, encoding="utf-8", errors="replace"
        )
        docs = [
            _table_doc(match.group("name"), match.group("body"), path.name)
            for match in _CREATE_TABLE.finditer(raw)
        ]
        if docs:
            return docs
        # No tables detected — keep the raw DDL as a single document.
        return [
            SourceDocument(
                id=str(uuid4()),
                source_type=self.source_type,
                filename=path.name,
                raw_content=raw,
                metadata={"chars": len(raw)},
            )
        ]


def _table_doc(name: str, body: str, filename: str) -> SourceDocument:
    columns = _column_names(body)
    lines = [f"# Table: {name}", "", "## Columns", ""]
    lines.extend(f"- `{col}`" for col in columns)
    lines.extend(["", "## DDL", "", "```sql", f"CREATE TABLE {name} ({body});", "```"])
    return SourceDocument(
        id=str(uuid4()),
        source_type="database",
        filename=filename,
        raw_content="\n".join(lines),
        metadata={"table": name, "columns": columns},
    )


def _column_names(body: str) -> list[str]:
    """Best-effort column-name extraction from a CREATE TABLE body."""

    columns: list[str] = []
    depth = 0
    current = ""
    for char in body:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            columns.append(current)
            current = ""
        else:
            current += char
    columns.append(current)

    names: list[str] = []
    skip = ("primary", "foreign", "unique", "constraint", "key", "check", "index")
    for col in columns:
        token = col.strip().split()
        if not token:
            continue
        first = token[0].strip('`"[]')
        if first.lower() in skip:
            continue
        names.append(first)
    return names


__all__ = ["SqlAdapter"]
