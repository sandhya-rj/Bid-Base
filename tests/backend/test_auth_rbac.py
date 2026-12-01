"""Tests for workspace registration, JWT login, and RBAC role enforcement."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_and_rbac_enforcement(api_client: AsyncClient) -> None:
    # 1. Register company admin + workspace
    reg_resp = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@acme-gov.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Admin",
            "workspace_name": "Acme Federal Systems",
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    reg_data = reg_resp.json()
    admin_token = reg_data["access_token"]
    workspace_id = reg_data["workspace_id"]
    assert reg_data["role"] == "admin"

    # 2. Verify /me
    me_resp = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "admin@acme-gov.com"
    assert len(me_data["workspaces"]) == 1
    assert me_data["workspaces"][0]["role"] == "admin"

    # 3. Login valid & invalid
    bad_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@acme-gov.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    good_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@acme-gov.com", "password": "StrongPassword123!"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["workspace_id"] == workspace_id

    # 4. Admin invites Proposal Lead and Approver
    lead_resp = await api_client.post(
        f"/api/v1/auth/workspaces/{workspace_id}/members",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": "lead@acme-gov.com",
            "full_name": "Pat Proposal",
            "password": "LeadPassword123!",
            "role": "proposal_lead",
        },
    )
    assert lead_resp.status_code == 201
    assert lead_resp.json()["role"] == "proposal_lead"

    approver_resp = await api_client.post(
        f"/api/v1/auth/workspaces/{workspace_id}/members",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": "approver@acme-gov.com",
            "full_name": "Alex Approver",
            "password": "ApproverPassword123!",
            "role": "approver",
        },
    )
    assert approver_resp.status_code == 201
    approver_id = approver_resp.json()["user_id"]

    # 5. Proposal Lead logs in and is blocked (403) from admin-only invite / role change
    lead_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "lead@acme-gov.com", "password": "LeadPassword123!"},
    )
    assert lead_login.status_code == 200
    lead_token = lead_login.json()["access_token"]

    forbidden_invite = await api_client.post(
        f"/api/v1/auth/workspaces/{workspace_id}/members",
        headers={"Authorization": f"Bearer {lead_token}"},
        json={
            "email": "unauthorized@acme-gov.com",
            "full_name": "Unauth User",
            "password": "Password123!",
            "role": "capture_manager",
        },
    )
    assert forbidden_invite.status_code == 403

    forbidden_patch = await api_client.patch(
        f"/api/v1/auth/workspaces/{workspace_id}/members/{approver_id}",
        headers={"Authorization": f"Bearer {lead_token}"},
        json={"role": "admin"},
    )
    assert forbidden_patch.status_code == 403

    # 6. Admin lists members and updates role
    list_resp = await api_client.get(
        f"/api/v1/auth/workspaces/{workspace_id}/members",
        headers={"Authorization": f"Bearer {lead_token}"},
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 3
