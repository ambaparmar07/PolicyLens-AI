from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.answers.models import EvidenceContext, GroundedAnswerOutput
from app.models.answer import AnswerCitation, AnswerClaim, AnswerRequest, AnswerStatus


class AnswerRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_processing(
        self,
        *,
        workspace_id: UUID,
        question: str,
        retrieval_strategy: str,
        created_by_user_id: UUID | None = None,
    ) -> AnswerRequest:
        record = AnswerRequest(
            workspace_id=workspace_id,
            question=question,
            original_query=question,
            retrieval_strategy=retrieval_strategy,
            created_by_user_id=created_by_user_id,
            answer_status=AnswerStatus.PROCESSING,
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def get(self, answer_id: UUID) -> AnswerRequest | None:
        result = await self._session.execute(
            select(AnswerRequest)
            .options(
                selectinload(AnswerRequest.claims).selectinload(AnswerClaim.citations),
                selectinload(AnswerRequest.citations),
            )
            .where(AnswerRequest.id == answer_id)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        workspace_id: UUID,
        *,
        limit: int,
        offset: int,
        status: AnswerStatus | None,
    ) -> tuple[list[AnswerRequest], int]:
        filters = [AnswerRequest.workspace_id == workspace_id]
        if status is not None:
            filters.append(AnswerRequest.answer_status == status)
        result = await self._session.execute(
            select(AnswerRequest)
            .where(*filters)
            .order_by(AnswerRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(
            select(func.count()).select_from(AnswerRequest).where(*filters)
        )
        return list(result.scalars()), total or 0

    async def save_result(
        self,
        record: AnswerRequest,
        *,
        output: GroundedAnswerOutput,
        context: EvidenceContext,
        evidence_status: str,
        search_query: str,
        query_rewritten: bool,
        prompt_version: str,
        model_name: str,
        provider_name: str,
        total_latency_ms: float,
        retrieval_latency_ms: float,
        generation_latency_ms: float,
        validation_latency_ms: float,
        repair_attempted: bool,
    ) -> None:
        record.search_query = search_query
        record.query_rewritten = query_rewritten
        record.evidence_status = evidence_status
        record.answer_status = AnswerStatus(output.status.value)
        record.answer_text = output.answer
        record.prompt_version = prompt_version
        record.model_name = model_name
        record.provider_name = provider_name
        record.total_latency_ms = total_latency_ms
        record.retrieval_latency_ms = retrieval_latency_ms
        record.generation_latency_ms = generation_latency_ms
        record.validation_latency_ms = validation_latency_ms
        record.repair_attempted = repair_attempted
        claim_rows: dict[str, AnswerClaim] = {}
        for index, claim in enumerate(output.claims):
            row = AnswerClaim(
                answer_request_id=record.id,
                claim_index=index,
                claim_text=claim.text,
            )
            self._session.add(row)
            claim_rows[claim.claim_id] = row
        await self._session.flush()
        citation_claims: dict[str, list[AnswerClaim]] = {}
        for claim in output.claims:
            for citation_id in claim.citation_ids:
                citation_claims.setdefault(citation_id, []).append(claim_rows[claim.claim_id])
        for citation_id in output.used_citation_ids:
            source = context.citation_map[citation_id].chunk
            supporting_claims = citation_claims.get(citation_id) or [None]
            for claim_row in supporting_claims:
                self._session.add(
                    AnswerCitation(
                        answer_request_id=record.id,
                        claim_id=claim_row.id if claim_row else None,
                        citation_label=citation_id,
                        chunk_id=source.chunk_id,
                        source_chunk_id=source.chunk_id,
                        document_id=source.document_id,
                        quoted_text=source.text,
                        document_title=source.document_title,
                        original_filename=source.original_filename,
                        section_title=source.section_title,
                        page_start=source.page_start,
                        page_end=source.page_end,
                        chunk_index=source.chunk_index,
                        relevance_score=source.relevance_score,
                        reranker_score=source.reranker_score,
                        retrieval_method=source.retrieval_method,
                    )
                )
        await self._session.flush()

    async def save_failure(self, record: AnswerRequest, error_code: str) -> None:
        record.answer_status = AnswerStatus.FAILED
        record.error_code = error_code
        await self._session.flush()
