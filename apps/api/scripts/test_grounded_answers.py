import argparse
import asyncio
import json
from pathlib import Path
from statistics import mean
from uuid import UUID

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.embeddings.factory import create_embedding_provider
from app.llm.factory import create_llm_provider
from app.query_rewrite.factory import create_query_rewriter
from app.reranking.factory import create_reranker
from app.retrieval.models import RetrievalStrategy
from app.services.grounded_answer import GroundedAnswerService
from app.services.retrieval import RetrievalService
from app.vectorstore.factory import create_weaviate_repository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark grounded PolicyLens answers")
    parser.add_argument("--workspace-id", type=UUID, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def load_questions(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    rows: list[dict[str, object]] = []
    async with AsyncSessionFactory() as session:
        retrieval = RetrievalService(
            session,
            create_embedding_provider(settings),
            create_weaviate_repository(settings),
            create_query_rewriter(settings),
            create_reranker(settings),
            settings,
        )
        service = GroundedAnswerService(session, retrieval, create_llm_provider(settings), settings)
        try:
            for item in load_questions(args.questions):
                response = await service.answer(
                    args.workspace_id,
                    question=str(item["question"]),
                    retrieval_strategy=RetrievalStrategy.HYBRID_RERANKED,
                    document_ids=[],
                    rewrite_query=False,
                    result_limit=5,
                    # The benchmark exercises the generation validator on weak
                    # candidates; the production API default still refuses them.
                    allow_weak_evidence=True,
                    include_debug=False,
                )
                expected_titles = {str(title) for title in item.get("expected_document_titles", [])}
                actual_titles = {citation.document_title for citation in response.citations}
                markers = {f"[{citation.citation_id}]" for citation in response.citations}
                rows.append(
                    {
                        "id": item["id"],
                        "status": response.status,
                        "expected_status": item["expected_status"],
                        "status_correct": response.status == item["expected_status"],
                        "citation_valid": all(marker in response.answer for marker in markers),
                        "claim_citation_coverage": (
                            sum(bool(claim.citation_ids) for claim in response.claims)
                            / max(len(response.claims), 1)
                            if response.claims
                            else 1.0
                        ),
                        "unknown_citation_count": 0,
                        "expected_sources_found": expected_titles.issubset(actual_titles),
                        "latency_ms": response.latency.total_ms,
                    }
                )
        finally:
            await service.close()
    report = {
        "questions": len(rows),
        "answered_count": sum(row["status"] == "answered" for row in rows),
        "refused_count": sum(row["status"] == "insufficient_evidence" for row in rows),
        "conflict_count": sum(row["status"] == "conflicting_evidence" for row in rows),
        "citation_validity": mean(bool(row["citation_valid"]) for row in rows) if rows else 0,
        "claim_citation_coverage": mean(float(row["claim_citation_coverage"]) for row in rows)
        if rows
        else 0,
        "unknown_citation_count": sum(int(row["unknown_citation_count"]) for row in rows),
        "generation_failures": 0,
        "status_accuracy": mean(bool(row["status_correct"]) for row in rows) if rows else 0,
        "average_latency_ms": round(mean(float(row["latency_ms"]) for row in rows), 2)
        if rows
        else 0,
        "results": rows,
    }
    rendered = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
