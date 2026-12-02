import hashlib
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.audit import log_audit
from app.auth import create_access_token, get_current_user, hash_password, require_roles, verify_password
from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import (
    ApprovedLocality,
    AuditLog,
    Document,
    DuplicateCandidate,
    LandRecord,
    RecordVersion,
    Review,
    Role,
    User,
)
from app.schemas import (
    AuditLogOut,
    DuplicateCandidateOut,
    DuplicateResolutionRequest,
    LandRecordOut,
    LoginRequest,
    RecordUpdate,
    ReviewDecisionRequest,
    TokenResponse,
    UserCreate,
    UserOut,
)
from app.seed import seed_database
from app.services.ocr import extract_text_from_document, parse_fields_from_text
from app.services.validation import validate_record

ALLOWED_MIME_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/tiff"}

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.PROJECT_NAME, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "ILRDVS"}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, user_id=None, username=payload.username, action="LOGIN_FAILED", entity_type="USER", outcome="DENIED")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    if user.status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")

    token = create_access_token({"sub": user.user_id, "role": user.role.role_name})
    log_audit(db, user_id=user.user_id, username=user.username, action="LOGIN_SUCCESS", entity_type="USER", entity_id=user.user_id)
    return TokenResponse(
        access_token=token,
        user=UserOut(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_name=user.role.role_name,
            status=user.status,
        ),
    )


@app.post("/api/documents")
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("DEED"),
    source_reference: Optional[str] = Form(None),
    current_user: User = Depends(require_roles(["ADMIN", "OPERATOR"])),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{file.content_type}'. Allowed: PDF, PNG, JPEG, TIFF.")

    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit.")

    file_hash = hashlib.sha256(content).hexdigest()
    ext = os.path.splitext(file.filename or "doc")[1].lower() or ".bin"
    storage_key = f"{uuid.uuid4()}{ext}"
    storage_path = os.path.join(settings.UPLOAD_DIR, storage_key)

    with open(storage_path, "wb") as f:
        f.write(content)

    doc = Document(
        file_name=file.filename or "uploaded_document",
        file_hash=file_hash,
        document_type=document_type.upper(),
        mime_type=file.content_type,
        file_size=len(content),
        storage_key=storage_key,
        source_reference=source_reference,
        upload_user_id=current_user.user_id,
    )
    db.add(doc)
    db.flush()

    record = LandRecord(
        source_document_id=doc.document_id,
        record_status="UPLOADED",
        created_by=current_user.user_id,
    )
    db.add(record)
    db.commit()
    db.refresh(doc)
    db.refresh(record)

    log_audit(
        db,
        user_id=current_user.user_id,
        username=current_user.username,
        action="DOCUMENT_UPLOADED",
        entity_type="DOCUMENT",
        entity_id=doc.document_id,
        event_detail={"file_name": doc.file_name, "record_id": record.record_id},
    )
    return {"document_id": doc.document_id, "record_id": record.record_id, "file_name": doc.file_name, "file_hash": doc.file_hash}


