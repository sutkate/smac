import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


ALGORITHMS = {"qmix": ("QMIX", "#245caf"), "mappo": ("MAPPO", "#bf541c")}
METRICS = {"winrate": "test_battle_won_mean", "return": "test_return_mean"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_runs(batch):
    runs = {algorithm: {} for algorithm in ALGORITHMS}
    paths = [*batch.glob("*_seed*/sacred/*/metrics.json"), *batch.glob("sacred/*/metrics.json")]
    for path in sorted(paths):
        if read_json(path.with_name("run.json"))["status"] != "COMPLETED":
            continue
        config = read_json(path.with_name("config.json"))
        algorithm, seed = config["name"], config["seed"]
        if algorithm not in runs or config["env_args"]["map_name"] != "2m_vs_1z":
            continue
        if seed in runs[algorithm]:
            raise ValueError(f"Multiple completed runs for {algorithm}, seed {seed}")
        runs[algorithm][seed] = read_json(path)
    return runs


def metric_curve(metrics, key):
    metric = metrics[key]
    points = {}
    for step, value in zip(metric["steps"], metric["values"], strict=True):
        points[step] = value
    steps = sorted(points)
    return np.array(steps), np.array([points[step] for step in steps])


def plot_metric(runs, metric, output, batch_name):
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), sharey=True, layout="constrained")
    for ax, (algorithm, (label, color)) in zip(axes, ALGORITHMS.items()):
        curves = []
        for seed, metrics in sorted(runs[algorithm].items()):
            steps, values = metric_curve(metrics, METRICS[metric])
            if len(steps):
                ax.plot(steps, values, marker=".", linewidth=1, label=f"Seed {seed}")
                curves.append((steps, values))
        ax.set_title(f"{label} · {len(curves)} completed")
        if not curves:
            continue
        ax.legend()

        # Compare runs only over steps covered by every seed in this algorithm.
        start = max(steps[0] for steps, _ in curves)
        end = min(steps[-1] for steps, _ in curves)
        if start > end:
            continue
        steps = np.unique(np.concatenate([steps for steps, _ in curves]))
        steps = steps[(steps >= start) & (steps <= end)]
        values = np.array([np.interp(steps, x, y) for x, y in curves])
        mean = values.mean(axis=0)
        axes[2].plot(steps, mean, color=color, marker=".", label=f"{label} (n={len(curves)})")
        if len(curves) > 1:
            std = values.std(axis=0, ddof=1)
            lower, upper = mean - std, mean + std
            if metric == "winrate":
                lower, upper = np.clip(lower, 0, 1), np.clip(upper, 0, 1)
            axes[2].fill_between(steps, lower, upper, color=color, alpha=0.15)

    axes[2].set_title("Mean ± 1 standard deviation")
    if axes[2].lines:
        axes[2].legend()
    axes[0].set_ylabel("Evaluation win rate" if metric == "winrate" else "Mean evaluation return")
    if metric == "winrate":
        axes[0].set_ylim(-0.02, 1.02)
        axes[0].yaxis.set_major_formatter(PercentFormatter(1))
    for ax in axes:
        ax.set_xlabel("Environment steps")
        ax.grid(alpha=0.25)
    fig.suptitle(f"SMAC · 2m_vs_1z · {batch_name}")
    fig.savefig(output / f"{metric}.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Plot completed SMAC runs from one batch.")
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    runs = load_runs(args.batch)
    if not any(runs.values()):
        parser.exit(1, f"No completed runs in {args.batch}\n")
    output = args.batch / "plots"
    output.mkdir(exist_ok=True)
    for metric in METRICS:
        plot_metric(runs, metric, output, args.batch.name)


if __name__ == "__main__":
    main()
