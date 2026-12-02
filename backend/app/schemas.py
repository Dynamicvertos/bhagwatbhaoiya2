from datetime import date, datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    user_id: str
    username: str
    full_name: str
    role_name: str
    status: str

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=6)
    role_name: str


class RecordUpdate(BaseModel):
    parcel_reference: Optional[str] = None
    recorded_party_name: Optional[str] = None
    locality_code: Optional[str] = None
    area_value: Optional[float] = None
    area_unit: Optional[str] = None
    document_date: Optional[date] = None
    transaction_date: Optional[date] = None
    change_reason: Optional[str] = "Operator correction"


class ReviewDecisionRequest(BaseModel):
    decision: str  # APPROVED, REJECTED, RETURNED
    comments: Optional[str] = ""


class DuplicateResolutionRequest(BaseModel):
    resolution: str  # SAME_RECORD, RELATED_RECORD, NOT_A_DUPLICATE


class ValidationResultOut(BaseModel):
    result_id: str
    rule_id: str
    rule_category: str
    field_name: Optional[str]
    severity: str
    message: str
    checked_at: datetime

    class Config:
        from_attributes = True


class DuplicateCandidateOut(BaseModel):
    candidate_id: str
    record_id: str
    matched_record_id: str
    similarity_score: float
    reason: str
    resolution: str

    class Config:
        from_attributes = True


class LandRecordOut(BaseModel):
    record_id: str
    source_document_id: str
    parcel_reference: Optional[str]
    recorded_party_name: Optional[str]
    locality_code: Optional[str]
    area_value: Optional[float]
    area_unit: Optional[str]
    document_date: Optional[date]
    transaction_date: Optional[date]
    ocr_confidence: Optional[float]
    record_status: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    validation_results: List[ValidationResultOut] = []

    class Config:
        from_attributes = True


class AuditLogOut(BaseModel):
    audit_id: str
    user_id: Optional[str]
    username: Optional[str]
    action: str
    entity_type: str
    entity_id: Optional[str]
    outcome: str
    timestamp: datetime
    event_detail: Any

    class Config:
        from_attributes = True
