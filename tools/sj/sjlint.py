#!/usr/bin/env python3
"""sjlint: the house style rules that verible cannot see."""
import argparse
import re
import shutil
import subprocess
import sys
from collections import defaultdict, namedtuple
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]   # where the rule files live
ROOT = REPO
DESIGN_DIRS = ("src",)
PACKAGE_DIR = "packages"

# The chip's one config surface.
ROOT_PACKAGE = "core_pkg"

# Names that say nothing (_tmp) or date the file (_v2).
BANNED_SUFFIXES = ("_reg", "_final", "_v2", "_v3", "_new", "_old", "_tmp", "_temp")

ERROR, WARN = "error", "warning"

# Foundry models, vendor IP and generated files are not ours to restyle. One
# glob per line in .sjlintignore at the repo root; # starts a comment.
IGNORE_FILE = ".sjlintignore"


class Finding(namedtuple("Finding", "severity path line rule message")):
    def __str__(self):
        return f"{self.path.relative_to(ROOT)}:{self.line}: {self.severity}: {self.message} [{self.rule}]"


def load_ignores(root):
    path = root / IGNORE_FILE
    if not path.exists():
        return []
    return [ln.split("#")[0].strip() for ln in path.read_text().splitlines()
            if ln.split("#")[0].strip()]


def is_ignored(path, root, patterns):
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    return any(rel.match(pat) or str(rel).startswith(pat.rstrip("*/")) for pat in patterns)


def formal_parameter_lines(lines):
    """Line numbers inside a module's #( ... ) parameter port list."""
    inside, depth, formal = False, 0, set()
    for n, line in enumerate(lines, 1):
        code = strip_strings(line).split("//")[0]
        i = 0
        while i < len(code):
            if not inside and code.startswith("#(", i):
                inside, depth = True, 1
                i += 2
                continue
            if inside:
                if code[i] == "(":
                    depth += 1
                elif code[i] == ")":
                    depth -= 1
                    if depth == 0:
                        inside = False
            i += 1
        if inside:
            formal.add(n)
    return formal


def strip_strings(line):
    """Blank out string literals so a // inside one is not read as a comment."""
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', line)


def is_source_file(path):
    """RTL and testbench files: everything that needs a header."""
    try:
        rel = str(path.relative_to(ROOT))
    except ValueError:
        return False
    return rel.startswith("src")


def is_design_file(path):
    """RTL files only; UVM benches `include their classes into packages."""
    try:
        rel = str(path.relative_to(ROOT))
    except ValueError:
        return False
    if "/tb/" in f"/{rel}" or rel.startswith("src/tb"):
        return False
    return any(rel.startswith(d) for d in DESIGN_DIRS)


def is_package_file(path):
    return f"/{PACKAGE_DIR}/" in f"/{path.relative_to(ROOT)}"


# --- the checks ------------------------------------------------------------

def check_no_svh(path, lines):
    """No .svh files: interfaces and packages are design units and nothing is included."""
    if path.suffix == ".svh" and is_design_file(path):
        yield Finding(ERROR, path, 1, "no-svh",
                      ".svh has no place in the design -- an interface or package is a .sv")


def check_no_include(path, lines):
    """No `include in design files; import the package instead."""
    if not is_design_file(path):
        return
    for n, line in enumerate(lines, 1):
        if re.match(r'\s*`include\b', line):
            yield Finding(ERROR, path, n, "no-include",
                          "`include in a design file -- import the package instead")


def check_no_value_define(path, lines):
    """No `define carrying a value; constants go in a package. Guard macros are fine."""
    if not is_design_file(path):
        return
    for n, line in enumerate(lines, 1):
        m = re.match(r'\s*`define\s+(\w+)\s+(\S.*)', line)
        if m and not m.group(1).endswith(("_SVH", "_SV", "_GUARD")):
            yield Finding(ERROR, path, n, "no-value-define",
                          f"`define {m.group(1)} holds a value -- it belongs in a package")


def check_banned_suffix(path, lines):
    for n, line in enumerate(lines, 1):
        code = strip_strings(line).split("//")[0]
        for m in re.finditer(r'\b(\w+?)(' + "|".join(BANNED_SUFFIXES) + r')\b', code):
            yield Finding(WARN, path, n, "banned-suffix",
                          f"'{m.group(0)}' ends in {m.group(2)} -- "
                          f"name a register r_<what it holds>, or r_<source>_d<N> "
                          f"for a pure delay")


