from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser
from app.core.config import Settings, get_settings
from app.repositories.identity import MembershipRepository
from app.schemas.identity import CurrentUserResponse
from app.services.membership import membership_response

router = APIRouter(prefix="/users")
SettingsDependency = Annotated[Settings, Depends(get_settings)]


@router.get("/me", response_model=CurrentUserResponse)
async def get_current_user_profile(
    user: CurrentUser,
    session: DatabaseSession,
    settings: SettingsDependency,
) -> CurrentUserResponse:
    rows = await MembershipRepository(session).list_for_user(user.id)
    memberships = [
        membership_response(
            membership,
            user,
            workspace_name=workspace.name,
            workspace_slug=workspace.slug,
        )
        for membership, workspace in rows
    ]
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        status=user.status,
        created_at=user.created_at,
        memberships=memberships,
        development_auth=settings.auth_provider == "development",
    )
