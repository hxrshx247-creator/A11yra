"""Deterministic detectors for review flags.

Each detector is a pure function: it reads a python-docx Document and returns
ReviewFlag objects. Nothing here changes the document, the six checks or audit
progress, and no document text is copied into a flag beyond counts and kinds.
"""

from docx.document import Document
from lxml.etree import XPath

from app.audit._body import visible_text
from app.review.constants import (
    ID_PREFIX,
    LARGE_IMAGE_MIN_WIDTH_EMU,
    SCAN_DOMINANT_MAX_TEXT_PER_IMAGE,
    SCAN_DOMINANT_MIN_IMAGES,
    SCAN_MIN_CONSECUTIVE_IMAGES,
    WHAT_TO_CHECK,
    WHY_IT_MATTERS,
)
from app.review_models import FlagConfidence, FlagKind, ReviewFlag

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "v": "urn:schemas-microsoft-com:vml",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
}

# Skip deleted or moved-away revisions, and the VML copy Word keeps as a fallback
# for newer drawings, so one object is never counted twice.
LIVE = "not(ancestor::w:del or ancestor::w:moveFrom or ancestor::mc:Fallback)"

# Top-level paragraphs only: paragraphs inside text boxes belong to the text box.
_PARAGRAPHS = XPath(f".//w:p[not(ancestor::w:txbxContent) and {LIVE}]", namespaces=NS)
_EQUATIONS = XPath(f".//m:oMathPara[{LIVE}] | .//m:oMath[not(ancestor::m:oMathPara) and {LIVE}]", namespaces=NS)
_ANCHORS = XPath(f".//w:drawing/wp:anchor[{LIVE}]", namespaces=NS)
_INLINE_TEXT_BOXES = XPath(f".//w:drawing/wp:inline[.//w:txbxContent and {LIVE}]", namespaces=NS)
_VML_TEXT_BOXES = XPath(f".//w:pict[.//v:textbox and {LIVE}]", namespaces=NS)
_PICTURE_DRAWINGS = XPath(
    f".//w:drawing/*[self::wp:inline or self::wp:anchor][a:graphic/a:graphicData/pic:pic and {LIVE}]",
    namespaces=NS,
)
_TABLES = XPath(f".//w:tbl[not(ancestor::w:txbxContent) and {LIVE}]", namespaces=NS)
_MERGED_CELLS = XPath(".//w:tcPr[w:vMerge or w:gridSpan[number(@w:val) > 1]]", namespaces=NS)
_NESTED_TABLES = XPath(".//w:tc//w:tbl", namespaces=NS)
_OWN_TABLE = XPath("ancestor::w:tbl[1]", namespaces=NS)
_PARENT_TABLE = XPath("ancestor::w:tbl", namespaces=NS)
_CONTAINING_PARAGRAPH = XPath("ancestor::w:p[not(ancestor::w:txbxContent)][last()]", namespaces=NS)
_TEXT_BOX_CONTENT = XPath(".//w:txbxContent | .//v:textbox", namespaces=NS)
_IS_PICTURE = XPath("a:graphic/a:graphicData/pic:pic", namespaces=NS)


def _flag(kind: FlagKind, number: int, location: str, locator: dict, evidence: str,
          confidence: FlagConfidence) -> ReviewFlag:
    return ReviewFlag(
        id=f"{ID_PREFIX[kind]}-{number:03d}",
        kind=kind,
        location=location,
        locator=locator,
        evidence=evidence,
        why_it_matters=WHY_IT_MATTERS[kind],
        what_to_check=WHAT_TO_CHECK[kind],
        confidence=confidence,
    )


def _paragraph_numbers(body) -> dict:
    return {paragraph: index for index, paragraph in enumerate(_PARAGRAPHS(body))}


def _paragraph_of(element, numbers: dict) -> int | None:
    found = _CONTAINING_PARAGRAPH(element)
    return numbers.get(found[0]) if found else None


def _place(paragraph_index: int | None, fallback: str = "in the document") -> str:
    return f"paragraph {paragraph_index + 1}" if paragraph_index is not None else fallback


def detect_equations(document: Document) -> list[ReviewFlag]:
    body = document.element.body
    numbers = _paragraph_numbers(body)
    flags = []
    for index, equation in enumerate(_EQUATIONS(body)):
        paragraph = _paragraph_of(equation, numbers)
        block = equation.tag.endswith("oMathPara")
        locator = {"equation_index": index}
        if paragraph is not None:
            locator["paragraph_index"] = paragraph
        flags.append(_flag(
            "equation", index + 1, f"Equation {index + 1}, {_place(paragraph)}", locator,
            f"A Word equation ({'display' if block else 'inline'}) was found.", "high",
        ))
    return flags


