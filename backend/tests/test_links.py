from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from app.audit.links import check_links, links_by_paragraph
from app.audit.reader_preview import build_reader_preview
from app.audit.runner import run_audit
from app.export.html_export import convert_docx_to_html
from app.models import Fix, FixPayload
from app.repair.service import apply_fixes
from scripts.make_fixtures import add_field, add_link


def test_broken_fixture_has_generic_link(broken_doc):
    check, findings = check_links(broken_doc)
    assert check.result == "issues"
    finding, = findings
    assert finding.locator == {"paragraph_index": 3, "link_index": 0}
    assert finding.fixable == "teacher_approved"


def test_clean_fixture_has_descriptive_link(clean_doc):
    check, findings = check_links(clean_doc)
    assert check.result == "passed"
    assert not findings


@pytest.mark.parametrize("label", [" CLICK  HERE! ", "here", "Link", "https://example.org/a", "www.example.org",
                                   "Learn more", "more", "More info", "this link", "Details"])
def test_flags_generic_text_and_raw_addresses_in_a_table(label):
    document = Document()
    document.add_paragraph("Intro")
    paragraph = document.add_table(rows=1, cols=1).cell(0, 0).paragraphs[0]
    add_link(paragraph, "Weekly study group schedule")
    add_link(paragraph, label)

    check, findings = check_links(document)

    assert check.result == "issues"
    finding, = findings
    assert finding.locator == {"paragraph_index": 1, "link_index": 1}
    assert " ".join(label.split()) in finding.evidence


def test_reads_text_from_simple_hyperlink_field():
    document = Document()
    paragraph = document.add_paragraph()
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), ' HYPERLINK "https://example.org" ')
    field.append(paragraph.add_run("Click ")._r)
    field.append(paragraph.add_run("here")._r)
    paragraph._p.append(field)

    check, findings = check_links(document)

    assert check.result == "issues"
    assert len(findings) == 1


def test_unlinked_url_is_plain_text():
    document = Document()
    document.add_paragraph("https://example.org")
    check, findings = check_links(document)
    assert check.result == "not_evaluated"
    assert not findings


@pytest.mark.parametrize("label", ["More about stacks", "Learn more about queues", "Course details"])
def test_descriptive_label_containing_a_generic_word_passes(label):
    document = Document()
    add_link(document.add_paragraph(), label)
    check, findings = check_links(document)
    assert check.result == "passed"
    assert not findings


def test_complex_field_link_is_audited_previewed_and_repaired(tmp_path):
    document = Document()
    paragraph = document.add_paragraph("Before ")
    add_link(paragraph, "Weekly study group schedule")
    paragraph.add_run(" middle ")
    add_field(paragraph, ' HYPERLINK "https://example.org/stack-reference" ', "Click ", "here")
    paragraph.add_run(" after")

    audit = run_audit(document, uuid4())
    finding, = [item for item in audit.findings if item.check_id == "links"]
    assert finding.id == "link-001-002"
    assert finding.locator == {"paragraph_index": 0, "link_index": 1}
    assert "example.org/stack-reference" in finding.evidence
    assert finding.suggested_value == "Stack reference"

    preview = build_reader_preview(document, audit, "original")
    link, = [item for item in preview.items if item.finding_id == finding.id]
    assert (link.text, link.issue) == ("Link: Click here", "generic")

    path = tmp_path / "links.docx"
    document.save(path)
    page = BeautifulSoup(convert_docx_to_html(path.read_bytes(), flags=[finding]), "html.parser")
    flag = page.find(id=f"finding-{finding.id}")
    assert flag.find_parent("article") is not None
    assert flag.find_next("a").get_text() == "Click here"

    fix = Fix(finding_id=finding.id, type="set_link_text", payload=FixPayload(new_text="Stack reference"))
    assert apply_fixes(document, audit, [fix]).applied
    document.save(path)
    repaired = Document(path)
    assert check_links(repaired)[0].result == "passed"
    assert repaired.paragraphs[0].text == "Before Weekly study group schedule middle Stack reference after"
    page = BeautifulSoup(convert_docx_to_html(path.read_bytes()), "html.parser")
    assert page.find("a", href="https://example.org/stack-reference").get_text() == "Stack reference"


def test_other_complex_fields_are_not_links():
    document = Document()
    add_field(document.add_paragraph(), " PAGE ", "here")
    check, findings = check_links(document)
    assert check.result == "not_evaluated"
    assert not findings


def test_nested_field_text_belongs_to_the_enclosing_link():
    document = Document()
    paragraph = document.add_paragraph()
    add_field(paragraph, r' HYPERLINK \l "_Toc1" ', "Stacks ")
    end = paragraph.runs[-1]._r
    add_field(paragraph, r" PAGEREF _Toc1 \h ", "4")
    paragraph._p.append(end)

    (link,), = links_by_paragraph(document)

    assert link.label == "Stacks 4"


