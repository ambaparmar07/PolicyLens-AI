from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser
from app.auth.permissions import Permission, has_permission
from app.core.config import get_settings
from app.core.exceptions import EvaluationEndpointsDisabledError
from app.repositories.identity import MembershipRepository
from app.schemas.evaluation import (
    EvaluationExampleResponse,
    EvaluationRunCreate,
    EvaluationRunDetailResponse,
    EvaluationRunListResponse,
    EvaluationRunResponse,
)
from app.services.audit import AuditService
from app.services.authorization import AuthorizationService
from app.services.evaluation import EvaluationService

router = APIRouter(prefix="/evaluations")


def _service(session: DatabaseSession) -> EvaluationService:
    settings = get_settings()
    if not settings.enable_evaluation_endpoints:
        raise EvaluationEndpointsDisabledError
    return EvaluationService(session, settings)


@router.post(
    "/runs",
    response_model=EvaluationRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_evaluation_run(
    payload: EvaluationRunCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> EvaluationRunDetailResponse:
    await AuthorizationService(session).require_permission(
        user, payload.workspace_id, Permission.EVALUATION_RUN
    )
    record = await _service(session).execute(
        workspace_id=payload.workspace_id,
        suite=payload.suite,
        baseline_run_id=payload.baseline_run_id,
        fail_on_threshold=payload.fail_on_threshold,
        created_by_user_id=user.id,
    )
    await AuditService(session, get_settings()).record(
        action="evaluation.run",
        resource_type="evaluation_run",
        resource_id=record.id,
        workspace_id=payload.workspace_id,
        actor_user_id=user.id,
        outcome=record.status.value,
    )
    await session.commit()
    return EvaluationRunDetailResponse.model_validate(record)


@router.get("/runs", response_model=EvaluationRunListResponse)
async def list_evaluation_runs(
    session: DatabaseSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EvaluationRunListResponse:
    memberships = await MembershipRepository(session).list_for_user(user.id)
    workspace_ids = [
        membership.workspace_id
        for membership, _workspace in memberships
        if has_permission(membership.role, Permission.EVALUATION_READ)
    ]
    items, total = await _service(session).list(
        limit=limit, offset=offset, workspace_ids=workspace_ids
    )
    return EvaluationRunListResponse(
        items=[EvaluationRunResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}", response_model=EvaluationRunDetailResponse)
async def get_evaluation_run(
    run_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> EvaluationRunDetailResponse:
    record = await _service(session).get(run_id)
    if record.workspace_id is None:
        from app.core.exceptions import EvaluationRunNotFoundError

        raise EvaluationRunNotFoundError
    await AuthorizationService(session).require_permission(
        user, record.workspace_id, Permission.EVALUATION_READ
    )
    return EvaluationRunDetailResponse.model_validate(record)


@router.get(
    "/runs/{run_id}/examples",
    response_model=list[EvaluationExampleResponse],
)
async def get_evaluation_examples(
    run_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> list[EvaluationExampleResponse]:
    record = await _service(session).get(run_id)
    if record.workspace_id is None:
        from app.core.exceptions import EvaluationRunNotFoundError

        raise EvaluationRunNotFoundError
    await AuthorizationService(session).require_permission(
        user, record.workspace_id, Permission.EVALUATION_READ
    )
    return [EvaluationExampleResponse.model_validate(item) for item in record.examples]


@router.get("/baseline", response_model=EvaluationRunResponse)
async def get_evaluation_baseline(
    workspace_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> EvaluationRunResponse:
    await AuthorizationService(session).require_permission(
        user, workspace_id, Permission.EVALUATION_READ
    )
    return EvaluationRunResponse.model_validate(
        await _service(session).baseline(workspace_id)
    )


@router.post("/runs/{run_id}/set-baseline", response_model=EvaluationRunResponse)
async def set_evaluation_baseline(
    run_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> EvaluationRunResponse:
    record = await _service(session).get(run_id)
    if record.workspace_id is None:
        from app.core.exceptions import EvaluationRunNotFoundError

        raise EvaluationRunNotFoundError
    await AuthorizationService(session).require_permission(
        user, record.workspace_id, Permission.EVALUATION_SET_BASELINE
    )
    baseline = await _service(session).set_baseline(run_id)
    await AuditService(session, get_settings()).record(
        action="evaluation.set_baseline",
        resource_type="evaluation_run",
        resource_id=run_id,
        workspace_id=record.workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    return EvaluationRunResponse.model_validate(baseline)
