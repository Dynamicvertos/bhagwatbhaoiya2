from fastapi.testclient import TestClient
from app.main import app


def get_token(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_health():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"


def test_upload_and_validation_flow():
    with TestClient(app) as client:
        op_token = get_token(client, "operator", "operator123")
        rev_token = get_token(client, "reviewer", "reviewer123")

        # TC-02: Unsupported file type
        bad_res = client.post(
            "/api/documents",
            headers={"Authorization": f"Bearer {op_token}"},
            files={"file": ("malware.exe", b"MZ...", "application/x-msdownload")},
        )
        assert bad_res.status_code == 400

        # TC-01: Upload allowed PNG
        up_res = client.post(
            "/api/documents",
            headers={"Authorization": f"Bearer {op_token}"},
            files={"file": ("deed.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
            data={"document_type": "DEED"},
        )
        assert up_res.status_code == 200
        doc_id = up_res.json()["document_id"]
        rec_id = up_res.json()["record_id"]

        # Process OCR
        proc_res = client.post(f"/api/documents/{doc_id}/process", headers={"Authorization": f"Bearer {op_token}"})
        assert proc_res.status_code == 200

        # TC-04: Negative area value -> NEEDS_CORRECTION
        neg_res = client.put(
            f"/api/records/{rec_id}",
            headers={"Authorization": f"Bearer {op_token}"},
            json={"area_value": -2.5, "area_unit": "Acres", "parcel_reference": "PB-TEST-99", "recorded_party_name": "Test User", "locality_code": "LOC-PB-01"},
        )
        assert neg_res.status_code == 200
        assert neg_res.json()["record_status"] == "NEEDS_CORRECTION"

        # Fix area value -> valid
        fix_res = client.put(
            f"/api/records/{rec_id}",
            headers={"Authorization": f"Bearer {op_token}"},
            json={"area_value": 4.0},
        )
        assert fix_res.status_code == 200

        # Submit for review
        sub_res = client.post(f"/api/records/{rec_id}/submit", headers={"Authorization": f"Bearer {op_token}"})
        assert sub_res.status_code == 200
        assert sub_res.json()["record_status"] == "UNDER_REVIEW"

        # TC-08: Operator cannot approve record (RBAC)
        op_approve = client.post(
            f"/api/records/{rec_id}/decision",
            headers={"Authorization": f"Bearer {op_token}"},
            json={"decision": "APPROVED", "comments": "Self"},
        )
        assert op_approve.status_code == 403

        # TC-09: Reviewer approves
        rev_approve = client.post(
            f"/api/records/{rec_id}/decision",
            headers={"Authorization": f"Bearer {rev_token}"},
            json={"decision": "APPROVED", "comments": "Verified"},
        )
        assert rev_approve.status_code == 200
        assert rev_approve.json()["record_status"] == "APPROVED"