def detect_floating_content(document: Document) -> list[ReviewFlag]:
    body = document.element.body
    numbers = _paragraph_numbers(body)
    items = []
    for anchor in _ANCHORS(body):
        if _TEXT_BOX_CONTENT(anchor):
            items.append((anchor, "A floating text box was found. Its text sits outside the main reading order that A11yra checks.", "high"))
        elif _IS_PICTURE(anchor):
            items.append((anchor, "A picture with text wrapping (not in line with text) was found. It may be read out of order.", "medium"))
        else:
            items.append((anchor, "A floating shape or drawing was found. It may be read out of order or skipped.", "medium"))
    items += [(box, "A text box was found. Its text sits outside the main reading order that A11yra checks.", "high") for box in _INLINE_TEXT_BOXES(body)]
    items += [(box, "A text box (older Word format) was found. Its text sits outside the main reading order that A11yra checks.", "high") for box in _VML_TEXT_BOXES(body)]

    order = {element: position for position, element in enumerate(body.iter())}
    items.sort(key=lambda item: order.get(item[0], 0))
    flags = []
    for index, (element, what, confidence) in enumerate(items):
        paragraph = _paragraph_of(element, numbers)
        locator = {"item_index": index}
        if paragraph is not None:
            locator["paragraph_index"] = paragraph
        flags.append(_flag(
            "floating_content", index + 1, f"Floating item {index + 1}, {_place(paragraph)}", locator,
            what, confidence,
        ))
    return flags


def _large_picture_only(paragraph) -> bool:
    if visible_text(paragraph).strip():
        return False
    pictures = _PICTURE_DRAWINGS(paragraph)
    if not pictures:
        return False
    for drawing in pictures:
        extent = drawing.find("wp:extent", namespaces=NS)
        try:
            width = int(extent.get("cx")) if extent is not None else 0
        except (TypeError, ValueError):
            width = 0
        if width >= LARGE_IMAGE_MIN_WIDTH_EMU:
            return True
    return False


def detect_possible_scans(document: Document) -> list[ReviewFlag]:
    body = document.element.body
    paragraphs = _PARAGRAPHS(body)
    runs: list[list[int]] = []
    current: list[int] = []
    large_count = 0
    text_length = 0
    for index, paragraph in enumerate(paragraphs):
        if _large_picture_only(paragraph):
            large_count += 1
            current.append(index)
            continue
        text = visible_text(paragraph).strip()
        text_length += len(text)
        if not text and not _PICTURE_DRAWINGS(paragraph):
            continue  # empty spacer paragraphs do not break a run
        if current:
            runs.append(current)
        current = []
    if current:
        runs.append(current)

    flags = []
    for run in runs:
        if len(run) < SCAN_MIN_CONSECUTIVE_IMAGES:
            continue
        first, last = run[0], run[-1]
        flags.append(_flag(
            "possible_scan", len(flags) + 1, f"Paragraphs {first + 1} to {last + 1}",
            {"paragraph_index": first, "end_paragraph_index": last, "image_count": len(run)},
            f"{len(run)} page-sized pictures appear in a row with no text between them. They may be scanned pages.",
            "medium",
        ))

    dominant = (large_count >= SCAN_DOMINANT_MIN_IMAGES
                and text_length < large_count * SCAN_DOMINANT_MAX_TEXT_PER_IMAGE)
    if dominant and not flags:
        flags.append(_flag(
            "possible_scan", 1, "Whole document", {"image_count": large_count},
            f"{large_count} page-sized pictures make up most of this document, with very little real text.",
            "low",
        ))
    return flags


def detect_complex_tables(document: Document) -> list[ReviewFlag]:
    body = document.element.body
    numbers = _paragraph_numbers(body)
    tables = _TABLES(body)
    flags = []
    for table_index, table in enumerate(tables):
        if _PARENT_TABLE(table):
            continue  # nested tables are reported on their outer table
        merged = [cell for cell in _MERGED_CELLS(table) if _OWN_TABLE(cell)[0] is table]
        nested = _NESTED_TABLES(table)
        if not merged and not nested:
            continue
        reasons = []
        if merged:
            reasons.append(f"{len(merged)} merged cell{'s' if len(merged) != 1 else ''}")
        if nested:
            reasons.append(f"{len(nested)} table{'s' if len(nested) != 1 else ''} inside a cell")
        before = table.getprevious()
        while before is not None and before not in numbers:
            before = before.getprevious()
        location = f"Table {table_index + 1}"
        if before is not None:
            location += f", after paragraph {numbers[before] + 1}"
        flags.append(_flag(
            "complex_table", len(flags) + 1, location, {"table_index": table_index},
            f"This table has {' and '.join(reasons)}.", "high",
        ))
    return flags


DETECTORS = (detect_equations, detect_floating_content, detect_possible_scans, detect_complex_tables)


def detect_review_flags(document: Document) -> list[ReviewFlag]:
    """Run every detector and return all flags, grouped by kind in a fixed order."""
    flags: list[ReviewFlag] = []
    for detect in DETECTORS:
        flags.extend(detect(document))
    return flags
