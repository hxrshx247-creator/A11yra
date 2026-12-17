from pathlib import Path
from uuid import uuid4

import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.shared import Inches
from lxml import etree

from app.audit.runner import run_audit
from app.review.detectors import (
    detect_complex_tables,
    detect_floating_content,
    detect_possible_scans,
    detect_review_flags,
)
from app.review_models import ReviewFlag
from scripts.make_review_fixture import make_review_fixture, scanned_page

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
EXISTING_FIXTURES = ["broken.docx", "clean.docx", "syllabus.docx", "pilot-syllabus.docx", "stack-queue-lecture.docx"]


@pytest.fixture(scope="module")
def review_doc(tmp_path_factory):
    return Document(make_review_fixture(tmp_path_factory.mktemp("review") / "review_flags.docx"))


def test_fixture_raises_one_flag_per_example(review_doc):
    flags = detect_review_flags(review_doc)
    assert [(flag.id, flag.kind) for flag in flags] == [
        ("eq-001", "equation"),
        ("float-001", "floating_content"),
        ("float-002", "floating_content"),
        ("scan-001", "possible_scan"),
        ("table-001", "complex_table"),
    ]
    assert all(flag.status == "flagged" for flag in flags)


def test_flag_details_are_specific(review_doc):
    flags = {flag.id: flag for flag in detect_review_flags(review_doc)}
    assert "text box" in flags["float-001"].evidence and flags["float-001"].confidence == "high"
    assert "text wrapping" in flags["float-002"].evidence and flags["float-002"].confidence == "medium"
    assert flags["scan-001"].locator["image_count"] == 2
    assert "merged" in flags["table-001"].evidence
    assert flags["eq-001"].what_to_check.startswith("Fix this in Word")


def test_committed_fixture_matches_generator(review_doc):
    committed = detect_review_flags(Document(FIXTURES / "review_flags.docx"))
    assert committed == detect_review_flags(review_doc)


def test_clean_control_section_raises_no_flags(tmp_path):
    assert detect_review_flags(Document(make_review_fixture(tmp_path / "clean.docx", clean_only=True))) == []


@pytest.mark.parametrize("name", EXISTING_FIXTURES)
def test_existing_fixtures_raise_no_flags(name):
    assert detect_review_flags(Document(FIXTURES / name)) == []


def test_flags_match_the_model_and_hold_no_document_text(review_doc):
    for flag in detect_review_flags(review_doc):
        dumped = ReviewFlag.model_validate(flag.model_dump()).model_dump_json()
        for document_text in ("exam starts", "Stacks", "Scanned page", "quadratic", "Week"):
            assert document_text not in dumped


def test_detectors_do_not_change_the_document_or_its_audit(review_doc):
    before_xml = etree.tostring(review_doc.element)
    document_id = uuid4()
    before = run_audit(review_doc, document_id).model_dump(exclude={"audit_id", "created_at"})
    detect_review_flags(review_doc)
    assert etree.tostring(review_doc.element) == before_xml
    assert run_audit(review_doc, document_id).model_dump(exclude={"audit_id", "created_at"}) == before


def test_single_large_picture_is_not_a_scan():
    document = Document()
    document.add_paragraph("A photo of the lab:")
    document.add_picture(scanned_page("Lab"), width=Inches(6))
    document.add_paragraph("The lab opens at 9 AM.")
    assert detect_possible_scans(document) == []


def test_pictures_split_by_text_are_not_a_run_but_can_dominate():
    document = Document()
    for page in range(3):
        document.add_picture(scanned_page(f"Page {page}"), width=Inches(6))
        document.add_paragraph(f"Page {page + 1}")
    [flag] = detect_possible_scans(document)
    assert flag.location == "Whole document" and flag.confidence == "low"


def test_empty_paragraphs_do_not_break_a_scan_run():
    document = Document()
    document.add_picture(scanned_page("One"), width=Inches(6))
    document.add_paragraph("")
    document.add_picture(scanned_page("Two"), width=Inches(6))
    [flag] = detect_possible_scans(document)
    assert flag.locator["image_count"] == 2


def test_nested_table_is_reported_on_the_outer_table_once():
    document = Document()
    outer = document.add_table(rows=1, cols=2)
    outer.cell(0, 0).add_table(rows=1, cols=1)
    [flag] = detect_complex_tables(document)
    assert flag.locator == {"table_index": 0}
    assert "inside a cell" in flag.evidence


def test_simple_table_is_not_flagged():
    document = Document()
    document.add_table(rows=3, cols=3)
    assert detect_complex_tables(document) == []


def test_legacy_text_box_counts_once_with_its_fallback():
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    v = "urn:schemas-microsoft-com:vml"
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    document = Document()
    run = document.add_paragraph("Note:").add_run()
    run._r.append(parse_xml(f'<w:pict xmlns:w="{w}" xmlns:v="{v}"><v:shape><v:textbox><w:txbxContent>'
                            '<w:p><w:r><w:t>Old box</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict>'))
    fallback_run = document.add_paragraph("Second:").add_run()
    fallback_run._r.append(parse_xml(
        f'<mc:AlternateContent xmlns:mc="{mc}" xmlns:w="{w}" xmlns:v="{v}"><mc:Fallback><w:pict><v:shape><v:textbox>'
        '<w:txbxContent><w:p><w:r><w:t>Copy</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict>'
        '</mc:Fallback></mc:AlternateContent>'))
    [flag] = detect_floating_content(document)
    assert "older Word format" in flag.evidence
    assert flag.locator["paragraph_index"] == 0
