import re
from datetime import date, datetime, timezone
from difflib import SequenceMatcher
from typing import List, Tuple
from sqlalchemy.orm import Session

from app.config import settings
from app.models import LandRecord, ValidationResult, ApprovedLocality, DuplicateCandidate

APPROVED_AREA_UNITS = {"Acres", "Hectares", "SqMeters", "SqFeet", "Kanal", "Marla"}
PARCEL_FORMAT_REGEX = re.compile(r"^[A-Z0-9][A-Z0-9\-/]{2,49}$")
OCR_CONFIDENCE_THRESHOLD = 0.75


def _str_sim(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.strip().lower(), b.strip().lower()).ratio()


def run_duplicate_screening(db: Session, record: LandRecord) -> List[DuplicateCandidate]:
    """Staged duplicate candidate detection (Chapter 5.7). Flags for human review; never auto-merges."""
    # Clear previous pending candidates for this record
    db.query(DuplicateCandidate).filter(
        DuplicateCandidate.record_id == record.record_id,
        DuplicateCandidate.resolution == "PENDING",
    ).delete()

    others = db.query(LandRecord).filter(
        LandRecord.record_id != record.record_id,
        LandRecord.record_status != "ARCHIVED",
    ).all()

    flagged: List[DuplicateCandidate] = []
    for other in others:
        id_sim = 1.0 if (record.parcel_reference and other.parcel_reference and record.parcel_reference.upper() == other.parcel_reference.upper()) else _str_sim(record.parcel_reference, other.parcel_reference)
        loc_sim = 1.0 if (record.locality_code and other.locality_code and record.locality_code == other.locality_code) else 0.0
        date_sim = 1.0 if (record.document_date and other.document_date and record.document_date == other.document_date) else 0.0
        attr_sim = _str_sim(record.recorded_party_name, other.recorded_party_name)

        score = round(0.45 * id_sim + 0.20 * loc_sim + 0.10 * date_sim + 0.25 * attr_sim, 2)
        if score >= settings.DUPLICATE_REVIEW_THRESHOLD:
            reasons = []
            if id_sim >= 0.9:
                reasons.append("matching parcel reference")
            if loc_sim == 1.0:
                reasons.append("same locality")
            if attr_sim >= 0.75:
                reasons.append("similar party name")
            cand = DuplicateCandidate(
                record_id=record.record_id,
                matched_record_id=other.record_id,
                similarity_score=score,
                reason=", ".join(reasons) if reasons else "high attribute similarity",
            )
            db.add(cand)
            flagged.append(cand)

    return flagged


def validate_record(db: Session, record: LandRecord) -> Tuple[List[ValidationResult], str]:
    """Run configurable validation rules (Chapter 5.5 & 5.6) and return (results, new_status)."""
    db.query(ValidationResult).filter(ValidationResult.record_id == record.record_id).delete()
    results: List[ValidationResult] = []

    def add_res(rule_id: str, category: str, field_name: str, severity: str, message: str):
        results.append(
            ValidationResult(
                record_id=record.record_id,
                rule_id=rule_id,
                rule_category=category,
                field_name=field_name,
                severity=severity,
                message=message,
            )
        )

    # 1. Completeness
    required = {
        "parcel_reference": record.parcel_reference,
        "recorded_party_name": record.recorded_party_name,
        "locality_code": record.locality_code,
        "area_value": record.area_value,
        "area_unit": record.area_unit,
    }
    for fname, val in required.items():
        if val is None or (isinstance(val, str) and not val.strip()):
            add_res(f"REQ_{fname.upper()}", "Completeness", fname, "FAIL", f"Required field '{fname}' is missing.")

    # 2. Format
    if record.parcel_reference and not PARCEL_FORMAT_REGEX.match(record.parcel_reference.strip().upper()):
        add_res("FMT_PARCEL", "Format", "parcel_reference", "FAIL", "Invalid parcel reference format (expected alphanumeric/hyphen, 3-50 chars).")

    # 3. Range
    if record.area_value is not None:
        if record.area_value <= 0:
            add_res("RNG_AREA_POS", "Range", "area_value", "FAIL", "Area value must be a positive number.")
        elif record.area_value > 100000:
            add_res("RNG_AREA_MAX", "Range", "area_value", "WARNING", "Area value is unusually large; requires reviewer verification.")

    # 4. Consistency (Approved Units)
    if record.area_unit and record.area_unit not in APPROVED_AREA_UNITS:
        add_res("CON_AREA_UNIT", "Consistency", "area_unit", "FAIL", f"Unsupported area unit '{record.area_unit}'. Allowed: {', '.join(sorted(APPROVED_AREA_UNITS))}.")

    # 5. Cross-field & Date
    if record.document_date and record.document_date > date.today():
        add_res("FMT_DOC_DATE", "Format", "document_date", "FAIL", "Document date cannot be in the future.")
    if record.transaction_date and record.document_date and record.transaction_date < record.document_date:
        add_res("XFLD_TX_DATE", "Cross-field", "transaction_date", "WARNING", "Transaction date precedes document date.")

    # 6. Referential (Approved Locality)
    if record.locality_code:
        loc = db.query(ApprovedLocality).filter(ApprovedLocality.locality_code == record.locality_code).first()
        if not loc:
            add_res("REF_LOCALITY", "Referential", "locality_code", "FAIL", f"Locality code '{record.locality_code}' is not in the authorised lookup list.")

    # 7. OCR Confidence
    if record.ocr_confidence is not None and record.ocr_confidence < OCR_CONFIDENCE_THRESHOLD:
        add_res("OCR_LOW_CONF", "Document match", "ocr_confidence", "WARNING", f"Low OCR confidence ({record.ocr_confidence:.2f}); manual verification required.")

    # 8. Duplicate Screening
    duplicates = run_duplicate_screening(db, record)
    if duplicates:
        add_res("UNQ_DUPLICATE", "Uniqueness", "parcel_reference", "WARNING", f"{len(duplicates)} potential duplicate record(s) found; reviewer decision required.")

    has_fail = any(r.severity == "FAIL" for r in results)
    has_warn = any(r.severity == "WARNING" for r in results)

    if has_fail:
        new_status = "NEEDS_CORRECTION"
    elif has_warn:
        new_status = "PENDING_REVIEW"
    else:
        new_status = "READY_FOR_REVIEW"
        add_res("ALL_PASS", "Summary", "record", "PASS", "All configured validation checks passed.")

    for r in results:
        db.add(r)

    record.record_status = new_status
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    return results, new_status
