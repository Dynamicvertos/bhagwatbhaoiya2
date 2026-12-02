import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Date, Text, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


def gen_uuid():
    return str(uuid.uuid4())


class Role(Base):
    __tablename__ = "roles"
    role_id = Column(String(36), primary_key=True, default=gen_uuid)
    role_name = Column(String(50), unique=True, nullable=False)  # ADMIN, OPERATOR, REVIEWER, READ_ONLY
    permissions = Column(JSON, default=list)
    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"
    user_id = Column(String(36), primary_key=True, default=gen_uuid)
    username = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(String(36), ForeignKey("roles.role_id"), nullable=False)
    status = Column(String(20), default="ACTIVE")  # ACTIVE, INACTIVE
    created_at = Column(DateTime(timezone=True), default=utcnow)

    role = relationship("Role", back_populates="users")


class ApprovedLocality(Base):
    __tablename__ = "approved_localities"
    locality_code = Column(String(50), primary_key=True)
    locality_name = Column(String(150), nullable=False)
    district = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)


class Document(Base):
    __tablename__ = "documents"
    document_id = Column(String(36), primary_key=True, default=gen_uuid)
    file_name = Column(String(255), nullable=False)
    file_hash = Column(String(64), nullable=False, index=True)
    document_type = Column(String(50), nullable=False)  # DEED, MUTATION, REGISTER, TAX_RECEIPT, MAP
    mime_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False)
    storage_key = Column(String(255), nullable=False, unique=True)
    source_reference = Column(String(100), nullable=True)
    upload_user_id = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    upload_time = Column(DateTime(timezone=True), default=utcnow)
    ocr_raw_text = Column(Text, nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    ocr_engine = Column(String(50), nullable=True)

    records = relationship("LandRecord", back_populates="document")


class LandRecord(Base):
    __tablename__ = "land_records"
    record_id = Column(String(36), primary_key=True, default=gen_uuid)
    source_document_id = Column(String(36), ForeignKey("documents.document_id"), nullable=False)
    parcel_reference = Column(String(100), nullable=True, index=True)
    recorded_party_name = Column(String(200), nullable=True)
    locality_code = Column(String(50), nullable=True, index=True)
    area_value = Column(Float, nullable=True)
    area_unit = Column(String(30), nullable=True)
    document_date = Column(Date, nullable=True)
    transaction_date = Column(Date, nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    record_status = Column(String(30), default="UPLOADED", index=True)
    # States: UPLOADED, PROCESSING, NEEDS_CORRECTION, PENDING_REVIEW, READY_FOR_REVIEW, UNDER_REVIEW, APPROVED, REJECTED, ARCHIVED
    created_by = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    document = relationship("Document", back_populates="records")
    versions = relationship("RecordVersion", back_populates="record", order_by="RecordVersion.version_no.desc()")
    validation_results = relationship("ValidationResult", back_populates="record", cascade="all, delete-orphan")
    reviews = relationship("Review", back_populates="record", order_by="Review.decision_time.desc()")


class RecordVersion(Base):
    __tablename__ = "record_versions"
    version_id = Column(String(36), primary_key=True, default=gen_uuid)
    record_id = Column(String(36), ForeignKey("land_records.record_id"), nullable=False)
    version_no = Column(Integer, nullable=False)
    field_snapshot = Column(JSON, nullable=False)
    change_reason = Column(String(255), nullable=True)
    changed_by = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    changed_at = Column(DateTime(timezone=True), default=utcnow)

    record = relationship("LandRecord", back_populates="versions")


class ValidationResult(Base):
    __tablename__ = "validation_results"
    result_id = Column(String(36), primary_key=True, default=gen_uuid)
    record_id = Column(String(36), ForeignKey("land_records.record_id"), nullable=False)
    rule_id = Column(String(50), nullable=False)
    rule_category = Column(String(50), nullable=False)
    field_name = Column(String(50), nullable=True)
    severity = Column(String(20), nullable=False)  # PASS, WARNING, FAIL
    message = Column(String(500), nullable=False)
    checked_at = Column(DateTime(timezone=True), default=utcnow)

    record = relationship("LandRecord", back_populates="validation_results")


class DuplicateCandidate(Base):
    __tablename__ = "duplicate_candidates"
    candidate_id = Column(String(36), primary_key=True, default=gen_uuid)
    record_id = Column(String(36), ForeignKey("land_records.record_id"), nullable=False)
    matched_record_id = Column(String(36), ForeignKey("land_records.record_id"), nullable=False)
    similarity_score = Column(Float, nullable=False)
    reason = Column(String(300), nullable=False)
    resolution = Column(String(30), default="PENDING")  # PENDING, SAME_RECORD, RELATED_RECORD, NOT_A_DUPLICATE
    resolved_by = Column(String(36), ForeignKey("users.user_id"), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class Review(Base):
    __tablename__ = "reviews"
    review_id = Column(String(36), primary_key=True, default=gen_uuid)
    record_id = Column(String(36), ForeignKey("land_records.record_id"), nullable=False)
    reviewer_id = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    decision = Column(String(30), nullable=False)  # APPROVED, REJECTED, RETURNED
    comments = Column(Text, nullable=True)
    decision_time = Column(DateTime(timezone=True), default=utcnow)

    record = relationship("LandRecord", back_populates="reviews")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    audit_id = Column(String(36), primary_key=True, default=gen_uuid)
    user_id = Column(String(36), ForeignKey("users.user_id"), nullable=True)
    username = Column(String(100), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    outcome = Column(String(20), default="SUCCESS")  # SUCCESS, DENIED, ERROR
    timestamp = Column(DateTime(timezone=True), default=utcnow, index=True)
    event_detail = Column(JSON, default=dict)
