from pathlib import Path
from uuid import uuid4

import pytest
from docx import Document

from app.audit.runner import run_audit
from app.core.config import DOCX_MIME
from app.review.hints import build_hints
from app.review_models import FixHints

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def hints_for(name, check_id):
    document = Document(FIXTURES / name)
    audit = run_audit(document, uuid4(), name)
    finding = next(item for item in audit.findings if item.check_id == check_id and item.fixable == "teacher_approved")
    return finding, build_hints(document, finding, name)


def values(hints):
    return [item.value for item in hints.suggestions]


def test_title_offers_main_suggestion_first_then_alternatives():
    finding, hints = hints_for("broken.docx", "title")
    assert values(hints)[0] == finding.suggested_value
    assert "Study group handout" in values(hints)


def test_language_is_suggested_from_the_script_in_use():
    _, hints = hints_for("stack-queue-lecture.docx", "language")
    assert values(hints)[:2] == ["en-IN", "en"]


def test_alt_text_uses_caption_and_nearby_text_without_full_document_text():
    _, hints = hints_for("stack-queue-lecture.docx", "images")
    assert values(hints)[0] == "The next removal after inserting A, B, and C."
    contexts = [item.text for item in hints.hints if item.kind == "context"]
    assert any(text.startswith("Caption below the picture") for text in contexts)
    assert any(text.startswith("Picture file: PNG") for text in contexts)
    assert all(len(item.value) <= 150 for item in hints.suggestions)
    assert all(len(item.text) <= 220 for item in hints.hints)


def test_link_suggestions_come_from_address_and_sentence():
    finding, hints = hints_for("stack-queue-lecture.docx", "links")
    assert values(hints) == ["Using lists as queues", "More examples of Python lists and deques",
                             "Datastructures on docs.python.org"]
    assert any("docs.python.org/3/tutorial/datastructures.html" in item.text for item in hints.hints)
    _, broken = hints_for("broken.docx", "links")
    assert "Schedule" in values(broken)


def test_table_header_shows_the_first_row():
    _, hints = hints_for("broken.docx", "tables")
    assert hints.suggestions == []
    assert "The first row reads: Day | Room" in [item.text for item in hints.hints]


def test_heading_suggests_a_level():
    _, hints = hints_for("broken.docx", "headings")
    assert [(item.value, item.label) for item in hints.suggestions] == [("1", "Heading 1")]


def test_recommendation_only_findings_have_no_hints():
    document = Document(FIXTURES / "broken.docx")
    audit = run_audit(document, uuid4(), "broken.docx")
    finding = next(item for item in audit.findings if item.fixable == "recommendation_only")
    assert build_hints(document, finding) is None


def test_hints_do_not_change_the_document_or_audit():
    document = Document(FIXTURES / "stack-queue-lecture.docx")
    document_id = uuid4()
    before = run_audit(document, document_id, "lecture.docx").model_dump(exclude={"audit_id", "created_at"})
    for finding in run_audit(document, document_id, "lecture.docx").findings:
        build_hints(document, finding, "lecture.docx")
    after = run_audit(document, document_id, "lecture.docx").model_dump(exclude={"audit_id", "created_at"})
    assert after == before
    assert before["progress"] == {"passed": 2, "evaluated": 6, "percent": 33}


def test_hints_endpoint(client):
    path = FIXTURES / "stack-queue-lecture.docx"
    upload = client.post("/api/documents", files={"file": (path.name, path.read_bytes(), DOCX_MIME)}).json()
    base = f"/api/documents/{upload['document_id']}/findings"
    response = client.get(f"{base}/img-001/hints")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = FixHints.model_validate(response.json())
    assert body.finding_id == "img-001" and body.suggestions
    title = client.get(f"{base}/title-missing/hints").json()
    assert title["suggestions"][0]["value"] == "Stacks and Queues"
    missing = client.get(f"{base}/img-999/hints")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "finding_not_found"
    assert client.get(f"/api/documents/{uuid4()}/findings/img-001/hints").json()["error"]["code"] == "document_not_found"
    assert client.get(f"/api/documents/{upload['document_id']}/audit").json() == upload["audit"]


@pytest.mark.parametrize("name", ["broken.docx"])
def test_hints_endpoint_rejects_recommendation_only(client, name):
    path = FIXTURES / name
    upload = client.post("/api/documents", files={"file": (path.name, path.read_bytes(), DOCX_MIME)}).json()
    response = client.get(f"/api/documents/{upload['document_id']}/findings/headings-missing/hints")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "fix_not_supported"
