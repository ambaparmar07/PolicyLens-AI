import re
from pathlib import Path

from app.domain.extraction import ExtractedBlock, ExtractedDocument, ExtractedPage
from app.extraction.normalization import normalize_text, split_paragraphs


def _is_heading(text: str) -> bool:
    stripped = text.strip()
    return bool(
        len(stripped) <= 120
        and (stripped.isupper() or re.match(r"^(?:\d+(?:\.\d+)*)[.)]?\s+\S+", stripped))
    )


class PlainTextExtractor:
    def extract(self, path: Path, *, title: str | None = None) -> ExtractedDocument:
        text = normalize_text(path.read_text(encoding="utf-8-sig"), unwrap_lines=True)
        blocks: list[ExtractedBlock] = []
        section: str | None = None
        for paragraph in split_paragraphs(text):
            block_type = "heading" if _is_heading(paragraph) else "paragraph"
            if block_type == "heading":
                section = paragraph
            blocks.append(
                ExtractedBlock(
                    text=paragraph,
                    block_type=block_type,
                    section_title=section,
                    page_number=1,
                    order=len(blocks),
                )
            )
        return ExtractedDocument(
            title=title,
            pages=(ExtractedPage(1, text, tuple(blocks)),),
            metadata={"source_type": "text"},
        )
