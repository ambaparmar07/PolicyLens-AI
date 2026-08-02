import argparse
import asyncio
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import exists, select

from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.models.identity import (
    MembershipStatus,
    User,
    WorkspaceMembership,
    WorkspaceRole,
)
from app.models.workspace import Workspace
from app.services.identity import normalize_email


async def bootstrap(args: argparse.Namespace) -> int:
    async with AsyncSessionFactory() as session:
        user = await session.scalar(
            select(User).where(User.external_subject == args.external_subject)
        )
        if user is None:
            user = User(
                external_subject=args.external_subject,
                email=normalize_email(args.email),
                display_name=args.display_name,
            )
            session.add(user)
            await session.flush()
        query = select(Workspace).where(
            ~exists().where(
                WorkspaceMembership.workspace_id == Workspace.id,
                WorkspaceMembership.role == WorkspaceRole.OWNER,
                WorkspaceMembership.status == MembershipStatus.ACTIVE,
            )
        )
        if args.workspace_id:
            query = query.where(Workspace.id == UUID(args.workspace_id))
        workspaces = list(await session.scalars(query))
        for workspace in workspaces:
            print(f"{'Would assign' if args.dry_run else 'Assigning'} {workspace.slug}")
            if not args.dry_run:
                membership = await session.scalar(
                    select(WorkspaceMembership).where(
                        WorkspaceMembership.workspace_id == workspace.id,
                        WorkspaceMembership.user_id == user.id,
                    )
                )
                if membership is None:
                    session.add(
                        WorkspaceMembership(
                            workspace_id=workspace.id,
                            user_id=user.id,
                            role=WorkspaceRole.OWNER,
                            status=MembershipStatus.ACTIVE,
                            joined_at=datetime.now(UTC),
                        )
                    )
                else:
                    membership.role = WorkspaceRole.OWNER
                    membership.status = MembershipStatus.ACTIVE
                    membership.joined_at = membership.joined_at or datetime.now(UTC)
        if args.dry_run:
            await session.rollback()
        else:
            await session.commit()
        print(f"workspaces={len(workspaces)} dry_run={args.dry_run}")
        return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Assign an explicit bootstrap owner to unowned workspaces"
    )
    parser.add_argument("--external-subject", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", default="Bootstrap Owner")
    parser.add_argument("--workspace-id")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


async def main() -> int:
    try:
        return await bootstrap(parse_args())
    finally:
        await dispose_database_engine()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
