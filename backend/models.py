from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    ForeignKey,
    DateTime
)

from sqlalchemy.orm import relationship

from datetime import datetime

from database import Base


# ============================================================
# TENDER
# ============================================================

class Tender(Base):

    __tablename__ = "tenders"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    tender_id = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    title = Column(
        String,
        nullable=False
    )

    filename = Column(
        String,
        nullable=False
    )

    classification = Column(
        String,
        default="General"
    )

    description = Column(
        Text,
        nullable=True
    )

    pages = Column(
        Integer,
        default=0
    )

    full_text = Column(
        Text,
        nullable=True
    )

    requirements_count = Column(
        Integer,
        default=0
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    # Tender → Requirements
    requirements = relationship(
        "TenderRequirement",
        back_populates="tender",
        cascade="all, delete-orphan"
    )

    # Tender → Bidders
    bidders = relationship(
        "Bidder",
        back_populates="tender",
        cascade="all, delete-orphan"
    )


# ============================================================
# TENDER REQUIREMENT
# ============================================================

class TenderRequirement(Base):

    __tablename__ = "tender_requirements"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    requirement_id = Column(
        String,
        nullable=False
    )

    tender_id = Column(
        Integer,
        ForeignKey("tenders.id"),
        nullable=False
    )

    title = Column(
        String,
        nullable=True
    )

    description = Column(
        Text,
        nullable=True
    )

    category = Column(
        String,
        nullable=True
    )

    requirement_type = Column(
        String,
        nullable=True
    )

    value = Column(
        Text,
        nullable=True
    )

    tender = relationship(
        "Tender",
        back_populates="requirements"
    )


# ============================================================
# BIDDER
# ============================================================

class Bidder(Base):

    __tablename__ = "bidders"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    bidder_id = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    tender_id = Column(
        Integer,
        ForeignKey("tenders.id"),
        nullable=False,
        index=True
    )

    filename = Column(
        String,
        nullable=False
    )

    document_name = Column(
        String,
        nullable=True
    )

    pages = Column(
        Integer,
        default=0
    )

    text = Column(
        Text,
        nullable=True
    )

    status = Column(
        String,
        default="PENDING"
    )

    qualification_status = Column(
        String,
        default="PENDING"
    )

    qualification_percentage = Column(
        Float,
        default=0
    )

    compliant = Column(
        Integer,
        default=0
    )

    non_compliant = Column(
        Integer,
        default=0
    )

    review = Column(
        Integer,
        default=0
    )

    pending = Column(
        Integer,
        default=0
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    # Bidder → Tender
    tender = relationship(
        "Tender",
        back_populates="bidders"
    )

    # Bidder → Verification results
    verification_results = relationship(
        "VerificationResult",
        back_populates="bidder",
        cascade="all, delete-orphan"
    )


# ============================================================
# VERIFICATION RESULT
# ============================================================

class VerificationResult(Base):

    __tablename__ = "verification_results"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    bidder_id = Column(
        Integer,
        ForeignKey("bidders.id"),
        nullable=False,
        index=True
    )

    requirement_id = Column(
        String,
        nullable=False
    )

    status = Column(
        String,
        default="PENDING"
    )

    remarks = Column(
        Text,
        nullable=True
    )

    evidence_found = Column(
        Text,
        nullable=True
    )

    bidder = relationship(
        "Bidder",
        back_populates="verification_results"
    )