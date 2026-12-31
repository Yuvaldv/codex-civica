"""Writes site/static/history/israel/<law>.json for every law whose history history_follow.py could follow.

  python pipeline/israel/history_pages.py [law ...]
  python pipeline/israel/history_pages.py [regulations] unchanged      those that weren't amended
  python pipeline/israel/history_pages.py regulations [id ...]

The form is that of history_build.py, with one thing more: {"unknown": true} is a time in which the law said something else that
isn't known; the site then shows the wording that came after it and says so. A law is written only if its wording of today comes
out word for word as on its page."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import convert  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402
from israel.history import units, words  # noqa: E402
from israel.history_build import _EDITORS, OUT, PAGES, REG, ROOT, label, regs, rounds  # noqa: E402
from israel.history_undo import balanced  # noqa: E402
from israel.history_follow import CACHE, FLOOR, KEPT, Law, acts, body_of, cites, concerns, named  # noqa: E402

BY_HAND = {"2000613"}  # history_build.py
TODAY = "2026-12-31"
WHAT = {"start": "תחילת התוקף", "end": "תום התוקף", "lapsed": "פקיעה או ביטול", "gone": "", "came": ""}
NOTE = {"unclear": "היום המדויק שבו נכנס השינוי לתוקף לא נבדק",
        "postponed": "היום נקבע בתיקון עצמו, שאפשר לדחות אותו או התנה אותו. לא נבדק אם נדחה" if REG else
                     "היום נקבע בחוק המתקן, שאפשר לדחות אותו או התנה אותו בתקנות. לא נבדק אם נדחה",
        "mended": "המקור תיקן מאז ניסוח בסעיף זה בלי לציין " + ("תיקון של התקנות" if REG else "תיקון לחוק"),
        "undone": "הנוסח הורכב מהנוסח שאחריו לפי חוברת התיקון הרשמית"}


def _same(a, b) -> bool:
    if a.unknown or b.unknown or (a.text is None) != (b.text is None):
        return a.unknown and b.unknown
    read = lambda t: words(_EDITORS.sub("", t))  # noqa: E731
    return a.text is None or read(a.text.partition("\n")[2]) == read(b.text.partition("\n")[2])


def lines(law: Law) -> dict[str, list]:
    """The wordings of each section, without steps in which nothing that is read changed."""
    out = {}
    by_citation = acts(law.id, law.pages[-1][1])[0]
    for key, line in law.lines.items():
        keep = [line[0]]
        for w in line[1:]:
            if w.start > TODAY:
                break
            if _same(keep[-1], w):
                keep[-1].text = w.text
            else:
                keep.append(w)
        for w in keep[:-1]:
            if w.text:
                w.text = balanced(w.text)
        out[key] = keep
        # A wording names the amendments made until then: the source adds the later ones to a heading that is mended.
        later: set[str] = set()
        for w in reversed(keep):
            if w.text and later:
                head, _, rest = w.text.partition("\n")
                left = [c for c in cites(head) if not named(f"@ (תיקון: {c})", by_citation) & later]
                if len(left) < len(cites(head)):
                    w.text = re.sub(r"\s*\((?:תיקון|תיקונים):? .*", "", head) + (f" (תיקון: {', '.join(left)})" if left else "") + "\n" + rest
            later |= set(w.by)
    return out


def doubts(law: Law, history: dict) -> list[tuple[str, str, str]]:
    """What leaves a day of effect uncertain: (file, day of publication, clause), once for each wording. For reading by hand."""
    return [(act.url or act.where, act.published or "", clause) for key, line in history.items() for w in line if "unclear" in w.note
            for c in w.by if (act := law.acts.get(c)) for clause in act.unclear if concerns(clause, key, law, c)] + \
        [("", "", w.what) for line in history.values() for w in line if "unclear" in w.note and not w.by]


def loose(law: Law, history: dict, begin: str) -> list[dict]:
    """The amendments that the law lists, and of which no section tells: neither a change by them, nor a wording that isn't known.
    "until" is the day of effect, or the end of the Jewish year when the day of publication isn't known."""
    traced = {c for line in history.values() for w in line for c in w.by}
    out = []
    for n, (key, act) in enumerate(acts(law.id, law.pages[-1][1])[1].items()):
        year = int(re.search(r"\d{4}", key)[0])
        until = act.day or act.published or f"{year - 3760}-10-01"
        if n == 0 or key in traced or (act.published or until) <= begin or act.published and act.published <= FLOOR or until > TODAY and act.published \
                or not act.published and year <= 5766 or re.match(r"ת\"ט|תיקון טעו", act.name):
            continue
        told = any(w.unknown and w.start < until for k, names in law.cited.items() if key in names for w in history.get(k, []))
        if not told:
            out.append({"until": until, "name": act.name or "תיקון", "in": act.where, **({"url": act.url} if act.url else {})})
    return out


