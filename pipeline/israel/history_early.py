"""The wordings between the page of 2006 and the first page that marks amendments (2014).

Between the two there is no page to follow, so each wording is made from the official amendments: a section with one amendment
had the wording of 2006 until that day and the wording of 2014 after it; a section with more has its steps written by hand in
data/history/<law>-early.json, as "in place of X comes Y" on the wording before. Every step must find its words, or the run fails."""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.history import RAW, cited, units, units_2006, words  # noqa: E402
from israel.history_dates import DATA, Version, hunks  # noqa: E402


def typing(p: str, q: str) -> bool:
    """The same words in another spelling (ועדה/וועדה), or one letter mistyped. Numbers must be the same."""
    if re.sub(r"\D", "", p) != re.sub(r"\D", "", q):
        return False
    a, b = (re.sub("[וי]", "", "".join(x.split())) for x in (p, q))
    if a == b and len(a) > 1:
        return True
    return min(len(a), len(b)) >= 4 and abs(len(a) - len(b)) <= 2 and difflib.SequenceMatcher(None, a, b).ratio() >= .86


def restyled(part: str) -> str:
    """The marks of 2006 as the marks of today: '''1. title''' → @ 1. title, ::(1) → :: (1), '''"word"''' → - "word"."""
    head, _, body = part.partition("\n")
    head = re.sub(r"^(\d+\S*?)\s*\.\s*", r"@ \1. ", head.replace("'''", "").strip())
    out = [head]
    for line in body.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        line = re.sub(r"^(:+)\s*'''\s*(\".*?\")\s*'''", r"\1- \2", line)
        line = re.sub(r"^(:+)\s*(?=[^:\s-])", r"\1 ", line.replace("'''", "").replace(" – ", " - "))
        if line:
            out.append(line)
    return "\n".join(out) + "\n"


def in_today_spelling(old: str, new: str) -> str:
    """The old wording, with every line that didn't change taken from the new page: its links, its spelling, its commas."""
    theirs = [(line, words(line)) for line in new.split("\n")[1:] if line.strip()]
    out = []
    for n, line in enumerate(old.split("\n")):
        if n == 0:
            title = re.sub(r"\s*\((?:תיקון|תיקונים): .*", "", new.split("\n", 1)[0])
            known = [c for y, c in cited(new) if y < 5767]
            same = all(typing(p, q) for p, q in hunks(line, title))
            line = (title if same else line) + (f" (תיקון: {', '.join(known)})" if known else "")
        elif line.strip():
            mine = words(line)
            near = [t for t, w in theirs if w == mine or (abs(len(w) - len(mine)) <= 3 and
                                                        all(typing(p, q) for p, q in hunks(line, t)))]
            if near:
                line = min(near, key=lambda t: len(hunks(line, t)))
            elif m := re.match(r":+ (\(\S+\)|- \".*?\")", line):  # the depth of the same item today
                depths = {t[:len(t) - len(t.lstrip(":"))] for t, _ in theirs if t.lstrip(": ").startswith(m[1])}
                if len(depths) == 1:
                    line = depths.pop() + line.lstrip(":")
        out.append(line)
    return "\n".join(out)


def _step(now: str | None, new: str, s: dict) -> str | None:
    """The wording after one amendment."""
    if s.get("last"):
        return new
    if "text" in s:
        return "\n".join(s["text"]) + "\n" if s["text"] else None
    lines = (new if s.get("new") else now or "").split("\n")

    def at(pattern: str, where: list[str], start: int = 0) -> int:
        found = [n for n, line in enumerate(where) if n >= start and re.match(pattern, line)]
        if not found:
            raise ValueError(f"no line {pattern}")
        return found[0]
    theirs = new.split("\n")
    for after, a, b in s.get("take", []):  # lines the amendment added, as the later page has them
        n = at(a, theirs)
        put = at(after, lines) + 1
        lines[put:put] = theirs[n:at(b, theirs, n) + 1]
    for after, words_ in s.get("after", []):
        n = at(after, lines) + 1
        lines[n:n] = words_.split("\n")
    for pattern in s.get("drop", []):
        at(pattern, lines)
        lines = [line for line in lines if not re.match(pattern, line)]
    out = "\n".join(lines)
    for a, b in s.get("edits", []):
        if out.count(a) != 1:
            raise ValueError(f"{out.count(a)} times: {a}")
        out = out.replace(a, b)
    return out


