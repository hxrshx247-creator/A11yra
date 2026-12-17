"""Types for review flags (v2 extension, additive).

Review flags point at content A11yra cannot safely fix. They are separate from
the six checks and never change check results or audit progress. Keep this file
in sync by hand with frontend/src/types/contract-extension.ts.
"""

from typing import Literal

from pydantic import BaseModel

FlagKind = Literal["equation", "floating_content", "possible_scan", "complex_table"]
FlagStatus = Literal["flagged", "acknowledged"]
FlagConfidence = Literal["high", "medium", "low"]


class ReviewFlag(BaseModel):
    id: str
    kind: FlagKind
    location: str
    locator: dict[str, int | str]
    evidence: str
    why_it_matters: str
    what_to_check: str
    confidence: FlagConfidence
    status: FlagStatus = "flagged"


class ReviewFlagList(BaseModel):
    flags: list[ReviewFlag]


class Suggestion(BaseModel):
    """A value the teacher can copy into the fix form. Never applied automatically."""

    value: str
    source: str
    label: str | None = None


class Hint(BaseModel):
    kind: Literal["context", "checklist"]
    text: str


class FixHints(BaseModel):
    finding_id: str
    suggestions: list[Suggestion]
    hints: list[Hint]