def build(law_id: str) -> dict:
    law = Law(law_id)
    history = lines(law)
    (KEPT / "doubts").mkdir(exist_ok=True)
    (KEPT / "doubts" / f"{law_id}.json").write_text(json.dumps(doubts(law, history), ensure_ascii=False), encoding="utf-8")
    today_body = units(body_of(convert.corrected(law_id, law.raw["page"]["content"], *([regs.CORRECTIONS] if REG else []))))
    history = {k: v for k, v in history.items() if k in today_body or any(w.text for w in v)}
    olders = [body_of(content) for _, content in reversed(law.pages)]
    markdown, today, order = rounds(law_id, law.raw, history, {}, olders)
    now = markdown.pop("now")
    headed = [k for k in today if now[k].startswith("#")]
    live = (PAGES / f"{law_id}.md").read_text(encoding="utf-8")
    if not headed or not today or today[0] != headed[0]:
        raise ValueError("the page doesn't begin with a heading")
    first = live.index(now[headed[0]].split("\n", 1)[0])
    if re.findall(r"^#{2,6} ", live[:first], re.M):
        raise ValueError("a heading before the text")
    if sum(len(re.findall(r"^#{2,6} ", now[k], re.M)) for k in today) != len(headed):
        raise ValueError("a heading inside a section")
    # A part without a heading of its own belongs to the heading before it.
    blocks: list[tuple[str, list[str]]] = []
    for key in order:
        old = [md for md in markdown.get(key, {}).values()]
        own = key in headed or key not in today and any(md.startswith("#") for md in old)
        if own or not blocks:
            blocks.append((key, [key]))
        elif key in today:  # not to a heading that is gone, or its place in the page would be lost
            next(members for first_, members in reversed(blocks) if first_ in headed).append(key)
        else:
            blocks[-1][1].append(key)

    def at(key: str, day: str):
        line = history.get(key)
        if not line:
            return now.get(key, ""), None
        i = max((i for i, w in enumerate(line) if w.start <= day), default=0)
        w = line[i]
        if w.unknown:
            return None, w
        if w.text is None:
            return "", w
        if i == len(line) - 1 and key in today:
            return now[key], w
        return markdown.get(key, {}).get(i), w  # None: a wording that couldn't be put on a page counts as not known

    listed = []
    # A law made after 2006 begins on the day it was published.
    begin = born(law_id, law.raw)
    for key, members in blocks:
        days = sorted({begin, *(w.start for m in members for w in history.get(m, []) if w.start > begin)})
        line = []
        for day in days:
            parts = [at(m, day) for m in members]
            entry = {"from": day}
            by, notes = [], []
            for m in members:
                for w in history.get(m, []):
                    if w.start == day:
                        for c in w.by:
                            act = law.acts.get(c)
                            if act and day > begin:
                                one = {"name": act.name or "תיקון", "in": act.where, **({"url": act.url} if act.url else {})}
                                if one not in by:
                                    by.append(one)
                        if w.what and day > begin and WHAT[w.what] and {"what": WHAT[w.what]} not in by:
                            by.append({"what": WHAT[w.what]})
                    if w is at(m, day)[1]:
                        notes += [NOTE[n] for n in w.note.split() if NOTE[n] not in notes]
            if by:
                entry["by"] = by
            if about := [NOTE[n] for n in ("unclear", "postponed") if NOTE[n] in notes]:
                entry["note"] = about[0]  # about the day
            if how := [n for n in notes if n not in (NOTE["unclear"], NOTE["postponed"])]:
                entry["how"] = ". ".join(how)  # about the wording
            if any(md is None for md, _ in parts):
                entry["unknown"] = True
            elif day == days[-1] and key in today:
                entry["now"] = True
            elif md := "\n\n".join(md for md, _ in parts if md):
                entry["md"] = md
            before = line[-1] if line else None
            if before and all(before.get(k) == entry.get(k) for k in ("md", "unknown", "now")):
                continue
            if before:
                before["to"] = day
            line.append(entry)
        if key in today and line and not line[-1].get("now") and not line[-1].get("unknown"):
            raise ValueError(f"{key}: the last wording isn't that of today")
        if len(line) < 2:
            continue
        unit = {"title": label(key, now.get(key) or next((e["md"] for e in reversed(line) if "md" in e), "")), "v": line}
        if key in today:
            unit["n"] = headed.index(key)
        else:
            unit["after"] = next((headed.index(k) for k in reversed(order[:order.index(key)]) if k in headed), None)
            if unit["after"] is None or not any("md" in e for e in line):
                continue
        listed.append(unit)
    missing = loose(law, history, begin)
    depths = sorted({len(m) for m in re.findall(r"(?m)^(#{2,6}) ", live)})
    return {"law": law_id, "revision": law.raw["page"]["revision"], "since": begin,
            "folder": PAGES.relative_to(ROOT).as_posix(), "depths": depths, "headings": len(headed), **({"loose": missing} if missing else {}), "units": listed}


