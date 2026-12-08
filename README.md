# SPEC2026 log analysis

Read completed single-core ChampSim logs and the trace package's existing weights to calculate IPC, CPI, weighted cycles and speedup. Requires Python 3.6+.

## Quick start

Set `SPEC2026_TRACE_DIR` to the root of the SPEC2026 ChampSim trace package. This is the directory that holds `trace-index.tsv` next to one directory per benchmark (`706.stockfish_r/`, `721.gcc_r/`, ...). It is not a single `.xz` trace or a benchmark directory. Only `trace-index.tsv` is read from it.

```sh
git clone https://github.com/shotsh/spec2026-champsim.git
cd spec2026-champsim
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces-final"   # holds trace-index.tsv
python3 summarize.py example/baseline example/variant \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --benchmark 721.gcc_r --out example/summary/gcc
```

This reads full, unmodified GCC output logs with their original filenames and the original supplied weights. The command prints about **1.00309x speedup** and writes:

- `example/summary/gcc/inputs.csv`: weighted cycles, IPC and CPI for each input.
- `example/summary/gcc/benchmarks.csv`: benchmark speedup and cycle ratio, about **0.99692** in this example.

The example also includes `727.cppcheck_r`. Change `--benchmark` to that name and `--out` to `example/summary/cppcheck` to try it. Both examples contain all three inputs and use the original package index directly.

## Analyze your logs

The input is ChampSim's standard output. This assumes your simulation saves it to a file, one single-core run per file, in the same format as the logs in `example/baseline`. Runs that did not finish, such as a time-out or a deadlock, are rejected.

Put the baseline configuration's logs in `logs/original` and the configuration to compare in `logs/modified`, unchanged. Keep the `trace-index.tsv` supplied with your traces. The speedup is that of the second directory over the first. Logs are paired by trace, so the two directories need:

- one log for every indexed trace of the selected benchmark in each directory,
- no second log of the same trace in the same directory,
- the same warmup and simulation instruction counts in all logs.

Each log is matched to its weights by the trace path printed in its `CPU 0 runs ...` line, so filenames and subdirectories are free. Every file under each directory is read as text, so do not put binary files such as `.xz` traces or archives there.

```sh
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces-final"   # holds trace-index.tsv
python3 summarize.py logs/original logs/modified \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --benchmark 721.gcc_r --out analysis/gcc
```

| Input | Meaning |
| --- | --- |
| First directory | Logs from the original configuration. |
| Second directory | Logs from the modified configuration. |
| `--weights` | The trace package's index with its existing weights. Change the example path to your file. |
| `--benchmark` | One benchmark name from that index. |
| `--out` | Report directory. Default: `summary/<benchmark>`. |

## ChampSim log format

Pass the full output log unchanged. The reader uses these lines (excerpt, with the trace path abbreviated):

```text
Warmup Instructions: 200000000
Simulation Instructions: 500000000
Number of CPUs: 1
Simulation complete CPU 0 instructions: 500000000 cycles: 964424425 ...
ChampSim completed all CPUs
CPU 0 runs <trace path>
```

The lines can appear anywhere in the log. Progress messages and cache/DRAM statistics can stay. All selected logs must have the same warmup and measurement settings. CPI/IPC use the printed requested instruction count, including normal completion overshoot. Missing, incomplete, duplicate or inconsistent results stop calculation.

## CSV output

`inputs.csv` has one row per input. `benchmarks.csv` combines inputs geometrically. `baseline_*` refers to the first log directory and `variant_*` to the second.

| Columns | Meaning |
| --- | --- |
| `benchmark`, `input` | Workload identity. `input` appears in `inputs.csv`. |
| `n_slices_used`, `n_slices_in_weights` | SimPoints used and listed in the index. |
| `weight_coverage` | Weight coverage, `1` for complete results. |
| `n_inputs_used`, `n_inputs_in_weights` | Inputs used and expected, in `benchmarks.csv`. |
| `weighted_baseline`, `weighted_variant` | Weighted cycles for the original and modified configurations. |
| `baseline_cpi`, `variant_cpi` | Cycles per instruction, in `inputs.csv`. |
| `baseline_ipc`, `variant_ipc` | Instructions per cycle, in `inputs.csv`. |
| `weighted_ratio` | Speedup: original cycles / modified cycles. Larger is faster. |
| `weighted_change_pct` | Performance change: `100 * (speedup - 1)`, in percent. |
| `cycle_ratio` | Modified cycles / original cycles. Smaller is faster. |

Cycle ratios represent time ratios at equal clock frequencies. For multiple benchmarks, repeat the command from your shell.
