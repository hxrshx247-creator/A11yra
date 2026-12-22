import re
from dataclasses import dataclass
from itertools import groupby
from urllib.parse import unquote, urlsplit

from docx.document import Document
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement

from app.audit._body import BODY_CONTENT, body_paragraphs, excerpt, visible_text, visible_text_nodes
from app.models import Check, CheckResult, Finding

GENERIC_LABELS = {
    "click here", "details", "here", "learn more", "link", "more", "more info", "read more", "this link",
}


@dataclass
class Link:
    """A Word hyperlink element or field and the text nodes that make up its label."""

    element: BaseOxmlElement  # For a complex field, the run that opens it.
    text_nodes: list[BaseOxmlElement]
    instruction: str = ""
    index: int = 0  # Saved in finding IDs and locators. Not always the reading order.

    @property
    def label(self) -> str:
        paragraphs = groupby(self.text_nodes, key=lambda node: next(node.iterancestors(qn("w:p"))))
        return " ".join("".join(node.text or "" for node in nodes) for _, nodes in paragraphs)


@dataclass
class _ComplexField:
    link: Link
    in_result: bool = False
    closed: bool = False
    label_owner: Link | None = None  # The innermost link that text in this field's result belongs to.


def _is_hyperlink(instruction: str) -> bool:
    return re.match(r"\s*HYPERLINK(?:\s|$)", instruction, re.IGNORECASE) is not None


def _paragraph_links(candidates: list[Link | _ComplexField]) -> list[Link]:
    # Number complex fields after the other links so positions saved by audits that
    # did not count complex fields still point to the same link.
    simple = [item for item in candidates if isinstance(item, Link)]
    fields = [item.link for item in candidates if isinstance(item, _ComplexField)
              and item.closed and _is_hyperlink(item.link.instruction)]
    for index, link in enumerate(simple + fields):
        link.index = index
    links = (item if isinstance(item, Link) else item.link for item in candidates)
    kept = {id(link) for link in simple + fields}
    return [link for link in links if id(link) in kept]


def links_by_paragraph(document: Document) -> list[list[Link]]:
    """Return each body paragraph's links in reading order, aligned with body_paragraphs.

    Word stores a complex field as sibling runs: begin, instruction, separate, result, end.
    Fields can nest and can end in a later paragraph. A link belongs to the paragraph it starts in.
    """
    paragraphs: list[list[Link | _ComplexField]] = []
    open_fields: list[_ComplexField] = []
    nodes = document.element.body.xpath(
        ".//*[self::w:p or self::w:hyperlink or self::w:fldSimple or self::w:fldChar"
        f" or self::w:instrText or self::w:t][{BODY_CONTENT}]"
    )
    for node in nodes:
        field = open_fields[-1] if open_fields else None
        if node.tag == qn("w:p"):
            paragraphs.append([])
        elif node.tag == qn("w:hyperlink"):
            paragraphs[-1].append(Link(node, visible_text_nodes(node)))
        elif node.tag == qn("w:fldSimple"):
            instruction = node.get(qn("w:instr"), "")
            if _is_hyperlink(instruction):
                paragraphs[-1].append(Link(node, visible_text_nodes(node), instruction))
        elif node.tag == qn("w:fldChar"):
            kind = node.get(qn("w:fldCharType"))
            if kind == "begin":
                field = _ComplexField(Link(node.getparent(), []))
                paragraphs[-1].append(field)
                open_fields.append(field)
            elif field and kind == "separate":
                field.in_result = True
                if _is_hyperlink(field.link.instruction):
                    field.label_owner = field.link
                elif len(open_fields) > 1:
                    field.label_owner = open_fields[-2].label_owner
            elif field and kind == "end":
                open_fields.pop().closed = True
        elif node.tag == qn("w:instrText"):
            if field and not field.in_result:
                field.link.instruction += node.text or ""
        elif field and field.label_owner:
            field.label_owner.text_nodes.append(node)

    return [_paragraph_links(candidates) for candidates in paragraphs]


