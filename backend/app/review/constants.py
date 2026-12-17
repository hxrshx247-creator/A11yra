"""Thresholds and wording for review flag detectors.

All values are deliberately conservative: a missed flag is better than a noisy
one, and every flag can be dismissed with "Reviewed by you".
"""

# Word stores sizes in EMU: 914,400 EMU = 1 inch.
EMU_PER_INCH = 914_400

# A picture at least this wide is treated as "page sized" for scan detection.
# A portrait A4 or Letter page with normal margins has about 6 to 6.5 inches of text width.
LARGE_IMAGE_MIN_WIDTH_EMU = int(4.5 * EMU_PER_INCH)

# Flag a run of this many large picture-only paragraphs in a row (empty paragraphs between them are ignored).
SCAN_MIN_CONSECUTIVE_IMAGES = 2

# Also flag the whole document when large pictures dominate it:
# at least this many large picture-only paragraphs ...
SCAN_DOMINANT_MIN_IMAGES = 2
# ... and fewer than this many characters of real text per large picture.
SCAN_DOMINANT_MAX_TEXT_PER_IMAGE = 200

ID_PREFIX = {
    "equation": "eq",
    "floating_content": "float",
    "possible_scan": "scan",
    "complex_table": "table",
}

WHY_IT_MATTERS = {
    "equation": "Screen readers may not read Word equations reliably, especially after the document is exported "
                "to other formats.",
    "floating_content": "Floating text boxes and pictures can be read out of order or skipped by screen readers.",
    "possible_scan": "Text inside a picture cannot be read by screen readers, magnifiers that reflow text, "
                     "or read-aloud tools.",
    "complex_table": "Merged or nested cells make it hard to move through a table cell by cell and to hear "
                     "which header each cell belongs to.",
}

WHAT_TO_CHECK = {
    "equation": "Fix this in Word: confirm the equation reads correctly with a screen reader. If you are unsure, "
                "add a short spoken description in the text next to it.",
    "floating_content": "Fix this in Word: set the item's text wrapping to \"In line with text\", or check that it is "
                        "read at the right point in the reading order.",
    "possible_scan": "Fix this in Word: replace pictures of text with real text, or share a text version alongside "
                     "the document.",
    "complex_table": "Fix this in Word: split merged cells or simplify the table, or check it cell by cell with a "
                     "screen reader.",
}
