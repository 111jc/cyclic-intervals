# /// script
# requires-python = ">=3.10"
# dependencies = ["ortools==9.15.6755"]
# ///
"""Independent verification from cyclic windows and target sets.
Run: uv run independent_check.py path/to/cyclic-interval-research.zip output.json
Published results are compared only after an optimization has finished.
"""

import argparse
import csv
import io
import json
import platform
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from zipfile import ZipFile

import ortools
from ortools.sat.python import cp_model


def ring_masks(n, length):
    doubled = list(range(n)) * 2
    return [sum(1 << p for p in doubled[i:i + length]) for i in range(n)]


def optimize(n, prices, lengths, distance, empty, fixed_count=None):
    """Minimize cost from scratch. No theorem-based cuts or bounds are used."""
    states = [s for length in lengths for s in ring_masks(n, length)]
    if empty:
        states.append(0)
    tests = [(k, mask) for k in sorted(prices) for mask in ring_masks(n, k)]
    signatures = [sum(1 << i for i, (_, mask) in enumerate(tests) if mask & state)
                  for state in states]
    differences = {a ^ b for a, b in combinations(signatures, 2)}
    model = cp_model.CpModel()
    cap = distance if fixed_count is None else fixed_count
    counts = [model.new_int_var(0, cap, f'x{i}') for i in range(len(tests))]
    if fixed_count is not None:
        model.add(sum(counts) == fixed_count)
    # With nonnegative counts a row containing a retained row is redundant.
    retained = []
    for mask in sorted(differences, key=lambda x: (x.bit_count(), x)):
        if any(old & mask == old for old in retained):
            continue
        retained.append(mask)
        model.add(sum(v for i, v in enumerate(counts) if mask & (1 << i)) >= distance)
    model.minimize(sum(v * prices[k] for v, (k, _) in zip(counts, tests)))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1 if n <= 12 else 4
    solver.parameters.random_seed = 47
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError(f'Unexpected CP-SAT status {solver.status_name(status)}')
    witness = [solver.value(v) for v in counts]
    assert all(0 <= x <= cap for x in witness)
    assert fixed_count is None or sum(witness) == fixed_count
    # Include every original distinction, even those removed before the solve.
    for delta in differences:
        assert sum(x for j, x in enumerate(witness) if delta >> j & 1) >= distance
    by_width = Counter()
    for count, (width, _) in zip(witness, tests):
        by_width[width] += count
    cost = sum(prices[k] * x for k, x in by_width.items())
    assert cost == solver.objective_value == solver.best_objective_bound
    return cost, dict(by_width)


def check_example(example):
    # Start from the example as printed, including the one wraparound width-five arc.
    raw = [(i, 3) for i in range(15)] + [(i, 3) for i in (0, 1, 4, 5, 6, 10, 11)] + [(12, 5)]
    canonical = sorted(raw)
    listed = [(r['start'], r['width']) for r in example['probes'] for _ in range(r['copies'])]
    assert canonical == listed
    sites = [(list(range(15)) * 2)[start:start + width] for start, width in canonical]
    words = [''.join('1' if x in block else '0' for block in sites) for x in range(16)]
    assert words == example['words'] and words[-1] == '0' * 23
    spectrum = Counter(sum(i != j for i, j in zip(x, y)) for x, y in combinations(words, 2))
    receipts = set()
    deletion_cases = 0
    for state, word in enumerate(words):
        for index in range(-1, len(word)):
            flip = list(word)
            if index >= 0:
                flip[index] = '0' if flip[index] == '1' else '1'
            rx = ''.join(flip)
            assert rx not in receipts
            scores = [sum(a != b for a, b in zip(rx, v)) for v in words]
            assert [i for i, s in enumerate(scores) if s == min(scores)] == [state]
            receipts.add(rx)
        for p, q in combinations(range(len(word)), 2):
            candidates = [i for i, other in enumerate(words)
                          if all(a == b for j, (a, b) in enumerate(zip(word, other)) if j not in (p, q))]
            assert candidates == [state]
            deletion_cases += 1
    return {'pairs': sum(spectrum.values()), 'minimum_distance': min(spectrum),
            'distance_histogram': dict(sorted(spectrum.items())), 'flip_receipts': len(receipts),
            'two_erasure_decodings': deletion_cases}


def expected_grids():
    unit, priced = set(), set()
    for n in range(4, 9):
        for size in range(1, n):
            for widths in combinations(range(1, n), size):
                for d, empty in product((2, 3, 4, 5), (False, True)):
                    unit.add((n, widths, d, empty))
    for n in (4, 5, 6):
        for vector in product((0, 2, 3, 5), repeat=n - 1):
            p = tuple((k, v) for k, v in enumerate(vector, 1) if v)
            if not p:
                continue
            least = min(v for _, v in p)
            for empty in (False, True):
                if any(2 + int(empty) <= k < n - 1 and v == least for k, v in p):
                    for d in (3, 4):
                        priced.add((n, p, d, empty))
    return unit, priced


