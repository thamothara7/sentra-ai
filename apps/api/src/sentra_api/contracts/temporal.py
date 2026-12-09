"""Point-in-time cutoff parsing utilities (IST day-end or explicit timezone offset)."""

import re
from datetime import date, datetime, timedelta, timezone

from sentra_api.contracts.errors import MalformedDocumentError

_IST = timezone(timedelta(hours=5, minutes=30))
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_as_of_cutoff(as_of: str | None) -> datetime | None:
    """Parse YYYY-MM-DD (end of day in IST) or timezone-aware ISO-8601 timestamp."""
    if as_of is None:
        return None
    cleaned = as_of.strip()
    if _DATE_ONLY_RE.match(cleaned):
        try:
            d = date.fromisoformat(cleaned)
        except ValueError as exc:
            raise MalformedDocumentError(f"Invalid as_of date: {as_of!r}") from exc
        return datetime(d.year, d.month, d.day, 23, 59, 59, 999999, tzinfo=_IST)
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise MalformedDocumentError(f"Invalid as_of timestamp: {as_of!r}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise MalformedDocumentError("as_of timestamp must include an explicit timezone offset")
    return dt
