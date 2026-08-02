import argparse
import asyncio
from pathlib import Path

import httpx

FIXTURES = {
    "retrieval-leave-policy.txt": "Leave Policy",
    "retrieval-security-policy.txt": "Security Policy",
    "retrieval-api-manual.txt": "API Manual",
    "retrieval-travel-policy.txt": "Travel Policy",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed deterministic retrieval benchmark data")
    parser.add_argument("--api-url", default="http://api:8000")
    parser.add_argument("--documents", type=Path, default=Path("/samples"))
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    async with httpx.AsyncClient(base_url=args.api_url, timeout=60) as client:
        workspaces = (await client.get("/api/v1/workspaces?limit=100")).json()["items"]
        workspace = next(
            (item for item in workspaces if item["slug"] == "retrieval-benchmark"),
            None,
        )
        if workspace is None:
            response = await client.post(
                "/api/v1/workspaces",
                json={"name": "Retrieval Benchmark", "slug": "retrieval-benchmark"},
            )
            response.raise_for_status()
            workspace = response.json()
        listing = (
            await client.get(f"/api/v1/workspaces/{workspace['id']}/documents?limit=100")
        ).json()["items"]
        by_filename = {item["original_filename"]: item for item in listing}
        for filename, title in FIXTURES.items():
            document = by_filename.get(filename)
            if document is None:
                path = args.documents / filename
                with path.open("rb") as stream:
                    response = await client.post(
                        f"/api/v1/workspaces/{workspace['id']}/documents/upload",
                        data={"title": title},
                        files={"file": (filename, stream, "text/plain")},
                    )
                response.raise_for_status()
                document = response.json()
            response = await client.post(
                f"/api/v1/workspaces/{workspace['id']}/documents/{document['id']}/index",
                json={"force": False},
            )
            response.raise_for_status()
        print(workspace["id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
