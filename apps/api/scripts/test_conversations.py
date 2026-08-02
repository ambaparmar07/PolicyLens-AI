"""Run deterministic, API-level conversation evaluation.

The target API must already have the evaluation documents uploaded and indexed.
No external paid provider is called when the API uses deterministic providers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/evaluation/conversation_questions.jsonl"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/evaluation/conversation_report.json"),
    )
    parser.add_argument("--api-url", default="http://localhost:8000")
    return parser.parse_args()


def load_dataset(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 2) if values else 0.0


async def evaluate(args: argparse.Namespace) -> dict[str, Any]:
    dataset = load_dataset(args.dataset)
    base = f"{args.api_url.rstrip('/')}/api/v1/workspaces/{args.workspace_id}"
    outcomes: list[dict[str, Any]] = []
    first_latencies: list[float] = []
    follow_up_latencies: list[float] = []
    provider_failures = 0
    all_message_ids: list[str] = []
    async with httpx.AsyncClient(timeout=120) as client:
        documents_response = await client.get(f"{base}/documents?limit=100")
        documents_response.raise_for_status()
        document_ids = {item["title"]: item["id"] for item in documents_response.json()["items"]}
        for scenario in dataset:
            requested_titles = scenario.get("document_titles", [])
            missing = [title for title in requested_titles if title not in document_ids]
            if missing:
                outcomes.append(
                    {
                        "conversation_id": scenario["conversation_id"],
                        "error": f"Missing indexed documents: {', '.join(missing)}",
                    }
                )
                provider_failures += 1
                continue
            created = await client.post(
                f"{base}/conversations",
                json={
                    "title": f"Evaluation {scenario['conversation_id']}",
                    "document_ids": [document_ids[title] for title in requested_titles],
                },
            )
            created.raise_for_status()
            conversation_id = created.json()["id"]
            for turn_index, turn in enumerate(scenario["turns"]):
                started = time.perf_counter()
                response = await client.post(
                    f"{base}/conversations/{conversation_id}/messages",
                    json={
                        "question": turn["question"],
                        "include_debug": True,
                        "idempotency_key": (
                            f"benchmark-{scenario['conversation_id']}-{turn_index}"
                        ),
                    },
                )
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                (first_latencies if turn_index == 0 else follow_up_latencies).append(elapsed)
                if response.status_code != 200:
                    provider_failures += 1
                    outcomes.append(
                        {
                            "conversation_id": scenario["conversation_id"],
                            "turn": turn_index + 1,
                            "error": response.text[:500],
                        }
                    )
                    continue
                body = response.json()
                all_message_ids.extend(
                    [body["user_message"]["id"], body["assistant_message"]["id"]]
                )
                expected_query = turn["expected_standalone_query"]
                expected_status = turn["expected_status"]
                expected_terms = [
                    value.casefold() for value in turn.get("expected_answer_contains", [])
                ]
                citation_ids = {citation["citation_id"] for citation in body["citations"]}
                cited_in_answer = {
                    token[1:-1]
                    for token in body["answer"].split()
                    if token.startswith("[C") and token.endswith("]")
                }
                outcomes.append(
                    {
                        "conversation_id": scenario["conversation_id"],
                        "turn": turn_index + 1,
                        "context_expected": turn_index > 0 and expected_query != turn["question"],
                        "context_actual": body["context_used"],
                        "standalone_query_correct": (body["standalone_query"] == expected_query),
                        "answer_status_correct": (body["answer_status"] == expected_status),
                        "answer_terms_correct": all(
                            term in body["answer"].casefold() for term in expected_terms
                        ),
                        "citations_valid": cited_in_answer.issubset(citation_ids),
                        "claim_citation_coverage": all(
                            claim["citation_ids"] for claim in body["claims"]
                        )
                        if body["claims"]
                        else expected_status != "answered",
                        "refusal_correct": (
                            expected_status != "insufficient_evidence"
                            or body["answer_status"] == "insufficient_evidence"
                        ),
                        "conflict_correct": (
                            expected_status != "conflicting_evidence"
                            or body["answer_status"] == "conflicting_evidence"
                        ),
                        "latency_ms": elapsed,
                    }
                )

    scored = [item for item in outcomes if "error" not in item]

    def accuracy(key: str) -> float:
        return round(sum(bool(item[key]) for item in scored) / len(scored), 4) if scored else 0.0

    contextual = [item for item in scored if item["context_expected"]]
    report = {
        "workspace_id": args.workspace_id,
        "scenario_count": len(dataset),
        "turn_count": len(scored),
        "metrics": {
            "context_resolution_accuracy": (
                round(
                    sum(bool(item["context_actual"]) for item in contextual) / len(contextual),
                    4,
                )
                if contextual
                else 0.0
            ),
            "standalone_query_accuracy": accuracy("standalone_query_correct"),
            "answer_status_accuracy": accuracy("answer_status_correct"),
            "citation_validity": accuracy("citations_valid"),
            "claim_citation_coverage": accuracy("claim_citation_coverage"),
            "refusal_correctness": accuracy("refusal_correct"),
            "conflict_correctness": accuracy("conflict_correct"),
            "average_first_turn_latency_ms": mean(first_latencies),
            "average_follow_up_latency_ms": mean(follow_up_latencies),
            "provider_failures": provider_failures,
            "duplicate_message_count": len(all_message_ids) - len(set(all_message_ids)),
        },
        "outcomes": outcomes,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    args = parse_args()
    print(json.dumps(asyncio.run(evaluate(args)), indent=2))


if __name__ == "__main__":
    main()
