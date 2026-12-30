"""Which editor's notes only say how the source reads: "[במקור: …]", '[צ"ל: …]', "[כך נכתב במקור.]"."""
from __future__ import annotations

import re
from datetime import date, timedelta

HEADING = "הבדלים מהנוסח המקורי והערות"
_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_WITHHELD = re.compile("(?:ניכוי|מדידה|מס) במקור")  # tax at source
_SAYS_MORE = re.compile(r"מתואם|נכון לשנת|בהודעה מיום|\(החל מיום")  # updated sums, days, notices: needed beside the text


def is_remark(note: str) -> bool:
    text = re.sub(r"[.:,;]$", "", _MARKS.sub("", note).strip().replace("״", '"'))
    if text[:1] + text[-1:] not in ("[]", "()") or _SAYS_MORE.search(text):
        return False
    depth = 0
    for i, c in enumerate(text):  # one pair of brackets around all of it
        depth += (c in "[(") - (c in ")]")
        if depth == 0 and i < len(text) - 1:
            return False
    inner = text[1:-1].strip()
    return bool(re.match('במקור(?![א-ת])|צ"ל|צריך להיות', inner)
                or re.search("(?<![א-ת])במקור(?![א-ת])", _WITHHELD.sub("", inner)))


_NUMBERED = re.compile(r"#+ (\d[\dא-ת]*(?:\.\d+)*)\\?\. ")
_STARTS = re.compile(r"- <small>\((?:החל|הוראת שעה[^)]{0,20}?) מיום (\d{1,2})\.(\d{1,2})\.(\d{4})\):</small>")


def mark_versions(body: str) -> str:
    """Where a section stands twice, as it is now and as it will be from a given day, the source says so only at the second.
    Without a word at the first, the two look like a mistake."""
    lines = body.split("\n")
    first = lambda at: next((i for i in range(at + 1, len(lines)) if lines[i].strip() and not lines[i].startswith(">")), at)  # noqa: E731
    heads = [i for i, line in enumerate(lines) if line.startswith("#")]
    notes = {}
    for now, later in zip(heads, heads[1:]):
        a, b = _NUMBERED.match(lines[now]), _NUMBERED.match(lines[later])
        if not a or not b or a[1] != b[1] or not (start := _STARTS.match(lines[first(later)])):
            continue
        at = first(now)
        if at >= later or lines[at].startswith("- <small>("):
            continue
        day = date(int(start[3]), int(start[2]), int(start[1]))
        last = day - timedelta(days=1)
        notes[at] = (f"- <small>(נוסח זה חל עד יום {last.day}.{last.month}.{last.year}. "
                     f"הנוסח שחל מיום {day.day}.{day.month}.{day.year} מופיע מיד אחריו.)</small>")
    return "\n".join(f"{notes[i]}\n{line}" if i in notes else line for i, line in enumerate(lines))
