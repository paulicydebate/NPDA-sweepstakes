#!/usr/bin/env python3
"""Build NPDA season sweepstakes standings.

    python3 build.py                 # default season 2026-2027
    python3 build.py --season 2026-2027

Reads data/<season>/matchups.csv and config/, writes site/data/standings-<season>.json
and site/data/index.json (list of available seasons).
"""

import argparse
import json
import sys
from pathlib import Path

from npda.engine import Config, compute, read_csv

ROOT = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2026-2027")
    args = ap.parse_args()

    matchups = read_csv(ROOT / "data" / args.season / "matchups.csv")
    if not matchups:
        print(f"no data in data/{args.season}/matchups.csv", file=sys.stderr)
        return 1
    cfg = Config.load(ROOT / "config")
    result = compute(matchups, cfg, args.season)

    out_dir = ROOT / "site" / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"standings-{args.season}.json").write_text(json.dumps(result, indent=1))
    seasons = sorted(p.name[len("standings-"):-len(".json")] for p in out_dir.glob("standings-*.json"))
    (out_dir / "index.json").write_text(json.dumps({"seasons": seasons, "default": seasons[-1]}, indent=1))

    print(f"Season {args.season}")
    for t in result["tournaments"]:
        for d in t["divisions"]:
            state = "counted" if d["counted"] else f"EXCLUDED ({d['excluded_reason']})"
            print(f"  {t['tournament']:<34} {d['division']:<7} field {d['field_size']:>2}  "
                  f"points from: {d['first_counting_round'] or '-':<9} {state}")
    print("\nOverall (top 10):")
    for r in result["standings"]["overall"][:10]:
        print(f"  {r['rank']:>2}. {r['school']:<40} {r['total']:>7.2f}  (tiebreak {r['tiebreak']})")
    for w in result["warnings"]:
        print("WARNING:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
