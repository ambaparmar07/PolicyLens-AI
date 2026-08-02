from dataclasses import dataclass, field
import re
import structlog

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TransformedQuery:
    original_query: str
    rewritten_query: str
    expanded_terms: list[str] = field(default_factory=list)
    intent: str = "informational"
    language: str = "en"


class QueryIntelligenceService:
    def process(self, query: str) -> TransformedQuery:
        clean_query = query.strip()
        rewritten = clean_query

        # Basic intent classification heuristic
        lower = clean_query.lower()
        if any(w in lower for w in ["how to", "where is", "what is", "policy for"]):
            intent = "informational"
        elif any(w in lower for w in ["download", "export", "file"]):
            intent = "transactional"
        else:
            intent = "general"

        # Synonym expansion rules
        expanded = []
        if "policy" in lower:
            expanded.extend(["guidelines", "compliance", "standard"])
        if "security" in lower:
            expanded.extend(["protection", "access control"])

        return TransformedQuery(
            original_query=clean_query,
            rewritten_query=rewritten,
            expanded_terms=expanded,
            intent=intent,
            language="en",
        )
