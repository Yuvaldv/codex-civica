"""Writes site/static/history/israel/<law>.json: every wording a law had since 2006, ready to be put in its page.

The days come from history_early.py (2006-2014) and history_dates.py (2014 to today). To read old wording exactly as the
page does, the whole page is made again with old sections in the place of the new: round 1 has the last wording
before today's of each section, round 2 the one before it, and so on."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import replace
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from common.frontmatter import split_frontmatter  # noqa: E402
from common.law_model import Node, Run  # noqa: E402
from israel import convert, remarks, wikisource  # noqa: E402
from israel import regulations as regs  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import KIND, RAW, units, words  # noqa: E402
from israel.history_dates import DATA, Version, dated, unmarked  # noqa: E402
from israel.history_early import early  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402

OUT = ROOT / "site" / "static" / "history" / "israel"
REG = KIND == "regulations"  # their ids differ from those of the laws, so the files stand together
PAGES = regs.PAGES_DIR if REG else convert.PAGES_DIR
# Regulations that were made and powers that passed on: the source adds them to the text of today, with no day.
_EDITORS = re.compile(r"^:*\s*\({2,3}(?:(?:פורסמ?ו?|לפי|ראו|ראה|סמכות)\s).*\){2,3}\.?\s*$", re.M)
_SENTINEL = re.compile(r"^- \ue000(\d+)\ue000$", re.M)


def merged(law: str) -> dict[str, list[Version]]:
    old, new = early(law)[0], dated(law)[0]
    out = {}
    for key, versions in new.items():
        if key.startswith("@ (((") or key.endswith("+") and versions[-1].text is None:
            continue
        before = old.get(key) or [Version("2006-07-20", None)]
        if versions[0].text is None and before[-1].text is not None:
            raise SystemExit(f"{key}: in the early part only")
        line = [*before[:-1], replace(before[-1], text=versions[0].text), *versions[1:]]
        out[key] = [line[0]]
        for v in line[1:]:
            last = out[key][-1]
            if (v.text is None) == (last.text is None) and (v.text is None or _read(v.text) == _read(last.text)):
                last.text = v.text  # nothing that is read has changed
            else:
                out[key].append(v)
    return out


def _read(text: str) -> tuple:
    """What tells two wordings apart: the words, and the marks of the days."""
    return tuple(words(_EDITORS.sub("", text.partition("\n")[2]))), tuple(words(re.sub(r"\((?:תיקון|תיקונים):.*", "", text.partition("\n")[0])))


def amendments(law: str, raw: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """The amendments by the day they were published, and by the citation that the sections use ("תשע"ד-2")."""
    known = json.loads((DATA / f"{law}.json").read_text(encoding="utf-8"))
    plain = lambda t: re.sub("[\"״”“]", "", t)  # noqa: E731
    by_page, by_day, by_citation, count = {}, {}, {}, {}
    year = None
    for a in openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history):
        ours = not re.match(r'ק"ת|.*בג"ץ', a.citation)
        if m := re.search(r"תש[א-ת\"״]+", a.citation):
            year = m[0].strip('"״')
        pages = re.findall(r"(?<![\d-])(\d+)(?![\d-])", a.citation)
        if not year or not pages:
            continue
        one = {"name": a.title, "in": f"{'ס״ח' if ours and not a.title.startswith('צו ') else 'ק״ת'} {year}, {pages[0]}", **({"url": a.url} if a.url else {})}
        by_page[("" if ours else "קת ") + f"{plain(year)} {pages[0]}"] = one
        by_page.setdefault(f"{plain(year)} {pages[0]}", one)
        if ours and not a.title.startswith("צו "):
            for _ in pages:
                count[year] = count.get(year, 0) + 1
                by_citation[plain(year) + (f"-{count[year]}" if count[year] > 1 else "")] = one
        number = re.search(r"(?:^|\s)(?:תיקון מס[׳'] )(\d+)", a.title or "")
        for r in raw["register"]:
            if number and "התכנון והבני" in r["name"] and f"תיקון מס' {number[1]}" in r["name"] and str(r["page"]) == pages[0]:
                by_day.setdefault(r["date"], one)
    for citation, ref in known.get("citations", {}).items():  # a law of the list that the sections don't count
        by_citation[plain(citation)] = by_page[plain(ref)]
    for day, x in known["day_names"].items():
        entry = {**by_page[plain(x["ref"])]} if "ref" in x else {}
        by_day[day] = {**by_day.get(day, {}), **entry, **({"what": x["what"]} if "what" in x else {})}
    return by_day, by_citation


