from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ExtractedBlock:
    text: str
    block_type: str
    section_title: str | None
    page_number: int | None
    order: int


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    page_number: int
    text: str
    blocks: tuple[ExtractedBlock, ...]


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    title: str | None
    pages: tuple[ExtractedPage, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def character_count(self) -> int:
        return sum(len(page.text) for page in self.pages)
