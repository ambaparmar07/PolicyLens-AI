import asyncio

from sqlalchemy import select

from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.models.document import Document
from app.models.workspace import Workspace

SAMPLE_DOCUMENTS = (
    {
        "original_filename": "employee-handbook.pdf",
        "title": "Employee Handbook",
        "file_extension": "pdf",
        "mime_type": "application/pdf",
        "checksum": "seed-employee-handbook-v1",
        "file_size_bytes": 245_760,
    },
    {
        "original_filename": "remote-work-policy.docx",
        "title": "Remote Work Policy",
        "file_extension": "docx",
        "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "checksum": "seed-remote-work-policy-v1",
        "file_size_bytes": 86_016,
    },
)


async def seed() -> None:
    async with AsyncSessionFactory() as session:
        workspace = await session.scalar(
            select(Workspace).where(Workspace.slug == "policylens-demo")
        )
        if workspace is None:
            workspace = Workspace(
                name="PolicyLens Demo",
                slug="policylens-demo",
                description="Sample workspace for local development.",
            )
            session.add(workspace)
            await session.flush()

        for values in SAMPLE_DOCUMENTS:
            existing = await session.scalar(
                select(Document).where(
                    Document.workspace_id == workspace.id,
                    Document.checksum == values["checksum"],
                )
            )
            if existing is None:
                session.add(Document(workspace_id=workspace.id, **values))

        await session.commit()
        print(f"Seed complete: workspace={workspace.slug}")


async def main() -> None:
    try:
        await seed()
    finally:
        await dispose_database_engine()


if __name__ == "__main__":
    asyncio.run(main())
