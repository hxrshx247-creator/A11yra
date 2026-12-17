"""Review flag endpoints (v2 extension, additive).

Flags are recomputed from the current working copy on every request, so they
follow each audit and re-audit. They never change checks or audit progress.
"""

from io import BytesIO

from docx import Document as WordDocument
from fastapi import APIRouter, Depends, Request, Response

from app.api.routes import document_not_found, parse_document_id
from app.core.errors import ApiError
from app.product.workspaces import require_role
from app.review.detectors import detect_review_flags
from app.review.hints import build_hints
from app.review.storage import read_acks, write_acks
from app.review_models import FixHints, ReviewFlag, ReviewFlagList

router = APIRouter(prefix="/api", tags=["Review flags"])


def flag_not_found() -> ApiError:
    return ApiError(404, "flag_not_found", "This review flag could not be found. Reload the audit to see current flags.")


def _current_flags(session, store) -> list[ReviewFlag]:
    state = store.current_state(session)
    try:
        document = WordDocument(BytesIO((state / "working.docx").read_bytes()))
    except (OSError, ValueError):
        raise ApiError(500, "storage_failed", "The server could not read the document. Try uploading it again.") from None
    acknowledged = read_acks(session)
    flags = detect_review_flags(document)
    for flag in flags:
        if flag.id in acknowledged:
            flag.status = "acknowledged"
    return flags


@router.get("/documents/{id}/review-flags")
def list_review_flags(id: str, request: Request, response: Response,
                      _context=Depends(require_role("viewer", document=True, active=True))) -> ReviewFlagList:
    store = request.app.state.documents
    with store.locked_session(parse_document_id(id)) as session:
        if session is None:
            raise document_not_found()
        flags = _current_flags(session, store)
    response.headers["Cache-Control"] = "no-store"
    return ReviewFlagList(flags=flags)


def _set_acknowledged(id: str, flag_id: str, request: Request, response: Response, acknowledged: bool) -> ReviewFlag:
    store = request.app.state.documents
    with store.locked_session(parse_document_id(id)) as session:
        if session is None:
            raise document_not_found()
        flag = next((item for item in _current_flags(session, store) if item.id == flag_id), None)
        if flag is None:
            raise flag_not_found()
        saved = read_acks(session)
        saved = saved | {flag_id} if acknowledged else saved - {flag_id}
        try:
            write_acks(session, saved)
        except OSError:
            raise ApiError(500, "storage_failed", "The server could not save your review. Try again.") from None
        flag.status = "acknowledged" if acknowledged else "flagged"
    response.headers["Cache-Control"] = "no-store"
    return flag


@router.post("/documents/{id}/review-flags/{flag_id}/acknowledge")
def acknowledge_review_flag(id: str, flag_id: str, request: Request, response: Response,
                            _context=Depends(require_role("editor", document=True, active=True))) -> ReviewFlag:
    return _set_acknowledged(id, flag_id, request, response, True)


@router.delete("/documents/{id}/review-flags/{flag_id}/acknowledge")
def withdraw_review_flag(id: str, flag_id: str, request: Request, response: Response,
                         _context=Depends(require_role("editor", document=True, active=True))) -> ReviewFlag:
    return _set_acknowledged(id, flag_id, request, response, False)


@router.get("/documents/{id}/findings/{finding_id}/hints")
def finding_hints(id: str, finding_id: str, request: Request, response: Response,
                  context=Depends(require_role("viewer", document=True, active=True))) -> FixHints:
    _, _, doc = context
    store = request.app.state.documents
    with store.locked_session(parse_document_id(id)) as session:
        if session is None:
            raise document_not_found()
        state = store.current_state(session)
        try:
            audit = store.read_audit(state)
            document = WordDocument(BytesIO((state / "working.docx").read_bytes()))
        except (OSError, ValueError):
            raise ApiError(500, "storage_failed", "The server could not read the document. Try uploading it again.") from None
    finding = next((item for item in audit.findings if item.id == finding_id), None)
    if finding is None:
        raise ApiError(404, "finding_not_found", "This finding could not be found. Reload the audit to see current findings.")
    hints = build_hints(document, finding, doc.filename)
    if hints is None:
        raise ApiError(422, "fix_not_supported", "Suggestions are only available for findings you can fix in A11yra.")
    response.headers["Cache-Control"] = "no-store"
    return hints