@app.post("/api/documents/{document_id}/process", response_model=LandRecordOut)
def process_document_ocr(
    document_id: str,
    current_user: User = Depends(require_roles(["ADMIN", "OPERATOR"])),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    record = db.query(LandRecord).filter(LandRecord.source_document_id == document_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Associated land record not found.")

    file_path = os.path.join(settings.UPLOAD_DIR, doc.storage_key)
    raw_text, conf, engine_name = extract_text_from_document(file_path, doc.mime_type, doc.file_name)
    doc.ocr_raw_text = raw_text
    doc.ocr_confidence = conf
    doc.ocr_engine = engine_name

    parsed = parse_fields_from_text(raw_text)
    record.parcel_reference = parsed["parcel_reference"]
    record.recorded_party_name = parsed["recorded_party_name"]
    record.locality_code = parsed["locality_code"]
    record.area_value = parsed["area_value"]
    record.area_unit = parsed["area_unit"]
    record.document_date = parsed["document_date"]
    record.ocr_confidence = conf

    validate_record(db, record)
    db.refresh(record)

    log_audit(
        db,
        user_id=current_user.user_id,
        username=current_user.username,
        action="OCR_PROCESSED",
        entity_type="LAND_RECORD",
        entity_id=record.record_id,
        event_detail={"ocr_engine": engine_name, "confidence": conf, "status": record.record_status},
    )
    return record


@app.get("/api/documents/{document_id}")
def get_document_metadata(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "document_id": doc.document_id,
        "file_name": doc.file_name,
        "document_type": doc.document_type,
        "mime_type": doc.mime_type,
        "file_hash": doc.file_hash,
        "ocr_raw_text": doc.ocr_raw_text,
        "ocr_confidence": doc.ocr_confidence,
        "ocr_engine": doc.ocr_engine,
        "upload_time": doc.upload_time,
    }


@app.get("/api/documents/{document_id}/file")
def download_document_file(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = os.path.join(settings.UPLOAD_DIR, doc.storage_key)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Stored file not found on disk.")
    return FileResponse(file_path, media_type=doc.mime_type, filename=doc.file_name)


@app.get("/api/records", response_model=List[LandRecordOut])
def list_records(
    status_filter: Optional[str] = None,
    q: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(LandRecord)
    if current_user.role.role_name == "READ_ONLY":
        query = query.filter(LandRecord.record_status == "APPROVED")
    elif status_filter:
        query = query.filter(LandRecord.record_status == status_filter)

    if q:
        like_q = f"%{q}%"
        query = query.filter(
            (LandRecord.parcel_reference.ilike(like_q))
            | (LandRecord.recorded_party_name.ilike(like_q))
            | (LandRecord.locality_code.ilike(like_q))
        )
    return query.order_by(LandRecord.updated_at.desc()).all()


@app.get("/api/records/{record_id}", response_model=LandRecordOut)
def get_record(
    record_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(LandRecord).filter(LandRecord.record_id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")
    if current_user.role.role_name == "READ_ONLY" and record.record_status != "APPROVED":
        raise HTTPException(status_code=403, detail="Read-only users can only view approved records.")
    return record


@app.put("/api/records/{record_id}", response_model=LandRecordOut)
def update_record(
    record_id: str,
    payload: RecordUpdate,
    current_user: User = Depends(require_roles(["ADMIN", "OPERATOR"])),
    db: Session = Depends(get_db),
):
    record = db.query(LandRecord).filter(LandRecord.record_id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")
    if record.record_status == "APPROVED":
        raise HTTPException(status_code=400, detail="Approved records cannot be edited directly.")

    latest_ver = db.query(RecordVersion).filter(RecordVersion.record_id == record_id).count()
    snapshot = {
        "parcel_reference": record.parcel_reference,
        "recorded_party_name": record.recorded_party_name,
        "locality_code": record.locality_code,
        "area_value": record.area_value,
        "area_unit": record.area_unit,
        "document_date": str(record.document_date) if record.document_date else None,
    }
    db.add(
        RecordVersion(
            record_id=record.record_id,
            version_no=latest_ver + 1,
            field_snapshot=snapshot,
            change_reason=payload.change_reason or "Operator correction",
            changed_by=current_user.user_id,
        )
    )

    for field in ["parcel_reference", "recorded_party_name", "locality_code", "area_value", "area_unit", "document_date", "transaction_date"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(record, field, val)

    validate_record(db, record)
    db.refresh(record)

    log_audit(
        db,
        user_id=current_user.user_id,
        username=current_user.username,
        action="RECORD_UPDATED",
        entity_type="LAND_RECORD",
        entity_id=record.record_id,
        event_detail={"reason": payload.change_reason, "new_status": record.record_status},
    )
    return record


@app.post("/api/records/{record_id}/validate", response_model=LandRecordOut)
def revalidate_record(
    record_id: str,
    current_user: User = Depends(require_roles(["ADMIN", "OPERATOR", "REVIEWER"])),
    db: Session = Depends(get_db),
):
    record = db.query(LandRecord).filter(LandRecord.record_id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")
    validate_record(db, record)
    db.refresh(record)
    return record


@app.post("/api/records/{record_id}/submit", response_model=LandRecordOut)
def submit_for_review(
    record_id: str,
    current_user: User = Depends(require_roles(["ADMIN", "OPERATOR"])),
    db: Session = Depends(get_db),
):
    record = db.query(LandRecord).filter(LandRecord.record_id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")
    if record.record_status == "NEEDS_CORRECTION":
        raise HTTPException(status_code=400, detail="Record has critical validation failures and must be corrected before submission.")
    record.record_status = "UNDER_REVIEW"
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)

    log_audit(db, user_id=current_user.user_id, username=current_user.username, action="SUBMITTED_FOR_REVIEW", entity_type="LAND_RECORD", entity_id=record.record_id)
    return record


@app.post("/api/records/{record_id}/decision", response_model=LandRecordOut)
def record_review_decision(
    record_id: str,
    payload: ReviewDecisionRequest,
    current_user: User = Depends(require_roles(["ADMIN", "REVIEWER"])),
    db: Session = Depends(get_db),
):
    record = db.query(LandRecord).filter(LandRecord.record_id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")

    # Separation of duties (Appendix B - Test Case G)
    if record.created_by == current_user.user_id and current_user.role.role_name != "ADMIN":
        log_audit(
            db,
            user_id=current_user.user_id,
            username=current_user.username,
            action="SELF_APPROVAL_BLOCKED",
            entity_type="LAND_RECORD",
            entity_id=record.record_id,
            outcome="DENIED",
        )
        raise HTTPException(status_code=403, detail="Separation of duties: you cannot approve or review a record you created.")

    decision = payload.decision.upper()
    if decision not in {"APPROVED", "REJECTED", "RETURNED"}:
        raise HTTPException(status_code=400, detail="Decision must be APPROVED, REJECTED, or RETURNED.")

    status_map = {"APPROVED": "APPROVED", "REJECTED": "REJECTED", "RETURNED": "NEEDS_CORRECTION"}
    record.record_status = status_map[decision]
    record.updated_at = datetime.now(timezone.utc)

    db.add(Review(record_id=record.record_id, reviewer_id=current_user.user_id, decision=decision, comments=payload.comments))
    db.commit()
    db.refresh(record)

    log_audit(
        db,
        user_id=current_user.user_id,
        username=current_user.username,
        action=f"REVIEW_{decision}",
        entity_type="LAND_RECORD",
        entity_id=record.record_id,
        event_detail={"comments": payload.comments},
    )
    return record


@app.get("/api/records/{record_id}/duplicates", response_model=List[DuplicateCandidateOut])
def get_duplicates(
    record_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(DuplicateCandidate).filter(DuplicateCandidate.record_id == record_id).all()


@app.post("/api/duplicates/{candidate_id}/resolve", response_model=DuplicateCandidateOut)
def resolve_duplicate(
    candidate_id: str,
    payload: DuplicateResolutionRequest,
    current_user: User = Depends(require_roles(["ADMIN", "REVIEWER"])),
    db: Session = Depends(get_db),
):
    cand = db.query(DuplicateCandidate).filter(DuplicateCandidate.candidate_id == candidate_id).first()
    if not cand:
        raise HTTPException(status_code=404, detail="Duplicate candidate not found.")
    if payload.resolution not in {"SAME_RECORD", "RELATED_RECORD", "NOT_A_DUPLICATE"}:
        raise HTTPException(status_code=400, detail="Invalid resolution.")
    cand.resolution = payload.resolution
    cand.resolved_by = current_user.user_id
    cand.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cand)
    log_audit(db, user_id=current_user.user_id, username=current_user.username, action="DUPLICATE_RESOLVED", entity_type="DUPLICATE_CANDIDATE", entity_id=candidate_id, event_detail={"resolution": payload.resolution})
    return cand


@app.get("/api/audit", response_model=List[AuditLogOut])
def get_audit_logs(
    limit: int = 100,
    current_user: User = Depends(require_roles(["ADMIN", "REVIEWER"])),
    db: Session = Depends(get_db),
):
    return db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit).all()


@app.get("/api/localities")
def list_localities(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(ApprovedLocality).all()


@app.get("/api/stats")
def get_stats(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    records = db.query(LandRecord).all()
    by_status = {}
    for r in records:
        by_status[r.record_status] = by_status.get(r.record_status, 0) + 1
    return {"total_records": len(records), "by_status": by_status}


@app.get("/api/admin/users", response_model=List[UserOut])
def list_users(current_user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    users = db.query(User).all()
    return [
        UserOut(user_id=u.user_id, username=u.username, full_name=u.full_name, role_name=u.role.role_name, status=u.status)
        for u in users
    ]


@app.post("/api/admin/users", response_model=UserOut)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles(["ADMIN"])),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")
    role = db.query(Role).filter(Role.role_name == payload.role_name.upper()).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role name.")
    u = User(
        username=payload.username,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role_id=role.role_id,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    log_audit(db, user_id=current_user.user_id, username=current_user.username, action="USER_CREATED", entity_type="USER", entity_id=u.user_id, event_detail={"role": role.role_name})
    return UserOut(user_id=u.user_id, username=u.username, full_name=u.full_name, role_name=role.role_name, status=u.status)
