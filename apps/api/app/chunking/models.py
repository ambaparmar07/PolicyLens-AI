from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class GeneratedChunk:
    chunk_index: int
    text: str
    token_count: int
    character_count: int
    page_start: int | None
    page_end: int | None
    section_title: str | None
    source_type: str
    content_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)
