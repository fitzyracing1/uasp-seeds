#!/usr/bin/env python3
"""Draw results/walls.png: the old router's curve against the new one, plus the speed probe.

Reads results/walls.csv, results/walls_embed.csv (optional, local only) and results/scale_probe.csv.
"""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return list(csv.DictReader(p.open())) if p.exists() else []


def series(rows, router, taskset, col):
    pts = sorted((int(r["seeds"]), float(r[col]) * 100) for r in rows if r["router"] == router and r["taskset"] == taskset)
    return [p[0] for p in pts], [p[1] for p in pts]


STYLES = [
    ("legacy", "old", "0.2 router, old tasks", "tab:gray", "o--"),
    ("legacy", "untuned", "0.2 router, fresh frozen tasks", "tab:red", "o-"),
    ("keyword", "old", "0.3 router, old tasks (guided tuning)", "tab:olive", "s--"),
    ("keyword", "untuned", "0.3 router, fresh frozen tasks (wall metric)", "tab:blue", "s-"),
    ("embed", "untuned", "0.3 + embeddings (optional, local), fresh", "tab:green", "^-"),
]


def main() -> int:
    rows = read(ROOT / "results" / "walls.csv") + read(ROOT / "results" / "walls_embed.csv")
    probe = read(ROOT / "results" / "scale_probe.csv")
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    for ax, col, title in ((axes[0], "top1", "Top-1 accuracy"), (axes[1], "top3", "Top-3 accuracy")):
        for router, ts, label, color, style in STYLES:
            x, y = series(rows, router, ts, col)
            if not x:
                continue
            ax.plot(x, y, style, color=color, label=label)
            ax.annotate(f"{y[-1]:.0f}%", (x[-1], y[-1]), textcoords="offset points", xytext=(8, -3), fontsize=8, color=color)
        if col == "top1":
            ax.axhline(85, color="red", linewidth=1, linestyle="-.")
            ax.text(24, 87, "wall: top-1 < 85% for 2 batches", color="red", fontsize=8)
        ax.set_title(f"{title} vs seed count")
        ax.set_xlabel("seeds in library (one point per batch)")
        ax.set_ylabel("% of held-out tasks")
        ax.set_ylim(0, 100)
        ax.set_xlim(20, 58)
        ax.set_xticks(sorted({int(r["seeds"]) for r in rows}))
        ax.grid(alpha=0.3)
    axes[0].legend(loc="lower left", fontsize=7)
    if probe:
        ax2 = axes[2]
        px = [int(r["seeds"]) for r in probe]
        ax2.plot(px, [float(r["legacy_ms_mean"]) for r in probe], "o--", color="tab:gray", label="0.2 router, ms/call")
        ax2.plot(px, [float(r["keyword_ms_mean"]) for r in probe], "s-", color="tab:blue", label="0.3 router, ms/call")
        ax2.axhline(50, color="red", linewidth=1, linestyle="-.")
        ax2.text(px[0], 53, "wall: 50 ms", color="red", fontsize=8)
        ax2.set_xscale("log")
        ax2.set_yscale("log")
        ax2.set_xlabel("seeds (synthetic clones, log scale)")
        ax2.set_ylabel("ms per recommend call (log)")
        ax2.set_title("Speed probe (not real seeds)")
        ax2.legend(loc="upper left", fontsize=8)
        ax2.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "results" / "walls.png"
    fig.savefig(out, dpi=130)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
