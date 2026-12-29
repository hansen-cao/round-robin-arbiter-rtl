#!/usr/bin/env python3
"""sjsynth: synthesise one module with sjsyn (Design Compiler) in build/syn/<module>-<time>/.

The run folder holds a copy of sjsyn with src/rtl/ linking every file the module needs;
--period edits CLOCK_PERIOD in that copy only.
"""
import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import sjdesign

REPO = Path(__file__).resolve().parents[2]
SJSYN = REPO / "tools" / "sjsyn"
COPIED = ("scripts", "inputs", "envsetup")
# sjsyn's own clock is commented out, so every path came back unconstrained.
DEFAULT_CLOCK = """
# sj synth: a clock on every *clk* port, or a virtual one when there is none
if {[sizeof_collection $::input_clocks] > 0} {
  create_clock -name clk -period $CLOCK_PERIOD $::input_clocks
  set_dont_touch_network $::input_clocks
} else {
  create_clock -name clk -period $CLOCK_PERIOD
}
set data_inputs [remove_from_collection [all_inputs] $::input_clocks]
if {[sizeof_collection $data_inputs] > 0} {
  set_input_delay [expr 0.2*$CLOCK_PERIOD] -clock clk $data_inputs
}
if {[sizeof_collection [all_outputs]] > 0} {
  set_output_delay [expr 0.2*$CLOCK_PERIOD] -clock clk [all_outputs]
}
"""


def stage(module, period):
    for needed in (*COPIED, "resources/pdk/synopsys_libs"):
        if not (SJSYN / needed).exists():
            raise SystemExit(f"sjsynth: tools/sjsyn/{needed} is missing. Run\n"
                             "  git submodule update --init --recursive")
    run_dir = REPO / "build" / "syn" / f"{module}-{time.strftime('%Y%m%d-%H%M%S')}"
    root = run_dir / "sjsyn"
    root.mkdir(parents=True)
    for name in COPIED:
        source = SJSYN / name
        if source.is_dir():
            shutil.copytree(source, root / name, ignore=shutil.ignore_patterns("lists", "__pycache__"))
        else:
            shutil.copy2(source, root / name)
    (root / "resources").symlink_to(SJSYN / "resources")

    rtl = run_dir / "src" / "rtl"
    rtl.mkdir(parents=True)
    (run_dir / "src" / "packages").mkdir()
    for source in sjdesign.of_module(module):
        link = rtl / source.name
        if link.exists():
            raise SystemExit(f"sjsynth: two design files are named {source.name}")
        link.symlink_to(source)

    if period is not None:
        config = root / "scripts" / "config.tcl"
        text, count = re.subn(r"(variable\s+CLOCK_PERIOD\s+)[0-9.]+", rf"\g<1>{period}",
                              config.read_text(), count=1)
        if not count:
            raise SystemExit("sjsynth: no CLOCK_PERIOD line in sjsyn's config.tcl")
        config.write_text(text)
    with open(root / "scripts" / "steps" / "step_constraints.tcl", "a") as constraints:
        constraints.write(DEFAULT_CLOCK)
    return run_dir, root


def summary(outputs, module):
    area = slack = None
    area_report = outputs / "RPT" / "area.rpt"
    if area_report.exists():
        found = re.search(r"Total cell area:\s*([0-9.]+)", area_report.read_text(errors="replace"))
        area = found and found.group(1)
    slack = None
    full = outputs / "RPT" / "timing_max.full_paths.rpt"
    table = outputs / "RPT" / "timing_max.rpt"
    if full.exists():
        found = [float(v) for v in re.findall(r"slack \((?:MET|VIOLATED)[^)]*\)\s+(-?[0-9.]+)",
                                              full.read_text(errors="replace"))]
        slack = min(found) if found else None
    if slack is None and table.exists():
        # The end-point table's last column: a number, or infinity for an unconstrained path.
        found = re.findall(r"^\S+.*\s[rf]\s+\S+\s+(-?[0-9.]+|infinity)\s*$",
                           table.read_text(errors="replace"), re.M)
        numbers = [float(v) for v in found if v != "infinity"]
        slack = min(numbers) if numbers else ("unconstrained" if found else None)
    parts = [f"area {area}" if area else "area not reported",
             "worst slack: every path unconstrained" if slack == "unconstrained" else
             f"worst slack {slack:.3f} ns" if slack is not None else "no timing paths reported"]
    print(f"sjsynth: {module}: " + ", ".join(parts))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module", help="the top module to synthesise")
    ap.add_argument("--period", type=float, help="clock period in ns (default: sjsyn's, 5.0)")
    args = ap.parse_args()
    module = Path(args.module.rstrip("/")).name.removesuffix(".sv")

    if shutil.which("tcsh") is None:
        raise SystemExit("sjsynth: tcsh is not installed; synthesis runs on an ECE Linux server")
    run_dir, root = stage(module, args.period)
    print(f"sjsynth: run folder {run_dir}", flush=True)

    # envsetup exits early if ENV_SETUP is already set, so start from a shell without it.
    setup = "unsetenv ENV_SETUP; source envsetup >& /dev/null"
    found = subprocess.run(["tcsh", "-c", f"{setup}; which dc_shell-t"], cwd=root,
                           capture_output=True, text=True)
    if found.returncode:
        raise SystemExit("sjsynth: dc_shell-t is not on PATH after sourcing sjsyn's envsetup.\n"
                         "  Run this on an ECE Linux server with the Synopsys tools, and sign the\n"
                         "  Synopsys EULA first (see tools/sjsyn/README.md).")

    rc = subprocess.run(["tcsh", "-c", f"{setup}; SJsyn {module}"], cwd=root).returncode
    outputs = root / "outputs" / "synthesis"
    netlist = outputs / f"{module}.gate.v"
    if rc or not netlist.exists():
        log = outputs / "synthesis.log"
        print(f"sjsynth: FAIL {module}: exit {rc}, no netlist; read {log}")
        return rc or 1
    print(f"sjsynth: netlist {netlist.relative_to(REPO)}")
    print(f"sjsynth: reports {(outputs / 'RPT').relative_to(REPO)}/")
    summary(outputs, module)
    return 0


if __name__ == "__main__":
    sys.exit(main())
