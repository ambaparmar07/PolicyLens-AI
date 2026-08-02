from collections.abc import AsyncIterator
from pathlib import Path

import fitz
import pytest

from app.chunking.structure import StructureAwareChunker
from app.chunking.tokenizer import RegexTokenCounter
from app.core.exceptions import (
    EncryptedPDFError,
    InvalidFilenameError,
    InvalidPDFError,
    OCRRequiredError,
)
from app.domain.extraction import ExtractedBlock, ExtractedDocument, ExtractedPage
from app.extraction.markdown import MarkdownExtractor
from app.extraction.normalization import normalize_text
from app.extraction.pdf import PDFExtractor
from app.extraction.text import PlainTextExtractor
from app.storage.local import LocalFileStorage, sanitize_filename


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Employee Handbook.pdf", "Employee-Handbook.pdf"),
        ("policy_2026.MD", "policy_2026.md"),
    ],
)
def test_filename_sanitization(value: str, expected: str) -> None:
    assert sanitize_filename(value) == expected


@pytest.mark.parametrize("value", ["../secret.txt", "..\\secret.txt", "", "."])
def test_filename_path_traversal_rejected(value: str) -> None:
    with pytest.raises(InvalidFilenameError):
        sanitize_filename(value)


@pytest.mark.asyncio
async def test_local_storage_hash_size_and_traversal(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    async def content() -> AsyncIterator[bytes]:
        yield b"policy "
        yield b"text"

    size, checksum = await storage.save("workspace/document/policy.txt", content())
    assert size == 11
    assert checksum == "94390f6463b2b2cd6f34a762138b5799f8a34e05af5e7908ba88f1fa82f86cba"
    assert storage.get_size("workspace/document/policy.txt") == 11
    with pytest.raises(InvalidFilenameError):
        storage.open("../../secret.txt")


def test_text_normalization_preserves_paragraphs() -> None:
    value = "Policy\x00   ID-12\r\n\r\n\r\nEmployees   must comply."
    assert normalize_text(value) == "Policy ID-12\n\nEmployees must comply."


def test_markdown_extraction_preserves_sections_and_code(tmp_path: Path) -> None:
    path = tmp_path / "policy.md"
    path.write_text("# Leave Policy\n\nEmployees receive leave.\n\n```text\nDO NOT EXECUTE\n```")
    extracted = MarkdownExtractor().extract(path)
    assert extracted.pages[0].blocks[0].block_type == "heading"
    assert extracted.pages[0].blocks[1].section_title == "Leave Policy"
    assert any(block.block_type == "code" for block in extracted.pages[0].blocks)


def test_plain_text_extraction_detects_heading(tmp_path: Path) -> None:
    path = tmp_path / "policy.txt"
    path.write_text("1. SCOPE\n\nThis policy applies to everyone.", encoding="utf-8")
    extracted = PlainTextExtractor().extract(path)
    assert extracted.pages[0].blocks[0].block_type == "heading"
    assert extracted.pages[0].blocks[1].section_title == "1. SCOPE"


def test_pdf_extraction_preserves_pages(tmp_path: Path) -> None:
    path = tmp_path / "policy.pdf"
    pdf = fitz.open()
    for number in range(2):
        page = pdf.new_page()
        page.insert_text((72, 72), f"Policy page {number + 1} with meaningful text.")
    pdf.save(path)
    pdf.close()
    extracted = PDFExtractor(
        max_pages=10,
        minimum_characters=10,
        minimum_per_page=5,
    ).extract(path)
    assert len(extracted.pages) == 2
    assert extracted.pages[1].page_number == 2


def test_image_only_pdf_requires_ocr(tmp_path: Path) -> None:
    path = tmp_path / "scan.pdf"
    pdf = fitz.open()
    pdf.new_page()
    pdf.save(path)
    pdf.close()
    with pytest.raises(OCRRequiredError):
        PDFExtractor(
            max_pages=10,
            minimum_characters=10,
            minimum_per_page=5,
        ).extract(path)


def test_encrypted_pdf_rejected(tmp_path: Path) -> None:
    path = tmp_path / "encrypted.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Confidential policy text")
    pdf.save(
        path,
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner",
        user_pw="password",
    )
    pdf.close()
    with pytest.raises(EncryptedPDFError):
        PDFExtractor(
            max_pages=10,
            minimum_characters=10,
            minimum_per_page=5,
        ).extract(path)


def test_malformed_pdf_is_invalid_not_ocr(tmp_path: Path) -> None:
    path = tmp_path / "malformed.pdf"
    path.write_bytes(b"%PDF-1.7\nthis is not a valid PDF structure")
    with pytest.raises(InvalidPDFError):
        PDFExtractor(
            max_pages=10,
            minimum_characters=10,
            minimum_per_page=5,
        ).extract(path)


def test_chunker_bounds_overlap_metadata_and_hashes() -> None:
    blocks = tuple(
        ExtractedBlock(
            text=f"Sentence {index}. " + "policy " * 18,
            block_type="paragraph",
            section_title="Scope",
            page_number=1 + index // 2,
            order=index,
        )
        for index in range(6)
    )
    document = ExtractedDocument(
        title="Policy",
        pages=(ExtractedPage(1, "", blocks),),
    )
    chunker = StructureAwareChunker(
        RegexTokenCounter(),
        target_tokens=50,
        max_tokens=70,
        overlap_tokens=10,
        min_tokens=5,
    )
    chunks = chunker.chunk(document, "text")
    assert len(chunks) > 1
    assert all(chunk.token_count <= 70 for chunk in chunks)
    assert all(chunk.section_title == "Scope" for chunk in chunks)
    assert all(len(chunk.content_hash) == 64 for chunk in chunks)
    assert chunks[1].text.startswith("policy")


def test_large_paragraph_is_split() -> None:
    block = ExtractedBlock("word " * 300, "paragraph", None, 1, 0)
    document = ExtractedDocument(None, (ExtractedPage(1, block.text, (block,)),))
    chunks = StructureAwareChunker(
        RegexTokenCounter(),
        target_tokens=50,
        max_tokens=80,
        overlap_tokens=10,
        min_tokens=5,
    ).chunk(document, "text")
    assert len(chunks) >= 3
    assert max(chunk.token_count for chunk in chunks) <= 80
