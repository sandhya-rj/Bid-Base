"""Pydantic schemas for Stage 3 ranked matches and Stage 4 qualification & Go/No-Go."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.services.rules.eligibility import RuleEvaluation


class RankedOpportunityOut(BaseModel):
    """Ranked opportunity item combining hybrid semantic score and hard eligibility rules."""

    opportunity_id: uuid.UUID
    notice_id: str
    solicitation_number: str | None
    title: str
    agency_name: str | None
    naics_code: str | None
    set_aside_code: str | None
    set_aside_label: str | None
    response_deadline: datetime | None
    estimated_value_usd: Decimal | None
    is_vehicle_ceiling: bool
    ui_link: str | None
    semantic_score_100: Decimal
    rrf_score: Decimal
    bm25_rank: int
    dense_rank: int
    rerank_score: Decimal
    reranker_model: str
    eligible: bool
    overall_status: str
    hard_failures: list[RuleEvaluation] = Field(default_factory=list)
    warnings: list[RuleEvaluation] = Field(default_factory=list)
    passed_rules: list[RuleEvaluation] = Field(default_factory=list)
    bookmarked: bool = False
    pursuit_stage: str = "new"
    go_no_go_decision: str | None = None


class PursuitBookmarkRequest(BaseModel):
    """Toggle bookmark flag on an opportunity pursuit."""

    bookmarked: bool


class GoNoGoDecisionRequest(BaseModel):
    """Human Go/No-Go decision request."""

    decision: str = Field(pattern="^(pursue|hold|no_bid)$")
    rationale: str = Field(default="", max_length=2000)


class PursuitOut(BaseModel):
    """Serialized pursuit with Convergence Guard qualification report."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    opportunity_id: uuid.UUID
    company_id: uuid.UUID | None
    stage: str
    bookmarked: bool
    go_no_go_decision: str | None
    decision_rationale: str
    decision_at: datetime | None
    semantic_score: Decimal | None
    rrf_score: Decimal | None
    eligible: bool | None
    eligibility_json: dict[str, Any]
    convergence_branch: str | None
    confidence_score: Decimal | None
    justification_report_json: dict[str, Any]
    locked_audit_hash: str | None
    created_at: datetime
    updated_at: datetime
