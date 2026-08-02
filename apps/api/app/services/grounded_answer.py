import json
import re
import time
from dataclasses import dataclass
from uuid import UUID

import structlog
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers.completeness import AnswerCompletenessValidator
from app.answers.context import EvidenceContextBuilder, detect_injection_warnings
from app.answers.models import (
    ConfidenceLabel,
    EvidenceContext,
    GroundedAnswerOutput,
    GroundedAnswerStatus,
)
from app.answers.prompts import PromptLoader
from app.answers.question_analysis import (
    DeterministicQuestionDecomposer,
    QuestionPlan,
    extract_attributes,
)
from app.answers.validation import CitationValidator, DeterministicGroundednessValidator
from app.core.config import Settings
from app.core.exceptions import (
    AnswerGenerationFailedError,
    AnswerNotFoundError,
    ApplicationError,
    CitationValidationFailedError,
    DebugEndpointDisabledError,
    GroundednessValidationFailedError,
    InvalidStructuredResponseError,
    WorkspaceNotFoundError,
)
from app.llm.base import LLMProvider
from app.models.answer import AnswerRequest, AnswerStatus
from app.repositories.answer import AnswerRepository
from app.repositories.workspace import WorkspaceRepository
from app.retrieval.models import EvidenceStatus
from app.schemas.answer import (
    AnswerCitationResponse,
    AnswerClaimResponse,
    AnswerHistoryListResponse,
    AnswerLatencyResponse,
    GroundedAnswerResponse,
)
from app.services.retrieval import RetrievalResponse, RetrievalService

logger = structlog.get_logger(__name__)
REFUSAL_TEXT = "I could not find enough evidence in the provided documents to answer this question."


def _plan_debug(plan: QuestionPlan, responses: list[RetrievalResponse]) -> dict[str, object]:
    return {
        "is_compound": plan.is_compound,
        "method": plan.decomposition_method,
        "confidence": plan.confidence,
        "required_answer_parts": list(plan.required_answer_parts),
        "sub_questions": [
            {
                "part_id": part.part_id,
                "question": part.question,
                "expected_type": part.expected_type.value,
                "evidence_status": responses[index].evidence_status,
                "supporting_chunk_ids": [
                    str(item.chunk_id) for item in responses[index].supporting_results
                ],
            }
            for index, part in enumerate(plan.parts)
        ],
    }


def _best_conflict_sentence(question: str, text: str) -> str:
    requested = extract_attributes(question)
    sentences = [
        item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", text) if item.strip()
    ]
    aligned = [item for item in sentences if not requested or requested & extract_attributes(item)]
    values = [item for item in aligned if re.search(r"\d", item)]
    return (values or aligned or sentences or [text.strip()])[0]


@dataclass(slots=True)
class GenerationTimings:
    retrieval_ms: float = 0
    generation_ms: float = 0
    validation_ms: float = 0


