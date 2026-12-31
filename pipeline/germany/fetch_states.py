#!/usr/bin/env python3
"""Downloads the law of Bavaria, Saxony and Brandenburg, one request after the other. Can be stopped and started again.

  python pipeline/germany/fetch_states.py sn|by|bb

The addresses are read from data/raw/germany/states/<state>/list.txt: "<file name> <address>" on each line.
"""
import subprocess
import sys
import time
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "germany" / "states"
PAUSE = {"sn": 1.0, "by": 1.0, "bb": 20.0}  # seconds; robots.txt of Brandenburg asks for 20
AGENT = "Mozilla/5.0 (X11; Linux x86_64) research script"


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
    raise SystemExit(main(sys.argv[1]))
