# SPEC2026 log analysis

Read completed single-core ChampSim logs and the trace package's existing weights to report weighted IPC and CPI of one configuration, or the speedup of one configuration over another, for one benchmark or for every benchmark that has logs. Requires Python 3.6+.

## Quick start

Set `SPEC2026_TRACE_DIR` to the root of the SPEC2026 ChampSim trace package. This is the directory that holds `trace-index.tsv` next to one directory per benchmark (`706.stockfish_r/`, `721.gcc_r/`, ...). It is not a single `.xz` trace or a benchmark directory. Only `trace-index.tsv` is read from it.

The bundled example logs were run on the older package `spec2026-specrate-champsim-traces-final`, so the Quick start uses that package's index. For your own runs, use the index of the package the runs used (see below).

```sh
git clone https://github.com/shotsh/spec2026-champsim.git
cd spec2026-champsim
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces-final"   # the package the example logs ran
python3 summarize.py example/baseline example/variant \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv" \
    --benchmark 721.gcc_r --out example/summary/gcc
```

This reads full, unmodified GCC output logs with their original filenames and the original supplied weights. The command prints about **1.00309x speedup** and writes:

- `example/summary/gcc/inputs.csv`: weighted cycles, IPC and CPI for each input.
- `example/summary/gcc/benchmarks.csv`: benchmark speedup, IPC, CPI and cycle ratio (about **0.99692** in this example).
- `example/summary/gcc/suite.csv`: the geometric mean over the reported benchmarks.

The example also includes `727.cppcheck_r`. Leave out `--benchmark` (and `--out`) to summarize both benchmarks at once, or give only `example/baseline` to report the IPC and CPI of that configuration alone.

## Analyze your logs

The input is ChampSim's standard output. This assumes your simulation saves it to a file, one single-core run per file, in the same format as the logs in `example/baseline`. Runs that did not finish, such as a time-out or a deadlock, are rejected.

Use the `trace-index.tsv` of the trace package your runs used. New runs should use the current package, `spec2026-specrate-champsim-traces`. Packages share trace names but not SimPoints or weights, so the tool stops if the logs name a package whose index does not hold the given weights. If that package directory cannot be read, for example because the runs used a copy elsewhere, it prints a warning and continues.

### One configuration: IPC and CPI

```sh
SPEC2026_TRACE_DIR="/path/to/spec2026-specrate-champsim-traces"   # the package your runs used
python3 summarize.py logs/golden_cove \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv"
```

### Two configurations: IPC, CPI and speedup

```sh
python3 summarize.py logs/golden_cove logs/modified \
    --weights "$SPEC2026_TRACE_DIR/trace-index.tsv"
```

The first directory is the baseline and the speedup is that of the second over the first. Both commands report every benchmark that has logs. Add `--benchmark 721.gcc_r` to report one benchmark. Without `--benchmark`, the console lists the evaluated and not evaluated benchmarks, and the geometric mean line names how many benchmarks it covers.

Logs are matched to their weights by trace, so the log directories need:

- one log for every indexed trace of each reported benchmark in each directory,
- no second log of the same trace in the same directory,
- the same warmup and simulation instruction counts in all logs.

Each log is matched to its weights by the trace path printed in its `CPU 0 runs ...` line, so filenames and subdirectories are free. Every file under each directory is read as text, so do not put binary files such as `.xz` traces or archives there.

| Input | Meaning |
| --- | --- |
| Log directories | One directory for IPC and CPI, or two for a comparison. The first is the baseline. |
| `--weights` | The `trace-index.tsv` of the package the runs used, with its existing weights. |
| `--benchmark` | Optional. One benchmark name from that index. Default: every benchmark that has logs. |
| `--out` | Report directory. Default: `summary/<benchmark>`, or `summary/all` without `--benchmark`. |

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

`inputs.csv` has one row per input. `benchmarks.csv` combines the inputs of each benchmark geometrically, and `suite.csv` combines the reported benchmarks geometrically.

With one log directory, each file has `weighted_cycles`, `cpi` and `ipc`. With two, `baseline_*` refers to the first directory and `variant_*` to the second.

| Columns | Meaning |
| --- | --- |
| `benchmark`, `input` | Workload identity, in `inputs.csv` and `benchmarks.csv`. |
| `n_slices_used`, `n_slices_in_weights` | SimPoints used and listed in the index. |
| `weight_coverage` | Weight coverage, `1` for complete results. |
| `n_inputs_used`, `n_inputs_in_weights` | Inputs used and expected, in `benchmarks.csv`. |
| `n_benchmarks`, `n_benchmarks_in_weights` | Benchmarks reported and listed in the index, in `suite.csv`. |
| `weighted_cycles`, or `weighted_baseline` and `weighted_variant` | Weighted cycles. |
| `cpi`, or `baseline_cpi` and `variant_cpi` | Cycles per instruction. |
| `ipc`, or `baseline_ipc` and `variant_ipc` | Instructions per cycle. |
| `weighted_ratio` | Speedup: baseline cycles / modified cycles. Larger is faster. |
| `weighted_change_pct` | Performance change: `100 * (speedup - 1)`, in percent. |
| `cycle_ratio` | Modified cycles / baseline cycles. Smaller is faster. |

Within an input, SimPoint cycles are averaged with the weights. Benchmark and suite values are geometric means, so benchmark IPC is the geometric mean of the input IPCs, not total instructions over total cycles. The IPC ratio of the two configurations therefore equals the speedup. Cycle ratios represent time ratios at equal clock frequencies.
