from pathlib import Path
from typing import Protocol

from app.domain.extraction import ExtractedDocument


class DocumentExtractor(Protocol):
    def extract(self, path: Path, *, title: str | None = None) -> ExtractedDocument: ...
