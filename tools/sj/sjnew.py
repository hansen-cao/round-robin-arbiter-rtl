#!/usr/bin/env python3
"""sjnew: start a module from the house template.

    sj new module gpio_debounce              in the current folder
    sj new module gpio_debounce peripherals/gpio --parents --import core_pkg

Writes <name>/<name>.sv and a failing sanity bench; `sj check` fails until the Description is filled in.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

import sjlint
import sjrepo

MAKEFILE = ("SJ_ROOT := $(shell git rev-parse --show-toplevel)\n"
            "include $(SJ_ROOT)/tools/make/sim.mk\n")


def checkout(start):
    """The repo checkout holding a folder, or None."""
    top = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True).stdout.strip()
    if top and (Path(top) / sjrepo.DESIGN_ROOT).is_dir() and (Path(top) / "tools/sj").is_dir():
        return Path(top)
    return None


def nearest_existing(path):
    while not path.exists():
        path = path.parent
    return path


def taken(root, name):
    """Where a module of this name already exists, as a file, a folder or a declaration."""
    for top in ("src", "vendor"):
        for path in sorted((root / top).rglob("*")):
            if path.name in (name, f"{name}.sv", f"{name}.v"):
                return path
            if path.suffix in (".sv", ".v") and path.is_file():
                if re.search(rf"^\s*module\s+{re.escape(name)}\b", path.read_text(errors="ignore"), re.M):
                    return path
    return None


def packages(root):
    """Package name -> the file declaring it, from the configured package folders."""
    found = {}
    for folder in sjrepo.PACKAGE_DIRS:
        for path in sorted((root / folder).glob("*.sv")):
            for name in re.findall(r"^\s*package\s+(\w+)", path.read_text(errors="ignore"), re.M):
                found[name] = path
    return found


def validate(name, parent, root, imports=(), make_parents=False):
    """Every refusal, before anything is written. Returns the module folder."""
    if root is None:
        raise SystemExit("sj new module: not inside this repo's checkout")
    parent = parent.resolve()
    relative = Path(*parent.relative_to(root).parts) if parent.is_relative_to(root) else None
    if relative is None:
        raise SystemExit(f"sj new module: {parent} is outside this checkout ({root})")
    if relative.parts[:1] in (("vendor",), ("lib",), ("tools",)):
        raise SystemExit(f"sj new module: {relative} is under {relative.parts[0]}/; "
                         f"design goes under {sjrepo.DESIGN_ROOT}/")
    if "tb" in relative.parts:
        raise SystemExit(f"sj new module: {relative} is inside a tb/ folder; "
                         f"a module goes beside the module folders, not in a bench")
    design = Path(sjrepo.DESIGN_ROOT)
    if not relative.is_relative_to(design):
        raise SystemExit(f"sj new module: {relative} is not a unit folder under {design}/")
    if parent.exists() and (parent / f"{parent.name}.sv").exists():
        raise SystemExit(f"sj new module: {relative} is the module {parent.name}'s own folder; "
                         f"use its parent: sj new module {name} {relative.parent}")
    if not parent.exists() and not make_parents:
        raise SystemExit(f"sj new module: {relative} does not exist; add --parents to create it")
    problems = sjlint.name_problems(name)
    if problems:
        raise SystemExit("sj new module: " + "; ".join(problems))
    clash = taken(root, name)
    if clash:
        raise SystemExit(f"sj new module: '{name}' already exists: {clash.relative_to(root)}")
    known = packages(root)
    for package in imports:
        if package not in known:
            raise SystemExit(f"sj new module: no package '{package}' in "
                             f"{' or '.join(sjrepo.PACKAGE_DIRS)}")
    return parent / name


TEMPLATES = Path(__file__).resolve().parent / "templates"


def fill(template, name, author, imports=()):
    text = (TEMPLATES / template).read_text()
    imported = "".join(f"\n    import {p}::*;" for p in imports) + "\n" if imports else " "
    for key, value in (("@IMPORTS@", imported), ("@NAME@", name), ("@AUTHOR@", author),
                       ("@DATE@", time.strftime("%m/%d/%Y"))):
        text = text.replace(key, value)
    return text


def main():
    ap = argparse.ArgumentParser(prog="sj new module", description=__doc__.splitlines()[0])
    ap.add_argument("name")
    ap.add_argument("parent", nargs="?", default=".", help="the unit folder (default: here)")
    ap.add_argument("--import", dest="imports", action="append", default=[], metavar="PKG",
                    help="add import PKG::*; to the module (repeatable)")
    ap.add_argument("--parents", action="store_true", help="create a missing parent folder")
    args = ap.parse_args()

    parent = Path(args.parent).expanduser()
    root = checkout(nearest_existing(parent.resolve()))
    folder = validate(args.name, parent, root, args.imports, args.parents)
    relative = folder.relative_to(root)

    author = subprocess.run(["git", "config", "user.name"], capture_output=True,
                            text=True).stdout.strip() or "TODO"
    bench = folder / "tb" / "sanity"
    bench.mkdir(parents=True)
    rtl = folder / f"{args.name}.sv"
    rtl.write_text(fill("module.sv", args.name, author, args.imports))
    (bench / f"tb_{args.name}.sv").write_text(fill("tb.sv", args.name, author))
    (bench / "Makefile").write_text(MAKEFILE)
    for path in (rtl, bench / f"tb_{args.name}.sv", bench / "Makefile"):
        print(path.relative_to(root))

    print(f"\n$ sj lint {relative}", flush=True)
    lint = subprocess.run([sys.executable, str(root / "tools/sj/sjlint.py"), str(folder)])
    print(f"\nnext: write the Description and a real check, then `sj sim {args.name}` "
          f"(or `make xrun` in {relative}/tb/sanity)")
    return 0 if lint.returncode in (0, 1) else lint.returncode


if __name__ == "__main__":
    sys.exit(main())
