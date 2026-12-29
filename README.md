# 8-Requester Round-Robin Arbiter

A synthesizable SystemVerilog round-robin arbiter designed and verified by **Hansen Cao** during Georgia Tech's Silicon Jackets digital design onboarding.

The arbiter accepts eight request inputs and produces a one-hot grant output. Its rotating priority scheme prevents any single requester from monopolizing access: after requester `k` is granted, requester `k+1` receives the highest priority, wrapping from requester 7 to requester 0.

## Features

- Eight requesters, with a `NUM_REQUESTERS` parameter and default configuration of 8
- One-hot grant output with at most one requester granted per cycle
- Back-to-back grants on consecutive clock cycles
- Rotating priority for fair arbitration
- Initial priority from requester 0 (highest) to requester 7 (lowest)
- Priority preserved while the request vector is idle
- Zero grant and deasserted valid output when no requests are present
- Asynchronous, active-low reset
- Self-checking directed SystemVerilog testbench

## Interface

| Signal | Direction | Width | Description |
|---|---|---:|---|
| `NUM_REQUESTERS` | Parameter | — | Number of requesters; defaults to 8 |
| `clk_i` | Input | 1 | Clock; requests are sampled on the rising edge |
| `rst_ni` | Input | 1 | Asynchronous, active-low reset |
| `req_i` | Input | `NUM_REQUESTERS` | Request vector, one bit per requester |
| `grant_o` | Output | `NUM_REQUESTERS` | One-hot grant vector for the selected requester |
| `valid_o` | Output | 1 | High when a requester is granted |

The RTL and included verification target the default eight-requester configuration.

## Architecture

The design is divided into three modules:

1. **`shifter`** — Rotates the request vector according to the next priority position, converting the rotating-priority problem into a fixed-priority scan.
2. **`arbiter`** — Scans the rotated request vector, selects the first active request, updates the round-robin pointer, and registers whether a grant occurred.
3. **`demux`** — Decodes the selected pointer into a one-hot grant vector.

The pointer stores the most recently granted requester. Resetting the pointer to requester 7 makes requester 0 the highest-priority requester after reset. When no request is active, the pointer retains its value so arbitration resumes with the same priority order.

## Verification

The self-checking sanity testbench is located at:

```text
src/starter/arbiter/tb/sanity/tb_arbiter.sv
```

Directed checks cover:

- Basic arbitration with simultaneous requests
- Reset behavior and restoration of initial priority
- Every individual requester and corresponding one-hot grant
- Back-to-back grants
- Pointer wraparound from requester 7 to requester 0
- Idle behavior with no requests
- Priority preservation across idle cycles
- Persistent requesters across multiple cycles

Checks use case inequality (`!==`) so unknown or high-impedance output bits are treated as failures. The final sanity simulation completed with `TEST PASSED`.

## Synthesis Results

Final results were obtained using **Synopsys Design Compiler** with the **SKY130** standard-cell library on a Georgia Tech ECE Linux server.

| Metric | Result |
|---|---:|
| Clock period | 5.0 ns |
| Standard-cell library | `sky130_tt_1.8_25_LP` |
| Cell count | 102 |
| Total cell area | 1302.609622 µm² |
| Worst setup slack | +0.51 ns |
| Worst hold slack | +0.46 ns |
| Total estimated power | 0.1126 mW |
| Critical path | `r_ptr_reg[0]/CK` → `r_ptr_reg[1]/D` |

Area, power, and timing results depend on the target library, constraints, and tool version.

## Repository Structure

```text
.
├── README.md
├── setup.csh
├── sj
├── src/starter/arbiter/
│   ├── arbiter.sv
│   ├── shifter.sv
│   ├── demux.sv
│   └── tb/sanity/
│       ├── Makefile
│       └── tb_arbiter.sv
└── tools/
    ├── make/
    └── sj/
```

## Running the Sanity Simulation

The included `sj` flow expects the Georgia Tech ECE Linux environment and Cadence Xcelium setup used for the project:

```bash
git clone https://github.com/hansen-cao/round-robin-arbiter-rtl.git
cd round-robin-arbiter-rtl
tcsh
source setup.csh
sj sim arbiter
```

A successful run ends with:

```text
TEST PASSED
```

Useful additional commands:

```bash
sj sim arbiter --gui    # Run with waveform dumping and open SimVision
sj sim arbiter --view   # Reopen the latest waveforms
sj sim log              # Print the latest simulation log
sj check                # Run repository configuration and lint checks
```

Synthesis requires the original Silicon Jackets `tools/sjsyn` resources, Synopsys Design Compiler, and the configured SKY130 PDK. Those vendor/tooling resources are not included in this public snapshot.

## Generated Artifacts

The generated `build/` and `logs/` directories are intentionally excluded. They contain reproducible simulation and synthesis intermediates rather than source files. Curated evidence such as the final simulation log and area, timing, and power reports can be stored separately in a `results/` directory without committing an entire tool-generated build tree.

## Tools

- SystemVerilog
- Cadence Xcelium
- Synopsys Design Compiler
- SKY130 standard-cell library
- Git

## Acknowledgments

Developed by **Hansen Cao** as part of the Georgia Tech Silicon Jackets digital design onboarding program. The starter repository structure, utility scripts, and testbench scaffolding were provided by Silicon Jackets; the arbiter implementation and directed verification checks were completed by Hansen Cao.