def born(law_id: str, raw: dict) -> str:
    """The first day that can be shown: that of 2006, or the day on which the law was published."""
    fm = regs.split_frontmatter((PAGES / f"{law_id}.md").read_text(encoding="utf-8"))[0]
    if day := str(convert.field(fm, "publication_date") or ""):
        return max(FLOOR, day)
    if REG:
        first = openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history)[:1]
        year = hebrew_year(first[0].citation) or 0 if first else 0
        if not year or year < 5766:
            return FLOOR
        from israel.history_gazette import front
        if first[0].url and (day := front(first[0].url)[0]):
            return max(FLOOR, day)
        raise ValueError("no day of publication")
    return FLOOR


def unchanged(law_id: str) -> dict:
    """The history of a law that wasn't amended since the first day: there is nothing to show but the day it was made."""
    raw = json.loads((CACHE / f"{law_id}.json").read_text(encoding="utf-8"))
    return {"law": law_id, "revision": str(raw["page"]["revision"]), "since": born(law_id, raw), "units": [], "lines": []}


def _one(law: str) -> tuple[str, str, dict]:
    try:
        if law in BY_HAND:
            return law, "made by hand: history_build.py", {}
        result = build(law)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        (OUT / f"{law}.json").unlink(missing_ok=True)
        return law, f"{type(e).__name__}: {e}"[:200], {}
    draft = OUT / f"{law}.json"
    draft.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["node", "scripts/history-html.js", str(draft)], cwd=ROOT / "site", capture_output=True, text=True)
    if r.returncode:
        draft.unlink()
        return law, r.stderr[-200:], {}
    v = [e for u in result["units"] for e in u["v"]]
    return law, "", {"units": len(result["units"]), "steps": len(v) - len(result["units"]), "unknown": sum("unknown" in e for e in v),
                     "note": sum("note" in e for e in v), "how": sum("how" in e for e in v), "size": draft.stat().st_size}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1 + REG:]
    if args == ["unchanged"]:
        from israel.history_fetch import amended_since
        n = 0
        for page in sorted(PAGES.glob("[0-9]*.md")):
            cached = CACHE / f"{page.stem}.json"
            if page.stem in BY_HAND or not cached.exists():
                continue
            raw = json.loads(cached.read_text(encoding="utf-8"))
            try:
                if amended_since(raw, REG):
                    continue
                result = unchanged(page.stem)
            except (openlaw.Unsupported, ValueError) as e:
                print(page.stem, e)
                (OUT / f"{page.stem}.json").unlink(missing_ok=True)
                continue
            (OUT / f"{page.stem}.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            n += 1
        sys.exit(f"{n} laws that weren't amended")
    laws = args or [i for p in sorted((KEPT / "pages").glob("*.done")) if (i := p.stem) not in BY_HAND]
    total: dict[str, int] = {}
    with ProcessPoolExecutor(3) as pool:
        for law, error, count in pool.map(_one, laws):
            print(law, error or count, flush=True)
            for k, v in (count or {"failed": 1}).items():
                total[k] = total.get(k, 0) + v
            total["laws"] = total.get("laws", 0) + 1
    print(total)