def check_archive(archive):
    def rows(z, name):
        return list(csv.DictReader(io.StringIO(z.read('results/' + name).decode('utf-8'))))

    with ZipFile(archive) as z:
        unit = rows(z, 'instances.csv')
        priced = rows(z, 'weighted.csv')
        example = check_example(json.loads(z.read('results/example15.json')))
    expected_unit, expected_priced = expected_grids()
    observed_unit, observed_priced = set(), set()
    tier_counts = Counter()
    for i, row in enumerate(unit, 1):
        n, d, empty = int(row['n']), int(row['d']), bool(int(row['empty_allowed']))
        widths = tuple(map(int, row['widths'].split()))
        lengths = tuple(map(int, row['block_lengths'].split()))
        cost, _ = optimize(n, dict.fromkeys(widths, 1), lengths, d, empty)
        assert cost == int(row['formula']) == int(row['ip_optimum']), row
        if lengths == (1,) and n <= 8:
            key = n, widths, d, empty
            assert key not in observed_unit
            observed_unit.add(key)
        if i % 500 == 0:
            print(f'Unit-price rows {i}/{len(unit)}', flush=True)
    assert expected_unit == observed_unit
    for i, row in enumerate(priced, 1):
        n, d, empty = int(row['n']), int(row['d']), bool(int(row['empty_allowed']))
        prices = {int(k): int(v) for k, v in (s.split('=') for s in row['width_prices'].split())}
        cost, _ = optimize(n, prices, (1,), d, empty)
        assert cost == int(row['formula_cost']) == int(row['ip_optimum_cost']), row
        if n <= 6:
            key = n, tuple(sorted(prices.items())), d, empty
            assert key not in observed_priced
            observed_priced.add(key)
        else:
            tier_counts[len(set(prices.values()))] += 1
        if i % 750 == 0:
            print(f'Priced rows {i}/{len(priced)}', flush=True)
    assert expected_priced == observed_priced
    return {'unit_rows': len(unit), 'priced_rows': len(priced),
            'complete_unit_grid': len(observed_unit), 'complete_price_grid': len(observed_priced),
            'additional_priced_rows_by_number_of_price_levels': dict(sorted(tier_counts.items())),
            'fifteen_site_code': example}


def further_checks():
    examples = []

    def one(n, prices, lengths, d, empty, target, fixed_count=None):
        cost, witness = optimize(n, prices, lengths, d, empty, fixed_count)
        assert cost == target, (n, prices, lengths, d, empty, cost, target)
        examples.append({'n': n, 'prices': prices, 'block_lengths': list(lengths), 'd': d,
                         'empty': empty, 'fixed_count': fixed_count, 'cost': cost,
                         'counts_by_width': witness})

    one(8, {2: 1}, (1,), 1, False, 5)
    one(4, {2: 1}, (1,), 3, False, 6)
    one(4, {2: 1}, (1,), 3, True, 7)
    one(6, {1: 1}, (1,), 3, False, 11)
    one(6, {1: 1}, (1,), 3, True, 18)
    for prices, target in (({2: 1}, 15), ({3: 1}, 15), ({2: 1, 3: 1}, 14)):
        one(9, prices, (1,), 3, True, target)
    one(15, {3: 10, 5: 24}, (1,), 3, True, 240)
    one(15, {3: 10, 5: 24}, (1,), 3, True, 244, fixed_count=23)
    one(15, {3: 10, 5: 20}, (1,), 3, True, 240, fixed_count=23)
    one(15, {3: 10, 5: 20}, (1,), 3, True, 240, fixed_count=24)
    for empty in (False, True):
        one(15, {3: 1, 5: 1}, (1, 2), 3, empty, 45)
        one(11, {3: 1, 7: 1, 10: 1}, (1, 3, 4), 3, empty, 33)
        for price, target in ((1999, 23999), (2000, 24000), (2001, 24000)):
            one(15, {3: 1000, 5: price}, (1,), 3, empty, target)
        for prices, target in (({6: 1}, 48), ({10: 1}, 50), ({6: 1, 10: 1}, 46)):
            one(30, prices, (1,), 3, empty, target)
        one(27, {9: 10, 3: 12, 2: 16}, (1,), 3, empty, 422)
    # Optimize physical block probes and their corresponding single-site system.
    paired = 0
    for n, b, prices in ((10, 2, {2: 7, 3: 9, 7: 11}), (13, 3, {1: 10, 4: 15, 7: 20})):
        for d, empty in product((3, 6), (False, True)):
            direct, _ = optimize(n, prices, (b,), d, empty)
            effective, _ = optimize(n, {k + b - 1: v for k, v in prices.items()}, (1,), d, empty)
            assert direct == effective
            paired += 1
    layer_checks = 0
    for n in range(4, 41):
        for k in range(1, n):
            probes = ring_masks(n, k)
            for t in range(1, n):
                diff = sum(bool(x & 1) != bool(x & (1 << t)) for x in probes)
                assert diff == 2 * min(k, n - k, t, n - t)
                layer_checks += 1
    return {'targeted_instances': examples, 'known_block_pairs': paired, 'layer_checks': layer_checks}


def main():
    if not __debug__:
        raise SystemExit('Use Python without -O to enable all assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    data = {'python': platform.python_version(), 'ortools': ortools.__version__,
            'published': check_archive(args.archive), 'additional': further_checks()}
    args.output.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('All independent checks passed.', flush=True)


if __name__ == '__main__':
    main()
