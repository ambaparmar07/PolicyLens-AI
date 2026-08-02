from pathlib import Path
from typing import Any

import fitz

from app.core.exceptions import (
    EncryptedPDFError,
    InvalidPDFError,
    OCRRequiredError,
    PDFPageLimitError,
)
from app.domain.extraction import ExtractedBlock, ExtractedDocument, ExtractedPage
from app.extraction.normalization import normalize_text, split_paragraphs


class PDFExtractor:
    def __init__(
        self,
        *,
        max_pages: int,
        minimum_characters: int,
        minimum_per_page: int,
    ) -> None:
        self._max_pages = max_pages
        self._minimum_characters = minimum_characters
        self._minimum_per_page = minimum_per_page

    def extract(self, path: Path, *, title: str | None = None) -> ExtractedDocument:
        try:
            pdf = fitz.open(path)
        except (fitz.FileDataError, RuntimeError) as exception:
            raise InvalidPDFError from exception
        with pdf:
            if pdf.needs_pass:
                raise EncryptedPDFError
            if pdf.page_count > self._max_pages:
                raise PDFPageLimitError(self._max_pages)
            pages: list[ExtractedPage] = []
            total = 0
            text_pages = 0
            for page_index, page in enumerate(pdf):
                raw_blocks: list[tuple[Any, ...]] = page.get_text("blocks", sort=True)
                blocks: list[ExtractedBlock] = []
                page_texts: list[str] = []
                for raw in raw_blocks:
                    value = normalize_text(str(raw[4]), unwrap_lines=True)
                    for paragraph in split_paragraphs(value):
                        page_texts.append(paragraph)
                        blocks.append(
                            ExtractedBlock(
                                text=paragraph,
                                block_type="paragraph",
                                section_title=None,
                                page_number=page_index + 1,
                                order=len(blocks),
                            )
                        )
                page_text = "\n\n".join(page_texts)
                total += len(page_text)
                if len(page_text) >= self._minimum_per_page:
                    text_pages += 1
                pages.append(ExtractedPage(page_index + 1, page_text, tuple(blocks)))
            if total < self._minimum_characters or text_pages == 0:
                raise OCRRequiredError("The PDF contains insufficient extractable text")
            metadata = {
                key: value
                for key, value in (pdf.metadata or {}).items()
                if value and key in {"title", "author", "subject", "keywords"}
            }
            return ExtractedDocument(
                title=title or metadata.get("title"),
                pages=tuple(pages),
                metadata=metadata,
            )
