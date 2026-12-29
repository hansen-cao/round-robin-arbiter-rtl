#!/usr/bin/env python3
"""sjsim: run a module's testbench on this machine under the vendor `sj use` names.

Each run gets build/sim/<module>-<lane>-<tool>-<time>/ holding files.f (what it
compiled), command.sh (the command) and run.sh (it, under a time limit and a
10 GB file cap), so a run can be repeated by hand from its folder.
"""
import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import sjdesign
import sjuse

REPO = Path(__file__).resolve().parents[2]
RUNS = REPO / "build" / "sim"

# Cadence licenses only under tcsh with the site csh setup sourced; never set CDS_LIC_FILE by hand.
TOOL_SETUP = {
    "xcelium": "source ~/.cshrc >& /dev/null\nsource ~/.my-cshrc >& /dev/null",
    "vcs": ("source ~/.cshrc >& /dev/null\nsource ~/.my-cshrc >& /dev/null\n"
            "source /tools/software/synopsys/vcs/latest/bin/environ.csh >& /dev/null\n"
            "setenv VERDI_HOME /tools/software/synopsys/verdi/latest\n"
            "set path = ($VERDI_HOME/bin $path)"),
}
# The behavioural ring oscillators and the SRAM model without its timing checks.
DEFINES = ("+define+SIM", "+define+functional")
# Macro specify blocks fail every check in a zero-delay sim; one hung bench wrote a 279 GB log.
NO_TIMING = {"xcelium": ["-nospecify", "-notimingchecks"], "vcs": ["+nospecify", "+notimingcheck"]}
VIEWER = {"xcelium": "simvision waves.shm", "vcs": "verdi -ssf waves.fsdb -dbdir simv.daidir"}
WAVES = {"xcelium": "waves.shm", "vcs": "waves.fsdb"}
FILE_CAP_GB = 10


def suites():
    """(module, lane) -> folder for every tb/<lane>/ holding .sv files."""
    lanes = set()
    for source in REPO.joinpath("src").rglob("*.sv"):
        parts = source.relative_to(REPO).parts
        if "tb" in parts[1:-1]:
            i = parts.index("tb", 1)
            lanes.add(REPO.joinpath(*parts[:i + 2]))
    return {(lane.parent.parent.name, lane.name): lane for lane in sorted(lanes)}


def lane_order(files):
    """Interfaces first, then packages after the packages they import, then the rest."""
    text = {f: re.sub(r"//.*", "", f.read_text(errors="ignore")) for f in files}
    declares = {f: set(re.findall(r"^\s*package\s+(\w+)", t, re.M)) for f, t in text.items()}
    interfaces = [f for f in files if re.search(r"^\s*interface\b", text[f], re.M)]
    packages = [f for f in files if declares[f] and f not in interfaces]
    ordered = []
    while packages:
        ready = [p for p in packages
                 if not any(n in declares[q] for q in packages if q is not p
                            for n in re.findall(r"\b(\w+)::", text[p]))] or packages[:1]
        ordered += ready
        packages = [p for p in packages if p not in ready]
    return interfaces + ordered + [f for f in files if f not in interfaces and f not in ordered]


def lane_sources(lane):
    """Defines, include dirs, everything the lane reaches, then the lane's own files."""
    dirs = sorted({lane, *(p.parent for p in lane.rglob("*.sv*"))})
    files = sorted(lane.rglob("*.sv"))
    included = {name for f in files for name in
                re.findall(r'^\s*`include\s+"([^"]+)"', f.read_text(errors="ignore"), re.M)}
    own = lane_order([f for f in files if f.name not in included])
    lines = [*DEFINES, *(f"+incdir+{d}" for d in dirs)]
    return "\n".join(lines + [str(p) for p in sjdesign.needs(own) + own]) + "\n"


def module_name(argument):
    """A module, its folder or its testbench name all mean the same module."""
    name = Path(argument.rstrip("/")).name.removesuffix(".sv")
    return name[3:] if name.startswith("tb_") and (name[3:], "sanity") in suites() else name