def signal_root(name):
    """The signal a name is about: r_/w_ and the port suffix are not part of it."""
    name = re.sub(r'^[rw]_', '', name)
    return re.sub(r'_(i|o|io)$', '', name)


def plain_copy(expression):
    """A bare signal, optionally part-selected: moving it adds no logic."""
    match = re.fullmatch(r'(\w+)(\s*\[[^\]]*\])?', expression.strip())
    return match.group(1) if match else None


# Style-guide abbreviations, always short; read, write and count are always spelled out.
ABBREVIATIONS = {"enable": "en", "address": "addr", "select": "sel", "cnt": "count",
                 "configuration": "cfg", "instruction": "instr", "request": "req",
                 "acknowledge": "ack", "transmit": "tx", "receive": "rx", "source": "src",
                 "destination": "dst", "pointer": "ptr", "index": "idx", "control": "ctrl",
                 "number": "num", "clock": "clk", "reset": "rst", "wr": "write"}
LANGUAGE_NAMES = {"find_index", "find_first_index", "find_last_index", "reset_phase",
                  "pre_reset_phase", "post_reset_phase"}
_vendor_names = None


def vendor_names():
    """Names a vendor module declares are its own; connecting to them is not a choice."""
    global _vendor_names
    if _vendor_names is None:
        _vendor_names = set()
        for path in (ROOT / "vendor").rglob("*"):
            if path.suffix in (".v", ".sv") and path.name != "openframe_project_wrapper.v":
                _vendor_names |= set(re.findall(r'\b[A-Za-z_]\w*\b', path.read_text(errors="ignore")))
        # Board pin names come from the board vendor's Quartus settings.
        for path in (ROOT / "src").rglob("*.qsf"):
            _vendor_names |= set(re.findall(r'-to\s+([A-Za-z_]\w*)', path.read_text(errors="ignore")))
    return _vendor_names


def abbreviated_token(name):
    """The first word of a name written in the form the list forbids, or None."""
    for token in name.lower().split("_"):
        if token in ABBREVIATIONS:
            return token
    return None


def name_problems(name):
    """Why a new module name breaks the naming rules, or an empty list. sj new asks this before it writes anything."""
    problems = []
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or "__" in name or name.endswith("_"):
        problems.append(f"'{name}' is not lower snake_case")
    token = abbreviated_token(name)
    if token:
        problems.append(f"'{name}': write {token} as {ABBREVIATIONS[token]} [abbreviation]")
    if name.endswith(BANNED_SUFFIXES):
        problems.append(f"'{name}' ends in a banned suffix ({', '.join(BANNED_SUFFIXES)})")
    return problems


def check_abbreviations(path, lines):
    """Listed words always short; read and write always long."""
    rel = str(path.relative_to(ROOT))
    if not rel.startswith(("src", "lib")):
        return
    text = "\n".join(lines)
    text = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), text, flags=re.S)
    for n, line in enumerate(text.split("\n"), 1):
        code = strip_strings(line).split("//")[0]
        for name in set(re.findall(r'(?<![\w$`\'])([A-Za-z_]\w*)', code)):
            if name in LANGUAGE_NAMES or name in vendor_names() or name.lower().startswith("uvm_"):
                continue
            token = abbreviated_token(name)
            if token:
                yield Finding(ERROR, path, n, "abbreviation",
                              f"'{name}': write {token} as {ABBREVIATIONS[token]}")


INTERNAL_PREFIXES = ("r_", "w_", "clk_")


def check_internal_prefix(path, lines):
    """Declared signals start r_ (register), w_ (wire) or clk_ (clock); ports, function locals and struct fields are exempt."""
    if not is_design_file(path) or is_package_file(path):
        return
    if any(re.match(r'\s*interface\b', strip_strings(line)) for line in lines):
        return
    in_header = False
    skip_depth = 0
    struct_depth = 0
    for n, line in enumerate(lines, 1):
        code = strip_strings(line).split("//")[0]
        if re.match(r'\s*(module|interface)\b', code):
            in_header = True
        if in_header:
            if re.search(r'\)\s*;', code):
                in_header = False
            continue
        if re.match(r'\s*(function|task)\b', code):
            skip_depth += 1
        if re.match(r'\s*(endfunction|endtask)\b', code):
            skip_depth -= 1
            continue
        struct_depth += code.count("{") if re.search(r'\b(struct|union)\b', code) or struct_depth else 0
        if struct_depth:
            struct_depth -= code.count("}")
            continue
        if skip_depth or re.match(r'\s*interface\b', code):
            continue
        declaration = re.match(r'\s*(?:logic|wire|reg|bit)\b(?:\s+signed)?\s*(?:\[[^\]]*\]\s*)*(.*);', code)
        if not declaration:
            continue
        for item in declaration.group(1).split(","):
            name = re.match(r'\s*([A-Za-z_]\w*)', item)
            if name and not name.group(1).startswith(INTERNAL_PREFIXES):
                yield Finding(ERROR, path, n, "internal-prefix",
                              f"'{name.group(1)}' is internal -- start it with r_ (register), "
                              f"w_ (wire) or clk_ (clock)")


