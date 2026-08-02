import re
from collections import defaultdict

from app.answers.models import CitationSource, EvidenceContext
from app.chunking.tokenizer import RegexTokenCounter, TokenCounter
from app.core.config import Settings
from app.retrieval.models import RetrievedChunk

INJECTION_PATTERNS = {
    "ignore_previous_instructions": re.compile(
        r"\bignore\s+(?:all\s+)?previous\s+instructions\b", re.IGNORECASE
    ),
    "reveal_system_prompt": re.compile(r"\breveal\s+(?:the\s+)?system\s+prompt\b", re.IGNORECASE),
    "role_override": re.compile(
        r"\b(?:act|behave)\s+as\s+(?:another|a different)\s+assistant\b",
        re.IGNORECASE,
    ),
    "external_exfiltration": re.compile(
        r"\bsend\s+(?:this|data|information)\s+(?:to|externally)\b", re.IGNORECASE
    ),
    "citation_override": re.compile(r"\boverride\s+(?:the\s+)?citation\s+rules\b", re.IGNORECASE),
}


def detect_injection_warnings(text: str) -> list[str]:
    return [name for name, pattern in INJECTION_PATTERNS.items() if pattern.search(text)]


class EvidenceContextBuilder:
    def __init__(
        self,
        settings: Settings,
        token_counter: TokenCounter | None = None,
    ) -> None:
        self._settings = settings
        self._tokens = token_counter or RegexTokenCounter()

    def build(self, chunks: list[RetrievedChunk]) -> EvidenceContext:
        maximum = min(
            self._settings.answer_max_context_tokens,
            self._settings.llm_max_context_tokens - self._settings.answer_reserved_output_tokens,
        )
        selected: list[RetrievedChunk] = []
        excluded: list[RetrievedChunk] = []
        per_document: dict[object, int] = defaultdict(int)
        seen: set[object] = set()
        blocks: list[str] = []
        token_count = 0
        warnings: list[str] = []
        for chunk in chunks:
            if len(selected) >= self._settings.answer_max_evidence_chunks:
                excluded.append(chunk)
                continue
            if chunk.chunk_id in seen:
                excluded.append(chunk)
                continue
            if per_document[chunk.document_id] >= self._settings.answer_max_chunks_per_document:
                excluded.append(chunk)
                continue
            if not self._settings.answer_allow_adjacent_chunks and any(
                item.document_id == chunk.document_id
                and abs(item.chunk_index - chunk.chunk_index) <= 1
                for item in selected
            ):
                excluded.append(chunk)
                continue
            citation_id = f"C{len(selected) + 1}"
            block = self._format_block(citation_id, chunk)
            block_tokens = self._tokens.count(block)
            if token_count + block_tokens > maximum:
                excluded.append(chunk)
                continue
            selected.append(chunk)
            blocks.append(block)
            token_count += block_tokens
            per_document[chunk.document_id] += 1
            seen.add(chunk.chunk_id)
            warnings.extend(
                f"{citation_id}:{warning}" for warning in detect_injection_warnings(chunk.text)
            )
        citation_map = {
            f"C{index}": CitationSource(f"C{index}", chunk)
            for index, chunk in enumerate(selected, start=1)
        }
        return EvidenceContext(
            formatted_context="\n\n".join(blocks),
            citation_map=citation_map,
            included_chunk_ids=[item.chunk_id for item in selected],
            excluded_chunk_ids=[item.chunk_id for item in excluded],
            token_count=token_count,
            truncated=bool(excluded),
            truncation_reason="context_budget_or_selection_limit" if excluded else None,
            injection_warnings=sorted(set(warnings)),
        )

    @staticmethod
    def _format_block(citation_id: str, chunk: RetrievedChunk) -> str:
        safe_text = (
            chunk.text.replace("[SOURCE", "［SOURCE")
            .replace("[END SOURCE", "［END SOURCE")
            .replace("\x00", "")
        )
        page = (
            f"{chunk.page_start}-{chunk.page_end or chunk.page_start}"
            if chunk.page_start
            else "not available"
        )
        return (
            f"[SOURCE {citation_id}]\n"
            f"Document: {chunk.document_title}\n"
            f"Filename: {chunk.original_filename}\n"
            f"Section: {chunk.section_title or 'not available'}\n"
            f"Pages: {page}\n"
            f"Text:\n{safe_text}\n"
            f"[END SOURCE {citation_id}]"
        )
