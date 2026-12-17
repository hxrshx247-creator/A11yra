"""Deterministic "Suggested fix" hints for teacher-approved fixes (v2 extension A2).

No AI is used. Suggestions come from the document itself (headings, captions,
nearby sentences, link destinations, character scripts). They are offered to
the teacher to copy into the fix form; nothing is ever applied automatically.
Only short excerpts of nearby text are returned, never the full document.
"""

import re
from pathlib import PurePath
from urllib.parse import unquote, urlsplit

from docx.document import Document
from docx.oxml.ns import qn

from app.audit._body import body_paragraphs, excerpt, visible_text, word_value
from app.audit.images import iter_picture_drawings
from app.audit.links import iter_link_elements
from app.audit.tables import body_tables, table_rows
from app.models import Finding
from app.review_models import FixHints, Hint, Suggestion

MAX_CONTEXT = 150
CAPTION_PREFIX = re.compile(r"^\s*(?:fig(?:ure)?|image|diagram|chart|photo|table)\.?\s*\d+[.:)\-–—]?\s*", re.I)

# Unicode script ranges for languages commonly used in Indian classrooms.
SCRIPTS = [
    ("\u0900", "\u097f", "hi", "Devanagari (Hindi, Marathi and others). Use hi for Hindi or mr for Marathi"),
    ("\u0980", "\u09ff", "bn", "Bengali"),
    ("\u0a00", "\u0a7f", "pa", "Gurmukhi (Punjabi)"),
    ("\u0a80", "\u0aff", "gu", "Gujarati"),
    ("\u0b00", "\u0b7f", "or", "Odia"),
    ("\u0b80", "\u0bff", "ta", "Tamil"),
    ("\u0c00", "\u0c7f", "te", "Telugu"),
    ("\u0c80", "\u0cff", "kn", "Kannada"),
    ("\u0d00", "\u0d7f", "ml", "Malayalam"),
    ("\u0600", "\u06ff", "ur", "Arabic script (Urdu and others)"),
]

ALT_CHECKLIST = [
    "Say what the picture shows and why it is there, not what it looks like pixel by pixel.",
    "Keep it under about 150 characters unless it is a complex diagram.",
    "Don't start with \"image of\" or \"picture of\". Screen readers already say it is an image.",
    "If the caption already says it, describe only what the caption leaves out.",
    "Choose Decorative only if the picture adds no information.",
]
LINK_CHECKLIST = [
    "Describe where the link goes or what it does, not \"click here\" or \"read more\".",
    "Make the label make sense on its own, because screen reader users often hear a list of links.",
    "Keep it short. A page or document name is usually enough.",
]


def _clean(text: str, limit: int = MAX_CONTEXT) -> str:
    return excerpt(" ".join(text.split()), limit)


def _add(suggestions: list[Suggestion], value: str | None, source: str, label: str | None = None) -> None:
    value = " ".join((value or "").split()).strip()
    if value and all(item.value.casefold() != value.casefold() for item in suggestions):
        suggestions.append(Suggestion(value=value, source=source, label=label))


def _first_sentences(text: str, limit: int = MAX_CONTEXT) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
    result = ""
    for sentence in sentences:
        candidate = f"{result} {sentence}".strip()
        if len(candidate) > limit:
            break
        result = candidate
    return result


def _style(paragraph) -> str:
    return (word_value(paragraph, "w:pPr/w:pStyle") or "").lower()


def _nearest_heading(paragraphs, index: int) -> str:
    for paragraph in reversed(paragraphs[:index]):
        if _style(paragraph).startswith(("heading", "title")) and (text := visible_text(paragraph).strip()):
            return _clean(text, 80)
    return ""


def title_hints(document: Document, finding: Finding, filename: str) -> FixHints:
    suggestions: list[Suggestion] = []
    _add(suggestions, finding.suggested_value, "A11yra's main suggestion, also shown in the finding")
    paragraphs = body_paragraphs(document)
    for paragraph in paragraphs:
        text = visible_text(paragraph).strip()
        if text and _style(paragraph).startswith(("heading", "title")) and len(text) <= 120:
            _add(suggestions, text, "the first heading in the document")
            break
    first = next((text for paragraph in paragraphs if (text := visible_text(paragraph).strip())), "")
    if first and len(first) <= 80:
        _add(suggestions, first, "the first line of the document")
    stem = " ".join(PurePath(filename).stem.replace("_", " ").replace("-", " ").split())
    if stem:
        _add(suggestions, stem, "the uploaded file name")
    return FixHints(finding_id=finding.id, suggestions=suggestions, hints=[
        Hint(kind="checklist", text="Use the topic a learner would search for, such as the lesson or chapter name."),
        Hint(kind="checklist", text="Avoid file-style names like \"final_v2\" or \"Document1\"."),
    ])


