"""Keeps old versions of the source page of a law: data/raw/israel/history/<revision>.txt (not committed)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.history import RAW  # noqa: E402
from israel.wikisource import _query  # noqa: E402


def fetch(ids: list[str], at_once: int = 8) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    ids = [i for i in ids if not (RAW / f"{i}.txt").exists()]
    for n in range(0, len(ids), at_once):
        time.sleep(bool(n))
        more: dict = {}
        while True:
            data = _query(prop="revisions", revids="|".join(ids[n:n + at_once]), rvprop="ids|content", rvslots="main", **more)
            for page in data["query"]["pages"]:
                for r in page.get("revisions", []):
                    (RAW / f"{r['revid']}.txt").write_text(r["slots"]["main"]["content"], encoding="utf-8")
            if "continue" not in data:
                break
            more = data["continue"]


if __name__ == "__main__":
    fetch(sys.argv[1:] or sys.stdin.read().split())