def testbench_top(lane, fallback):
    """The one module the lane declares, so a UVM bench can keep its template's name."""
    declared = re.findall(r"^\s*module\s+(\w+)", "\n".join(f.read_text(errors="ignore")
                                                          for f in sorted(lane.rglob("*.sv"))), re.M)
    return declared[0] if len(declared) == 1 else fallback


def command(tool, top, waves, args):
    if tool == "xcelium":
        flags = ["xrun -64bit -sv -timescale 1ns/1ps -access +rwc -licqueue", *NO_TIMING[tool],
                 f"-f files.f -top {top}"]
        flags += ["-uvm -uvmhome CDNS-1.2"] if args.uvm else []
        flags += [f"-svseed {args.seed}"] if args.seed is not None else []
        flags += plusargs(args) + ["-elaborate" if args.compile_only else "-input dump.tcl", "-l simulation.log"]
        return " ".join(flags)
    build = ["vcs -full64 -sverilog -timescale=1ns/1ps", *NO_TIMING[tool], f"-f files.f -top {top} -l compile.log"]
    build += ["-debug_access+all -kdb -lca"] if waves else []
    build += ["-ntb_opts uvm-1.2 +define+UVM"] if args.uvm else []
    if args.compile_only:
        return " ".join(build)
    simv = ["./simv -l simulation.log", *plusargs(args)]
    simv += [f"+ntb_random_seed={args.seed}"] if args.seed is not None else []
    simv += ["-ucli -do dump.do"] if waves else []
    return f"{' '.join(build)} || exit $?\n{' '.join(simv)}"


def plusargs(args):
    return ([f"+UVM_TESTNAME={args.test}"] if args.uvm and args.test else []) + \
           ([f"+UVM_VERBOSITY={args.verbosity}"] if args.uvm and args.verbosity else [])


def launch(args):
    module, kind = module_name(args.module), "uvm" if args.uvm else "sanity"
    lane = suites().get((module, kind))
    if not lane:
        have = ", ".join(f"{m}/{k}" for m, k in sorted(suites())) or "nothing"
        raise SystemExit(f"sjsim: no {kind} testbench for '{module}'. Available: {have}")
    team = "DV" if args.uvm else "DD"
    vendor, source = sjuse.vendor(team, REPO)
    tool, waves = sjuse.TOOLS[vendor], args.waves or args.gui
    if tool not in TOOL_SETUP:
        raise SystemExit(f"sjsim: {vendor} is not wired; `sj use {team}=cadence` (or synopsys)")
    top = testbench_top(lane, f"tb_{module}")

    run_dir = RUNS / f"{module}-{kind}-{tool}-{time.strftime('%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True)
    print(f"sjsim: {module}/{kind} under {tool} ({team}={vendor} from {source}), top {top} -> {run_dir}", flush=True)
    (run_dir / "files.f").write_text(lane_sources(lane))
    (run_dir / "dump.tcl").write_text(("database -open waves -into waves.shm -default\n"
                                       "probe -create -shm -all -depth all\n" if waves else "") + "run\nexit\n")
    if waves:
        (run_dir / "dump.do").write_text("dump -file waves.fsdb -type FSDB\ndump -add / -depth 0\nrun\nquit\n")
    body = command(tool, top, waves, args)
    limit = f"timeout -k 30 {args.timeout * 60} " if args.timeout else ""
    (run_dir / "command.sh").write_text(f"#!/bin/sh\n{body}\n")
    (run_dir / "run.sh").write_text(f"#!/bin/sh\nulimit -f {FILE_CAP_GB * 1024 * 1024 * 2}\n{limit}sh ./command.sh\n")
    (run_dir / "run.csh").write_text(f"#!/bin/tcsh\n{TOOL_SETUP[tool]}\ncd {run_dir}\nsh ./run.sh\nexit $status\n")
    rc = subprocess.run(["tcsh", "-f", str(run_dir / "run.csh")]).returncode
    log = run_dir / "simulation.log"
    rc = verdict(rc, log.read_text(errors="replace") if log.exists() else "", f"{module}/{kind} ({tool})", args)
    if args.gui:
        open_viewer(tool, run_dir)
    return rc