def language_hints(document: Document, finding: Finding) -> FixHints:
    suggestions: list[Suggestion] = []
    _add(suggestions, finding.suggested_value, "a language tag already used inside the document")
    text = " ".join(visible_text(paragraph) for paragraph in body_paragraphs(document))
    counts = {code: sum(start <= char <= end for char in text) for start, end, code, _ in SCRIPTS}
    latin = sum(char.isascii() and char.isalpha() for char in text)
    hints: list[Hint] = []
    ranked = sorted(((count, code) for code, count in counts.items() if count), reverse=True)
    if ranked and ranked[0][0] > latin:
        code = ranked[0][1]
        name = next(description for _, _, item, description in SCRIPTS if item == code)
        _add(suggestions, f"{code}-IN" if code != "ur" else "ur", f"most of the text is written in {name}")
        hints.append(Hint(kind="context", text=f"Most letters in the document are in {name.split('.')[0]}."))
    if latin:
        _add(suggestions, "en-IN", "most of the text uses English letters. en-IN means English (India)")
        _add(suggestions, "en", "English, without a region")
    if ranked and ranked[0][0] <= latin:
        hints.append(Hint(kind="context", text="The document also contains some text in another script. "
                                               "Tag those passages in Word if they are in a different language."))
    hints.append(Hint(kind="checklist", text="Choose the language most of the document is written in."))
    hints.append(Hint(kind="checklist", text="Common tags: en-IN English (India), hi-IN Hindi, ta-IN Tamil, "
                                             "te-IN Telugu, kn-IN Kannada, ml-IN Malayalam, bn-IN Bengali, mr-IN Marathi."))
    return FixHints(finding_id=finding.id, suggestions=suggestions, hints=hints)


def alt_text_hints(document: Document, finding: Finding) -> FixHints:
    paragraphs = body_paragraphs(document)
    image_index = int(finding.locator.get("image_index", -1))
    drawing = next((item for index, (_, item) in enumerate(iter_picture_drawings(document)) if index == image_index), None)
    paragraph_index = int(finding.locator.get("paragraph_index", -1))
    suggestions: list[Suggestion] = []
    hints: list[Hint] = []

    following = visible_text(paragraphs[paragraph_index + 1]).strip() if 0 <= paragraph_index + 1 < len(paragraphs) else ""
    is_caption = following and (_style(paragraphs[paragraph_index + 1]) == "caption" or CAPTION_PREFIX.match(following))
    if is_caption:
        caption = CAPTION_PREFIX.sub("", following).strip()
        hints.append(Hint(kind="context", text=f"Caption below the picture: “{_clean(following)}”"))
        _add(suggestions, _clean(caption), "the caption below the picture. Add what the picture shows that the caption doesn't")
    before = next((visible_text(paragraph).strip() for paragraph in reversed(paragraphs[:max(paragraph_index, 0)])
                   if visible_text(paragraph).strip()), "")
    if before:
        hints.append(Hint(kind="context", text=f"Text just before the picture: “{_clean(before)}”"))
        _add(suggestions, _first_sentences(before), "the text just before the picture. Edit it to describe the picture itself")
    if heading := _nearest_heading(paragraphs, max(paragraph_index, 0)):
        hints.append(Hint(kind="context", text=f"Section: “{heading}”"))

    if drawing is not None:
        blip = drawing.find(".//" + qn("a:blip"))
        part = document.part.related_parts.get(blip.get(qn("r:embed"))) if blip is not None else None
        if part is not None:
            kind = part.content_type.split("/")[-1].upper().replace("JPEG", "JPG")
            hints.append(Hint(kind="context", text=f"Picture file: {kind}, {max(1, round(len(part.blob) / 1024))} KB."))
        extent = drawing.find(qn("wp:extent"))
        if extent is not None and extent.get("cx", "").isdigit():
            hints.append(Hint(kind="context", text=f"Shown about {int(extent.get('cx')) / 914400:.1f} inches wide in the document."))
    hints += [Hint(kind="checklist", text=text) for text in ALT_CHECKLIST]
    return FixHints(finding_id=finding.id, suggestions=suggestions, hints=hints)


def _label_from_url(target: str) -> tuple[str, str | None]:
    try:
        url = urlsplit(target)
    except ValueError:
        return "", None
    if not url.hostname:
        return "", None
    host = url.hostname.removeprefix("www.")
    topic = unquote(url.path.rstrip("/").rsplit("/", 1)[-1])
    topic = re.sub(r"\.(?:html?|php|aspx?|pdf)$", "", topic, flags=re.I)
    topic = " ".join(re.sub(r"[-_+]+", " ", topic).split())
    label = f"{topic.capitalize()} on {host}" if re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]{2,60}", topic) else f"{host} page"
    return excerpt(host + url.path, 80), label


