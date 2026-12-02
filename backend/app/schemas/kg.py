"""Pydantic schemas for Canonical Knowledge Graph, ER HITL Queue, Conflicts, Quality, and GraphRAG."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class NodeUpdateRequest(BaseModel):
    label: str | None = None
    verification_status: Literal["UNVERIFIED", "AUTO_VERIFIED", "HUMAN_VERIFIED", "CONFLICTED", "REJECTED"] | None = None
    properties: dict[str, Any] | None = None


class ResolutionDecisionRequest(BaseModel):
    action: Literal["merge", "keep_separate", "link_parent_subsidiary"]
    rationale: str = Field(min_length=3, max_length=500)


class EntityResolutionCandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_node_id: uuid.UUID
    target_node_id: uuid.UUID
    entity_type: str
    match_probability: Decimal
    feature_weights_json: dict[str, Any]
    status: str
    resolution_action: str | None
    rationale: str | None
    resolved_at: datetime | None


class ConflictResolutionRequest(BaseModel):
    choice: Literal["accept_left", "accept_right", "mark_resolved"]
    rationale: str = Field(min_length=3, max_length=500)


class KnowledgeConflictOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conflict_type: str
    field_name: str
    left_node_id: uuid.UUID | None
    right_node_id: uuid.UUID | None
    left_value: str
    right_value: str
    left_provenance_json: dict[str, Any]
    right_provenance_json: dict[str, Any]
    status: str
    resolution_choice: str | None
    rationale: str | None
    resolved_at: datetime | None


class GraphRagQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    max_hops: int = Field(default=2, ge=1, le=4)
