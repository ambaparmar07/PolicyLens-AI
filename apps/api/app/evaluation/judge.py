from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.evaluation.metrics import substring_coverage
from app.evaluation.models import JudgeResult


class EvaluationJudge(ABC):
    @abstractmethod
    async def evaluate(
        self, *, rubric: str, example_id: str, expected: dict[str, Any], actual: dict[str, Any]
    ) -> JudgeResult: ...


class DeterministicEvaluationJudge(EvaluationJudge):
    async def evaluate(
        self, *, rubric: str, example_id: str, expected: dict[str, Any], actual: dict[str, Any]
    ) -> JudgeResult:
        started = time.perf_counter()
        required = [str(item) for item in expected.get("expected_answer_contains", [])]
        score = substring_coverage(str(actual.get("answer", "")), required)
        return JudgeResult(
            score=score,
            label="pass" if score == 1 else "review",
            rationale=f"Deterministic {rubric} check for {example_id}: required fact coverage.",
            provider="deterministic",
            model="policylens-evaluation-v1",
            prompt_version="v1",
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )


class OpenAICompatibleEvaluationJudge(EvaluationJudge):
    """Optional advisory judge; structured rationale only, never chain-of-thought."""

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        self._model = model

    async def evaluate(
        self, *, rubric: str, example_id: str, expected: dict[str, Any], actual: dict[str, Any]
    ) -> JudgeResult:
        started = time.perf_counter()
        response = await self._client.post(
            "/chat/completions",
            json={
                "model": self._model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Evaluate only supplied material. Return JSON with score (0..1), "
                            "label, and a concise rationale; never reveal hidden reasoning."
                        ),
                    },
                    {
                        "role": "user",
                        "content": str(
                            {
                                "example_id": example_id,
                                "rubric": rubric,
                                "expected": expected,
                                "actual": actual,
                            }
                        ),
                    },
                ],
            },
        )
        response.raise_for_status()
        import json

        data = json.loads(response.json()["choices"][0]["message"]["content"])
        return JudgeResult(
            score=float(data["score"]),
            label=str(data["label"]),
            rationale=str(data["rationale"])[:500],
            provider="openai_compatible",
            model=self._model,
            prompt_version="v1",
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )
