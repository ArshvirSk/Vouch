"""Ground-truth benchmark for civic bridging clustering.

Run from ``backend``:

    venv/Scripts/python scripts/bridging_bench.py

The benchmark prints a full mean/min ARI table for every world and coverage
level, plus unknown (swing-in-cluster) and unclustered (singleton) rates.

Selection rule: the best setting is the one with the highest mean ARI on the
50% coverage row, averaged over every world except ``noise30``. ``noise30`` is
a held-out stress world and is reported on its own. The margin over the
runner-up is compared with the seed-to-seed standard deviation of the paired
difference, so a win inside seed noise is called out instead of hidden.
"""

from __future__ import annotations

from pathlib import Path
from statistics import mean, pstdev, stdev
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from bridging_benchmark import (  # noqa: E402
    PROMISES,
    generate_dataset,
    genuine_support,
    metrics,
    swing_only_support,
)

THRESHOLDS = (0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75)
MIN_SHARED = (2, 3, 4, 5, 6)
COVERAGES = (0.10, 0.25, 0.50, 0.70)
SEEDS = range(40)
SELECTION_COVERAGE = 0.50
SWING_COVERAGES = (0.25, 0.50, 0.70)
COHESION_FLOORS = (0.60, 0.65, 0.70, 0.75, 0.80, 0.85)
HELD_OUT_WORLD = "noise30"
SCORED_WORLDS = ("baseline", "k2", "k4", "size3", "swing20", "mixed")
WORLDS = (
    ("baseline", {}),
    ("noise30", {"noise": 0.30}),
    ("k2", {"groups": 2}),
    ("k4", {"groups": 4}),
    ("size3", {"group_size": 3}),
    ("swing20", {"swing_ratio": 0.20}),
    ("mixed", {"mixed_topic": True}),
)


def _datasets(coverage: float, world_kwargs: dict) -> list:
    return [
        generate_dataset(
            noise=world_kwargs.get("noise", 0.10),
            seed=seed,
            coverage=coverage,
            **{k: v for k, v in world_kwargs.items() if k != "noise"},
        )
        for seed in SEEDS
    ]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _selection_rows(per_seed: dict[tuple[str, tuple[float, int]], list[float]]):
    """Rank settings by mean ARI over scored worlds at 50% coverage."""
    rows = []
    for threshold in THRESHOLDS:
        for min_shared in MIN_SHARED:
            key = (threshold, min_shared)
            seed_means = [
                _mean([per_seed[(world, key)][index] for world in SCORED_WORLDS])
                for index in range(len(SEEDS))
            ]
            rows.append(
                {
                    "key": key,
                    "seed_means": seed_means,
                    "mean": _mean(seed_means),
                    "seed_std": pstdev(seed_means),
                    "noise30": _mean(per_seed[(HELD_OUT_WORLD, key)]),
                }
            )
    rows.sort(key=lambda row: row["mean"], reverse=True)
    return rows


def _print_selection(rows: list[dict]) -> None:
    print(
        f"\n## Selection at coverage={SELECTION_COVERAGE:.0%}, "
        f"mean ARI over {', '.join(SCORED_WORLDS)}"
    )
    print(
        f"{HELD_OUT_WORLD} is held out and listed separately. "
        f"seeds={len(SEEDS)}"
    )
    print("| rank | threshold | ms | mean ARI | seed std | noise30 mean |")
    print("|---|---|---|---|---|---|")
    for rank, row in enumerate(rows, start=1):
        threshold, min_shared = row["key"]
        print(
            f"| {rank} | {threshold:.2f} | {min_shared} | "
            f"{row['mean']:.3f} | {row['seed_std']:.3f} | "
            f"{row['noise30']:.3f} |"
        )

    best, runner_up = rows[0], rows[1]
    diffs = [
        first - second
        for first, second in zip(best["seed_means"], runner_up["seed_means"])
    ]
    margin = best["mean"] - runner_up["mean"]
    diff_std = stdev(diffs)
    best_key, runner_key = best["key"], runner_up["key"]
    print(
        f"\nSelected: threshold={best_key[0]:.2f}, min_shared={best_key[1]} "
        f"(mean ARI {best['mean']:.3f} over {len(SCORED_WORLDS)} worlds "
        f"at {SELECTION_COVERAGE:.0%} coverage)"
    )
    print(
        f"Runner-up: threshold={runner_key[0]:.2f}, min_shared={runner_key[1]} "
        f"(mean ARI {runner_up['mean']:.3f})"
    )
    print(
        f"Margin: {margin:.3f} (paired seed std {diff_std:.3f}, "
        f"margin/std {margin / diff_std if diff_std else float('inf'):.2f})"
    )
    verdict = (
        "INSIDE seed variance - the two settings are statistically tied"
        if margin < diff_std
        else "outside seed variance"
    )
    print(f"Verdict: margin is {verdict}.")

    tie_band: list[str] = []
    for row in rows[1:]:
        paired = [
            lead - other
            for lead, other in zip(best["seed_means"], row["seed_means"])
        ]
        if best["mean"] - row["mean"] < stdev(paired):
            tie_band.append(
                f"{row['key'][0]:.2f}/{row['key'][1]}={row['mean']:.3f}"
            )
    print(
        "Tie band (margin inside the paired seed std vs the leader): "
        + ", ".join(tie_band)
    )
    print(
        "Read the 25% coverage rows before raising min_shared: with at most "
        "8 ballots per juror, min_shared 4-6 leave most jurors unclustered "
        "and the mean ARI collapses. The 50% row alone cannot see that."
    )
    print(
        f"{HELD_OUT_WORLD} at {SELECTION_COVERAGE:.0%}: "
        f"selected {best['noise30']:.3f}, runner-up {runner_up['noise30']:.3f}."
    )


def _print_swing_support(threshold: float, min_shared: int) -> None:
    """Swing-only clusters that back the majority, before vs after gating."""
    print(
        f"\n## Swing-only support before vs after cohesion gating "
        f"(threshold={threshold:.2f}, min_shared={min_shared})"
    )
    print(
        "before = swing-only cluster (>=2 members) backs the majority; "
        "after = also needs >=3 members and mean cohesion >= floor. "
        "World=swing20, seeds=40. Share of datasets with such support."
    )
    datasets = {
        coverage: [
            generate_dataset(noise=0.10, seed=seed, coverage=coverage, swing_ratio=0.20)
            for seed in SEEDS
        ]
        for coverage in SWING_COVERAGES
    }
    print(
        "| floor | "
        + " | ".join(f"cov {coverage:.0%}" for coverage in SWING_COVERAGES)
        + " | swing-only clusters |"
    )
    print("|---|" + "---|" * (len(SWING_COVERAGES) + 1))
    for floor in COHESION_FLOORS:
        cells: list[str] = []
        total_clusters = 0
        for coverage in SWING_COVERAGES:
            before = after = 0
            for dataset in datasets[coverage]:
                was, now, clusters = swing_only_support(
                    dataset,
                    threshold=threshold,
                    min_shared=min_shared,
                    floor=floor,
                )
                before += was
                after += now
                total_clusters += clusters
            count = len(datasets[coverage])
            cells.append(f"{before / count:.2f} -> {after / count:.2f}")
        print(f"| {floor:.2f} | " + " | ".join(cells) + f" | {total_clusters} |")

    print(
        "\nPure-group support retained at 50% coverage "
        "(share of datasets with a pure cluster backing the majority):"
    )
    retained_worlds = (
        ("baseline", {}),
        ("noise30", {"noise": 0.30}),
        ("k2", {"groups": 2}),
        ("k4", {"groups": 4}),
        ("size3", {"group_size": 3}),
        ("mixed", {"mixed_topic": True}),
    )
    world_datasets = {
        name: [
            generate_dataset(
                seed=seed, coverage=0.50, **{"noise": 0.10, **kwargs}
            )
            for seed in SEEDS
        ]
        for name, kwargs in retained_worlds
    }
    print(
        "| floor | "
        + " | ".join(name for name, _kwargs in retained_worlds)
        + " |"
    )
    print("|---|" + "---|" * len(retained_worlds))
    for floor in COHESION_FLOORS:
        cells = []
        for name, _kwargs in retained_worlds:
            before = after = 0
            for dataset in world_datasets[name]:
                kept_before, kept_after = genuine_support(
                    dataset,
                    threshold=threshold,
                    min_shared=min_shared,
                    floor=floor,
                )
                before += kept_before > 0
                after += kept_after > 0
            count = len(world_datasets[name])
            cells.append(f"{before / count:.2f} -> {after / count:.2f}")
        print(f"| {floor:.2f} | " + " | ".join(cells) + " |")


def main() -> None:
    cache = {
        (name, coverage): _datasets(coverage, kwargs)
        for name, kwargs in WORLDS
        for coverage in COVERAGES
    }
    setting_scores: dict[tuple[float, int], list[float]] = {
        (threshold, min_shared): []
        for threshold in THRESHOLDS
        for min_shared in MIN_SHARED
    }
    nonlow_scores: dict[tuple[float, int], list[float]] = {
        key: [] for key in setting_scores
    }
    per_seed: dict[tuple[str, tuple[float, int]], list[float]] = {}

    print(
        f"Planted promises N={PROMISES}; seeds={len(SEEDS)}; "
        "cell = mean/min ARI, u=share of swing jurors in a multi-juror "
        "cluster, s=share of all jurors left unclustered"
    )
    for name, kwargs in WORLDS:
        print(f"\n## World: {name} {kwargs}")
        for coverage in COVERAGES:
            datasets = cache[(name, coverage)]
            print(
                f"\n### coverage={coverage:.0%} "
                f"(max ballots/juror={round(PROMISES * coverage)})"
            )
            print("| threshold | " + " | ".join(f"ms={m}" for m in MIN_SHARED) + " |")
            print("|---|" + "---|" * len(MIN_SHARED))
            means: dict[int, float] = {}
            for threshold in THRESHOLDS:
                cells: list[str] = []
                for min_shared in MIN_SHARED:
                    key = (threshold, min_shared)
                    results = [
                        metrics(
                            dataset,
                            threshold=threshold,
                            min_shared=min_shared,
                        )
                        for dataset in datasets
                    ]
                    aris = [result[0] for result in results]
                    mean_ari = _mean(aris)
                    means[min_shared] = mean_ari
                    setting_scores[key].append(mean_ari)
                    if coverage != 0.10:
                        nonlow_scores[key].append(mean_ari)
                    if coverage == SELECTION_COVERAGE:
                        per_seed[(name, key)] = aris
                    unknown = _mean([result[1] for result in results])
                    singles = _mean([result[2] for result in results])
                    cells.append(
                        f"{mean_ari:.2f}/{min(aris):.2f} "
                        f"u{unknown:.2f} s{singles:.2f}"
                    )
                print(f"| {threshold:.2f} | " + " | ".join(cells) + " |")
            identical = [
                m
                for m in MIN_SHARED[1:]
                if abs((means[m] - means[m - 1])) < 1e-9
            ]
            if identical:
                max_ballots = round(PROMISES * coverage)
                print(
                    "identical neighbour columns: "
                    + ", ".join(f"ms={m}" for m in identical)
                    + f". At coverage={coverage:.0%} a juror casts at most "
                    f"{max_ballots} ballots, so any min_shared above that "
                    "cannot change the unknown set."
                )

    select = _selection_rows(per_seed)
    _print_selection(select)
    _print_swing_support(*select[0]["key"])

    print("\n## Worst-case summary (secondary check)")
    print("| threshold | ms | worst all | worst >=25% | mean all |")
    print("|---|---|---|---|---|")
    ranked = []
    for key, values in setting_scores.items():
        worst = min(values)
        worst_nonlow = min(nonlow_scores[key])
        ranked.append((worst_nonlow, worst, _mean(values), key))
        print(
            f"| {key[0]:.2f} | {key[1]} | {worst:.3f} | "
            f"{worst_nonlow:.3f} | {_mean(values):.3f} |"
        )
    ranked.sort(reverse=True)
    print(
        f"\nWorst-case at coverage >=25% picks threshold={ranked[0][3][0]:.2f}, "
        f"min_shared={ranked[0][3][1]} (worst={ranked[0][0]:.3f}); "
        "the selection rule above takes priority."
    )
    print(
        "The 10% coverage world is a cold-start floor: with N=30 each juror "
        "casts at most 3 ballots, so min_shared 4-6 are identical by "
        "arithmetic and cannot be tuned on that column."
    )


if __name__ == "__main__":
    main()
