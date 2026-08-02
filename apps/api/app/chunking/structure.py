import hashlib
import re

from app.chunking.models import GeneratedChunk
from app.chunking.tokenizer import TokenCounter
from app.domain.extraction import ExtractedBlock, ExtractedDocument
from app.extraction.normalization import normalize_text

SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


class StructureAwareChunker:
    def __init__(
        self,
        token_counter: TokenCounter,
        *,
        target_tokens: int,
        max_tokens: int,
        overlap_tokens: int,
        min_tokens: int,
    ) -> None:
        if target_tokens > max_tokens or overlap_tokens >= max_tokens:
            raise ValueError("Invalid chunk token configuration")
        self._counter = token_counter
        self._target = target_tokens
        self._maximum = max_tokens
        self._overlap = overlap_tokens
        self._minimum = min_tokens

    def _split_large(self, block: ExtractedBlock) -> list[ExtractedBlock]:
        if self._counter.count(block.text) <= self._maximum:
            return [block]
        sentences = SENTENCE_BOUNDARY.split(block.text)
        pieces: list[str] = []
        current: list[str] = []
        for sentence in sentences:
            if self._counter.count(" ".join([*current, sentence])) > self._maximum:
                if current:
                    pieces.append(" ".join(current))
                    current = []
                if self._counter.count(sentence) > self._maximum:
                    words = sentence.split()
                    for start in range(0, len(words), self._maximum):
                        pieces.append(" ".join(words[start : start + self._maximum]))
                else:
                    current.append(sentence)
            else:
                current.append(sentence)
        if current:
            pieces.append(" ".join(current))
        return [
            ExtractedBlock(
                text=piece,
                block_type=block.block_type,
                section_title=block.section_title,
                page_number=block.page_number,
                order=block.order,
            )
            for piece in pieces
            if piece
        ]

    def chunk(self, document: ExtractedDocument, source_type: str) -> list[GeneratedChunk]:
        blocks = [
            part
            for page in document.pages
            for block in page.blocks
            for part in self._split_large(block)
            if block.text.strip()
        ]
        groups: list[list[ExtractedBlock]] = []
        current: list[ExtractedBlock] = []
        for block in blocks:
            candidate = "\n\n".join(item.text for item in [*current, block])
            section_change = current and block.section_title != current[-1].section_title
            if current and (
                self._counter.count(candidate) > self._target
                or (section_change and self._counter.count(candidate) >= self._minimum)
            ):
                groups.append(current)
                current = []
            current.append(block)
        if current:
            groups.append(current)

        output: list[GeneratedChunk] = []
        previous_text = ""
        for group in groups:
            body = "\n\n".join(block.text for block in group)
            if previous_text and self._overlap:
                overlap_words = previous_text.split()[-self._overlap :]
                overlap = " ".join(overlap_words)
                if overlap and not body.startswith(overlap):
                    body = f"{overlap}\n\n{body}"
            body = normalize_text(body)
            tokens = self._counter.count(body)
            if tokens > self._maximum:
                body = " ".join(body.split()[: self._maximum])
                tokens = self._counter.count(body)
            pages = [block.page_number for block in group if block.page_number is not None]
            section = next((block.section_title for block in group if block.section_title), None)
            output.append(
                GeneratedChunk(
                    chunk_index=len(output),
                    text=body,
                    token_count=tokens,
                    character_count=len(body),
                    page_start=min(pages) if pages else None,
                    page_end=max(pages) if pages else None,
                    section_title=section,
                    source_type=source_type,
                    content_hash=hashlib.sha256(body.encode("utf-8")).hexdigest(),
                    metadata={"block_count": len(group)},
                )
            )
            previous_text = body
        return output
