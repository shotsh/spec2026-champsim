# SPEC2026 log analysis

A lightweight Python tool for analyzing SPEC CPU 2026 ChampSim simulation results using the SimPoint weights supplied with the trace package.

- **One configuration:** weighted IPC and CPI.
- **Two configurations:** weighted IPC and CPI for both configurations, plus speedup and cycle ratio.
- Results at the input, benchmark and benchmark-suite levels.

## Requirements

- Python 3.6 or later (no third-party Python packages).
- The `trace-index.tsv` from the SPEC2026 trace package used for the simulations.
- Completed single-core ChampSim logs, with one simulation per file.

The trace binaries and ChampSim executable are not needed for analysis. See the [SPEC CPU 2026 ChampSim trace distribution](https://speccpu2026-champsim-traces.lowmpki.com/) for the current package.

## Quick start

The repository includes sample logs for `721.gcc_r` and `727.cppcheck_r`, generated using the older `spec2026-specrate-champsim-traces-final` package. These examples require the original index from that package, which is not bundled here. If you only have the current package, use your own logs as described in [Analyze your logs](#analyze-your-logs) instead.

### Setup

```sh
git clone https://github.com/shotsh/spec2026-champsim.git
cd spec2026-champsim
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces-final"
```

Set `SPEC2026_TRACE_DIR` to the root of the trace package, where `trace-index.tsv` and the benchmark directories (e.g., `721.gcc_r/`) are located. Only the index file is read.

### Example 1: One configuration (IPC and CPI)

```sh
python3 summarize.py example/baseline \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --benchmark 721.gcc_r --out example/summary/single
```

Expected benchmark IPC: approximately **0.887013**.

### Example 2: Two configurations (IPC, CPI and speedup)

```sh
python3 summarize.py example/baseline example/variant \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --benchmark 721.gcc_r --out example/summary/comparison
```

Expected speedup: approximately **1.00309x** (cycle ratio **0.99692**). The first directory is the baseline, and the speedup is that of the second configuration relative to the first.

Both examples generate `inputs.csv`, `benchmarks.csv` and `suite.csv` in their respective output directories. Omit `--benchmark` to analyze both included benchmarks, or use `--benchmark 727.cppcheck_r` to analyze only cppcheck.

## Analyze your logs

Save the standard output of each ChampSim simulation to a separate text file. Organize the logs by configuration. For example:

```text
logs/
├── golden_cove/
│   ├── run_001.log
│   ├── run_002.log
│   └── ...
└── modified/
    ├── run_001.log
    ├── run_002.log
    └── ...
```

Filenames and subdirectories are arbitrary. The tool matches logs to weights using the trace path printed in the `CPU 0 runs ...` line, not the log filename.

Use the index from the same trace package as the simulations. For new runs, use the current package, `spec2026-specrate-champsim-traces`. Do not mix logs and weights from different package versions.

```sh
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces"
```

### One configuration: IPC and CPI

```sh
python3 summarize.py logs/golden_cove \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --out summary/golden_cove
```

### Two configurations: IPC, CPI and speedup

```sh
python3 summarize.py logs/golden_cove logs/modified \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --out summary/comparison
```

Both commands analyze every indexed benchmark with matching logs. Add `--benchmark 721.gcc_r` to analyze only GCC. A benchmark with no matching logs is omitted; a selected benchmark with missing traces is rejected. When comparing two configurations, every selected benchmark must be complete in both directories.

Without `--benchmark`, the console lists the number and names of evaluated and not evaluated benchmarks. The suite geometric mean covers only the evaluated benchmarks. Compare suite results only when they cover the same benchmark set.

## Command-line arguments

| Argument | Meaning |
| --- | --- |
| `LOG_DIR [LOG_DIR]` | One log directory for IPC/CPI, or two for comparison (baseline first). |
| `--weights FILE` | Required. The original `trace-index.tsv` for the simulations. |
| `--benchmark NAME` | Optional. One benchmark from the index. Default: every benchmark with matching logs. |
| `--out DIRECTORY` | Optional. Default: `summary/<benchmark>`, or `summary/all` without `--benchmark`. |

Use different output directories for separate analyses to avoid overwriting previous CSV reports.

## Output files

| File | Contents |
| --- | --- |
| `inputs.csv` | One row per benchmark input. |
| `benchmarks.csv` | One row per evaluated benchmark. |
| `suite.csv` | One row aggregating the evaluated benchmarks. |

For example, the following are selected columns from the benchmark-level results for the bundled logs, rounded for readability (using the original index and omitting `--benchmark`).

**One configuration (`example/baseline`)**

| Benchmark | `ipc` | `cpi` |
| --- | ---: | ---: |
| `721.gcc_r` | 0.887013 | 1.127379 |
| `727.cppcheck_r` | 1.667773 | 0.599602 |

**Two configurations (`example/baseline` and `example/variant`)**

| Benchmark | `baseline_ipc` | `variant_ipc` | `weighted_ratio` |
| --- | ---: | ---: | ---: |
| `721.gcc_r` | 0.887013 | 0.889752 | 1.003088 |
| `727.cppcheck_r` | 1.667773 | 1.752602 | 1.050864 |

In an all-benchmark run with the bundled logs and the full original index, the console reports 26 indexed benchmarks, 2 evaluated benchmarks and 24 not evaluated benchmarks. It prints the names in both groups.

### CSV columns

With one log directory, each CSV contains `weighted_cycles`, `cpi` and `ipc`. With two, `baseline_*` refers to the first directory and `variant_*` to the second.

| Columns | Meaning |
| --- | --- |
| `benchmark`, `input` | Workload identity. `input` appears in `inputs.csv`. |
| `n_slices_used`, `n_slices_in_weights` | SimPoints used and listed in the index. |
| `weight_coverage` | Weight coverage (1 for complete results). |
| `n_inputs_used`, `n_inputs_in_weights` | Inputs used and expected, in `benchmarks.csv`. |
| `n_benchmarks`, `n_benchmarks_in_weights` | Benchmarks reported and listed in the index, in `suite.csv`. |
| `weighted_cycles`, or `weighted_baseline` and `weighted_variant` | Weighted or geometrically aggregated cycles. |
| `cpi`, or `baseline_cpi` and `variant_cpi` | Cycles per instruction. |
| `ipc`, or `baseline_ipc` and `variant_ipc` | Instructions per cycle. |
| `weighted_ratio` | Speedup: baseline cycles / variant cycles. Larger is faster. |
| `weighted_change_pct` | Performance change: `100 * (speedup - 1)`, in percent. |
| `cycle_ratio` | Variant cycles / baseline cycles. Smaller is faster. |

The last three columns are available in comparison mode only.

## Log requirements and validation

- Include one complete log for every indexed trace of each selected benchmark, in each configuration's directory.
- Do not include duplicate logs for the same trace in a directory.
- Use identical warmup and simulation instruction counts across all selected logs.
- Keep only text files in the log directories. Every file is read recursively, so do not include trace binaries (`.xz`) or archives.

Pass the full ChampSim output unchanged. The tool reads these lines (excerpt, with the trace path abbreviated):

```text
Warmup Instructions: 200000000
Simulation Instructions: 500000000
Number of CPUs: 1
Simulation complete CPU 0 instructions: 500000000 cycles: 964424425 ...
ChampSim completed all CPUs
CPU 0 runs <trace path>
```

The lines can appear anywhere in the log. Progress messages and cache/DRAM statistics can remain. Missing, incomplete, duplicate or inconsistent selected logs, including timed-out and deadlocked runs, stop calculation.

### Trace package check

When the trace path identifies its package directory, the tool checks that the package's `trace-index.tsv` contains the selected weights and matching trace paths. A mismatch stops calculation. If the package index cannot be read, the tool warns and continues. Flattened trace filenames do not identify a package directory, so the package check cannot be performed for them. Always use the index from the package that produced your logs.

## Aggregation methodology

Within each input, SimPoint cycles are averaged using the supplied weights, normalized by their sum. CPI is the resulting weighted cycle count divided by the requested simulation instruction count. IPC is its reciprocal. The requested instruction count is used even if the completed count slightly exceeds it.

Benchmark values are geometric means across inputs, and suite values are geometric means across evaluated benchmarks. Benchmark and suite IPC therefore represent geometric means of IPC values, not total instructions divided by total cycles. For two configurations, the variant-to-baseline IPC ratio equals the speedup. Cycle ratios represent execution-time ratios at equal clock frequencies.
