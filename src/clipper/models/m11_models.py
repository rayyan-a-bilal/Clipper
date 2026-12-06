"""M11 — URL-source contracts (docs/spec/m11.md m11-8).

Data contract ONLY: the download outcome handed from the adapter to the
service/ingest. Pure pydantic, additive to the existing M0–M10 contracts.
Mirror: docs/spec/contracts.md.
"""

from __future__ import annotations

from pydantic import BaseModel


class DownloadedSource(BaseModel):
    """A local, pipeline-ready file that was downloaded from a URL."""

    schema_version: int = 1
    url: str
    site: str = ""
    title: str = ""
    path: str
    size_bytes: int = 0
