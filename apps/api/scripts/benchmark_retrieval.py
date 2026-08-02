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
    parser = argparse.ArgumentParser(description="Benchmark PolicyLens retrieval")
    parser.add_argument("--workspace-id", type=UUID, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument(
        "--strategies",
        default="semantic,keyword,hybrid,hybrid_reranked",
    )
    parser.add_argument("--output", choices=("table", "json"), default="table")
    return parser.parse_args()


def load_queries(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    rows: list[dict[str, object]] = []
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
            for name in args.strategies.split(","):
                strategy = RetrievalStrategy(name.strip())
                hits_at_1 = 0
                hits_at_3 = 0
                latency = 0.0
                queries = load_queries(args.queries)
                for item in queries:
                    result = await service.search(
                        args.workspace_id,
                        query=str(item["query"]),
                        strategy=strategy,
                        limit=3,
                        document_ids=[],
                    )
                    titles = [chunk.document_title for chunk in result.results]
                    expected = str(item["expected_title"])
                    hits_at_1 += bool(titles and expected.casefold() in titles[0].casefold())
                    hits_at_3 += any(expected.casefold() in title.casefold() for title in titles)
                    latency += result.duration_ms
                rows.append(
                    {
                        "strategy": strategy.value,
                        "queries": len(queries),
                        "hit_at_1": round(hits_at_1 / len(queries), 3),
                        "hit_at_3": round(hits_at_3 / len(queries), 3),
                        "average_latency_ms": round(latency / len(queries), 2),
                    }
                )
        finally:
            await service.close()
    await dispose_database_engine()
    if args.output == "json":
        print(json.dumps(rows, indent=2))
    else:
        print("strategy            Hit@1  Hit@3  avg_ms")
        for row in rows:
            print(
                f"{row['strategy']:<20}{row['hit_at_1']:<7}"
                f"{row['hit_at_3']:<7}{row['average_latency_ms']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
