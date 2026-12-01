"""Authentication, workspace provisioning, and RBAC management endpoints."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_membership, require_roles
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import RoleEnum, User, Workspace, WorkspaceMembership
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserMeResponse,
    WorkspaceInviteRequest,
    WorkspaceMemberRoleUpdate,
    WorkspaceMembershipOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "workspace"


async def _unique_slug(db: AsyncSession, base_name: str) -> str:
    base = _slugify(base_name)
    candidate = base
    suffix = 1
    while True:
        existing = await db.execute(select(Workspace.id).where(Workspace.slug == candidate))
        if existing.scalar_one_or_none() is None:
            return candidate
        suffix += 1
        candidate = f"{base}-{suffix}"


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Register a company admin and provision an isolated Bid Base workspace."""
    existing = await db.execute(select(User.id).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    await db.flush()

    slug = await _unique_slug(db, payload.workspace_name)
    workspace = Workspace(
        name=payload.workspace_name.strip(),
        slug=slug,
        owner_id=user.id,
    )
    db.add(workspace)
    await db.flush()

    membership = WorkspaceMembership(
        workspace_id=workspace.id,
        user_id=user.id,
        role=RoleEnum.ADMIN.value,
    )
    db.add(membership)
    await db.commit()

    token = create_access_token(
        subject=str(user.id),
        workspace_id=str(workspace.id),
        role=membership.role,
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        workspace_id=workspace.id,
        role=membership.role,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing user and return a workspace-scoped JWT."""
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    mem_result = await db.execute(
        select(WorkspaceMembership)
        .where(WorkspaceMembership.user_id == user.id)
        .order_by(WorkspaceMembership.created_at.asc())
    )
    membership = mem_result.scalars().first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User has no active workspace memberships",
        )

    token = create_access_token(
        subject=str(user.id),
        workspace_id=str(membership.workspace_id),
        role=membership.role,
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        workspace_id=membership.workspace_id,
        role=membership.role,
    )


@router.get("/me", response_model=UserMeResponse)
async def me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMeResponse:
    """Return the authenticated user's profile and workspace RBAC memberships."""
    rows = (
        await db.execute(
            select(WorkspaceMembership, Workspace)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(WorkspaceMembership.user_id == current_user.id)
        )
    ).all()

    workspaces = [
        WorkspaceMembershipOut(
            workspace_id=ws.id,
            workspace_name=ws.name,
            user_id=current_user.id,
            email=current_user.email,
            full_name=current_user.full_name,
            role=mem.role,
        )
        for mem, ws in rows
    ]
    return UserMeResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        workspaces=workspaces,
    )


@router.get(
    "/workspaces/{workspace_id}/members",
    response_model=list[WorkspaceMembershipOut],
)
async def list_workspace_members(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMembershipOut]:
    """List all members and RBAC roles in a workspace."""
    rows = (
        await db.execute(
            select(WorkspaceMembership, Workspace, User)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at.asc())
        )
    ).all()

    return [
        WorkspaceMembershipOut(
            workspace_id=ws.id,
            workspace_name=ws.name,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=mem.role,
        )
        for mem, ws, u in rows
    ]


@router.post(
    "/workspaces/{workspace_id}/members",
    response_model=WorkspaceMembershipOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_workspace_member(
    workspace_id: uuid.UUID,
    payload: WorkspaceInviteRequest,
    _admin: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMembershipOut:
    """Admin-only endpoint to provision or add a member with an RBAC role."""
    ws_result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = ws_result.scalar_one_or_none()
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    user_result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = user_result.scalar_one_or_none()
    if user is None:
        user = User(
            email=payload.email.lower(),
            full_name=payload.full_name.strip(),
            hashed_password=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        await db.flush()

    existing_mem = await db.execute(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.user_id == user.id,
        )
    )
    if existing_mem.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace",
        )

    membership = WorkspaceMembership(
        workspace_id=workspace_id,
        user_id=user.id,
        role=payload.role.value,
    )
    db.add(membership)
    await db.commit()

    return WorkspaceMembershipOut(
        workspace_id=workspace.id,
        workspace_name=workspace.name,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
    )


@router.patch(
    "/workspaces/{workspace_id}/members/{user_id}",
    response_model=WorkspaceMembershipOut,
)
async def update_workspace_member_role(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: WorkspaceMemberRoleUpdate,
    _admin: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMembershipOut:
    """Admin-only endpoint to change an existing workspace member's RBAC role."""
    row = (
        await db.execute(
            select(WorkspaceMembership, Workspace, User)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")

    membership, workspace, user = row
    membership.role = payload.role.value
    await db.commit()

    return WorkspaceMembershipOut(
        workspace_id=workspace.id,
        workspace_name=workspace.name,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
    )