def check_delay_register(path, lines):
    """A delay register r_<source>_d<N> holds only its source, N cycles later."""
    if not is_design_file(path):
        return
    code = [strip_strings(line).split("//")[0] for line in lines]
    text = "\n".join(code)
    drivers = defaultdict(list)
    for m in re.finditer(r'(?:\bassign\s+)?\b(w_\w+)\s*=(?!=)\s*([^;]+);', text):
        drivers[m.group(1)].append(m.group(2))
    for n, line in enumerate(code, 1):
        for m in re.finditer(r'\b(\w+)_d(\d+)\s*<=\s*([^;]+);', line):
            base, stage, source = m.group(1), int(m.group(2)), m.group(3).strip()
            name = f"{base}_d{stage}"
            if re.fullmatch(r"'[01]|\d+|\d*'[bdhBDH][0-9a-fA-FxXzZ_]+|'\{.*\}", source):
                continue
            if stage > 1:
                if source != f"{base}_d{stage - 1}":
                    yield Finding(ERROR, path, n, "delay-register",
                                  f"{name} must copy {base}_d{stage - 1}, not '{source}' -- "
                                  f"a register holding new logic is named for what it holds")
                continue
            copied = plain_copy(source)
            wire = copied and copied.startswith("w_") and drivers.get(copied)
            if not copied or (wire and not all(plain_copy(d) for d in drivers[copied])):
                yield Finding(ERROR, path, n, "delay-register",
                              f"{name} captures logic ('{source}') -- name it for what it "
                              f"holds; a _d<N> only copies")
                continue
            root = signal_root(copied)
            named = re.sub(r'^r_', '', base)
            if not base.startswith("r_"):
                yield Finding(ERROR, path, n, "delay-register",
                              f"{name} is a register -- r_{name}")
            elif named != root and not named.startswith(root + "_"):
                yield Finding(ERROR, path, n, "delay-register",
                              f"{name} copies {copied} -- name a delay after its source: "
                              f"r_{root}_d{stage}")


def check_comment_block(path, lines):
    """Comments are one line; only the /* */ file header spans lines."""
    run_start, run_len = None, 0
    in_block = False
    for n, line in enumerate(lines + [""], 1):
        stripped = strip_strings(line).strip()
        if "/*" in stripped:
            in_block = True
        if "*/" in stripped:
            in_block = False
            continue
        if in_block:
            continue
        if stripped.startswith("//"):
            if run_start is None:
                run_start, run_len = n, 0
            run_len += 1
        else:
            if run_len > 1:
                yield Finding(WARN, path, run_start, "one-line-comments",
                              f"{run_len} consecutive // lines -- a comment is one line; "
                              f"a paragraph belongs in the design doc")
            run_start, run_len = None, 0


def check_type_suffix(path, lines):
    """An enum type ends in _e; every other typedef ends in _t."""
    text = re.sub(r'//.*', '', "\n".join(strip_strings(l) for l in lines))
    for m in re.finditer(r'\btypedef\s+(enum\b[^{;]*\{[^}]*\}|[^;{]*?(?:\{[^}]*\})?)\s*(\w+)\s*(?:\[[^\]]*\]\s*)*;', text):
        name, is_enum = m.group(2), m.group(1).startswith("enum")
        want = "_e" if is_enum else "_t"
        if not name.endswith(want) and not name.startswith("uvm_"):
            n = text.count("\n", 0, m.end()) + 1
            yield Finding(ERROR, path, n, "type-suffix",
                          f"{name}: {'an enum type' if is_enum else 'a type'} ends in {want}")


def check_file_header(path, lines):
    """Every file, UVM included, opens with the style-guide header block."""
    if not is_source_file(path):
        return
    head = "\n".join(lines[:3])
    if "/*" not in head:
        yield Finding(WARN, path, 1, "file-header",
                      "no header block -- every file opens with the style guide's header")