def rounds(law: str, raw: dict, history: dict, same: dict | None = None, older: list[str] | None = None) -> tuple[dict[str, dict[int, str]], list[str], list[str]]:
    """key -> {number of the version: markdown}; the keys of today's page in order; and those with the sections that are gone.
    older: earlier versions of the body, the last first, when they aren't in the list of data/history."""
    if same is None:
        same = json.loads((DATA / f"{law}.json").read_text(encoding="utf-8")).get("same_section", {})
    content = convert.corrected(law, raw["page"]["content"], *([regs.CORRECTIONS] if REG else []))
    body = openlaw.split_page(content).body
    today = {same.get(k, k): v for k, v in units(body).items()}
    # The opening words of a regulation say which law "the law" is.
    opening = m[0] + "\n\n" if REG and (m := re.search(r"(?ms)^<(?:מבוא|הקדמה)>.*?(?=^(?:@|=|<|__|\{\|)|^-{3,}$|\Z)", content)) else ""
    start = body.index(next(iter(today.values())))
    if body[start:] != "".join(today.values()) and "".join(units(body).values()) != body[start:]:
        raise SystemExit("the page isn't made of its units")
    order = _order(law, today, history, same, older)
    titles = convert.published_titles()
    on_site = {p.stem: convert.field(convert.existing_frontmatter(p.stem), "title_he") for p in convert.PAGES_DIR.glob("[0-9]*.md")}
    corpus = convert.corpus_of(on_site)
    headings_on = lambda i: convert.headings_on(convert.PAGES_DIR / f"{i}.md")  # noqa: E731
    if REG:  # as regulations.convert() does it
        corpus = _corpus()
        titles, headings_on = titles | {regs.PREFIX + law: raw["page"]["title"]}, regs.headings_of
    pages = {openlaw.title_key(t): url for t, url in json.loads((convert.CACHE_DIR / "_pages.json").read_text(encoding="utf-8")).items() if url}
    out: dict[str, dict[int, str]] = {}
    anchors: dict[str, str] = {}

    def page(texts: dict[str, str]) -> dict[str, str]:
        shown = [k for k in order if texts.get(k) is not None]
        text = body[:start] + "".join(texts[k] if texts[k].endswith("\n") else texts[k] + "\n" for k in shown)
        whole = re.sub(r"(?ms)^<מקור>.*", "", raw["page"]["content"]) + "<מקור>\n\n" + opening + text
        parsed = openlaw.parse_page(openlaw.RawPage(**{**raw["page"], "content": whole}), wikisource.page_url(raw["page"]["title"]))
        tops = [n for n in parsed.body if n.kind in ("heading", "section")]
        if len(tops) != len(shown):
            raise SystemExit(f"{len(tops)} headings for {len(shown)} units")
        for n, (key, node) in enumerate(zip(shown, tops)):
            if not anchors.get(key) and node.kind == "heading":
                node.anchor = f"part-old-{order.index(key)}" if anchors else node.anchor
            elif key in anchors:
                node.anchor = anchors[key]
        if not anchors:
            anchors.update({k: t.anchor or "" for k, t in zip(shown, tops)})
        openlaw.spell_out_references(parsed)
        openlaw.resolve_links(parsed, corpus, pages, titles, headings_on, convert.page_on_site)
        nodes, n = [], 0
        for node in parsed.body:
            if node.kind in ("heading", "section"):
                nodes.append(Node("paragraph", runs=[Run(f"\ue000{n}\ue000")]))
                n += 1
            nodes.append(node)
        parsed.body, parsed.history = nodes, []
        link = (regs if REG else convert).linker({law: set(filter(None, anchors.values()))})
        made = remarks.mark_versions((regs if REG else convert).page_body(parsed, link))
        if REG:  # the remarks on the wording stand at the end of the page
            made = made.split(f"\n## {remarks.HEADING}\n")[0]
        parts = _SENTINEL.split(made)
        if len(parts) != 2 * len(shown) + 1:
            (convert.CACHE_DIR / "_history.md").write_text("".join(parts), encoding="utf-8")
            raise SystemExit(f"{len(parts) // 2} parts of {len(shown)}")
        return {shown[int(i)]: md.strip() for i, md in zip(parts[1::2], parts[2::2])}

    def some(today: dict[str, str], texts: dict[str, str], keys: list[str]) -> dict[str, str]:
        """The old wordings of these units as markdown, without those that can't be read, such as a table that was never closed."""
        try:
            made = page(today | {k: texts[k] for k in keys})
            return {k: made[k] for k in keys}
        except (openlaw.Unsupported, SystemExit, KeyError, ValueError, IndexError):
            if len(keys) == 1:
                return {}
            half = len(keys) // 2
            return some(today, texts, keys[:half]) | some(today, texts, keys[half:])

    now = page(today)
    live = (PAGES / f"{law}.md").read_text(encoding="utf-8")
    live = re.sub(r" \[לפרסומים המקוריים בתחתית הדף\]\([^)]*\)", "", live)
    missing = [k for k, md in now.items() if md not in live]
    if older is not None:  # a form that never changed isn't shown again: it may differ in its layout
        missing = [k for k in missing if len(history.get(k, [])) > 1 or now[k].startswith("#")]
    if REG and missing:  # a regulation that came to the site later is linked now, and on the page isn't
        bare = lambda t: re.sub(r"\[((?:\\.|[^\]\\])*)\]\([^)]*\)", r"\1", t)  # noqa: E731
        missing = [k for k in missing if bare(now[k]) not in bare(live)]
    if missing:
        raise SystemExit(f"not as on the page: {missing[:9]}")
    if older is not None:
        out["now"] = now
    for back in range(1, 90):
        texts, which = dict(today), {}
        for key, versions in history.items():
            olds = [i for i, v in enumerate(versions[:-1]) if v.text is not None]
            if len(olds) >= back:
                i = olds[-back]
                texts[key], which[key] = _EDITORS.sub("", versions[i].text), i
        if not which:
            break
        for key, md in (page(texts) if older is None else some(today, texts, list(which))).items():
            if key in which:
                out.setdefault(key, {})[which[key]] = md
    return out, list(today), order


