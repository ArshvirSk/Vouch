"""Ground-truth benchmark for civic bridging clustering.

Run from ``backend``:

    venv/Scripts/python scripts/bridging_bench.py

The benchmark prints a full mean/min ARI table for every world and coverage
level, plus unknown (swing-in-cluster) and unclustered (singleton) rates. The
defaults in ``app/config.py`` come from the worst-case summary at the end.
"""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from bridging_benchmark import (  # noqa: E402
    PROMISES,
    generate_dataset,
    metrics,
)

THRESHOLDS = (0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75)
MIN_SHARED = (2, 3, 4, 5, 6)
COVERAGES = (0.10, 0.25, 0.50, 0.70)
SEEDS = range(20)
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
                    results = [
                        metrics(
                            dataset,
                            threshold=threshold,
                            min_shared=min_shared,
                        )
                        for dataset in datasets
                    ]
                    aris = [result[0] for result in results]
                    mean_ari = sum(aris) / len(aris)
                    means[min_shared] = mean_ari
                    setting_scores[(threshold, min_shared)].append(mean_ari)
                    if coverage != 0.10:
                        nonlow_scores[(threshold, min_shared)].append(mean_ari)
                    unknown = sum(result[1] for result in results) / len(results)
                    singles = sum(result[2] for result in results) / len(results)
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

    print("\n## Worst-case summary")
    print(
        "| threshold | ms | worst all | worst >=25% | mean all |"
    )
    print("|---|---|---|---|---|")
    ranked = []
    for key, values in setting_scores.items():
        worst = min(values)
        worst_nonlow = min(nonlow_scores[key])
        mean = sum(values) / len(values)
        ranked.append((worst_nonlow, worst, mean, key))
        print(
            f"| {key[0]:.2f} | {key[1]} | {worst:.3f} | "
            f"{worst_nonlow:.3f} | {mean:.3f} |"
        )
    ranked.sort(reverse=True)
    best = ranked[0]
    print(
        f"\nBest by worst-case at coverage >=25%: threshold={best[3][0]:.2f}, "
        f"min_shared={best[3][1]}, worst={best[0]:.3f}, "
        f"absolute worst={best[1]:.3f}"
    )
    print(
        "The 10% coverage world is a cold-start floor: with N=30 each juror "
        "casts at most 3 ballots, so min_shared 4-6 are identical by "
        "arithmetic and cannot be tuned on that column."
    )


if __name__ == "__main__":
    main()
