from uuid import uuid4

import pytest
from docx import Document
from docx.oxml import OxmlElement
from lxml.etree import SubElement

from app.audit.images import DECORATIVE_TAG, check_images
from app.audit.reader_preview import build_reader_preview
from app.audit.runner import run_audit
from scripts.make_fixtures import attendance_chart


def test_broken_fixture_flags_missing_alt_text(broken_doc):
    check, findings = check_images(broken_doc)
    assert check.result == "issues"
    finding, = findings
    assert finding.locator == {"image_index": 0, "paragraph_index": 2}
    assert finding.fixable == "teacher_approved"


def test_clean_fixture_alt_text_passes(clean_doc):
    check, findings = check_images(clean_doc)
    assert check.result == "passed"
    assert not findings


def test_decorative_marker_must_be_enabled(broken_doc):
    properties = broken_doc.inline_shapes[0]._inline.docPr
    extensions = OxmlElement("a:extLst")
    properties.append(extensions)
    extension = OxmlElement("a:ext")
    extensions.append(extension)
    marker = SubElement(extension, DECORATIVE_TAG)
    properties.set("descr", "   ")
    properties.set("title", "Attendance")

    marker.set("val", "0")
    check, _ = check_images(broken_doc)
    assert check.result == "issues"

    marker.set("val", "1")
    check, findings = check_images(broken_doc)
    assert check.result == "passed"
    assert not findings


def test_anchored_picture_in_table_is_included_after_described_picture(clean_doc):
    run = clean_doc.tables[0].cell(1, 0).paragraphs[0].add_run()
    inline = run.add_picture(attendance_chart())._inline
    anchor = OxmlElement("wp:anchor")
    for child in list(inline):
        anchor.append(child)
    inline.getparent().replace(inline, anchor)

    check, findings = check_images(clean_doc)

    assert check.result == "issues"
    finding, = findings
    assert finding.id == "img-002"
    assert finding.locator["image_index"] == 1


def test_no_pictures_is_not_evaluated():
    check, findings = check_images(Document())
    assert check.result == "not_evaluated"
    assert not findings


@pytest.mark.parametrize(("description", "kind"), [
    ("chart.png", "filename"), ("IMG_2041.webp", "filename"), ("photo.heic", "filename"),
    ("Picture 1", "placeholder"), ("image1", "placeholder"), ("IMG_2041", "placeholder"), ("Photo", "placeholder"),
])
def test_filenames_and_placeholders_are_flagged_in_audit_and_preview(broken_doc, description, kind):
    broken_doc.inline_shapes[0]._inline.docPr.set("descr", description)

    audit = run_audit(broken_doc, uuid4())

    finding, = [item for item in audit.findings if item.check_id == "images"]
    assert finding.status == "needs_review"
    assert f"looks like a {kind}" in finding.evidence
    preview = build_reader_preview(broken_doc, audit, "original")
    image, = [item for item in preview.items if item.type == "image"]
    assert (image.issue, image.finding_id) == ("needs_review", finding.id)


@pytest.mark.parametrize("description", ["Picture of a stack of plates", "Image 1 shows a queue", "Photosynthesis"])
def test_descriptions_that_start_like_placeholders_pass(broken_doc, description):
    broken_doc.inline_shapes[0]._inline.docPr.set("descr", description)
    audit = run_audit(broken_doc, uuid4())
    assert not [item for item in audit.findings if item.check_id == "images"]
    preview = build_reader_preview(broken_doc, audit, "original")
    image, = [item for item in preview.items if item.type == "image"]
    assert image.issue is None
