import hashlib

from app.models.document import Document
from app.models.document_chunk import DocumentChunk


def prepare_embedding_input(
    document: Document,
    chunk: DocumentChunk,
    *,
    max_tokens: int,
) -> str:
    pages = (
        f"{chunk.page_start}-{chunk.page_end}"
        if chunk.page_start and chunk.page_end and chunk.page_start != chunk.page_end
        else str(chunk.page_start or "unknown")
    )
    header = (
        f"Document: {document.title}\n"
        f"Section: {chunk.section_title or 'Unspecified'}\n"
        f"Pages: {pages}\n\n"
    )
    words = chunk.text.split()
    return header + " ".join(words[:max_tokens])


def embedding_input_hash(
    chunk: DocumentChunk,
    *,
    model_name: str,
    dimensions: int,
    template_version: str,
) -> str:
    value = f"{chunk.content_hash}\n{model_name}\n{dimensions}\n{template_version}"
    return hashlib.sha256(value.encode()).hexdigest()


def needs_embedding(
    chunk: DocumentChunk,
    expected_hash: str,
    *,
    force: bool = False,
) -> bool:
    return force or chunk.embedding_input_hash != expected_hash or chunk.index_status != "indexed"
