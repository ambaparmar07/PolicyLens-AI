import re
from pathlib import Path

from app.domain.extraction import ExtractedBlock, ExtractedDocument, ExtractedPage
from app.extraction.normalization import normalize_text

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")


class MarkdownExtractor:
    def extract(self, path: Path, *, title: str | None = None) -> ExtractedDocument:
        text = normalize_text(path.read_text(encoding="utf-8-sig"))
        blocks: list[ExtractedBlock] = []
        section: str | None = None
        buffer: list[str] = []
        in_code = False

        def flush() -> None:
            if not buffer:
                return
            content = "\n".join(buffer).strip()
            if content:
                blocks.append(
                    ExtractedBlock(
                        text=content,
                        block_type="code" if in_code else "paragraph",
                        section_title=section,
                        page_number=1,
                        order=len(blocks),
                    )
                )
            buffer.clear()

        for line in text.splitlines():
            if line.startswith("```") or line.startswith("~~~"):
                if in_code:
                    buffer.append(line)
                    flush()
                    in_code = False
                else:
                    flush()
                    in_code = True
                    buffer.append(line)
                continue
            match = HEADING.match(line) if not in_code else None
            if match:
                flush()
                section = match.group(2).strip()
                blocks.append(
                    ExtractedBlock(
                        text=section,
                        block_type="heading",
                        section_title=section,
                        page_number=1,
                        order=len(blocks),
                    )
                )
            elif not line and not in_code:
                flush()
            else:
                buffer.append(line)
        flush()
        page_text = "\n\n".join(block.text for block in blocks)
        return ExtractedDocument(
            title=title,
            pages=(ExtractedPage(1, page_text, tuple(blocks)),),
            metadata={"source_type": "markdown"},
        )
