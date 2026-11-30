"""Raw snapshot archive: every fetched document is saved before parsing (PLAN.md §1, step 2).

Layout: ``<root>/<slug>/<YYYYmmddTHHMMSSZ>/manifest.json`` plus one file per document. Phase 4
moves snapshots to Supabase Storage; locally they live in ``snapshots/`` (git-ignored).
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from nutrifast_scrapers.http import RawDocument

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_EXTENSIONS = {"pdf": ".pdf", "xml": ".xml", "json": ".json", "html": ".html"}


def _extension(doc: RawDocument) -> str:
    for marker, ext in _EXTENSIONS.items():
        if marker in doc.content_type:
            return ext
    return ".bin"


def save_snapshot(root: Path, slug: str, docs: Sequence[RawDocument]) -> Path:
    """Write ``docs`` and their manifest; return the snapshot directory."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    directory = root / slug / stamp
    directory.mkdir(parents=True, exist_ok=True)
    manifest = []
    for index, doc in enumerate(docs):
        tail = _UNSAFE.sub("_", doc.url.rstrip("/").rsplit("/", 1)[-1])[:60] or "index"
        name = f"{index:02d}-{tail.removesuffix(_extension(doc))}{_extension(doc)}"
        (directory / name).write_bytes(doc.content)
        manifest.append(
            {
                "file": name,
                "url": doc.url,
                "status": doc.status,
                "content_type": doc.content_type,
                "fetched_at": doc.fetched_at.isoformat(),
                "sha256": doc.sha256,
            }
        )
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return directory


def load_snapshot(directory: Path) -> list[RawDocument]:
    """Read back the documents of a snapshot directory (for ``nutri reparse`` and tests)."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    return [
        RawDocument(
            url=entry["url"],
            status=int(entry["status"]),
            content_type=entry["content_type"],
            content=(directory / entry["file"]).read_bytes(),
            fetched_at=datetime.fromisoformat(entry["fetched_at"]),
        )
        for entry in manifest
    ]
