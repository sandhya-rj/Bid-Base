"""Company profile, evidence document vault, certification, and capability models."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import GUID, Base, EmbeddingVector, TimestampMixin, UUIDMixin


class CompanyProfile(Base, UUIDMixin, TimestampMixin):
    """Registered supplier legal entity and procurement profile."""

    __tablename__ = "company_profiles"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    uei: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    cage_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sam_registered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sam_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    annual_turnover_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    naics_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    psc_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    set_aside_eligibilities: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    services: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    capabilities_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    geographies: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    exclusion_flags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(384),
        nullable=True,
    )

    documents: Mapped[list["EvidenceDocument"]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
    )
    certifications: Mapped[list["CompanyCertification"]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
    )
    capabilities: Mapped[list["CompanyCapability"]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
    )


class EvidenceDocument(Base, UUIDMixin, TimestampMixin):
    """Uploaded supplier evidence file with SHA-256 hash and expiry tracking."""

    __tablename__ = "evidence_documents"

    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    issued_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        default="verified",
        nullable=False,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )

    company: Mapped["CompanyProfile"] = relationship(back_populates="documents")


class CompanyCertification(Base, UUIDMixin, TimestampMixin):
    """Supplier certification linked to an evidence document."""

    __tablename__ = "company_certifications"

    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    cert_name: Mapped[str] = mapped_column(String(255), nullable=False)
    cert_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    issued_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    company: Mapped["CompanyProfile"] = relationship(back_populates="certifications")


class CompanyCapability(Base, UUIDMixin, TimestampMixin):
    """Supplier capability or past performance record linked to evidence."""

    __tablename__ = "company_capabilities"

    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    naics_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    past_performance_value_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2),
        nullable=True,
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(384),
        nullable=True,
    )

    company: Mapped["CompanyProfile"] = relationship(back_populates="capabilities")
