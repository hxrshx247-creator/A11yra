from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import DOCX_MIME
from app.main import app
from app.models import Audit
from app.product.tables import Membership
from app.review.storage import ACKS_FILE
from app.review_models import ReviewFlag, ReviewFlagList
from conftest import sign_in
from test_product import workspace

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "review_flags.docx"
EXPECTED_IDS = ["eq-001", "float-001", "float-002", "scan-001", "table-001"]


def upload(client, path=FIXTURE):
    response = client.post("/api/documents", files={"file": (path.name, path.read_bytes(), DOCX_MIME)})
    assert response.status_code == 201
    return response.json()


def test_lists_flags_for_the_working_copy(client):
    document_id = upload(client)["document_id"]
    response = client.get(f"/api/documents/{document_id}/review-flags")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = ReviewFlagList.model_validate(response.json())
    assert [flag.id for flag in body.flags] == EXPECTED_IDS
    assert {flag.status for flag in body.flags} == {"flagged"}
    assert set(response.json()) == {"flags"}


def test_clean_document_has_no_flags(client, fixture_paths):
    document_id = upload(client, fixture_paths[1])["document_id"]
    assert client.get(f"/api/documents/{document_id}/review-flags").json() == {"flags": []}


def test_acknowledge_and_withdraw_without_touching_the_audit(client):
    uploaded = upload(client)
    document_id = uploaded["document_id"]
    base = f"/api/documents/{document_id}/review-flags"
    audit_before = client.get(f"/api/documents/{document_id}/audit").json()

    acknowledged = client.post(f"{base}/eq-001/acknowledge")
    assert acknowledged.status_code == 200
    assert ReviewFlag.model_validate(acknowledged.json()).status == "acknowledged"
    statuses = {flag["id"]: flag["status"] for flag in client.get(base).json()["flags"]}
    assert statuses == {**dict.fromkeys(EXPECTED_IDS, "flagged"), "eq-001": "acknowledged"}
    assert client.post(f"{base}/eq-001/acknowledge").json()["status"] == "acknowledged"

    withdrawn = client.delete(f"{base}/eq-001/acknowledge")
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "flagged"
    assert {flag["status"] for flag in client.get(base).json()["flags"]} == {"flagged"}

    audit_after = client.get(f"/api/documents/{document_id}/audit").json()
    assert audit_after == audit_before
    Audit.model_validate(audit_after)


def test_acknowledgement_survives_reaudit_and_is_deleted_with_the_document(client):
    document_id = upload(client)["document_id"]
    base = f"/api/documents/{document_id}/review-flags"
    assert client.post(f"{base}/table-001/acknowledge").status_code == 200
    before = client.get(f"/api/documents/{document_id}/audit").json()["progress"]
    reaudit = client.post(f"/api/documents/{document_id}/reaudit")
    assert reaudit.status_code == 200
    assert reaudit.json()["audit"]["progress"] == before
    flags = {flag["id"]: flag["status"] for flag in client.get(base).json()["flags"]}
    assert flags["table-001"] == "acknowledged"

    session = app.state.documents.root / document_id
    assert (session / ACKS_FILE).is_file()
    assert client.delete(f"/api/documents/{document_id}").status_code == 204
    assert not session.exists()
    assert client.get(base).json()["error"]["code"] == "document_not_found"


def test_unknown_flag_and_document_errors(client):
    document_id = upload(client)["document_id"]
    for method in ("post", "delete"):
        response = getattr(client, method)(f"/api/documents/{document_id}/review-flags/eq-999/acknowledge")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "flag_not_found"
    for bad_id in ("not-a-uuid", "00000000-0000-0000-0000-000000000000"):
        response = client.get(f"/api/documents/{bad_id}/review-flags")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"


@pytest.mark.parametrize(("role", "read", "write"), [
    ("outsider", 404, 404), ("viewer", 200, 403), ("editor", 200, 200),
])
def test_review_flags_follow_document_roles(client, role, read, write):
    owner_workspace = workspace(client)
    document_id = upload(client)["document_id"]
    colleague = TestClient(app)
    other = sign_in(colleague, "colleague@example.test")
    if role != "outsider":
        with app.state.sessions.begin() as db:
            db.add(Membership(workspace_id=owner_workspace, user_id=other["id"], role=role))
    base = f"/api/documents/{document_id}/review-flags"
    assert colleague.get(base).status_code == read
    assert colleague.post(f"{base}/eq-001/acknowledge").status_code == write
    assert colleague.delete(f"{base}/eq-001/acknowledge").status_code == write
