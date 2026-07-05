"""Stage 2 — Structure Analyzer.

Heuristic + regex scan of all SourceDocuments to build a ProjectManifest
(languages, frameworks, services, APIs, databases, queues, deployment
files, and an overall project type). Deterministic — no LLM.
"""

from __future__ import annotations

import re

from app.core.logging import get_logger
from app.pipeline.types import ProjectManifest, SourceDocument

logger = get_logger(__name__)

_EXT_LANGUAGE: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".jsx": "JavaScript",
    ".java": "Java",
    ".go": "Go",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".php": "PHP",
    ".cs": "C#",
    ".kt": "Kotlin",
    ".sql": "SQL",
}

_FRAMEWORK_TOKENS: dict[str, str] = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "express": "Express",
    "nestjs": "NestJS",
    "spring": "Spring",
    "rails": "Rails",
    "laravel": "Laravel",
    "react": "React",
    "vue": "Vue",
    "angular": "Angular",
    "next.js": "Next.js",
    "gin": "Gin",
}

_DATABASE_TOKENS: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "redis": "Redis",
    "sqlite": "SQLite",
    "cassandra": "Cassandra",
    "dynamodb": "DynamoDB",
    "elasticsearch": "Elasticsearch",
}

_QUEUE_TOKENS: dict[str, str] = {
    "celery": "Celery",
    "kafka": "Kafka",
    "rabbitmq": "RabbitMQ",
    "sqs": "SQS",
    "bull": "BullMQ",
    "nats": "NATS",
    "pubsub": "Pub/Sub",
}

_DEPLOYMENT_PATTERNS = (
    "dockerfile",
    "docker-compose",
    "jenkinsfile",
    ".tf",
    "k8s",
    "kubernetes",
    "workflow",
)

_SERVICE_HEADING = re.compile(r"^#+\s+(.+?service)\s*$", re.IGNORECASE | re.MULTILINE)


def _title_case(value: str) -> str:
    normalized = value.replace("-", " ").replace("_", " ")
    return " ".join(word.capitalize() for word in normalized.split())


def _dedup(values: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for value in values:
        key = value.lower()
        if key not in seen:
            seen[key] = value
    return list(seen.values())


def _scan_tokens(corpus: str, mapping: dict[str, str]) -> list[str]:
    return _dedup(
        [label for token, label in mapping.items() if token in corpus]
    )


async def run(name: str, docs: list[SourceDocument]) -> ProjectManifest:
    """Build a ProjectManifest by scanning all SourceDocuments."""

    corpus = "\n".join(doc.raw_content for doc in docs).lower()

    languages: list[str] = []
    services: list[str] = []
    apis: list[str] = []
    databases: list[str] = []
    deployment_files: list[str] = []

    for doc in docs:
        lower_name = doc.filename.lower()
        suffix = "." + lower_name.rsplit(".", 1)[-1] if "." in lower_name else ""
        if suffix in _EXT_LANGUAGE:
            languages.append(_EXT_LANGUAGE[suffix])

        if any(pattern in lower_name for pattern in _DEPLOYMENT_PATTERNS):
            deployment_files.append(doc.filename)

        if doc.source_type in ("api", "swagger") and "route" in doc.metadata:
            apis.append(str(doc.metadata["route"]))
        if doc.source_type == "database" and "table" in doc.metadata:
            databases.append(str(doc.metadata["table"]))

        if "service" in lower_name:
            services.append(_title_case(doc.filename.rsplit(".", 1)[0]))
        for match in _SERVICE_HEADING.findall(doc.raw_content):
            services.append(_title_case(match.strip()))

    languages = _dedup(languages)
    frameworks = _scan_tokens(corpus, _FRAMEWORK_TOKENS)
    databases = _dedup(databases + _scan_tokens(corpus, _DATABASE_TOKENS))
    queues = _scan_tokens(corpus, _QUEUE_TOKENS)
    services = _dedup(services)
    apis = _dedup(apis)
    deployment_files = _dedup(deployment_files)

    manifest = ProjectManifest(
        name=name,
        languages=languages,
        frameworks=frameworks,
        services=services,
        apis=apis,
        databases=databases,
        queues=queues,
        deployment_files=deployment_files,
        detected_type=_detect_type(services, apis, databases, docs),
    )
    logger.info(
        "Stage 2 manifest: %d languages, %d services, %d apis, %d databases",
        len(languages),
        len(services),
        len(apis),
        len(databases),
    )
    return manifest


def _detect_type(
    services: list[str],
    apis: list[str],
    databases: list[str],
    docs: list[SourceDocument],
) -> str:
    if len(services) >= 2:
        return "microservices"
    if len(services) == 1:
        return "monolith"
    if not apis and not databases and docs:
        return "documentation"
    return "mixed"


__all__ = ["run"]
