#!/usr/bin/env python3
"""sjdesign: the files a top needs, found by following what it instantiates and imports.

    python3 tools/sj/sjdesign.py chip_top              compile order, one path a line
    python3 tools/sj/sjdesign.py chip_top --absolute   absolute paths, for DC

No filelist: a file needs whichever indexed names it mentions; packages first.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import sjrepo

REPO = Path(__file__).resolve().parents[2]
UNIT = re.compile(r"^\s*(module|interface|package|program)\s+(?:automatic\s+|static\s+)?(\w+)", re.M)
INCLUDE = re.compile(r'^\s*`include\s+"([^"]+)"', re.M)


def words(path):
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(errors="ignore"), flags=re.S)
    return text, set(re.findall(r"\b[A-Za-z_]\w*\b", text))


def index():
    """name -> (kind, file) for every unit outside a testbench."""
    subprocess.run([sys.executable, str(REPO / "tools/sj/sjconfig.py")], check=True, capture_output=True)
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", *sjrepo.SEARCH],
                            cwd=REPO, capture_output=True, text=True).stdout.split()
    # build/ is ignored, so its rendered packages are globbed rather than listed.
    listed += [str(p.relative_to(REPO)) for d in sjrepo.SEARCH if d.startswith("build/")
               for p in sorted((REPO / d).glob("*.sv"))]
    files = [REPO / p for p in listed if p.endswith((".sv", ".v")) and "/tb/" not in p]
    included = {n for f in files for n in INCLUDE.findall(f.read_text(errors="ignore"))}
    units = {}
    for f in files:
        if f.name in included:
            continue
        for kind, name in UNIT.findall(words(f)[0]):
            if name in units and units[name][1] != f:
                raise SystemExit(f"sjdesign: {name} is declared in both "
                                 f"{units[name][1].relative_to(REPO)} and {f.relative_to(REPO)}")
            units[name] = (kind, f)
    return units


def needs(roots, units=None):
    """Every indexed file the roots reach, packages first in dependency order."""
    units = units or index()
    seen, queue, uses = [], list(roots), {}
    while queue:
        f = queue.pop()
        if f in seen:
            continue
        seen.append(f)
        uses[f] = {units[w][1] for w in words(f)[1] if w in units} - {f}
        queue += uses[f]
    packages = [f for f in seen if f not in roots and any(units[n] == ("package", f) for n in units)]
    ordered = []
    while packages:
        ready = [p for p in packages if not uses[p] & set(packages)] or packages[:1]
        ordered += ready
        packages = [p for p in packages if p not in ready]
    return ordered + [f for f in seen if f not in ordered and f not in roots]


def of_module(name):
    units = index()
    if name not in units:
        raise SystemExit(f"sjdesign: no module named {name}")
    top = units[name][1]
    return needs([top], units) + [top]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module", nargs="?", default=sjrepo.TOP)
    ap.add_argument("--absolute", action="store_true")
    args = ap.parse_args()
    for f in of_module(args.module):
        print(f if args.absolute else f.relative_to(REPO))


if __name__ == "__main__":
    sys.exit(main())