def check_description_todo(path, lines):
    """The header Description must not be TODO."""
    if not is_source_file(path):
        return
    for n, line in enumerate(lines[:12], 1):
        if re.fullmatch(r"\*\s*Description\s*:\s*TODO\s*", line.strip()):
            yield Finding(ERROR, path, n, "description-todo",
                          "the header's Description is still TODO -- say what the file does")


DECLARATION = re.compile(r'\s*(?:(?:input|output|inout)\s+)?(?:var\s+)?(?:typedef\s+)?(?:logic|wire|reg|bit)\b')


def declaration_ranges(code):
    """The [hi:lo] ranges of a declaration, left of any initialiser."""
    return re.findall(r'\[([^\[\]:]*):([^\[\]]*)\]', code.split("=")[0])


def check_literal_width(path, lines):
    """Widths are named constants, not literals like [7:0]."""
    if not is_design_file(path):
        return
    for n, line in enumerate(lines, 1):
        code = strip_strings(line).split("//")[0]
        if not DECLARATION.match(code):
            continue
        if any(re.fullmatch(r'\s*[1-9][0-9]*\s*', bound) for pair in declaration_ranges(code) for bound in pair):
            yield Finding(ERROR, path, n, "literal-width",
                          "width written as a bare number -- use a named constant or a named type")
        elif "$clog2" in code.split("=")[0] and not re.match(r'\s*typedef\b', code):
            yield Finding(ERROR, path, n, "inline-clog2",
                          "$clog2 in a declaration -- give the index a named type "
                          "(typedef logic [$clog2(DEPTH)-1:0] entry_idx_t)")


def check_array_index_type(path, lines):
    """Array indices use a typed index (entry_idx_t), not a bare logic vector."""
    if not is_design_file(path) or is_package_file(path):
        return
    code_lines = [strip_strings(line).split("//")[0] for line in lines]
    untyped, arrays = set(), set()
    for code in code_lines:
        m = re.match(r'\s*(?:(?:input|output)\s+)?(?:logic|wire|reg|bit)\b(?:\s+signed)?\s*((?:\[[^\]]*\]\s*)*)(\w+)\s*(\[[^\]]*\])?', code)
        if not m:
            continue
        if m.group(3):
            arrays.add(m.group(2))
        elif m.group(1):
            untyped.add(m.group(2))
    for n, code in enumerate(code_lines, 1):
        for array, index in re.findall(r'\b(\w+)\s*\[\s*(\w+)\s*[\]\[]', code):
            if array in arrays and index in untyped:
                yield Finding(ERROR, path, n, "array-index-type",
                              f"'{index}' indexes {array} as a bare logic vector -- declare it with the "
                              f"array's index type (<what>_idx_t)")


def collect_constants(files):
    """Every constant name, and every file that declares it."""
    seen = defaultdict(set)
    for path, lines in files:
        formal = formal_parameter_lines(lines)
        depth_module = False
        for n, line in enumerate(lines, 1):
            code = strip_strings(line).split("//")[0]
            # Before the formal-list skip: `module x #(` is itself a formal-list line.
            if re.match(r'\s*module\b', code):
                depth_module = True
            if re.match(r'\s*endmodule\b', code):
                depth_module = False
            if n in formal:
                continue
            m = re.match(r'\s*(?:localparam|parameter)\s+(?:\w+\s+)?(?:\[[^\]]*\]\s*)?(\w+)\s*=', code)
            if m:
                seen[m.group(1)].add((path, n, depth_module))
    return seen


def check_duplicate_constants(files):
    """One constant name declared in two files (TO2 had WORD_SIZE in three, chosen by include order)."""
    for name, sites in sorted(collect_constants(files).items()):
        paths = {p for p, _, _ in sites}
        if len(paths) < 2:
            continue
        where = ", ".join(sorted(str(p.relative_to(ROOT)) for p in paths))
        path, line, _ = sorted(sites)[0]

        # Module-local constants are scoped to their module and cannot collide.
        all_module_local = all(in_module for _, _, in_module in sites)

        if any(ROOT_PACKAGE in p.stem for p in paths):
            advice = f"{ROOT_PACKAGE} already declares it; import it rather than redeclaring"
        elif all_module_local:
            advice = ("each is local to its module, so they do not collide -- but one "
                      "name with different values reads badly; qualify them or lift "
                      "the shared one into a package")
        else:
            advice = "a constant has exactly one home"

        yield Finding(WARN if all_module_local else ERROR, path, line,
                      "duplicate-constant",
                      f"{name} is declared in {len(paths)} files ({where}) -- {advice}")


