from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.auth.permissions import Permission
from app.conversations.resolver import create_conversation_query_resolver
from app.core.config import get_settings
from app.core.exceptions import DebugEndpointDisabledError
from app.embeddings.factory import create_embedding_provider
from app.llm.factory import create_llm_provider
from app.query_rewrite.factory import create_query_rewriter
from app.reranking.factory import create_reranker
from app.schemas.conversation import (
    ConversationAskRequest,
    ConversationAskResponse,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageListResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.services.audit import AuditService
from app.services.authorization import AuthorizationService
from app.services.conversation import ConversationService
from app.services.conversational_answer import ConversationalAnswerService
from app.services.grounded_answer import GroundedAnswerService
from app.services.retrieval import RetrievalService
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(
    prefix="/workspaces/{workspace_id}/conversations",
    dependencies=[Depends(authorize_workspace_route)],
)


def _conversation_service(session: DatabaseSession) -> ConversationService:
    return ConversationService(session, get_settings())


def _answer_service(session: DatabaseSession) -> ConversationalAnswerService:
    settings = get_settings()
    retrieval = RetrievalService(
        session,
        create_embedding_provider(settings),
        create_weaviate_repository(settings),
        create_query_rewriter(settings),
        create_reranker(settings),
        settings,
    )
    grounded = GroundedAnswerService(
        session,
        retrieval,
        create_llm_provider(settings),
        settings,
    )
    return ConversationalAnswerService(
        session,
        grounded,
        create_conversation_query_resolver(settings),
        settings,
    )


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    workspace_id: UUID,
    payload: ConversationCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    conversation = await _conversation_service(session).create(
        workspace_id, payload, created_by_user_id=user.id
    )
    return ConversationService.to_response(conversation)


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationListResponse:
    return await _conversation_service(session).list(workspace_id, limit=limit, offset=offset)


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    session: DatabaseSession,
) -> ConversationDetailResponse:
    conversation = await _conversation_service(session).get(workspace_id, conversation_id)
    answers = _answer_service(session)
    try:
        messages = await answers.list_messages(workspace_id, conversation_id, limit=100, offset=0)
    finally:
        await answers.close()
    return ConversationDetailResponse(
        **ConversationService.to_response(conversation).model_dump(),
        messages=messages.items,
    )


@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: ConversationUpdate,
    session: DatabaseSession,
    user: CurrentUser,
) -> ConversationResponse:
    service = _conversation_service(session)
    conversation = await service.get(workspace_id, conversation_id)
    await AuthorizationService(session).check_conversation_access(
        user,
        workspace_id,
        conversation,
        Permission.CONVERSATION_UPDATE,
        require_creator_for_member=True,
    )
    conversation = await service.update(
        workspace_id, conversation_id, payload
    )
    return ConversationService.to_response(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> Response:
    service = _conversation_service(session)
    conversation = await service.get(workspace_id, conversation_id)
    await AuthorizationService(session).check_conversation_access(
        user,
        workspace_id,
        conversation,
        Permission.CONVERSATION_DELETE,
        require_creator_for_member=True,
    )
    await service.soft_delete(workspace_id, conversation_id)
    await AuditService(session, get_settings()).record(
        action="conversation.delete",
        resource_type="conversation",
        resource_id=conversation_id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationAskResponse,
)
async def ask_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: ConversationAskRequest,
    session: DatabaseSession,
) -> ConversationAskResponse:
    service = _answer_service(session)
    try:
        return await service.ask(workspace_id, conversation_id, payload)
    finally:
        await service.close()


@router.post(
    "/{conversation_id}/messages/debug",
    response_model=ConversationAskResponse,
)
async def debug_conversation(
    workspace_id: UUID,
    conversation_id: UUID,
    payload: ConversationAskRequest,
    session: DatabaseSession,
) -> ConversationAskResponse:
    if not get_settings().enable_debug_endpoints:
        raise DebugEndpointDisabledError
    values = payload.model_dump()
    values["include_debug"] = True
    service = _answer_service(session)
    try:
        return await service.ask(workspace_id, conversation_id, ConversationAskRequest(**values))
    finally:
        await service.close()


@router.get(
    "/{conversation_id}/messages",
    response_model=ConversationMessageListResponse,
)
async def list_conversation_messages(
    workspace_id: UUID,
    conversation_id: UUID,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationMessageListResponse:
    service = _answer_service(session)
    try:
        return await service.list_messages(
            workspace_id, conversation_id, limit=limit, offset=offset
        )
    finally:
        await service.close()
