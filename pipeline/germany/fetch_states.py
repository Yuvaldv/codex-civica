#!/usr/bin/env python3
"""Downloads the law of Bavaria, Saxony and Brandenburg, one request after the other. Can be stopped and started again.

  python pipeline/germany/fetch_states.py sn|by|bb           the texts
  python pipeline/germany/fetch_states.py sn|bb --extra      then the pictures in them, and where Saxony's links to federal law lead

The addresses are read from data/raw/germany/states/<state>/list.txt: "<file name> <address>" on each line.
"""
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "germany" / "states"
PAUSE = {"sn": 1.0, "by": 1.0, "bb": 20.0}  # seconds; robots.txt of Brandenburg asks for 20
AGENT = "Mozilla/5.0 (X11; Linux x86_64) research script"


EXTENSIONS = {b"GIF8": "gif", b"\x89PNG": "png", b"\xff\xd8\xff": "jpg", b"%PDF": "pdf", b"BM": "bmp"}


def extra(state: str) -> int:
    sys.path.insert(0, str(RAW.parents[3] / "pipeline"))
    from germany import brandenburg, saxony
    page = saxony.Page if state == "sn" else brandenburg.Page
    site = saxony.SITE if state == "sn" else brandenburg.SITE
    folder, laws, sources = RAW / state, set(), set()
    (folder / "files").mkdir(exist_ok=True)
    for path in folder.glob("*.html"):
        text = path.read_text(encoding="utf-8")
        start = text.find('id="lesetext"' if state == "sn" else "reiterbox_innen_text")
        body = text[start if start >= 0 else text.find('class="beitrag"'):]  # Brandenburg has a second layout
        sources |= {html.unescape(s) for s in re.findall(r'<img[^>]*? src="([^"]+)"', body) if page.picture(html.unescape(s))}
        laws |= set(re.findall(r"/federal_laws/(\d+)/redirect", body)) if state == "sn" else set()
    print(len(sources), "pictures,", len(laws), "federal laws", flush=True)
    for source in sorted(sources):
        name = page.picture(source)
        if list((folder / "files").glob(name + ("" if "." in name else ".*"))):
            continue
        got = subprocess.run(["curl", "-sfL", "-m", "90", "-A", AGENT, source if source.startswith("http") else site + source], capture_output=True).stdout
        kind = next((e for sign, e in EXTENSIONS.items() if got.startswith(sign)), None)
        if kind:
            (folder / "files" / (name if "." in name else f"{name}.{kind}")).write_bytes(got)
        else:
            print("not a picture:", source, got[:20], flush=True)
        time.sleep(PAUSE[state])
    file = folder / "federal.json"
    known = json.loads(file.read_text()) if file.exists() else {}
    for n in sorted(laws - set(known), key=int):
        known[n] = subprocess.run(["curl", "-s", "-m", "30", "-A", AGENT, "-o", "/dev/null", "-w", "%{redirect_url}", f"{site}/federal_laws/{n}/redirect"], capture_output=True, text=True).stdout
        file.write_text(json.dumps(known, indent=0))
        time.sleep(PAUSE[state])
    print("done", flush=True)
    return 0


def main(state: str) -> int:
    folder, refused = RAW / state, 0
    for line in (folder / "list.txt").read_text().splitlines():
        name, address = line.split(" ", 1)
        target = folder / name
        if target.exists():
            continue
        part = folder / (name + ".part")
        code = subprocess.run(["curl", "-sL", "-m", "90", "-A", AGENT, "-o", str(part), "-w", "%{http_code}", address], capture_output=True, text=True).stdout
        if code == "200" and part.stat().st_size:
            part.rename(target)
            refused = 0
        else:
            part.unlink(missing_ok=True)
            print(code, name, address, flush=True)
            refused = refused + 1 if code != "404" else 0
            if refused == 8:  # the site does not want more, or is down
                print("stopped: refused eight times in a row", flush=True)
                return 1
            time.sleep(10)
        time.sleep(PAUSE[state])
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(extra(sys.argv[1]) if "--extra" in sys.argv else main(sys.argv[1]))