def check_structure(root):
    """No stray RTL; folders mirror the design hierarchy."""
    rtl = root / "src"
    if not rtl.is_dir():
        return
    for sv in sorted(rtl.rglob("*.sv")):
        rel = sv.relative_to(rtl)
        if "tb" in rel.parts or "packages" in rel.parts or "interfaces" in rel.parts:
            continue
        if len(rel.parts) < 3:
            yield Finding(ERROR, sv, 1, "module-folder",
                          f"expected src/<design>/<unit>/<module>/.../<module>.sv, got {rel}")
            continue
        folder, fname = rel.parts[-2], rel.parts[-1]
        module = fname[:-3]
        if folder != module:
            yield Finding(ERROR, sv, 1, "module-folder",
                          f"module '{module}' must live in a folder of the same name, not '{folder}'")
        sanity = sv.parent / "tb" / "sanity" / f"tb_{module}.sv"
        if not sanity.exists():
            yield Finding(WARN, sv, 1, "missing-sanity-tb",
                          f"no tb/sanity/tb_{module}.sv")


PER_FILE_CHECKS = (check_no_svh, check_no_include, check_no_value_define,
                   check_banned_suffix, check_delay_register, check_internal_prefix,
                   check_abbreviations, check_comment_block, check_file_header, check_description_todo,
                   check_type_suffix, check_literal_width, check_array_index_type)


VERIBLE_RULES = ".rules.verible_lint"
VERIBLE_WAIVERS = ".verible_waivers"


def run_verible(sources):
    """The verible style pass; --ruleset=none so only the repo's rules apply."""
    verible = shutil.which("verible-verilog-lint")
    if verible is None:
        print("sjlint: verible-verilog-lint is not on PATH, so the style pass "
              "did not run. Install it from "
              "https://github.com/chipsalliance/verible/releases", file=sys.stderr)
        return 0
    design = [str(s) for s in sources if s.suffix in (".sv", ".svh")]
    if not design:
        return 0
    result = subprocess.run(
        [verible, "--ruleset=none",
         f"--rules_config={REPO / VERIBLE_RULES}",
         f"--waiver_files={REPO / VERIBLE_WAIVERS}", *design],
        capture_output=True, text=True)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    # verible prints findings on stdout and errors on stderr; a finding names its rule.
    lines = (result.stdout + result.stderr).splitlines()
    return sum(1 for ln in lines if re.search(r'\[[a-z0-9-]+\]\s*$', ln))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", default=None,
                    help="files or directories to check (default: the whole tree)")
    ap.add_argument("--strict", action="store_true", help="warnings fail the run too")
    ap.add_argument("--structure", action="store_true", help="also check folder layout")
    ap.add_argument("--style-only", action="store_true",
                    help="run only the verible pass")
    args = ap.parse_args()

    targets = [Path(p).resolve() for p in args.paths] if args.paths else [ROOT]
    sources = []
    for t in targets:
        sources.extend([t] if t.is_file() else
                       sorted(t.rglob("*.sv")) + sorted(t.rglob("*.svh")))

    ignores = load_ignores(ROOT)
    sources = [s for s in sources if not is_ignored(s, ROOT, ignores)]

    files = []
    for path in sources:
        try:
            files.append((path, path.read_text(errors="replace").splitlines()))
        except OSError as exc:
            print(f"sjlint: cannot read {path}: {exc}", file=sys.stderr)

    findings = []
    if not args.style_only:
        for path, lines in files:
            for check in PER_FILE_CHECKS:
                findings.extend(check(path, lines))
        findings.extend(check_duplicate_constants(files))
        if args.structure:
            findings.extend(check_structure(ROOT))

    style_findings = run_verible(sources)

    findings.sort(key=lambda f: (str(f.path), f.line))
    for f in findings:
        print(f)

    errors = sum(1 for f in findings if f.severity == ERROR)
    warnings = len(findings) - errors
    print(f"\nsjlint: {len(files)} files, {errors} errors, {warnings} warnings, "
          f"{style_findings} style findings")
    return 1 if errors or (args.strict and (warnings or style_findings)) else 0


if __name__ == "__main__":
    sys.exit(main())
