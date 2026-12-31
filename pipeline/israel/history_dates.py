"""When did each wording of a section start? Follows the sections through the old versions of the source page and gives
every change its day, by the rules in pipeline/LAW_BY_DATE.md and the days written by hand in data/history/<law>.json."""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.history import HE, RAW, cited, units, units_2006, words  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data" / "history"
# "(((החל מיום 1.1.2016)))", "(((הוראת שעה עד יום 31.12.2018)))": what the source writes beside wording that isn't for always.
MARK = re.compile(r"\({2,3}(?!\()((?:(?!\)\)).)*?(?:מיום|מים|עד יום|הורא[תה] שעה|יוחלף|תוחלף|בטל |תוקפו|תוקף|פקע|נוסח הפסקה)(?:(?!\)\)).)*)\){2,3}:?")
_DAY = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})")
_MONTHS = "ינואר פברואר מרס אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר".split()


@dataclass
class Version:
    start: str
    text: str | None  # None: the section isn't in the law
    by: str = ""
    why: str = ""
    seen: list[str] = field(default_factory=list)
    note: str = ""  # what the reader must know, such as a day that isn't certain


def marks(text: str) -> set[str]:
    return {re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", m[1]).strip() for m in MARK.finditer(re.sub("<!--.*?-->", "", text))}


def unmarked(text: str | None) -> list[str] | None:
    return None if text is None else words(MARK.sub(" ", re.sub("<!--.*?-->", "", text, flags=re.S)))


def days_in(mark: str) -> list[str]:
    text = re.sub(r"<s>.*?</s>", "", mark)
    text = re.sub(rf"(\d{{1,2}}) ב?({'|'.join(_MONTHS)}) (\d{{4}})", lambda m: f"{m[1]}.{_MONTHS.index(m[2]) + 1}.{m[3]}", text)
    return [f"{int(y):04}-{int(m):02}-{int(d):02}" for d, m, y in _DAY.findall(text)]


def next_day(day: str) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(1)).isoformat()


def hunks(a: str | None, b: str | None) -> list[tuple[str, str]]:
    x, y = words(a or ""), words(b or "")
    return [(" ".join(x[i:j]), " ".join(y[m:n]))
            for t, i, j, m, n in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if t != "equal"]


def followed(law: str, known: dict) -> dict[str, list[list]]:
    """Section -> [[revision, text]], a new line for each change of a word or a mark."""
    ids = (DATA / f"{law}-revisions.txt").read_text().split()
    ids = [known["first_revision"], *(i for i in ids if int(i) > int(known["first_revision"]))]
    alias = known.get("same_section", {})
    skip = [(re.compile(s["sections"]), s["from"], s["to"]) for s in known.get("skip_sections", [])]
    out: dict[str, list[list]] = {}
    for n, i in enumerate(ids):
        part = {alias.get(k, k): v for k, v in units((RAW / f"{i}.txt").read_text(encoding="utf-8")).items()}
        for key in dict.fromkeys([*out, *part]):
            if any(r.fullmatch(key) and int(a) <= int(i) <= int(b) for r, a, b in skip):
                continue
            text = part.get(key)
            line = out.setdefault(key, [[i, None]] if n else [])
            if line and (words(line[-1][1]) if line[-1][1] is not None else None) == (words(text) if text is not None else None):
                line[-1][1] = text if text is not None else line[-1][1]
            else:
                line.append([i, text])
    return out


def new_citations(a: str | None, b: str | None) -> list[str]:
    before = [c for _, c in cited(a or "@")]
    after = [c for _, c in cited(b or "@")]
    return after[len(before):] if len(after) > len(before) else []


def dated(law: str) -> tuple[dict[str, list[Version]], list[str]]:
    """Section -> its wordings since the first version we have, each with its first day; and a report of what was decided."""
    known = json.loads((DATA / f"{law}.json").read_text(encoding="utf-8"))
    revisions = json.loads((RAW / f"{law}-revisions.json").read_text(encoding="utf-8"))
    day_of = {str(r["revid"]): r["timestamp"][:10] for page in revisions.values() for r in page}
    out: dict[str, list[Version]] = {}
    report: list[str] = []
    for key, line in followed(law, known).items():
        versions = [Version(known["first_day"], line[0][1], seen=[day_of[line[0][0]]])]
        for (_, a), (rev, b) in zip(line, line[1:]):
            seen = day_of[rev]
            start, why = _start(known, key, seen, a, b)
            what = " ; ".join(f"{p[:70]} → {q[:70]}" for p, q in hunks(a, b)[:4])
            report.append(f"{'=' if start is None else start} {seen} {key} [{why}] {what}")
            last = versions[-1]
            if start is None or start <= last.start:  # typing, or a second step of the same change
                last.text = b
                last.seen.append(seen)
            else:
                versions.append(Version(start, b, " ".join(new_citations(a, b)), why, [seen]))
        out[key] = versions
    return out, report


def _start(known: dict, key: str, seen: str, a: str | None, b: str | None) -> tuple[str | None, str]:
    """The first day of wording b that the source had from the day `seen`. None: the law didn't change, only the page."""
    for rule in known["changes"]:
        if rule["seen"] == seen and re.fullmatch(rule.get("sections", ".*"), key) and (
                "words" not in rule or re.search(rule["words"], " ".join(f"{p} {q}" for p, q in hunks(a, b)))):
            return rule["start"], rule.get("why", "")
    gone = marks(a or "") - marks(b or "")
    new = marks(b or "") - marks(a or "")
    same = unmarked(a) == unmarked(b)
    if same and new:  # an order put the day off, or made a temporary wording longer: worth its own line, if we know the day
        return known["published"].get(seen), "mark reworded"
    if new_citations(a, b) and seen in known["published"] and not any(d == seen for m in gone for d in days_in(m)):
        return known["published"][seen], "published"
    if gone:
        starts = {d for m in gone if re.search("החל|מיום .*(?:יוחלף|תוחלף)|יוחלף|תוחלף|^מיום|בטל", m) for d in days_in(m)}
        ends = {next_day(d) for m in gone if re.search("עד|יפקעו|תוקפ", m) and not re.search("החל מיום", m) for d in days_in(m)[-1:]}
        near = sorted(d for d in starts | ends if d <= next_day(seen))
        if near:
            return near[-1], "mark: " + " / ".join(sorted(gone))[:80]
    if same and a is not None and b is not None:
        return None, "mark"
    if seen in known["published"] and (a is None or b is None or new_citations(a, b)):
        return known["published"][seen], "published"
    return None, "typing"


if __name__ == "__main__":
    result, lines = dated(sys.argv[1])
    print("\n".join(lines))
    print(len(result), sum(len(v) - 1 for v in result.values()), file=sys.stderr)
