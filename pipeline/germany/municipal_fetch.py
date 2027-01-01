#!/usr/bin/env python3
"""Reads the own websites of the German municipalities: a few pages of each, slowly, and as its robots.txt allows.

  python pipeline/germany/municipal_fetch.py <anschriftenverzeichnis.xlsx> <folder> [guess] [how many | share, as 1/4 | domain ...]

The list of all municipalities is the "Anschriftenverzeichnis" of the statistical offices (destatis.de, free to use). It has no
websites; the domain of the official e-mail address shows where to look. What is kept in <folder>, one file for each domain, are the
links and the words of the pages; municipalities.py decides what is certain enough for a page.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import openpyxl
import requests
from bs4 import BeautifulSoup

warnings.filterwarnings("ignore")
AGENT = "Mozilla/5.0 (X11; Linux x86_64) research script"
MAIL = {"", "t-online.de", "gmx.de", "gmx.net", "web.de", "freenet.de", "gmail.com", "googlemail.com", "outlook.de", "aol.com", "arcor.de", "yahoo.de",
        "hotmail.de", "hotmail.com", "online.de", "kabelmail.de", "ewetel.net", "ewe.net", "outlook.com", "vodafone.de", "1und1.de", "email.de", "posteo.de", "mail.de"}
LAW = re.compile(r"ortsrecht|stadtrecht|gemeinderecht|ortsgesetz|satzung|rechtsvorschriften|rechtsgrundlagen|amtsrecht|verordnungen", re.I)
GAZETTE = re.compile(r"amtsblatt|amtsblätter|bekanntmachung|bekanntgabe|amtliche mitteilung|mitteilungsblatt|verkündung", re.I)
MORE = [re.compile(p, re.I) for p in (r"^(sitemap|inhaltsverzeichnis|seitenübersicht|übersicht|inhalt)$", r"rathaus|verwaltung", r"politik|gemeinderat|bürgerservice|bürger")]


def rows(source):
    sheet = next(s for s in openpyxl.load_workbook(source, read_only=True) if s.title.startswith("Anschriften_"))
    return [r for r in sheet.iter_rows(values_only=True, min_row=7) if r[2]]


def domain(mail):
    found = re.search(r"@([\w.-]+\.\w+)", (mail or "").lower())
    return None if not found or found[1] in MAIL else found[1]


def guesses(row):
    """Likely addresses for an office whose e-mail domain has no website: the domain above it, and the name. The site has to show the official address."""
    found = []
    own = domain(row[12])
    if own and own.count(".") > 1:
        found.append(".".join(own.split(".")[-2:]))
    word = re.split(r"[,(/]", row[7].lower())[0].strip()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), (" ", "-"), (".", "")):
        word = word.replace(a, b)
    if re.fullmatch(r"[a-z0-9-]{3,}", word) and row[2] == 60:
        found += [f"{word}.de", f"gemeinde-{word}.de", f"stadt-{word}.de"]
    return [f for f in dict.fromkeys(found) if f != own and f not in MAIL | SHARED]


# The state's or a provider's domain, with many offices below it.
SHARED = {"bayern.de", "brandenburg.de", "thueringen.de", "sachsen.de", "hessen.de", "rlp.de", "saarland.de", "kdrs.de", "de-mail.de", "landsh.de", "kivbf.de"}


class Site:
    def __init__(self, name):
        self.name, self.pages, self.session, self.wait, self.robots = name, [], requests.Session(), 1.0, None
        self.session.headers.update({"User-Agent": AGENT, "Accept-Language": "de"})

    def rules(self, url):
        self.robots = RobotFileParser()
        try:
            answer = self.session.get(urljoin(url, "/robots.txt"), timeout=15)
            lines = answer.text.splitlines() if answer.ok and "<html" not in answer.text[:500].lower() else []
        except requests.RequestException:
            lines = []
        self.robots.parse(lines)
        self.wait = max(1.0, float(self.robots.crawl_delay(AGENT) or 0))

    def get(self, url):
        url = urldefrag(url)[0]
        if any(url in (p["asked"], p["url"]) for p in self.pages):
            return next(p for p in self.pages if url in (p["asked"], p["url"]))
        if self.robots and not self.robots.can_fetch(AGENT, url):
            return None
        time.sleep(self.wait)
        try:
            with self.session.get(url, timeout=20, stream=True) as answer:
                kind = answer.headers.get("Content-Type", "")
                body = b"".join(answer.iter_content(65536)) if "html" in kind and int(answer.headers.get("Content-Length") or 0) < 5e6 else b""
                page = {"asked": url, "url": answer.url, "status": answer.status_code, "kind": kind, "title": "", "links": [], "text": ""}
        except requests.RequestException as error:
            self.error = type(error).__name__
            return None
        if body:
            soup = BeautifulSoup(body, "lxml")
            page["title"] = soup.title.get_text(" ", strip=True) if soup.title else ""
            base = urljoin(page["url"], (soup.base or {}).get("href") or "")
            for a in soup.find_all("a", href=True):
                try:
                    page["links"].append([" ".join(a.get_text(" ").split())[:120] or a.get("title") or a.get("aria-label") or "", urljoin(base, a["href"].strip())])
                except ValueError:
                    pass
            # refresh by a tag in the head, as on old sites
            meta = soup.find("meta", attrs={"http-equiv": re.compile("refresh", re.I)})
            page["refresh"] = urljoin(page["url"], m[1]) if meta and (m := re.search(r"url=['\"]?([^'\"]+)", meta.get("content", ""), re.I)) else None
            for tag in soup(["script", "style", "noscript", "svg"]):
                tag.decompose()
            page["text"] = re.sub(r"[ \t\xa0]+", " ", soup.get_text("\n"))[:120000]
        self.pages.append(page)
        return page

    def links(self, pattern, pages=None):
        seen = []
        for page in pages or self.pages:
            for text, href in page["links"]:
                if pattern.search(text) and href.startswith("http") and href not in seen:
                    seen.append(href)
        return seen

    def own(self, url):
        home = urlsplit(self.pages[0]["url"]).hostname or ""
        return (urlsplit(url).hostname or "").removeprefix("www.") == home.removeprefix("www.")

    def read(self):
        self.error = None
        home = None
        for start in (f"https://www.{self.name}/", f"https://{self.name}/", f"http://www.{self.name}/"):
            self.rules(start)
            home = self.get(start)
            if home and home["status"] == 200:
                break
            self.pages.clear()
        if not home or home["status"] != 200:
            return {"domain": self.name, "error": self.error or (f"status {home['status']}" if home else "robots.txt"), "pages": []}
        if home.get("refresh") and len(home["links"]) < 5:
            self.get(home["refresh"])
        for pattern in (re.compile(r"^\W*impressum", re.I), re.compile(r"^\W*kontakt\W*$", re.I)):
            for url in self.links(pattern)[:1]:
                if self.own(url):
                    self.get(url)
        slow = self.wait > 10
        for pattern in MORE[:1] if slow else MORE:
            if self.links(LAW) and self.links(GAZETTE):
                break
            for url in self.links(pattern)[:1]:
                if self.own(url):
                    self.get(url)
        if not slow:
            for pattern in (LAW, GAZETTE):
                for url in self.links(pattern)[:1]:
                    if self.own(url) and not re.search(r"\.(pdf|docx?|zip)$", url, re.I):
                        self.get(url)
        return {"domain": self.name, "error": None, "pages": self.pages, "read": time.strftime("%Y-%m-%d")}


def main():
    source, folder, *only = sys.argv[1:]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    entries = [r for r in rows(source) if r[2] in (40, 50, 60)]
    names = {d for r in entries if (d := domain(r[12]))}
    if only[:1] == ["guess"]:  # the second round, after the first: only where the domain gave no answer at all
        only = only[1:]

        def silent(name):
            path = folder / f"{name}.json.gz"
            error = json.loads(gzip.decompress(path.read_bytes()))["error"] if path.exists() else "unread"
            return error in ("ConnectionError", "SSLError", "ProxyError", "ReadTimeout", "ConnectTimeout", "status 404")

        mute = {n for n in names if silent(n)}
        named = {r[6] for r in entries if r[2] == 60 and domain(r[12]) and domain(r[12]) not in mute}
        names = {g for r in entries if (r[2] != 60 or r[6] not in named) and (domain(r[12]) in mute or not domain(r[12])) for g in guesses(r)}
    names = sorted(names)
    if only and re.fullmatch(r"\d/\d", only[0]):  # a share of them, for several processes side by side
        names = names[int(only[0][0]) - 1 :: int(only[0][2])]
    elif only:
        names = names[:: max(1, len(names) // int(only[0]))] if only[0].isdigit() else only
    todo = [n for n in names if not (folder / f"{n}.json.gz").exists()]
    print(len(names), "sites,", len(todo), "to read", flush=True)
    done = []

    def work(name):
        try:
            result = Site(name).read()
        except Exception as error:  # one broken site must not end the run; the error is kept
            result = {"domain": name, "error": f"{type(error).__name__}: {error}"[:200], "pages": []}
        (folder / f"{name}.json.gz").write_bytes(gzip.compress(json.dumps(result, ensure_ascii=False).encode()))
        done.append(name)
        if len(done) % 200 == 0:
            print(len(done), flush=True)

    with ThreadPoolExecutor(60) as pool:
        list(pool.map(work, todo))


if __name__ == "__main__":
    main()
