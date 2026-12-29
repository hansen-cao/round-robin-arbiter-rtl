#!/usr/bin/env python3
"""sjuse: which simulator vendor DD (sanity) and DV (UVM) run, cadence by default.

The choice lives in .sj/use at the checkout root; SJ_DD / SJ_DV beat it for one shell.
"""
import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEAMS = ("DD", "DV")
TOOLS = {"cadence": "xcelium", "synopsys": "vcs"}


def store(root=None):
    return Path(root or REPO) / ".sj" / "use"


def read_file(root=None):
    path, chosen = store(root), {}
    for line in path.read_text().splitlines() if path.exists() else []:
        team, _, value = (s.strip() for s in line.partition("="))
        if team in TEAMS and value in TOOLS:
            chosen[team] = value
    return chosen


def vendor(team, root=None, environ=None):
    """(vendor, where it came from): the environment, then .sj/use, then cadence."""
    value = (os.environ if environ is None else environ).get(f"SJ_{team}", "").strip().lower()
    if value:
        if value not in TOOLS:
            raise SystemExit(f"sj use: SJ_{team}={value} is not one of {', '.join(TOOLS)}")
        return value, f"SJ_{team}"
    chosen = read_file(root)
    return (chosen[team], ".sj/use") if team in chosen else ("cadence", "default")


def parse(assignments):
    chosen = {}
    for word in assignments:
        team, equals, value = word.partition("=")
        team, value = team.strip().upper(), value.strip().lower()
        if team == "PD":
            raise SystemExit("sj use: PD's flow (DC + Innovus) is not switchable")
        if not equals or team not in TEAMS:
            raise SystemExit(f"sj use: '{word}' is not DD=<vendor> or DV=<vendor>")
        if value not in TOOLS:
            raise SystemExit(f"sj use: '{value}' is not one of {', '.join(TOOLS)}")
        chosen[team] = value
    return chosen


def save(chosen, root=None):
    merged = {**read_file(root), **chosen}
    store(root).parent.mkdir(parents=True, exist_ok=True)
    store(root).write_text("".join(f"{t}={merged[t]}\n" for t in TEAMS if t in merged))


def main():
    ap = argparse.ArgumentParser(prog="sj use", description=__doc__.splitlines()[0])
    ap.add_argument("assignments", nargs="*", metavar="TEAM=VENDOR", help="DD=... and/or DV=...: cadence or synopsys")
    ap.add_argument("--reset", action="store_true", help="both back to cadence")
    args = ap.parse_args()
    if args.reset:
        store().unlink(missing_ok=True)
    elif args.assignments:
        save(parse(args.assignments))
    for team in TEAMS:
        name, source = vendor(team)
        print(f"{team}={name:<9} {TOOLS[name]:<8} ({source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
