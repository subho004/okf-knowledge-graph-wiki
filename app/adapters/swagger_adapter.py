"""Swagger / OpenAPI JSON+YAML deterministic parser.

An OpenAPI spec becomes one ``SourceDocument`` per path and one per schema
component, each rendered as Markdown. Non-spec JSON/YAML falls back to a
single pass-through document so no upload is silently dropped. No LLM.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from app.core.logging import get_logger
from app.pipeline.types import SourceDocument

logger = get_logger(__name__)

_EXTENSIONS = (".json", ".yaml", ".yml")
_HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


class SwaggerAdapter:
    source_type = "swagger"

    def matches(self, filename: str) -> bool:
        return filename.lower().endswith(_EXTENSIONS)

    async def parse(self, path: Path) -> list[SourceDocument]:
        raw = await asyncio.to_thread(
            path.read_text, encoding="utf-8", errors="replace"
        )
        data = _load(raw, path.suffix.lower())
        if isinstance(data, dict) and _is_openapi(data):
            docs = _spec_to_docs(data, path.name)
            if docs:
                return docs
        # Not an OpenAPI spec — keep the content as a generic document.
        return [
            SourceDocument(
                id=str(uuid4()),
                source_type=path.suffix.lower().lstrip("."),
                filename=path.name,
                raw_content=raw,
                metadata={"chars": len(raw)},
            )
        ]


def _load(raw: str, suffix: str) -> Any:
    try:
        if suffix == ".json":
            return json.loads(raw)
        return yaml.safe_load(raw)
    except (json.JSONDecodeError, yaml.YAMLError):
        logger.warning("Failed to parse %s as structured data", suffix)
        return None


def _is_openapi(data: dict[str, Any]) -> bool:
    return "openapi" in data or "swagger" in data or "paths" in data


def _spec_to_docs(spec: dict[str, Any], filename: str) -> list[SourceDocument]:
    docs: list[SourceDocument] = []
    info = spec.get("info", {})
    api_title = info.get("title", filename)

    paths = spec.get("paths", {})
    if isinstance(paths, dict):
        for route, operations in paths.items():
            if isinstance(operations, dict):
                docs.append(_path_doc(api_title, route, operations, filename))

    schemas = spec.get("components", {}).get("schemas", {})
    if isinstance(schemas, dict):
        for name, schema in schemas.items():
            docs.append(_schema_doc(api_title, name, schema, filename))

    return docs


def _path_doc(
    api_title: str, route: str, operations: dict[str, Any], filename: str
) -> SourceDocument:
    lines = [f"# `{route}`", "", f"OpenAPI path from **{api_title}**.", ""]
    for method, op in operations.items():
        if method.lower() not in _HTTP_METHODS or not isinstance(op, dict):
            continue
        summary = op.get("summary") or op.get("description") or ""
        lines.append(f"## {method.upper()} {route}")
        if summary:
            lines.append(f"\n{summary}\n")
        params = op.get("parameters", [])
        if isinstance(params, list) and params:
            lines.append("Parameters:")
            for param in params:
                if isinstance(param, dict):
                    lines.append(
                        f"- `{param.get('name', '?')}` "
                        f"({param.get('in', '?')})"
                    )
            lines.append("")
    return SourceDocument(
        id=str(uuid4()),
        source_type="api",
        filename=filename,
        raw_content="\n".join(lines),
        metadata={"route": route, "api": api_title},
    )


def _schema_doc(
    api_title: str, name: str, schema: dict[str, Any], filename: str
) -> SourceDocument:
    lines = [f"# Schema: {name}", "", f"Component schema from **{api_title}**.", ""]
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if isinstance(properties, dict) and properties:
        lines.append("| Field | Type |")
        lines.append("|-------|------|")
        for field_name, field_schema in properties.items():
            field_type = "object"
            if isinstance(field_schema, dict):
                field_type = field_schema.get("type", "object")
            lines.append(f"| `{field_name}` | {field_type} |")
    return SourceDocument(
        id=str(uuid4()),
        source_type="schema",
        filename=filename,
        raw_content="\n".join(lines),
        metadata={"schema": name, "api": api_title},
    )


__all__ = ["SwaggerAdapter"]
