#!/usr/bin/env python3
"""sjconfig: render each src/**/*_pkg.py into build/**/*_pkg.sv.

Every ALL_CAPS number in the config becomes a localparam; IMPORTS chains packages.
"""
import argparse
import runpy
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "build"


def emitted_names(namespace):
    """ALL_CAPS module-level names, in the order the file declares them."""
    for name, value in namespace.items():
        if name.startswith("_") or not name.isupper():
            continue
        if isinstance(value, (int, float, str, bool)):
            yield name, value


def render_value(value):
    """A Python value as SystemVerilog, with its type."""
    if isinstance(value, bool):
        return "bit", "1'b1" if value else "1'b0"
    if isinstance(value, int):
        return "int", str(value)
    if isinstance(value, float):
        return "real", repr(value)
    # A string is passed through verbatim, for things Python cannot express:
    # 32'hDEAD_BEEF, or a width no int literal should carry.
    return "logic [31:0]", value


def render(config_path):
    namespace = runpy.run_path(str(config_path))
    package = config_path.stem
    doc = (namespace.get("__doc__") or "").strip().splitlines()
    summary = doc[0] if doc else f"Generated from {config_path.name}."
    imports = namespace.get("IMPORTS", [])

    lines = [
        "/**********************************************",
        f"* Package Name        : {package}",
        f"* Description         : {summary}",
        "*",
        f"*                       Generated from {config_path.relative_to(REPO)}.",
        "*                       Do not edit; edit the config and rebuild.",
        "**********************************************/",
        f"package {package};",
        "",
    ]
    for dependency in imports:
        lines.append(f"    import {dependency}::*;")
        lines.append(f"    export {dependency}::*;")
    if imports:
        lines.append("")

    entries = [(name, *render_value(value)) for name, value in emitted_names(namespace)]
    if entries:
        type_width = max(len(t) for _, t, _ in entries)
        name_width = max(len(n) for n, _, _ in entries)
        for name, sv_type, sv_value in entries:
            lines.append(f"    localparam {sv_type:<{type_width}} "
                         f"{name:<{name_width}} = {sv_value};")
    lines += ["", "endpackage", ""]
    return "\n".join(lines)


def sources():
    return sorted(REPO.joinpath("src").rglob("*_pkg.py"))


def output_for(config_path):
    return BUILD / config_path.relative_to(REPO / "src").parent / f"{config_path.stem}.sv"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true", help="what will be rendered")
    args = ap.parse_args()

    found = sources()
    if args.list:
        for config_path in found:
            print(f"{config_path.relative_to(REPO)}\t->\t{output_for(config_path).relative_to(REPO)}")
        return 0

    for config_path in found:
        out = output_for(config_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            out.write_text(render(config_path))
        except Exception as exc:
            print(f"sjconfig: {config_path.relative_to(REPO)}: {exc}", file=sys.stderr)
            return 1
    print(f"sjconfig: rendered {len(found)} package(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
