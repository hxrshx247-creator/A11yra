import re
from dataclasses import dataclass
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

    @property
    def label(self) -> str:
        return "".join(node.text or "" for node in self.text_nodes)


@dataclass
class _ComplexField:
    link: Link
    in_result: bool = False
    closed: bool = False


def _is_hyperlink(instruction: str) -> bool:
    return re.match(r"\s*HYPERLINK(?:\s|$)", instruction, re.IGNORECASE) is not None


def iter_links(paragraph):
    """Yield links in a paragraph in document order.

    Word stores a complex field as sibling runs: begin, instruction, separate, result, end.
    Fields can nest. A field that continues into another paragraph is not treated as a link.
    """
    links: list[Link | _ComplexField] = []
    open_fields: list[_ComplexField] = []
    nodes = paragraph.xpath(
        ".//*[self::w:hyperlink or self::w:fldSimple or self::w:fldChar or self::w:instrText or self::w:t]"
        f"[{BODY_CONTENT}]"
    )
    for node in nodes:
        if node.tag == qn("w:hyperlink"):
            links.append(Link(node, visible_text_nodes(node)))
        elif node.tag == qn("w:fldSimple"):
            instruction = node.get(qn("w:instr"), "")
            if _is_hyperlink(instruction):
                links.append(Link(node, visible_text_nodes(node), instruction))
        elif node.tag == qn("w:fldChar"):
            kind = node.get(qn("w:fldCharType"))
            if kind == "begin":
                field = _ComplexField(Link(node.getparent(), []))
                links.append(field)
                open_fields.append(field)
            elif open_fields and kind == "separate":
                open_fields[-1].in_result = True
            elif open_fields and kind == "end":
                open_fields.pop().closed = True
        elif node.tag == qn("w:instrText"):
            if open_fields and not open_fields[-1].in_result:
                open_fields[-1].link.instruction += node.text or ""
        else:
            for field in open_fields:
                # Text inside a field's instruction is not part of any enclosing label.
                if not field.in_result:
                    break
                field.link.text_nodes.append(node)

    for link in links:
        if isinstance(link, Link):
            yield link
        elif link.closed and _is_hyperlink(link.link.instruction):
            yield link.link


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
    for paragraph_index, paragraph in enumerate(body_paragraphs(document)):
        for link_index, link in enumerate(iter_links(paragraph)):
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
            evidence = f'Link {link_index + 1} in paragraph {paragraph_index + 1} is labeled “{shown_label}”.'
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
                id=f"link-{paragraph_index + 1:03d}-{link_index + 1:03d}",
                check_id="links",
                location=f"Link {link_index + 1}, paragraph {paragraph_index + 1}",
                locator={"paragraph_index": paragraph_index, "link_index": link_index},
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
