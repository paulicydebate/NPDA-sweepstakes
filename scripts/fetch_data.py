#!/usr/bin/env python3
"""Refresh data/<season>/ from the NPTE-Rankings repo.

    python3 scripts/fetch_data.py                    # defaults below
    python3 scripts/fetch_data.py --ref main --season 2026-2027

The source files are produced by NPTE-Rankings' tools/h2h/npda_divisions.py.
"""
import argparse
import csv
import io
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "paulicydebate/NPTE-Rankings"
REQUIRED = {"season", "tournament", "round", "round_order", "round_type", "aff_debaters", "neg_debaters",
            "winner", "status", "division", "aff_school", "neg_school"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2026-2027")
    ap.add_argument("--ref", default="npda-2026-27-divisions", help="branch, tag or commit in NPTE-Rankings")
    args = ap.parse_args()
    out = ROOT / "data" / args.season
    out.mkdir(parents=True, exist_ok=True)
    for name in ("matchups.csv", "divisions.csv"):
        url = f"https://raw.githubusercontent.com/{REPO}/{args.ref}/npda/{args.season}/{name}"
        text = urllib.request.urlopen(url, timeout=60).read().decode("utf-8")
        if name == "matchups.csv":
            cols = set(next(csv.reader(io.StringIO(text))))
            missing = REQUIRED - cols
            if missing:
                print(f"{url} is missing columns: {sorted(missing)}", file=sys.stderr)
                return 1
        (out / name).write_text(text, encoding="utf-8")
        print(f"wrote {out / name} ({text.count(chr(10))} lines) from {url}")
    print("now run: python3 build.py --season", args.season)
    return 0


if __name__ == "__main__":
    sys.exit(main())
