from datetime import date
import hashlib
from sqlalchemy.orm import Session
from app.models import Role, User, ApprovedLocality, Document, LandRecord, RecordVersion
from app.auth import hash_password
from app.services.validation import validate_record


def seed_database(db: Session):
    if db.query(Role).count() > 0:
        return

    roles = {
        "ADMIN": Role(role_name="ADMIN", permissions=["*"]),
        "OPERATOR": Role(role_name="OPERATOR", permissions=["upload", "edit", "validate", "submit", "read"]),
        "REVIEWER": Role(role_name="REVIEWER", permissions=["review", "approve", "reject", "read"]),
        "READ_ONLY": Role(role_name="READ_ONLY", permissions=["read"]),
    }
    for r in roles.values():
        db.add(r)
    db.flush()

    users = [
        User(username="admin", full_name="System Administrator", password_hash=hash_password("admin123"), role_id=roles["ADMIN"].role_id),
        User(username="operator", full_name="Himanshu Kumar (Operator)", password_hash=hash_password("operator123"), role_id=roles["OPERATOR"].role_id),
        User(username="reviewer", full_name="Senior Land Reviewer", password_hash=hash_password("reviewer123"), role_id=roles["REVIEWER"].role_id),
        User(username="viewer", full_name="Authorised Read-Only User", password_hash=hash_password("viewer123"), role_id=roles["READ_ONLY"].role_id),
    ]
    for u in users:
        db.add(u)
    db.flush()

    localities = [
        ApprovedLocality(locality_code="LOC-PB-01", locality_name="Phagwara Urban", district="Kapurthala", state="Punjab"),
        ApprovedLocality(locality_code="LOC-PB-02", locality_name="Jalandhar Cantt", district="Jalandhar", state="Punjab"),
        ApprovedLocality(locality_code="LOC-PB-03", locality_name="Ludhiana East", district="Ludhiana", state="Punjab"),
    ]
    for loc in localities:
        db.add(loc)
    db.flush()

    # Seed 2 synthetic sample records for immediate demonstration
    op_user = users[1]
    rev_user = users[2]

    doc1 = Document(
        file_name="sample_deed_01.pdf",
        file_hash=hashlib.sha256(b"synthetic-sample-1").hexdigest(),
        document_type="DEED",
        mime_type="application/pdf",
        file_size=1024,
        storage_key="seed_sample_1.pdf",
        source_reference="REG-2025-001",
        upload_user_id=op_user.user_id,
        ocr_raw_text="Khasra No.: PB-PHG-2025-1001\nRecorded Party: Gurpreet Singh\nLocality Code: LOC-PB-01\nArea: 3.25 Acres\nDocument Date: 2025-05-10",
        ocr_confidence=0.92,
        ocr_engine="seed-synthetic",
    )
    db.add(doc1)
    db.flush()

    rec1 = LandRecord(
        source_document_id=doc1.document_id,
        parcel_reference="PB-PHG-2025-1001",
        recorded_party_name="Gurpreet Singh",
        locality_code="LOC-PB-01",
        area_value=3.25,
        area_unit="Acres",
        document_date=date(2025, 5, 10),
        ocr_confidence=0.92,
        record_status="APPROVED",
        created_by=op_user.user_id,
    )
    db.add(rec1)
    db.flush()
    validate_record(db, rec1)
    rec1.record_status = "APPROVED"

    db.add(RecordVersion(
        record_id=rec1.record_id,
        version_no=1,
        field_snapshot={"parcel_reference": rec1.parcel_reference, "recorded_party_name": rec1.recorded_party_name, "area_value": rec1.area_value, "area_unit": rec1.area_unit},
        change_reason="Initial synthetic seed",
        changed_by=rev_user.user_id,
    ))
    db.commit()