def verdict(rc, log, name, args):
    """A bench prints TEST PASSED or TEST FAILED; a UVM report counts UVM_ERROR and UVM_FATAL."""
    if args.compile_only:
        print(f"sjsim: compiled, exit {rc}")
        return rc
    failed = "TEST FAILED" in log or re.search(r"UVM_(ERROR|FATAL)\s*:\s*[1-9]", log)
    if rc == 0 and "TEST PASSED" in log and not failed:
        print(f"sjsim: PASS {name}")
        return 0
    why = ("the bench reported a failure" if failed else
           f"stopped after {args.timeout} min (--timeout)" if rc == 124 else
           f"a file passed {FILE_CAP_GB} GB (runaway log or dump)" if rc == 153 else
           f"the simulator exited {rc}" if rc else "no TEST PASSED line in simulation.log")
    print(f"sjsim: FAIL {name}: {why}")
    return rc or 1


def open_viewer(tool, folder):
    setup = f"{TOOL_SETUP[tool].replace(chr(10), '; ')}; cd {folder}; {VIEWER[tool]}"
    return subprocess.run(["tcsh", "-c", setup]).returncode


def runs(module="", kind=""):
    """Run folders, oldest first, optionally of one lane."""
    found = sorted(RUNS.glob(f"{module}-{kind}-*" if module else "*"), key=lambda p: p.stat().st_mtime)
    return [p for p in found if p.is_dir()]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module", nargs="?", help="its name, folder or tb_ name")
    ap.add_argument("--uvm", action="store_true", help="the UVM lane, not sanity")
    ap.add_argument("--waves", action="store_true", help="dump a waveform")
    ap.add_argument("--gui", action="store_true", help="dump, then open SimVision or Verdi")
    ap.add_argument("--test", help="the UVM test to run")
    ap.add_argument("--seed", type=int, help="the simulator's random seed")
    ap.add_argument("--verbosity", help="+UVM_VERBOSITY, e.g. UVM_LOW")
    ap.add_argument("--timeout", type=int, default=60, metavar="MIN", help="stop after MIN minutes (0 = none)")
    ap.add_argument("--compile-only", action="store_true", help="elaborate, do not run")
    ap.add_argument("--view", action="store_true", help="open the newest run's waves")
    ap.add_argument("--clean", action="store_true", help="delete this lane's run folders")
    ap.add_argument("--list", action="store_true", help="what can be run")
    ap.add_argument("--runs", action="store_true", help="the run folders")
    ap.add_argument("--log", action="store_true", help="the newest run's log")
    args = ap.parse_args()

    if args.list:
        for (module, kind), lane in sorted(suites().items()):
            print(f"{module}/{kind}\t{lane.relative_to(REPO)}")
        return 0
    if args.runs or args.log:
        found = runs()
        if not found:
            raise SystemExit("sjsim: no runs yet")
        if args.runs:
            print("\n".join(p.name for p in found))
            return 0
        return subprocess.run(["tail", "-60", str(found[-1] / "simulation.log")]).returncode
    if not args.module:
        ap.error("name a module to simulate, or use --list")
    module, kind = module_name(args.module), "uvm" if args.uvm else "sanity"
    if args.view:
        for folder in reversed(runs(module, kind)):
            tool = folder.name.split("-")[2]
            if (folder / WAVES.get(tool, "-")).exists():
                return open_viewer(tool, folder)
        raise SystemExit(f"sjsim: no {module}/{kind} run with waves; run with --waves first")
    if args.clean:
        gone = runs(module, kind)
        for folder in gone:
            shutil.rmtree(folder)
        print(f"sjsim: removed {len(gone)} {module}/{kind} run(s)")
        return 0
    return launch(args)


if __name__ == "__main__":
    sys.exit(main())