def link_text_hints(document: Document, finding: Finding) -> FixHints:
    paragraphs = body_paragraphs(document)
    paragraph_index = int(finding.locator.get("paragraph_index", -1))
    link_index = int(finding.locator.get("link_index", -1))
    suggestions: list[Suggestion] = []
    hints: list[Hint] = []
    _add(suggestions, finding.suggested_value, "the page name in the link's address")
    if 0 <= paragraph_index < len(paragraphs):
        paragraph = paragraphs[paragraph_index]
        link = next((item for index, item in enumerate(iter_link_elements(paragraph)) if index == link_index), None)
        if link is not None:
            relationship = document.part.rels.get(link.get(qn("r:id")))
            target = relationship.target_ref if relationship is not None else ""
            destination, url_label = _label_from_url(target)
            if destination:
                hints.append(Hint(kind="context", text=f"The link goes to {destination}."))
            label = visible_text(link).strip()
            sentence = visible_text(paragraph).strip()
            lead = sentence.split(label, 1)[0].strip() if label and label in sentence else ""
            if lead.endswith(":") and 2 < len(lead) <= 60:
                _add(suggestions, lead.rstrip(":").strip(), "the words just before the link")
            elif lead.endswith(",") and 8 < len(lead) <= 90:
                phrase = re.sub(r"^(?:for|see|to|you can find)\s+", "", lead.rstrip(",").strip(), flags=re.I)
                _add(suggestions, phrase[:1].upper() + phrase[1:], "the sentence around the link")
            _add(suggestions, url_label, "the link's address")
            if sentence:
                hints.append(Hint(kind="context", text=f"Sentence around the link: “{_clean(sentence)}”"))
    hints += [Hint(kind="checklist", text=text) for text in LINK_CHECKLIST]
    return FixHints(finding_id=finding.id, suggestions=suggestions, hints=hints)


def table_header_hints(document: Document, finding: Finding) -> FixHints:
    tables = body_tables(document)
    table_index = int(finding.locator.get("table_index", -1))
    hints: list[Hint] = []
    if 0 <= table_index < len(tables) and (rows := table_rows(tables[table_index])):
        first = rows[0]
        cells = [cell for cell in first.xpath("./w:tc")]
        names = [_clean(visible_text(cell), 40) or "(empty)" for cell in cells]
        hints.append(Hint(kind="context", text=f"The first row reads: {' | '.join(names)}"))
        hints.append(Hint(kind="context", text=f"The table has {len(rows)} rows and {len(cells)} columns."))
        if any(name == "(empty)" for name in names):
            hints.append(Hint(kind="context", text="Some first-row cells are empty. Add a column name in Word first."))
    hints += [
        Hint(kind="checklist", text="Mark the first row as the header only if each cell names its column."),
        Hint(kind="checklist", text="If the first row holds data, add a header row in Word first."),
    ]
    return FixHints(finding_id=finding.id, suggestions=[], hints=hints)


def heading_hints(document: Document, finding: Finding) -> FixHints:
    suggestions: list[Suggestion] = []
    level = finding.suggested_value or (match[1] if (match := re.search(r"Heading ([1-6])", finding.suggestion)) else None)
    if level:
        _add(suggestions, level, "the headings around it in the document outline", label=f"Heading {level}")
    paragraphs = body_paragraphs(document)
    paragraph_index = int(finding.locator.get("paragraph_index", -1))
    hints: list[Hint] = []
    if heading := _nearest_heading(paragraphs, max(paragraph_index, 0)):
        hints.append(Hint(kind="context", text=f"The heading before it is “{heading}”."))
    hints += [
        Hint(kind="checklist", text="Use Heading 1 for the document's main title, Heading 2 for sections, Heading 3 inside them."),
        Hint(kind="checklist", text="Don't skip levels, for example from Heading 1 straight to Heading 3."),
    ]
    return FixHints(finding_id=finding.id, suggestions=suggestions, hints=hints)


def build_hints(document: Document, finding: Finding, filename: str = "") -> FixHints | None:
    """Return hints for a teacher-approved finding, or None if its fix type has no hints."""
    if finding.fixable != "teacher_approved":
        return None
    if finding.check_id == "title":
        return title_hints(document, finding, filename)
    if finding.check_id == "language":
        return language_hints(document, finding)
    if finding.check_id == "images":
        return alt_text_hints(document, finding)
    if finding.check_id == "links":
        return link_text_hints(document, finding)
    if finding.check_id == "tables":
        return table_header_hints(document, finding)
    if finding.check_id == "headings":
        return heading_hints(document, finding)
    return None