def find_link(document: Document, paragraph_index: int, link_index: int) -> Link | None:
    """Return the link at a position saved in a finding."""
    paragraphs = links_by_paragraph(document)
    if paragraph_index >= len(paragraphs):
        return None
    return next((link for link in paragraphs[paragraph_index] if link.index == link_index), None)


def link_label_issue(label: str) -> str | None:
    """Identify generic labels and labels that consist of a URL."""
    normalized = " ".join(label.split()).strip(" .?!…:;()[]").casefold()
    if normalized in GENERIC_LABELS:
        return "generic"
    if re.fullmatch(r"(?:https?://|ftp://|www\.)\S+", normalized):
        return "url"
    return None


def _destination(document, link: Link):
    relationship = document.part.rels.get(link.element.get(qn("r:id")))
    bookmark = re.search(r'\\l\s+(?:"([^"]+)"|(\S+))', link.instruction, re.I)
    anchor = (bookmark[1] or bookmark[2]) if bookmark else link.element.get(qn("w:anchor"))
    field = re.match(r'\s*HYPERLINK\s+(?:"([^"]+)"|([^\s\\]\S*))', link.instruction, re.I)
    target = relationship.target_ref if relationship else (field[1] or field[2]) if field else ""
    try:
        url = urlsplit(target)
        if url.hostname:
            topic = unquote(url.fragment or url.path.rstrip("/").rsplit("/", 1)[-1])
            topic = re.sub(r"[-_]+", " ", topic.removesuffix(".html"))
            suggestion = excerpt(topic.capitalize(), 80) if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9 ]{3,}", topic) and " " in topic else None
            return excerpt(url.hostname + url.path), suggestion
    except ValueError:
        pass
    return (f'bookmark “{excerpt(anchor)}”' if anchor else ""), None


def check_links(document: Document) -> tuple[Check, list[Finding]]:
    """Check whether links in the document have descriptive labels."""
    findings: list[Finding] = []
    link_count = 0
    paragraphs = zip(body_paragraphs(document), links_by_paragraph(document), strict=True)
    for paragraph_index, (paragraph, links) in enumerate(paragraphs):
        for link_number, link in enumerate(links, start=1):
            link_count += 1
            label = link.label
            kind = link_label_issue(label)
            if kind is None:
                continue
            destination, replacement = _destination(document, link)
            context = excerpt(visible_text(paragraph))
            shown_label = excerpt(label)
            if kind == "url":
                shown_label = excerpt(label.split("?", 1)[0].split("#", 1)[0])
            evidence = f'Link {link_number} in paragraph {paragraph_index + 1} is labeled “{shown_label}”.'
            if destination:
                evidence += f" It points to {destination}."
            if kind == "generic" and context != shown_label:
                evidence += f' The paragraph reads “{context}”.'
            barrier = (f'In a screen reader’s links list, “{shown_label}” gives readers no topic or action.'
                       if kind == "generic" else
                       f'A screen reader may read “{shown_label}” character by character, leaving readers to infer the topic.')
            suggestion = (f'Confirm the destination and replace “{shown_label}” with “{replacement}” if it describes the page.'
                          if replacement else
                          f'Replace “{shown_label}” with the name of the page or action'
                          f'{f" at {destination}" if destination else " described by this paragraph"}.')
            findings.append(Finding(
                id=f"link-{paragraph_index + 1:03d}-{link.index + 1:03d}",
                check_id="links",
                location=f"Link {link_number}, paragraph {paragraph_index + 1}",
                locator={"paragraph_index": paragraph_index, "link_index": link.index},
                evidence=evidence,
                barrier=barrier,
                suggestion=suggestion,
                severity="medium" if kind == "generic" else "low",
                confidence="high",
                status="open",
                fixable="teacher_approved",
                suggested_value=replacement,
            ))

    result: CheckResult
    if findings:
        result, summary = "issues", "Some links need clearer labels."
    elif link_count:
        result, summary = "passed", "No generic labels or web addresses found in the links checked."
    else:
        result, summary = "not_evaluated", "No supported links found in the main document."
    return Check(
        id="links", label="Link text", result=result, summary=summary,
        finding_ids=[finding.id for finding in findings],
    ), findings
