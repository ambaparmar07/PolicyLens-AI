import argparse
import asyncio
import json
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.embeddings.factory import create_embedding_provider
from app.query_rewrite.factory import create_query_rewriter
from app.reranking.factory import create_reranker
from app.retrieval.models import RetrievalStrategy
from app.services.retrieval import RetrievalService
from app.vectorstore.factory import create_weaviate_repository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare Weaviate hybrid alpha values")
    parser.add_argument("--workspace-id", type=UUID, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--alphas", default="0.0,0.2,0.4,0.6,0.8,1.0")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    queries = [
        json.loads(line)
        for line in args.queries.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    async with AsyncSessionFactory() as session:
        service = RetrievalService(
            session,
            create_embedding_provider(settings),
            create_weaviate_repository(settings),
            create_query_rewriter(settings),
            create_reranker(settings),
            settings,
        )
        try:
            print("alpha  Hit@1  Hit@3  exact_accuracy  avg_ms")
            for alpha in (float(value) for value in args.alphas.split(",")):
                hit_1 = hit_3 = exact_hits = exact_total = 0
                latency = 0.0
                for item in queries:
                    result = await service.search(
                        args.workspace_id,
                        query=str(item["query"]),
                        strategy=RetrievalStrategy.HYBRID,
                        limit=3,
                        document_ids=[],
                        alpha_override=alpha,
                    )
                    expected = str(item["expected_title"]).casefold()
                    titles = [chunk.document_title.casefold() for chunk in result.results]
                    hit_1 += bool(titles and expected in titles[0])
                    hit_3 += any(expected in title for title in titles)
                    if item.get("exact_identifier"):
                        exact_total += 1
                        exact_hits += bool(titles and expected in titles[0])
                    latency += result.duration_ms
                print(
                    f"{alpha:<7}{hit_1 / len(queries):<7.3f}"
                    f"{hit_3 / len(queries):<7.3f}"
                    f"{exact_hits / max(exact_total, 1):<16.3f}"
                    f"{latency / len(queries):.2f}"
                )
        finally:
            await service.close()
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
