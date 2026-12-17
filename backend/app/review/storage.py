"""Keep "Reviewed by you" acknowledgements next to the document's own files.

Acknowledgements live in the document's private session folder, so they are
deleted together with the document when it expires or is removed. No database
table is needed. Callers must hold the DocumentStore session lock.
"""

import json
from contextlib import suppress
from pathlib import Path

ACKS_FILE = "review-acks.json"


def read_acks(session: Path) -> set[str]:
    with suppress(OSError, ValueError, TypeError):
        data = json.loads((session / ACKS_FILE).read_bytes())
        return {item for item in data.get("acknowledged", []) if isinstance(item, str)}
    return set()


def write_acks(session: Path, acknowledged: set[str]) -> None:
    staged = session / f"{ACKS_FILE}.tmp"
    staged.write_text(json.dumps({"acknowledged": sorted(acknowledged)}), encoding="utf-8")
    staged.replace(session / ACKS_FILE)