@cache
def _corpus() -> dict[str, str]:
    laws = {p.stem: convert.field(convert.existing_frontmatter(p.stem), "title_he") for p in convert.PAGES_DIR.glob("[0-9]*.md")}
    fronts = {p.stem: split_frontmatter(p.read_text(encoding="utf-8"))[0] for p in regs.PAGES_DIR.glob("[0-9]*.md")}
    on_site = {i: convert.field(fm, "title_he") for i, fm in fronts.items() if not convert.field(fm, "missing_text")}
    return convert.corpus_of(convert.published_titles()) | convert.corpus_of(laws | {regs.PREFIX + i: t for i, t in on_site.items()})


def _order(law: str, today: dict, history: dict, same: dict, older: list[str] | None = None) -> list[str]:
    """Today's order, with each section that is gone after the one it followed."""
    order = list(today)
    lost = [k for k in history if k not in today]
    if older is None:
        older = ((RAW / f"{rev}.txt").read_text(encoding="utf-8") for rev in reversed((DATA / f"{law}-revisions.txt").read_text().split()))
    for text in older:
        if not lost:
            break
        keys = [same.get(k, k) for k in units(text)]
        for key in [k for k in keys if k in lost]:
            before = next((k for k in reversed(keys[:keys.index(key)]) if k in order), None)
            order.insert(order.index(before) + 1 if before else 0, key)
            lost.remove(key)
    if lost:
        raise SystemExit(f"no place for {lost}")
    return order


def label(key: str, md: str) -> str:
    title = re.sub(r"<[^>]*>|\\|\]\([^)]*\)|\[", "", md.split("\n", 1)[0]).strip("# ").strip()
    schedule = re.match(r"t(\w+):", key)
    return (f"תוספת {schedule[1]}, " if schedule and "#" not in key else "") + title


def build(law: str) -> None:
    raw = json.loads((convert.CACHE_DIR / f"{law}.json").read_text(encoding="utf-8"))
    history = merged(law)
    by_day, by_citation = amendments(law, raw)
    markdown, today, order = rounds(law, raw, history)
    listed, unknown = {}, set()
    for key in order:
        versions = history.get(key, [])
        if len(versions) < 2:
            continue
        line = []
        for i, v in enumerate(versions):
            entry = {"from": v.start}
            if i < len(versions) - 1:
                entry["to"] = versions[i + 1].start
            if i:
                named = [by_citation[re.sub("[\"״]", "", c)] for c in v.by.split(", ") if re.sub("[\"״]", "", c) in by_citation] if v.start < "2014" else []
                if by := named or [by_day[v.start]] if named or v.start in by_day else []:
                    entry["by"] = by
                elif v.why and re.search("[א-ת]", v.why):
                    entry["by"] = [{"what": v.why}]
                else:
                    unknown.add(v.start)
                if v.note:
                    entry["note"] = v.note
            if i == len(versions) - 1 and key in today:
                entry["now"] = True
            elif v.text is not None:
                entry["md"] = markdown[key][i]
            line.append(entry)
        at = order.index(key)
        listed[key] = {"title": label(key, next((e["md"] for e in reversed(line) if "md" in e), "")), "v": line}
        if key in today:
            listed[key]["n"] = today.index(key)
        else:
            listed[key]["after"] = next(today.index(k) for k in reversed(order[:at]) if k in today)
    if unknown:
        raise SystemExit(f"what happened on {sorted(unknown)}?")
    depths = sorted({len(m) for m in re.findall(r"(?m)^(#{2,6}) ", (convert.PAGES_DIR / f"{law}.md").read_text(encoding="utf-8"))})
    result = {"law": law, "revision": raw["page"]["revision"], "since": min(v[0].start for v in history.values()),
              "folder": convert.PAGES_DIR.relative_to(ROOT).as_posix(), "depths": depths,
              "headings": len(today), "units": list(listed.values())}
    OUT.mkdir(parents=True, exist_ok=True)
    draft = OUT / f"{law}.json"
    draft.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["node", "scripts/history-html.js", str(draft)], cwd=ROOT / "site", check=True)
    print(f"{len(listed)} sections changed, {sum(len(u['v']) - 1 for u in listed.values())} changes", file=sys.stderr)


if __name__ == "__main__":
    build(sys.argv[1])
