from __future__ import annotations

from typing import Any


class RagasAdapter:
    """Optional RAGAS boundary. Deterministic failures always remain authoritative."""

    def __init__(self) -> None:
        try:
            import ragas  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "RAGAS is optional; install the compatible ragas extra to enable it"
            ) from exc

    async def evaluate(self, rows: list[dict[str, Any]]) -> dict[str, float]:
        raise NotImplementedError(
            "Configure an explicit RAGAS LLM/embedding adapter before model-based evaluation"
        )
