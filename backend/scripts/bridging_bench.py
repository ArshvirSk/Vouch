"""Ground-truth benchmark for civic bridging clustering.

Run from ``backend``:

    venv/Scripts/python scripts/bridging_bench.py

Three planted groups of five jurors vote on 30 promises with 50-70% coverage.
The table reports mean adjusted Rand index over 10 seeds for each distance
threshold and minimum shared-ballot setting. The defaults in ``app/config.py``
come from this table.
"""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from bridging_benchmark import PROMISES, generate_dataset, score  # noqa: E402

THRESHOLDS = (0.55, 0.60, 0.65, 0.70, 0.75, 0.80)
MIN_SHARED = (2, 3, 4, 5)
SEEDS = range(10)
NOISES = (0.10, 0.20)


def main() -> None:
    print(
        f"Planted groups: K=3 x 5 jurors, N={PROMISES} promises, "
        f"coverage 50-70%, mean ARI over {len(SEEDS)} seeds"
    )
    for noise in NOISES:
        datasets = [
            generate_dataset(noise=noise, seed=seed) for seed in SEEDS
        ]
        print(f"\nNoise p={noise:.2f}")
        print("| threshold | " + " | ".join(f"min_shared={m}" for m in MIN_SHARED) + " |")
        print("|---|" + "---|" * len(MIN_SHARED))
        best = (-1.0, None, None)
        for threshold in THRESHOLDS:
            cells: list[str] = []
            for min_shared in MIN_SHARED:
                value = sum(
                    score(dataset, threshold=threshold, min_shared=min_shared)
                    for dataset in datasets
                ) / len(datasets)
                cells.append(f"{value:.3f}")
                if noise == 0.10 and value > best[0]:
                    best = (value, threshold, min_shared)
            print(f"| {threshold:.2f} | " + " | ".join(cells) + " |")
        if noise == 0.10:
            print(
                f"\nBest at p=0.10: threshold={best[1]:.2f}, "
                f"min_shared={best[2]}, mean ARI={best[0]:.3f}"
            )


if __name__ == "__main__":
    main()
