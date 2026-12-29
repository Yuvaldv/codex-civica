"""Downloads the XML of every text in the table of contents of gesetze-im-internet.de."""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import formatdate
from pathlib import Path

SITE = "https://www.gesetze-im-internet.de"
AGENT = {"User-Agent": "law-archive-downloader/1.0"}


def fetch(raw: Path) -> None:
    """A text that did not change since the last download is not sent again. Texts that left the list are named, not deleted."""
    folder = raw / "xml"
    folder.mkdir(parents=True, exist_ok=True)
    toc = urllib.request.urlopen(urllib.request.Request(f"{SITE}/gii-toc.xml", headers=AGENT), timeout=60).read()
    (raw / "toc.xml").write_bytes(toc)
    idents = sorted(set(re.findall(r"/([^/]+)/xml\.zip</link>", toc.decode("utf-8"))))
    if len(idents) < 5000:
        raise SystemExit(f"only {len(idents)} texts in the table of contents: stopped")
    new, errors = [], {}

    def one(ident: str) -> None:
        path = folder / f"{ident}.zip"
        headers = dict(AGENT)
        if path.exists():
            headers["If-Modified-Since"] = formatdate(path.stat().st_mtime, usegmt=True)
        for attempt in range(4):
            try:
                body = urllib.request.urlopen(urllib.request.Request(f"{SITE}/{ident}/xml.zip", headers=headers), timeout=60).read()
                part = path.with_suffix(".part")
                part.write_bytes(body)
                part.replace(path)
                new.append(ident)
                return
            except urllib.error.HTTPError as error:
                if error.code == 304:
                    return
                errors[ident] = repr(error)
            except OSError as error:
                errors[ident] = repr(error)
            time.sleep(2 * (attempt + 1))

    with ThreadPoolExecutor(8) as pool:  # about 13 files a second
        list(pool.map(one, idents))
    gone = {p.stem for p in folder.glob("*.zip")} - set(idents)
    lost = {i: e for i, e in errors.items() if i not in new}
    print(f"{len(idents)} texts listed, {len(new)} downloaded, {len(lost)} failed {lost or ''}; no longer listed: {sorted(gone) or 'none'}")
