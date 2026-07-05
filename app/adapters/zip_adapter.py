"""ZIP archive handling: safe extraction for recursive parsing.

ZIP recursion is driven by Stage 1 (which owns the adapter registry), so
this module only exposes a zip-slip-safe extractor plus a small predicate.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)


def is_zip(filename: str) -> bool:
    return filename.lower().endswith(".zip")


def safe_extract(zip_path: Path, dest_dir: Path) -> list[Path]:
    """Extract ``zip_path`` into ``dest_dir``, skipping zip-slip members.

    Returns the list of extracted file paths (directories omitted).
    """

    dest_root = dest_dir.resolve()
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            target = (dest_dir / member.filename).resolve()
            if not target.is_relative_to(dest_root):
                logger.warning("Skipping unsafe zip member %s", member.filename)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(target)
    return extracted


__all__ = ["is_zip", "safe_extract"]
