"""What the source says about the end of a text (standtyp "Aufh"), in its own words, and the last day if it is certain."""
from __future__ import annotations

import datetime
import re

_WHOLE = re.compile(r"(?:Die|Diese) (?:V|Verordnung) tritt\b|Das G tritt\b|(?:V|G|AnO) aufgeh\. durch\b")
# The end of a part, or an end with a condition.
_NOT_ALL = re.compile(r"Ausnahme|ausgenommen|soweit|Maßgabe|dadurch|verlängert|teilweise|Einschränkung|an dem Tag|nach der|Jahres", re.I)
_DAY = r"(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})"


def validity(statements: list[str]) -> dict:
    """{"ending": [the source's words], "last_day": "2026-12-31", "ending_kind": "repealed" | "expired"}"""
    out: dict = {"ending": statements}
    if len(statements) != 1:
        return out
    text = statements[0]
    if not _WHOLE.match(text) or _NOT_ALL.search(text):
        return out
    m = re.search(rf"(mit Ablauf (?:des|d\.)|am|mWv) {_DAY}(?: außer Kraft)?\.?$", text)
    if not m:
        return out
    day = datetime.date(int(m[4]), int(m[3]), int(m[2]))
    if not m[1].startswith("mit Ablauf"):  # from this day on it is no longer in force
        day -= datetime.timedelta(1)
    return {**out, "last_day": day.isoformat(), "ending_kind": "repealed" if "aufgeh." in text else "expired"}
