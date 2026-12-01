"""Pydantic schemas for authentication, workspaces, and RBAC."""

import uuid

from pydantic import BaseModel, EmailStr, Field

from app.models.user import RoleEnum


class RegisterRequest(BaseModel):
    """Company admin and initial workspace registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    workspace_name: str = Field(min_length=2, max_length=255)
    role: RoleEnum = RoleEnum.ADMIN


class LoginRequest(BaseModel):
    """Email/password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """JWT access token and active workspace context."""

    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    workspace_id: uuid.UUID
    role: str


class WorkspaceMembershipOut(BaseModel):
    """Workspace membership detail."""

    workspace_id: uuid.UUID
    workspace_name: str
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str


class UserMeResponse(BaseModel):
    """Authenticated user profile and workspace memberships."""

    id: uuid.UUID
    email: EmailStr
    full_name: str
    workspaces: list[WorkspaceMembershipOut]


class WorkspaceInviteRequest(BaseModel):
    """Admin request to add a user with a specific RBAC role."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: RoleEnum


class WorkspaceMemberRoleUpdate(BaseModel):
    """Admin request to update an existing member's RBAC role."""

    role: RoleEnum