def _cited(text: str, known: list[str], by: str) -> str:
    """The heading names the amendments up to this wording, as the page does."""
    head, _, rest = text.partition("\n")
    names = [*known, *([by] if by and by not in known else [])]
    head = re.sub(r"\s*\((?:תיקון|תיקונים): .*", "", head) + (f" (תיקון: {', '.join(names)})" if names else "")
    return f"{head}\n{rest}"


def early(law: str) -> tuple[dict[str, list[Version]], list[str]]:
    known = json.loads((DATA / f"{law}-early.json").read_text(encoding="utf-8"))
    same = known["same_section"]
    old, new = ({same.get(k, k): v for k, v in read((RAW / f"{known[r]}.txt").read_text(encoding="utf-8")).items()}
                for read, r in ((units_2006, "first_revision"), (units, "next_revision")))
    first, days, (year, until) = known["first_day"], known["amendments"], known["years"]
    out, report = {}, []
    for key, text in new.items():
        heading = "#" in key or key[0] == "@"
        every = [(y, c) for y, c in cited(re.sub(r"[= ]*(?:__NOTOC__)?[= ]*$", "", text.split("\n", 1)[0]) if heading else text)]
        cites = [c for y, c in every if year <= y <= until]
        before = None
        if key in old:
            before = text if heading else in_today_spelling(restyled(old[key]), text)
            for a, b in known["fix"].get(key, []):
                before = before.replace(a, b)
        late = next((r for p, r in known["late"].items() if re.fullmatch(p, key)), None)
        ended = next((r for r in known["ended"] if re.fullmatch(r["sections"], key)), None)
        added = next((d for p, d in known["added"].items() if re.fullmatch(p, key)), None)
        line = [Version(first, before)]
        if key in known["steps"]:
            names = [c for y, c in every if y < year]
            if before is None and key == "158יא" or not cites:
                line = [Version(first, re.sub(r"(?m)^: \(\(\(בטל מיום.*\n", "", text))]
            for s in known["steps"][key]:
                try:
                    now = _step(line[-1].text, text, s)
                except ValueError as e:
                    raise SystemExit(f"{key} {s['start']}: {e}\n{line[-1].text}") from None
                if s.get("by"):
                    names += [s["by"]] if s["by"] not in names else []
                if now and not s.get("last"):
                    now = _cited(now, names, "")
                line.append(Version(s["start"], now, s.get("by", ""), s.get("why", ""), note=s.get("note", "")))
            if line[-1].text != text:
                raise SystemExit(f"{key}: the last step isn't the wording of {known['next_revision']}")
        elif added:
            line = [Version(first, None), Version(added, text)]
        elif ended:
            line = [Version(first, re.sub(r" ?\(\(\(פקע\)\)\)| ?\(תיקון:.*?\)|__NOTOC__ ?", "", old[key]) if heading else before),
                    Version(ended["day"], None, "", ended["why"]), Version(days[cites[0]] if cites else "2014-08-01", text, *cites[:1])]
        elif heading or not cites:
            line = [Version(first, text)]
            if before is None:
                report.append(f"absent in 2006, no amendment: {key} {text[:60]!r}")
        elif len(cites) == 1:
            line.append(Version(late["day"] if late else days[cites[0]], text, cites[0], note=late["note"] if late else ""))
            report.append(f"{line[-1].start} {cites[0]} {key} " + ("new" if before is None else " ; ".join(
                f"{p[:160]} → {q[:160]}" for p, q in hunks(before, text) if not typing(p, q))))
        else:
            raise SystemExit(f"{key} needs steps: {cites}")
        out[key] = line
    return out, report


if __name__ == "__main__":
    result, lines = early(sys.argv[1])
    print("\n".join(lines))
    print(len(result), sum(len(v) - 1 for v in result.values()), file=sys.stderr)
