from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

import httpx

SLUG = "evaluation-workspace"
TITLES = {
    "api-operations-manual.txt": "API Operations Manual",
    "conflicting-leave-policy.txt": "Conflicting Leave Policy",
    "distractor-benefits-policy.txt": "Distractor Benefits Policy",
    "equipment-policy.txt": "Equipment Policy",
    "leave-policy.md": "Leave Policy",
    "security-incident-policy.txt": "Security Incident Policy",
    "travel-policy.md": "Travel Policy",
    "untrusted-instructions.txt": "Untrusted Instructions",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed isolated PolicyLens evaluation data")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--fixtures", type=Path, default=Path("../../data/evaluation/fixtures"))
    parser.add_argument("--token", default="dev-owner")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


async def request(client: httpx.AsyncClient, method: str, path: str, **kwargs: Any) -> Any:
    response = await client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json() if response.content else None


async def run(args: argparse.Namespace) -> int:
    fixtures_dir = args.fixtures
    if not fixtures_dir.exists():
        fixtures_dir = Path(__file__).resolve().parents[2] / "data" / "evaluation" / "fixtures"
    if args.dry_run:
        print(f"Would seed {len(list(fixtures_dir.glob('*.*')))} fixtures into {SLUG}")
        return 0
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    async with httpx.AsyncClient(
        base_url=args.api_url, timeout=120, headers=headers
    ) as client:
        workspaces = (await request(client, "GET", "/api/v1/workspaces?limit=100"))["items"]
        workspace = next((item for item in workspaces if item["slug"] == SLUG), None)
        if workspace and args.reset:
            documents = (
                await request(
                    client,
                    "GET",
                    f"/api/v1/workspaces/{workspace['id']}/documents?limit=100",
                )
            )["items"]
            for document in documents:
                await request(
                    client,
                    "DELETE",
                    (f"/api/v1/workspaces/{workspace['id']}/documents/{document['id']}"),
                )
        if workspace is None:
            workspace = await request(
                client,
                "POST",
                "/api/v1/workspaces",
                json={
                    "name": "PolicyLens Evaluation",
                    "slug": SLUG,
                    "description": "Deterministic golden-corpus workspace; never production data.",
                },
            )
        workspace_id = workspace["id"]
        existing = (
            await request(client, "GET", f"/api/v1/workspaces/{workspace_id}/documents?limit=100")
        )["items"]
        filenames = {item["original_filename"] for item in existing if item["status"] != "deleted"}
        for path in sorted(fixtures_dir.glob("*.*")):
            if path.name in filenames:
                continue
            mime = "text/markdown" if path.suffix == ".md" else "text/plain"
            with path.open("rb") as source:
                document = await request(
                    client,
                    "POST",
                    f"/api/v1/workspaces/{workspace_id}/documents/upload",
                    files={"file": (path.name, source, mime)},
                    data={"title": TITLES[path.name]},
                )
            doc_id = document["id"]
            doc_url = f"/api/v1/workspaces/{workspace_id}/documents/{doc_id}"
            # Trigger synchronous reprocessing (Celery eager mode
            # cannot use asyncio.run inside the running event loop,
            # so the background task stays queued; /reprocess runs
            # the extraction+chunking pipeline inline).
            reprocess_resp = await client.request(
                "POST", f"{doc_url}/reprocess"
            )
            if reprocess_resp.status_code not in (200, 409):
                reprocess_resp.raise_for_status()
            # Poll until the document reaches ready status
            for _ in range(60):
                doc = await request(client, "GET", doc_url)
                if doc["status"] in ("ready", "searchable"):
                    break
                await asyncio.sleep(2)
            else:
                raise RuntimeError(f"{path.name}: stuck in status {doc['status']}")
            index_url = f"{doc_url}/index"
            for _ in range(10):
                resp = await client.request("POST", index_url, json={"force": False})
                if resp.status_code == 409:
                    await asyncio.sleep(2)
                    continue
                resp.raise_for_status()
                break
            print(f"ready+indexed: {path.name}")
        documents = (
            await request(client, "GET", f"/api/v1/workspaces/{workspace_id}/documents?limit=100")
        )["items"]
        if not documents or any(
            item["status"] not in ("ready", "searchable") for item in documents
        ):
            raise RuntimeError("Evaluation documents did not all reach ready state")
        print(workspace_id)
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
