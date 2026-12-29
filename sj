#!/usr/bin/env python3
"""sj: one command for every tool in this repo. `sj <action> --help` for each.

A MODULE is its name (alu), its testbench's name (tb_alu) or its folder.
Bench folders hold a Makefile, so `make xrun` and `make simvision` still work.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "tools" / "sj"))

# action -> (tool, help)
ACTIONS = {
    "lint": ("sjlint", "style and layout checks"),
    "filelist": ("sjdesign", "the files a module needs, in compile order"),
    "use": ("sjuse", "which simulator DD and DV run: cadence (default) or synopsys"),
    "sim": ("sjsim", "run a module's testbench; also: sim list | runs | log"),
    "new": ("sjnew", "start a module and its sanity bench: new module NAME [PARENT]"),
    "synth": ("sjsynth", "synthesise one module with sjsyn (Design Compiler)"),
}
ALIASES = {"syn": "synth"}


def hand_off():
    """Run the sj of the checkout under the current directory, if that is not this one."""
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    here = Path(top) / "sj" if top else None
    if here and here.is_file() and here.resolve() != Path(__file__).resolve():
        os.execv(sys.executable, [sys.executable, str(here), *sys.argv[1:]])


def run(script, *argv, prog=None):
    module = __import__(script)
    sys.argv = [f"sj {prog or script}", *[str(a) for a in argv]]
    return module.main() or 0


def forward(action, rest):
    action = ALIASES.get(action, action)
    if action == "sim" and rest[:1] in (["list"], ["runs"], ["log"]):
        rest = [f"--{rest[0]}", *rest[1:]]
    if action == "new":
        if rest[:1] != ["module"]:
            raise SystemExit("sj new: only `sj new module NAME [PARENT]`")
        rest = rest[1:]
    if action in ("sim", "filelist", "synth") and rest and not rest[0].startswith("-"):
        import sjsim
        rest = [sjsim.module_name(rest[0]), *rest[1:]]
    return run(ACTIONS[action][0], *rest, prog=action)


def install(directory="~/.local/bin"):
    target = Path(directory).expanduser() / "sj"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    target.symlink_to(Path(__file__).resolve())
    print(f"sj: linked {target}")
    return 0


def main():
    hand_off()
    ap = argparse.ArgumentParser(prog="sj", description=__doc__.split("\n\n")[0],
                                 epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action", metavar="ACTION")
    for name, (_, text) in ACTIONS.items():
        sub.add_parser(name, help=text, add_help=False, aliases=[a for a, b in ALIASES.items() if b == name])
    sub.add_parser("check", help="render configs and lint: run before you push")
    sub.add_parser("install", help="put sj in ~/.local/bin")
    args, rest = ap.parse_known_args()
    if args.action == "check":
        return run("sjconfig") or run("sjlint")
    if args.action == "install":
        return install(*rest)
    if not args.action:
        ap.print_help()
        return 0
    return forward(args.action, rest)


if __name__ == "__main__":
    sys.exit(main())
