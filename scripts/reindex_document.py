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


async def main() -> int:
    parser = argparse.ArgumentParser(description="Re-index a single document by enqueueing a processing job.")
    parser.add_argument("document_id", type=str, help="UUID of document to re-index.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect document without enqueueing job.")
    args = parser.parse_args()

    doc_id = UUID(args.document_id)
    settings = get_settings()

    async with async_session_factory() as session:
        doc_repo = DocumentRepository(session)
        job_repo = DocumentProcessingJobRepository(session)
        outbox_repo = DocumentOutboxRepository(session)

        doc = await doc_repo.get_by_id(doc_id)
        if doc is None:
            print(f"[ERROR] Document {doc_id} not found.")
            await dispose_database_engine()
            return 1

        if not args.dry_run:
            from app.models.document_processing_job import JobStatus, JobType
            from app.models.document import DocumentStatus

            job = await job_repo.create(
                {
                    "workspace_id": doc.workspace_id,
                    "document_id": doc.id,
                    "job_type": JobType.REINDEX,
                    "status": JobStatus.QUEUED,
                    "current_stage": "queued",
                    "progress_percent": 0,
                    "attempt_count": 0,
                    "max_attempts": 3,
                    "input_checksum": doc.checksum,
                }
            )

            outbox = await outbox_repo.create(
                workspace_id=doc.workspace_id,
                document_id=doc.id,
                job_id=job.id,
                event_type="document.reindex",
                payload_json={
                    "workspace_id": str(doc.workspace_id),
                    "document_id": str(doc.id),
                    "job_id": str(job.id),
                    "processing_version": "v1",
                },
            )

            await doc_repo.update_status(doc, DocumentStatus.QUEUED)
            await session.commit()

            if settings.background_jobs_enabled:
                await OutboxDispatcher(session, settings).dispatch(outbox)

            job_id_str = str(job.id)
        else:
            job_id_str = "DRY-RUN-NO-JOB"

    print(
        f"[REINDEX DOCUMENT SUMMARY]\n"
        f"  Document ID  : {doc_id}\n"
        f"  Document Title: {doc.title}\n"
        f"  Created Job  : {job_id_str}\n"
        f"  Dry Run Mode : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
