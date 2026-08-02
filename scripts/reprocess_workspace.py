import argparse
import asyncio
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from app.core.config import get_settings
from app.db.session import async_session_factory, dispose_database_engine
from app.repositories.document import DocumentRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.services.outbox_dispatcher import OutboxDispatcher
from app.repositories.document_outbox import DocumentOutboxRepository
from app.models.document_processing_job import JobStatus, JobType
from app.models.document import DocumentStatus


async def main() -> int:
    parser = argparse.ArgumentParser(description="Reprocess all active documents in a workspace.")
    parser.add_argument("workspace_id", type=str, help="UUID of workspace to reprocess.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect workspace documents without enqueueing jobs.")
    args = parser.parse_args()

    ws_id = UUID(args.workspace_id)
    settings = get_settings()
    processed_count = 0

    async with async_session_factory() as session:
        doc_repo = DocumentRepository(session)
        job_repo = DocumentProcessingJobRepository(session)
        outbox_repo = DocumentOutboxRepository(session)
        dispatcher = OutboxDispatcher(session, settings)

        docs, _ = await doc_repo.list(ws_id, limit=500)
        active_docs = [d for d in docs if d.status != DocumentStatus.DELETED]

        for doc in active_docs:
            if not args.dry_run:
                job = await job_repo.create(
                    {
                        "workspace_id": ws_id,
                        "document_id": doc.id,
                        "job_type": JobType.REPROCESS,
                        "status": JobStatus.QUEUED,
                        "current_stage": "queued",
                        "progress_percent": 0,
                        "attempt_count": 0,
                        "max_attempts": 3,
                        "input_checksum": doc.checksum,
                    }
                )

                outbox = await outbox_repo.create(
                    workspace_id=ws_id,
                    document_id=doc.id,
                    job_id=job.id,
                    event_type="document.reprocess",
                    payload_json={
                        "workspace_id": str(ws_id),
                        "document_id": str(doc.id),
                        "job_id": str(job.id),
                        "processing_version": "v1",
                    },
                )

                await doc_repo.update_status(doc, DocumentStatus.QUEUED)
                await session.commit()

                if settings.background_jobs_enabled:
                    await dispatcher.dispatch(outbox)

            processed_count += 1

    print(
        f"[REPROCESS WORKSPACE SUMMARY]\n"
        f"  Workspace ID     : {ws_id}\n"
        f"  Documents Found  : {len(active_docs)}\n"
        f"  Jobs Scheduled   : {processed_count}\n"
        f"  Dry Run Mode     : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
