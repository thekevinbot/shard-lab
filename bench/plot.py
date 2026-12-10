# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib"]
# ///
"""Plots results/<label>-runs.csv (from driver.py) to results/<label>-runs.png.

    uv run bench/plot.py results/<label>-runs.csv

Critical path = the slowest job's execution time (started to completed): the run's time if every shard got a
runner at once. Runner minutes = the sum of job execution times. Neither counts queue time, which competing CI moves.
Train runs per hour = floor(CONCURRENT_JOBS / jobs per run) * 60 / median critical-path minutes.
"""

import csv
import statistics
import sys
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# GitHub Free, standard hosted runners: 20 concurrent jobs.
# https://docs.github.com/en/actions/reference/limits#job-concurrency-limits-for-github-hosted-runners
CONCURRENT_JOBS = 20
INK, MUTED = "#191919", "#666666"
WORKER_COLORS = {2: "#257de0", 3: "#f47230", 4: "#00b894", 1: "#6a4ce2", 5: "#f2a600", 6: "#ee7fac"}


def main(path):
    rows = list(csv.DictReader(open(path)))
    valid = [r for r in rows if r["valid"] == "1"]
    by = defaultdict(list)
    for r in valid:
        by[(int(r["shards"]), int(r["workers"]))].append(r)
    keys = sorted(by)
    workers = sorted({w for _, w in keys})

    fig, axes = plt.subplots(4, 1, figsize=(10, 17), constrained_layout=True)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)

    ax = axes[0]
    for w in workers:
        ns = [n for n, ww in keys if ww == w]
        walls = [[int(r["critical_path_s"]) / 60 for r in by[(n, w)]] for n in ns]
        color = WORKER_COLORS.get(w, MUTED)
        ax.plot(ns, [statistics.median(x) for x in walls], "-o", color=color, lw=2, ms=6, label=f"{w} workers, median")
        ax.plot(ns, [statistics.mean(x) for x in walls], "--", color=color, lw=1.5, label=f"{w} workers, mean")
        for n, x in zip(ns, walls):
            ax.scatter([n] * len(x), x, s=10, color=color, alpha=0.35, linewidths=0)
    ax.set_title("Critical path: slowest job, started to completed", color=INK, loc="left")
    ax.set_xlabel("shards (N)")
    ax.set_ylabel("minutes")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False)

    ax = axes[1]
    for w in workers:
        ns = [n for n, ww in keys if ww == w]
        mins = [[float(r["runner_min"]) for r in by[(n, w)]] for n in ns]
        color = WORKER_COLORS.get(w, MUTED)
        ax.plot(ns, [statistics.median(x) for x in mins], "-o", color=color, lw=2, ms=6, label=f"{w} workers, median")
        for n, x in zip(ns, mins):
            ax.scatter([n] * len(x), x, s=10, color=color, alpha=0.35, linewidths=0)
    ax.set_title("Runner minutes per run (sum of job execution times)", color=INK, loc="left")
    ax.set_xlabel("shards (N)")
    ax.set_ylabel("minutes")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False)

    ax = axes[2]
    all_by = defaultdict(list)
    for r in rows:
        if r["valid"] == "1":
            all_by[(int(r["shards"]), int(r["workers"]))].append(r["conclusion"] == "success")
    labels = [f"{n}x{w}" for n, w in keys]
    rates = [100 * sum(all_by[k]) / len(all_by[k]) for k in keys]
    bars = ax.bar(labels, rates, color=[WORKER_COLORS.get(w, MUTED) for _, w in keys], width=0.7)
    for b, k in zip(bars, keys):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, f"{sum(all_by[k])}/{len(all_by[k])}",
                ha="center", fontsize=7, color=MUTED)
    ax.set_title("Pass rate per strategy (shards x workers)", color=INK, loc="left")
    ax.set_ylabel("% of runs passing")
    ax.set_ylim(0, 110)
    ax.tick_params(axis="x", labelrotation=90, labelsize=8)

    ax = axes[3]
    for w in workers:
        ns = [n for n, ww in keys if ww == w]
        tph = []
        for n in ns:
            jobs = statistics.median(int(r["jobs"]) for r in by[(n, w)])
            wall = statistics.median(int(r["critical_path_s"]) for r in by[(n, w)]) / 60
            tph.append((CONCURRENT_JOBS // jobs) * 60 / wall)
        ax.plot(ns, tph, "-o", color=WORKER_COLORS.get(w, MUTED), lw=2, ms=6, label=f"{w} workers")
    ax.set_title(f"Train runs per hour the account can sustain ({CONCURRENT_JOBS} concurrent jobs)", color=INK, loc="left")
    ax.set_xlabel("shards (N)")
    ax.set_ylabel("runs per hour")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False)

    out = path.rsplit(".", 1)[0] + ".png"
    fig.savefig(out, dpi=130)
    print(out)
    print("\nshards workers runs pass median_critical_min mean_critical_min median_runner_min clean_runs median_clean_wall_min")
    for k in keys:
        rs = by[k]
        print(k[0], k[1], len(rs), sum(r["conclusion"] == "success" for r in rs),
              round(statistics.median(int(r["critical_path_s"]) for r in rs) / 60, 1),
              round(statistics.mean(int(r["critical_path_s"]) for r in rs) / 60, 1),
              round(statistics.median(float(r["runner_min"]) for r in rs), 1),
              sum(r["clean"] == "1" for r in rs),
              round(statistics.median(int(r["wall_s"]) for r in rs if r["clean"] == "1") / 60, 1) if any(r["clean"] == "1" for r in rs) else "")


if __name__ == "__main__":
    main(sys.argv[1])