def test_link_inside_a_field_that_spans_paragraphs_is_checked():
    document = Document()
    first = document.add_paragraph()
    add_field(first, r' TOC \o "1-3" ')
    end = first.runs[-1]._r
    add_field(first, r' HYPERLINK \l "_Toc1" ', "Stacks")
    second = document.add_paragraph()
    add_field(second, r' HYPERLINK \l "_Toc2" ', "here")
    second._p.append(end)

    _, findings = check_links(document)

    finding, = findings
    assert finding.locator == {"paragraph_index": 1, "link_index": 0}
    assert "bookmark “_Toc2”" in finding.evidence


def test_position_saved_before_complex_fields_were_counted_still_repairs_the_same_link():
    document = Document()
    paragraph = document.add_paragraph()
    add_field(paragraph, ' HYPERLINK "https://example.org/first" ', "here")
    add_link(paragraph, "click here")

    audit = run_audit(document, uuid4())

    # The older audit counted only the hyperlink element, so it saved position 0 for it.
    field, hyperlink = [item for item in audit.findings if item.check_id == "links"]
    assert (hyperlink.id, hyperlink.locator["link_index"]) == ("link-001-001", 0)
    assert (field.id, field.locator["link_index"]) == ("link-001-002", 1)
    # Teachers still see links numbered in reading order.
    assert [field.location, hyperlink.location] == ["Link 1, paragraph 1", "Link 2, paragraph 1"]
    preview = build_reader_preview(document, audit, "original")
    assert [(item.text, item.finding_id) for item in preview.items if item.type == "link"] == [
        ("Link: here", field.id), ("Link: click here", hyperlink.id),
    ]

    fix = Fix(finding_id=hyperlink.id, type="set_link_text", payload=FixPayload(new_text="Stack reference"))
    assert apply_fixes(document, audit, [fix]).applied
    assert paragraph.hyperlinks[0].text == "Stack reference"
    assert paragraph.text == "hereStack reference"


def test_link_that_runs_across_paragraphs_is_audited_and_repaired(tmp_path):
    document = Document()
    first = document.add_paragraph("See ")
    add_field(first, ' HYPERLINK "https://example.org/stack-reference" ', "Click", "here")
    second = document.add_paragraph()
    for run in first.runs[-2:]:
        second._p.append(run._r)
    second.add_run(" for more")
    add_link(second, "Weekly study group schedule")

    audit = run_audit(document, uuid4())
    finding, = [item for item in audit.findings if item.check_id == "links"]
    assert finding.locator == {"paragraph_index": 0, "link_index": 0}
    assert "labeled “Click here”" in finding.evidence
    preview = build_reader_preview(document, audit, "original")
    assert "Link: Click here" in [item.text for item in preview.items]

    path = tmp_path / "links.docx"
    document.save(path)
    page = BeautifulSoup(convert_docx_to_html(path.read_bytes(), flags=[finding]), "html.parser")
    assert page.find(id=f"finding-{finding.id}").find_parent("article") is not None

    fix = Fix(finding_id=finding.id, type="set_link_text", payload=FixPayload(new_text="Stack reference"))
    assert apply_fixes(document, audit, [fix]).applied
    document.save(path)
    repaired = Document(path)
    assert check_links(repaired)[0].result == "passed"
    assert [p.text for p in repaired.paragraphs] == [
        "See Stack reference", " for moreWeekly study group schedule",
    ]
    page = BeautifulSoup(convert_docx_to_html(path.read_bytes()), "html.parser")
    assert page.find("a", href="https://example.org/stack-reference").get_text() == "Stack reference"


def test_unfinished_field_is_not_a_link():
    document = Document()
    first = document.add_paragraph()
    add_field(first, ' HYPERLINK "https://example.org" ', "here")
    first._p.remove(first.runs[-1]._r)
    document.add_paragraph("Later text")
    check, findings = check_links(document)
    assert check.result == "not_evaluated"
    assert not findings


def test_repair_rejects_a_saved_position_that_now_points_to_a_descriptive_link():
    document = Document()
    paragraph = document.add_paragraph()
    add_link(paragraph, "click here")
    audit = run_audit(document, uuid4())
    finding, = [item for item in audit.findings if item.check_id == "links"]
    paragraph._p.remove(paragraph.hyperlinks[0]._element)
    add_link(paragraph, "Weekly study group schedule")

    fix = Fix(finding_id=finding.id, type="set_link_text", payload=FixPayload(new_text="Stack reference"))
    result = apply_fixes(document, audit, [fix])

    assert not result.applied
    assert paragraph.text == "Weekly study group schedule"
