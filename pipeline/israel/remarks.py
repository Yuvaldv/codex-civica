"""Which editor's notes only say how the source reads: "[במקור: …]", '[צ"ל: …]', "[כך נכתב במקור.]"."""
from __future__ import annotations

import re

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
