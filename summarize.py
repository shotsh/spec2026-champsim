#!/usr/bin/env python3
"""Report weighted IPC, CPI and branch MPKI, or compare two configurations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import math
from pathlib import Path
import re
import sys

from weighted import ManifestError, _change, _positive_geomean, _side_ratio, simpoint_weighted_input_tables


FIELDS = ['benchmark', 'input_number', 'workload_id', 'simpoint_index', 'weight', 'trace_path']


def identity(row):
    return row['benchmark'], row['input_number'], row['simpoint_index']


def read_index(path):
    with path.open(newline='') as source:
        reader = csv.DictReader(source, delimiter='\t')
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError('{}: missing trace index columns'.format(path))
        rows = list(reader)
    seen, weights = set(), {}
    for row in rows:
        key = identity(row)
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', key[0]):
            raise ValueError('Invalid benchmark: {}'.format(key[0]))
        if not key[1].isdigit() or not key[2].isdigit() or key in seen:
            raise ValueError('Invalid or duplicate identity: {}'.format(key))
        seen.add(key)
        weight = float(row['weight'])
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError('Invalid weight for {}'.format(key))
        weights.setdefault(key[:2], []).append(weight)
        trace = Path(row['trace_path'])
        if trace.is_absolute() or '..' in trace.parts:
            raise ValueError('Trace path must be relative to the package: {}'.format(trace))
    if not rows:
        raise ValueError('No traces selected')
    for key, values in weights.items():
        if abs(math.fsum(values) - 1) > .001:
            raise ValueError('Weights do not sum to one for {}'.format(key))
    return rows

CYCLES = re.compile('cycles: (?P<sim_cycles>[0-9]+)')
INSTRUCTIONS = re.compile('instructions: (?P<sim_instructions>[0-9]+)')


def header_number(text, label, path):
    values = re.findall(r'^' + re.escape(label) + r': ([0-9]+)[ \t]*$', text, re.MULTILINE)
    if len(values) != 1:
        raise ValueError('Missing or duplicate {}: {}'.format(label, path))
    return int(values[0])


def package_of(trace, benchmarks):
    """The trace package directory of a <benchmark>/input-NN/<file> trace path, or None for other layouts."""
    parts = Path(trace).parts
    if len(parts) >= 4 and parts[-3] in benchmarks and parts[-2].startswith('input-'):
        return str(Path(trace).parents[2])
    return None


def read_branch_mpki(text):
    """Read the printed CPU 0 branch MPKI from the ROI, or return None."""
    sections = re.split(r'^Region of Interest Statistics[ \t]*$', text, flags=re.MULTILINE)
    if len(sections) != 2:
        return None
    roi = re.split(r'^=== .+ ===[ \t]*$', sections[1], maxsplit=1, flags=re.MULTILINE)[0]
    lines = re.findall(r'^CPU 0 Branch Prediction Accuracy:[^\n]*$', roi, re.MULTILINE)
    if len(lines) != 1:
        return None
    match = re.search(r'\bMPKI:[ \t]+(\S+)', lines[0])
    if match is None:
        return None
    try:
        value = float(match.group(1))
    except ValueError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def read_log(path, aliases, benchmarks):
    text = path.read_text()
    traces = re.findall(r'^CPU 0 runs (.+)$', text, re.MULTILINE)
    selected = [aliases.get(str(Path(*Path(trace).parts[-3:]))) or aliases.get(Path(trace).name)
                for trace in traces]
    selected = [key for key in selected if key is not None]
    if not selected:
        packages = {package_of(trace, benchmarks) for trace in traces} - {None}
        return (None, packages) if packages else None
    if len(traces) != 1:
        raise ValueError('Expected one CPU0 trace header: {}'.format(path))
    warmup = header_number(text, 'Warmup Instructions', path)
    requested = header_number(text, 'Simulation Instructions', path)
    cpus = header_number(text, 'Number of CPUs', path)
    completed = re.findall(r'^Simulation complete CPU (\d+) (.*)$', text, re.MULTILINE)
    if cpus != 1 or len(completed) != 1 or completed[0][0] != '0':
        raise ValueError('Expected one CPU0 completion: {}'.format(path))
    if 'ChampSim completed all CPUs' not in text or 'DEADLOCK!' in text:
        raise ValueError('Incomplete or failed simulation: {}'.format(path))
    cycles, instructions = CYCLES.search(completed[0][1]), INSTRUCTIONS.search(completed[0][1])
    if cycles is None or instructions is None:
        raise ValueError('Missing completion counters: {}'.format(path))
    cycles, instructions = int(cycles.group('sim_cycles')), int(instructions.group('sim_instructions'))
    if requested <= 0 or instructions < requested or cycles <= 0:
        raise ValueError('Incomplete measurement: {}'.format(path))
    return selected[0], (warmup, requested), cycles, package_of(traces[0], benchmarks), read_branch_mpki(text)


def read_results(directories, rows, benchmarks):
    """Selected logs per directory, and the trace packages named by logs that match no selected identity."""
    aliases = {}
    for row in rows:
        flat = '{}_i{}_{}B.champsimtrace.xz'.format(
            row['benchmark'].replace('.', '_'), row['input_number'], row['simpoint_index'])
        for name in (str(Path(row['trace_path'])), flat):
            if name in aliases and aliases[name] != identity(row):
                raise ValueError('Ambiguous trace identity: {}'.format(name))
            aliases[name] = identity(row)
    paths = []
    for side, directory in enumerate(directories):
        if not directory.is_dir():
            raise ValueError('Not a log directory: {}'.format(directory))
        paths.extend((side, path) for path in directory.rglob('*') if path.is_file())
    with ThreadPoolExecutor(max_workers=max(1, min(8, len(paths)))) as pool:
        records = list(pool.map(lambda item: read_log(item[1], aliases, benchmarks), paths))
    sides = [{} for _ in directories]
    other_packages = set()
    for (side, path), record in zip(paths, records):
        if record is None:
            continue
        if record[0] is None:
            other_packages |= record[1]
            continue
        key, window, cycles, package, mpki = record
        if key in sides[side]:
            raise ValueError('Duplicate log for {}: {}'.format(key, path))
        if mpki is None:
            print('Warning: missing or invalid CPU 0 ROI branch MPKI in {}'.format(path), file=sys.stderr)
        sides[side][key] = (window, cycles, package, mpki)
    return sides, other_packages


def reported_rows(rows, sides, directories, other_packages):
    """Index rows of the benchmarks that have at least one log in any directory."""
    found = {key[0] for results in sides for key in results}
    if not found:
        hint = (' The logs ran traces from {}. Use the index of the package the runs used.'.format(
            ', '.join(sorted(other_packages))) if other_packages else '')
        raise ValueError('No logs for any indexed trace in {}.{}'.format(', '.join(map(str, directories)), hint))
    return [row for row in rows if row['benchmark'] in found]


def paired_cycles(directories, sides, rows):
    for directory, results in zip(directories, sides):
        missing = [identity(row) for row in rows if identity(row) not in results]
        if missing:
            raise ValueError('Missing logs in {} for {}. Check CPU 0 runs trace paths and that --weights is the index '
                             'of the trace package the runs used.'.format(directory, missing))
    windows = {results[identity(row)][0] for results in sides for row in rows}
    if len(windows) != 1:
        raise ValueError('The measurement windows differ across selected logs')
    instructions = next(iter(windows))[1]
    # One directory is paired with itself so the copied weighting closure is reused unchanged.
    values = {identity(row): (sides[0][identity(row)][1], sides[-1][identity(row)][1]) for row in rows}
    return values, instructions


def add_rates(row, instructions):
    row.update(baseline_cpi=row['weighted_baseline'] / instructions,
               variant_cpi=row['weighted_variant'] / instructions,
               baseline_ipc=instructions / row['weighted_baseline'],
               variant_ipc=instructions / row['weighted_variant'])


def suite_row(benchmarks, n_indexed, instructions):
    baseline = _positive_geomean([row['weighted_baseline'] for row in benchmarks])
    variant = _positive_geomean([row['weighted_variant'] for row in benchmarks])
    ratio = _side_ratio(baseline, variant, 'baseline')
    row = {'n_benchmarks': len(benchmarks), 'n_benchmarks_in_weights': n_indexed,
           'weighted_baseline': baseline, 'weighted_variant': variant, 'weighted_ratio': ratio,
           'weighted_change_pct': _change(ratio), 'cycle_ratio': _side_ratio(baseline, variant, 'variant')}
    add_rates(row, instructions)
    return row


def complete_mean(values):
    """Equal-weight mean, undefined if any required value is unavailable."""
    if not values or any(value is None for value in values):
        return None
    return math.fsum(values) / len(values)


def add_branch_stats(inputs, benchmarks, suite, sides, rows):
    """Weight SimPoint MPKI within inputs, then average inputs and benchmarks."""
    groups = {}
    for row in rows:
        groups.setdefault(identity(row)[:2], []).append((identity(row), float(row['weight'])))
    for prefix, results in (('baseline', sides[0]), ('variant', sides[-1])):
        column = prefix + '_branch_mpki'
        by_benchmark = {}
        for row in inputs:
            group = groups[(row['benchmark'], row['input'])]
            pairs = [(weight, results[key][3]) for key, weight in group]
            value = None
            if all(mpki is not None for _, mpki in pairs):
                value = math.fsum(weight * mpki for weight, mpki in pairs) / math.fsum(weight for weight, _ in pairs)
            row[column] = value
            by_benchmark.setdefault(row['benchmark'], []).append(value)
        for row in benchmarks:
            row[column] = complete_mean(by_benchmark[row['benchmark']])
        suite[column] = complete_mean([row[column] for row in benchmarks])
    for row in inputs + benchmarks + [suite]:
        baseline, variant = row['baseline_branch_mpki'], row['variant_branch_mpki']
        row['branch_mpki_reduction_pct'] = (100 * (1 - variant / baseline)
                                            if baseline is not None and baseline > 0 and variant is not None else None)


def one_side(row, keys):
    """Keep the baseline side of a self-paired row under one-configuration column names."""
    single = {key: row[key] for key in keys}
    single.update(weighted_cycles=row['weighted_baseline'], cpi=row['baseline_cpi'], ipc=row['baseline_ipc'],
                  branch_mpki=row['baseline_branch_mpki'])
    return single


def write_csv(directory, name, rows):
    rows = [{'speedup' if key == 'weighted_ratio' else key: value for key, value in row.items()} for row in rows]
    with (directory / name).open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def unreadable_packages(packages, rows, weights):
    """Fail if a trace package the logs ran does not hold the selected weight rows. Return the unreadable ones."""
    expected = {identity(row): (row['weight'], row['trace_path']) for row in rows}
    unreadable = []
    for package in sorted(packages):
        index = Path(package) / 'trace-index.tsv'
        try:
            with index.open(newline='') as source:
                found = {identity(row): (row['weight'], row['trace_path'])
                         for row in csv.DictReader(source, delimiter='\t')}
        except (OSError, KeyError):
            unreadable.append(package)
            continue
        if any(found.get(key) != value for key, value in expected.items()):
            raise ValueError('Logs ran traces from {}, whose trace-index.tsv does not match {}. '
                             'Use the index of the package the runs used.'.format(package, weights))
    return unreadable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path, metavar='LOG_DIR',
                        help='log directory, then optionally a second configuration to compare with it')
    parser.add_argument('--weights', required=True, type=Path, help='supplied trace-index.tsv')
    parser.add_argument('--benchmark', help='one benchmark, default: every benchmark that has logs')
    parser.add_argument('--out', type=Path, help='report directory, default: summary/<benchmark> or summary/all')
    args = parser.parse_args()
    if len(args.logs) > 2:
        parser.error('give one or two log directories')
    index = read_index(args.weights)
    indexed = sorted({row['benchmark'] for row in index})
    if args.benchmark:
        rows = [row for row in index if row['benchmark'] == args.benchmark]
        if not rows:
            raise ValueError('No traces for benchmark: {}'.format(args.benchmark))
        sides, other_packages = read_results(args.logs, rows, set(indexed))
    else:
        sides, other_packages = read_results(args.logs, index, set(indexed))
        rows = reported_rows(index, sides, args.logs, other_packages)
    packages = other_packages | ({record[2] for results in sides for record in results.values()} - {None})
    unreadable = unreadable_packages(packages, rows, args.weights)
    values, instructions = paired_cycles(args.logs, sides, rows)
    slices = {identity(row): (row['benchmark'], row['input_number'], float(row['weight'])) for row in rows}
    benchmarks, inputs = simpoint_weighted_input_tables(values, slices, 'baseline')
    for row in inputs:
        add_rates(row, instructions)
    for row in inputs + benchmarks:
        row['cycle_ratio'] = _side_ratio(row['weighted_baseline'], row['weighted_variant'], 'variant')
    for row in benchmarks:
        add_rates(row, instructions)
    suite = suite_row(benchmarks, len(indexed), instructions)
    add_branch_stats(inputs, benchmarks, suite, sides, rows)
    compare = len(args.logs) == 2
    if not compare:
        inputs = [one_side(row, ['benchmark', 'input', 'n_slices_used', 'n_slices_in_weights', 'weight_coverage'])
                  for row in inputs]
        benchmarks = [one_side(row, ['benchmark', 'n_slices_used', 'n_slices_in_weights', 'weight_coverage',
                                     'n_inputs_used', 'n_inputs_in_weights']) for row in benchmarks]
        suite = one_side(suite, ['n_benchmarks', 'n_benchmarks_in_weights'])
    output = args.out if args.out is not None else Path('summary') / (args.benchmark or 'all')
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output, 'inputs.csv', inputs)
    write_csv(output, 'benchmarks.csv', benchmarks)
    write_csv(output, 'suite.csv', [suite])

    for package in sorted(packages):
        print('Trace package: {}'.format(package))
    for package in unreadable:
        print('Warning: cannot read {}/trace-index.tsv, so the logs were not checked against {}'.format(
            package, args.weights), file=sys.stderr)
    for row in benchmarks:
        if compare:
            print('{}: {:.12g}x speedup'.format(row['benchmark'], row['weighted_ratio']))
        else:
            print('{}: IPC {:.6g}'.format(row['benchmark'], row['ipc']))
    if not args.benchmark:
        evaluated = [row['benchmark'] for row in benchmarks]
        print('Benchmarks in index: {}'.format(len(indexed)))
        print('Benchmarks evaluated: {}'.format(len(evaluated)))
        print('Benchmarks not evaluated: {}'.format(len(indexed) - len(evaluated)))
        print('Evaluated benchmarks:')
        print(''.join('  {}\n'.format(name) for name in evaluated), end='')
        print('Not evaluated benchmarks:')
        print(''.join('  {}\n'.format(name) for name in indexed if name not in evaluated), end='')
        if compare:
            print('Geomean speedup ({} benchmarks): {:.12g}x'.format(suite['n_benchmarks'], suite['weighted_ratio']))
        else:
            print('Geomean IPC ({} benchmarks): {:.6g}'.format(suite['n_benchmarks'], suite['ipc']))
    print('Wrote {}'.format(output))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, ManifestError) as error:
        sys.exit(str(error))