class GroundedAnswerService:
    def __init__(
        self,
        session: AsyncSession,
        retrieval: RetrievalService,
        llm: LLMProvider,
        settings: Settings,
        *,
        prompts: PromptLoader | None = None,
    ) -> None:
        self._session = session
        self._retrieval = retrieval
        self._llm = llm
        self._settings = settings
        self._prompts = prompts or PromptLoader()
        self._citations = CitationValidator(settings)
        self._groundedness = DeterministicGroundednessValidator()
        self._completeness = AnswerCompletenessValidator()
        self._decomposer = DeterministicQuestionDecomposer(
            enabled=settings.question_decomposition_enabled,
            max_parts=settings.question_decomposition_max_parts,
        )

    async def answer(
        self,
        workspace_id: UUID,
        *,
        question: str,
        retrieval_strategy: object,
        document_ids: list[UUID],
        rewrite_query: bool | None,
        result_limit: int,
        allow_weak_evidence: bool | None,
        include_debug: bool,
        created_by_user_id: UUID | None = None,
    ) -> GroundedAnswerResponse:
        if include_debug and not self._settings.enable_debug_endpoints:
            raise DebugEndpointDisabledError
        if await WorkspaceRepository(self._session).get_by_id(workspace_id) is None:
            raise WorkspaceNotFoundError
        normalized_question = question.strip()
        strategy_value = getattr(retrieval_strategy, "value", str(retrieval_strategy))
        repository = AnswerRepository(self._session)
        record = await repository.create_processing(
            workspace_id=workspace_id,
            question=normalized_question,
            retrieval_strategy=strategy_value,
            created_by_user_id=created_by_user_id,
        )
        record_id = record.id
        await self._session.commit()
        started = time.perf_counter()
        timings = GenerationTimings()
        try:
            retrieval_started = time.perf_counter()
            plan = self._decomposer.decompose(normalized_question)
            retrieval = await self._retrieve_for_plan(
                workspace_id,
                plan=plan,
                retrieval_strategy=retrieval_strategy,
                result_limit=result_limit,
                document_ids=document_ids,
                rewrite_query=rewrite_query,
            )
            timings.retrieval_ms = self._elapsed(retrieval_started)
            context = EvidenceContextBuilder(self._settings).build(
                retrieval.supporting_results
            )
            output, generation_ms, validation_ms, repaired = await self._decide_and_generate(
                normalized_question,
                retrieval,
                context,
                allow_weak_evidence,
                plan,
            )
            timings.generation_ms = generation_ms
            timings.validation_ms = validation_ms
            total_ms = self._elapsed(started)
            current = await repository.get(record_id)
            if current is None:
                raise AnswerGenerationFailedError
            await repository.save_result(
                current,
                output=output,
                context=context,
                evidence_status=retrieval.evidence_status,
                search_query=retrieval.search_query,
                query_rewritten=retrieval.query_rewritten,
                prompt_version=self._settings.answer_prompt_version,
                model_name=self._llm.model_name,
                provider_name=self._llm.provider_name,
                total_latency_ms=total_ms,
                retrieval_latency_ms=timings.retrieval_ms,
                generation_latency_ms=timings.generation_ms,
                validation_latency_ms=timings.validation_ms,
                repair_attempted=repaired,
            )
            await self._session.commit()
            saved = await repository.get(record_id)
            if saved is None:
                raise AnswerGenerationFailedError
            return self._response(
                saved,
                output,
                retrieval,
                context,
                timings,
                total_ms,
                include_debug,
                repaired,
            )
        except Exception as exception:
            await self._session.rollback()
            try:
                failed = await repository.get(record_id)
                if failed is not None and failed.answer_status is AnswerStatus.PROCESSING:
                    error_code = (
                        exception.code
                        if isinstance(exception, ApplicationError)
                        else "answer_generation_failed"
                    )
                    await repository.save_failure(failed, error_code)
                    await self._session.commit()
            except Exception:
                await self._session.rollback()
                logger.exception("answer_failure_state_write_failed", answer_id=str(record_id))
            if isinstance(exception, ApplicationError):
                raise
            logger.exception("grounded_answer_failed", answer_id=str(record_id))
            raise AnswerGenerationFailedError from exception

    async def _decide_and_generate(
        self,
        question: str,
        retrieval: RetrievalResponse,
        context: EvidenceContext,
        allow_weak: bool | None,
        plan: QuestionPlan,
    ) -> tuple[GroundedAnswerOutput, float, float, bool]:
        evidence = EvidenceStatus(retrieval.evidence_status)
        weak_allowed = (
            self._settings.answer_allow_weak_evidence if allow_weak is None else allow_weak
        )
        if evidence is EvidenceStatus.INSUFFICIENT and not (
            self._settings.answer_call_llm_on_insufficient_evidence
        ):
            return self._refusal(), 0, 0, False
        if evidence is EvidenceStatus.WEAK and not weak_allowed:
            return self._refusal(), 0, 0, False
        if not context.citation_map:
            return self._refusal(), 0, 0, False
        if evidence is EvidenceStatus.CONFLICTING and not (
            self._settings.answer_allow_conflicting_evidence
        ):
            return (
                self._conflict(question, context, retrieval.conflicting_chunk_ids),
                0,
                0,
                False,
            )

        prompt = self._prompts.load("answer", self._settings.answer_prompt_version)
        user_prompt = prompt.render(
            question=question,
            evidence=context.formatted_context,
            allowed_citation_ids=", ".join(context.citation_map),
        )
        generation_started = time.perf_counter()
        raw = await self._llm.generate_structured(
            system_prompt=prompt.system_prompt,
            user_prompt=user_prompt,
            schema_name=prompt.output_schema,
            json_schema=GroundedAnswerOutput.model_json_schema(),
        )
        generation_ms = self._elapsed(generation_started)
        validation_started = time.perf_counter()
        output, repaired = await self._parse_validate_repair(
            raw, user_prompt, context, plan=plan
        )
        if output.status is GroundedAnswerStatus.INSUFFICIENT_EVIDENCE:
            output = self._refusal()
        validation_ms = self._elapsed(validation_started)
        return output, generation_ms, validation_ms, repaired

    async def _parse_validate_repair(
        self,
        raw: dict[str, object],
        original_user_prompt: str,
        context: EvidenceContext,
        *,
        plan: QuestionPlan | None = None,
    ) -> tuple[GroundedAnswerOutput, bool]:
        errors: list[str] = []
        output: GroundedAnswerOutput | None = None
        try:
            output = GroundedAnswerOutput.model_validate(raw)
            errors.extend(self._citations.validate(output, context).errors)
            if self._settings.groundedness_validation_enabled:
                errors.extend(self._groundedness.validate(output, context).errors)
            if plan is not None and self._settings.answer_completeness_validation_enabled:
                errors.extend(self._completeness.validate(output, plan).errors)
        except (ValidationError, TypeError, ValueError):
            errors.append("invalid_structured_output")
        if output is not None and not errors:
            return output, False
        if (
            not self._settings.answer_repair_enabled
            or not self._settings.answer_max_repair_attempts
        ):
            if "invalid_structured_output" in errors:
                raise InvalidStructuredResponseError
            if any("citation" in item or "inline" in item for item in errors):
                raise CitationValidationFailedError
            raise GroundednessValidationFailedError
        repair = self._prompts.load("citation_validation", "v1")
        repaired_raw = await self._llm.generate_structured(
            system_prompt=repair.system_prompt,
            user_prompt=repair.render(
                invalid_output=json.dumps(raw, default=str),
                allowed_citation_ids=", ".join(context.citation_map),
                validation_errors=", ".join(errors),
                original_request=original_user_prompt,
            ),
            schema_name=repair.output_schema,
            json_schema=GroundedAnswerOutput.model_json_schema(),
        )
        try:
            repaired = GroundedAnswerOutput.model_validate(repaired_raw)
        except ValidationError as exception:
            raise InvalidStructuredResponseError from exception
        citation_result = self._citations.validate(repaired, context)
        if not citation_result.valid:
            raise CitationValidationFailedError
        grounded = self._groundedness.validate(repaired, context)
        if self._settings.groundedness_validation_enabled and not grounded.valid:
            raise GroundednessValidationFailedError
        if plan is not None and self._settings.answer_completeness_validation_enabled:
            complete = self._completeness.validate(repaired, plan)
            if not complete.valid and self._settings.answer_completeness_strict:
                raise GroundednessValidationFailedError
        return repaired, True

    @staticmethod
    def _refusal() -> GroundedAnswerOutput:
        return GroundedAnswerOutput(
            status=GroundedAnswerStatus.INSUFFICIENT_EVIDENCE,
            answer=REFUSAL_TEXT,
            claims=[],
            used_citation_ids=[],
            confidence_label=ConfidenceLabel.LOW,
        )

    @staticmethod
    def _conflict(
        question: str,
        context: EvidenceContext,
        conflicting_ids: list[str],
    ) -> GroundedAnswerOutput:
        selected = [
            citation_id
            for citation_id, source in context.citation_map.items()
            if not conflicting_ids or str(source.chunk.chunk_id) in conflicting_ids
        ][:3]
        if len(selected) < 2:
            selected = list(context.citation_map)[:2]
        claims = []
        rendered = ["The documents contain conflicting evidence for this question."]
        for index, citation_id in enumerate(selected, 1):
            source = context.citation_map[citation_id].chunk
            sentence = _best_conflict_sentence(question, source.text)
            claims.append(
                {
                    "claim_id": f"CL{index}",
                    "text": sentence,
                    "citation_ids": [citation_id],
                }
            )
            rendered.append(f"{source.document_title} states: {sentence} [{citation_id}]")
        text = " ".join(rendered)
        return GroundedAnswerOutput(
            status=GroundedAnswerStatus.CONFLICTING_EVIDENCE,
            answer=text,
            claims=claims,
            used_citation_ids=selected,
            confidence_label=ConfidenceLabel.LOW,
            conflict_summary=(
                "The supplied sources disagree; no source was treated as authoritative."
            ),
        )

    def _response(
        self,
        saved: AnswerRequest,
        output: GroundedAnswerOutput,
        retrieval: RetrievalResponse,
        context: EvidenceContext,
        timings: GenerationTimings,
        total_ms: float,
        include_debug: bool,
        repaired: bool,
    ) -> GroundedAnswerResponse:
        citations = []
        for citation_id in output.used_citation_ids:
            source = context.citation_map[citation_id].chunk
            citations.append(
                AnswerCitationResponse(
                    citation_id=citation_id,
                    chunk_id=source.chunk_id,
                    document_id=source.document_id,
                    document_title=source.document_title,
                    original_filename=source.original_filename,
                    section_title=source.section_title,
                    page_start=source.page_start,
                    page_end=source.page_end,
                    chunk_index=source.chunk_index,
                    quoted_text=source.text,
                    relevance_score=source.relevance_score,
                    reranker_score=source.reranker_score,
                    retrieval_method=source.retrieval_method,
                )
            )
        debug = None
        if include_debug:
            debug = {
                "candidate_count": retrieval.candidate_count,
                "selected_chunk_ids": [str(item) for item in context.included_chunk_ids],
                "excluded_chunk_ids": [str(item) for item in context.excluded_chunk_ids],
                "citation_mapping": {
                    key: str(value.chunk.chunk_id) for key, value in context.citation_map.items()
                },
                "evidence_token_count": context.token_count,
                "evidence_truncated": context.truncated,
                "truncation_reason": context.truncation_reason,
                "injection_warnings": context.injection_warnings
                + detect_injection_warnings(saved.question),
                "repair_attempted": repaired,
                "groundedness_status": "validated",
                "question_decomposition": retrieval.debug.get("question_decomposition"),
                "evidence_relevance": retrieval.debug.get("evidence_relevance"),
                "conflict_reasons": retrieval.debug.get("conflict_reasons"),
            }
        return GroundedAnswerResponse(
            id=saved.id,
            status=output.status.value,
            question=saved.question,
            answer=output.answer,
            claims=[
                AnswerClaimResponse(
                    claim_id=claim.claim_id,
                    text=claim.text,
                    citation_ids=claim.citation_ids,
                    answer_part_id=claim.answer_part_id,
                )
                for claim in output.claims
            ],
            citations=citations,
            evidence_status=retrieval.evidence_status,
            conflicting_sources=retrieval.conflicting_chunk_ids,
            retrieval_strategy=retrieval.strategy,
            query_rewritten=retrieval.query_rewritten,
            search_query=retrieval.search_query,
            prompt_version=self._settings.answer_prompt_version,
            model=self._llm.model_name,
            provider=self._llm.provider_name,
            latency=AnswerLatencyResponse(
                total_ms=total_ms,
                retrieval_ms=timings.retrieval_ms,
                generation_ms=timings.generation_ms,
                validation_ms=timings.validation_ms,
            ),
            created_at=saved.created_at,
            debug=debug,
        )

    async def _retrieve_for_plan(
        self,
        workspace_id: UUID,
        *,
        plan: QuestionPlan,
        retrieval_strategy: object,
        result_limit: int,
        document_ids: list[UUID],
        rewrite_query: bool | None,
    ) -> RetrievalResponse:
        responses = [
            await self._retrieval.search(
                workspace_id,
                query=part.question,
                strategy=retrieval_strategy,
                limit=result_limit,
                document_ids=document_ids,
                rewrite_query=rewrite_query,
            )
            for part in plan.parts
        ]
        if len(responses) == 1:
            response = responses[0]
            response.debug["question_decomposition"] = _plan_debug(plan, responses)
            return response
        supporting = []
        all_results = []
        seen_supporting: set[UUID] = set()
        seen_results: set[UUID] = set()
        for response in responses:
            for item in response.supporting_results:
                if item.chunk_id not in seen_supporting:
                    supporting.append(item)
                    seen_supporting.add(item.chunk_id)
            for item in response.results:
                if item.chunk_id not in seen_results:
                    all_results.append(item)
                    seen_results.add(item.chunk_id)
        statuses = {EvidenceStatus(item.evidence_status) for item in responses}
        if EvidenceStatus.CONFLICTING in statuses:
            evidence = EvidenceStatus.CONFLICTING
        elif statuses == {EvidenceStatus.SUFFICIENT}:
            evidence = EvidenceStatus.SUFFICIENT
        else:
            evidence = EvidenceStatus.INSUFFICIENT
        first = responses[0]
        return RetrievalResponse(
            original_query=plan.original_question,
            search_query=" | ".join(item.search_query for item in responses),
            query_rewritten=any(item.query_rewritten for item in responses),
            query_classification="multi_part",
            strategy=first.strategy,
            evidence_status=evidence.value,
            conflicting_chunk_ids=list(
                dict.fromkeys(
                    chunk_id
                    for response in responses
                    for chunk_id in response.conflicting_chunk_ids
                )
            ),
            candidate_count=sum(item.candidate_count for item in responses),
            result_count=len(all_results),
            duration_ms=round(sum(item.duration_ms for item in responses), 2),
            results=all_results,
            supporting_results=supporting,
            debug={
                "question_decomposition": _plan_debug(plan, responses),
                "evidence_relevance": [
                    diagnostic
                    for response in responses
                    for diagnostic in response.debug.get("evidence_relevance", [])
                ],
                "conflict_reasons": [
                    reason
                    for response in responses
                    for reason in response.debug.get("conflict_reasons", [])
                ],
            },
        )

    async def list_history(
        self,
        workspace_id: UUID,
        *,
        limit: int,
        offset: int,
        status: AnswerStatus | None,
    ) -> AnswerHistoryListResponse:
        if await WorkspaceRepository(self._session).get_by_id(workspace_id) is None:
            raise WorkspaceNotFoundError
        items, total = await AnswerRepository(self._session).list(
            workspace_id, limit=limit, offset=offset, status=status
        )
        return AnswerHistoryListResponse(items=items, total=total, limit=limit, offset=offset)

    async def get_history(self, workspace_id: UUID, answer_id: UUID) -> GroundedAnswerResponse:
        saved = await AnswerRepository(self._session).get(answer_id)
        if saved is None or saved.workspace_id != workspace_id:
            raise AnswerNotFoundError
        claims = [
            AnswerClaimResponse(
                claim_id=f"CL{index + 1}",
                text=claim.claim_text,
                citation_ids=sorted({citation.citation_label for citation in claim.citations}),
            )
            for index, claim in enumerate(saved.claims)
        ]
        unique: dict[str, object] = {}
        for citation in saved.citations:
            unique.setdefault(citation.citation_label, citation)
        citations = [
            AnswerCitationResponse(
                citation_id=item.citation_label,
                chunk_id=item.source_chunk_id,
                document_id=item.document_id,
                document_title=item.document_title,
                original_filename=item.original_filename,
                section_title=item.section_title,
                page_start=item.page_start,
                page_end=item.page_end,
                chunk_index=item.chunk_index,
                quoted_text=item.quoted_text,
                relevance_score=item.relevance_score,
                reranker_score=item.reranker_score,
                retrieval_method=item.retrieval_method,
            )
            for item in unique.values()
        ]
        return GroundedAnswerResponse(
            id=saved.id,
            status=saved.answer_status.value,
            question=saved.question,
            answer=saved.answer_text or "",
            claims=claims,
            citations=citations,
            evidence_status=saved.evidence_status or "insufficient",
            conflicting_sources=[],
            retrieval_strategy=saved.retrieval_strategy,
            query_rewritten=saved.query_rewritten,
            search_query=saved.search_query or saved.original_query,
            prompt_version=saved.prompt_version or "",
            model=saved.model_name or "",
            provider=saved.provider_name or "",
            latency=AnswerLatencyResponse(
                total_ms=saved.total_latency_ms or 0,
                retrieval_ms=saved.retrieval_latency_ms or 0,
                generation_ms=saved.generation_latency_ms or 0,
                validation_ms=saved.validation_latency_ms or 0,
            ),
            created_at=saved.created_at,
        )

    async def close(self) -> None:
        await self._retrieval.close()

    @staticmethod
    def _elapsed(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 2)
