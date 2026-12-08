#!/usr/bin/env python3
"""Draw results/walls.png from results/walls.csv (+ results/scale_probe.csv if present)."""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return list(csv.DictReader(p.open())) if p.exists() else []


def main() -> int:
    rows = read(ROOT / "results" / "walls.csv")
    probe = read(ROOT / "results" / "scale_probe.csv")
    fig, axes = plt.subplots(1, 2 if probe else 1, figsize=(12 if probe else 6.5, 4.6))
    ax = axes[0] if probe else axes
    x = [int(r["seeds"]) for r in rows]
    for col, label, style in [("top1", "top-1 accuracy", "o-"), ("top3", "top-3 accuracy", "s--"),
                              ("no_seed_share", "no seed returned", "^:")]:
        ax.plot(x, [float(r[col]) * 100 for r in rows], style, label=label)
        for xi, r in zip(x, rows):
            ax.annotate(f"{float(r[col]) * 100:.0f}%", (xi, float(r[col]) * 100), textcoords="offset points",
                        xytext=(0, 7), ha="center", fontsize=8)
    ax.axhline(85, color="red", linewidth=1, linestyle="-.")
    ax.text(x[0], 93, "wall: top-1 < 85% for 2 batches in a row", color="red", fontsize=8)
    ax.set_xlabel("seeds in library (one point per batch)")
    ax.set_ylabel("% of held-out tasks")
    ax.set_title("Router accuracy vs seed count (uasp@d9184db, unchanged)")
    ax.set_ylim(0, 105)
    ax.set_xticks(x)
    ax.grid(alpha=0.3)
    ax.legend(loc="center right")
    if probe:
        ax2 = axes[1]
        px = [int(r["seeds"]) for r in probe]
        ax2.plot(px, [float(r["recommend_ms_mean"]) for r in probe], "o-", label="recommend, ms per call")
        ax2.axhline(50, color="red", linewidth=1, linestyle="-.")
        ax2.text(px[0], 53, "wall: 50 ms", color="red", fontsize=8)
        ax2.set_xscale("log")
        ax2.set_xlabel("seeds (synthetic clones, log scale)")
        ax2.set_ylabel("ms per recommend call")
        ax2.set_title("Speed probe (not real seeds)")
        ax3 = ax2.twinx()
        ax3.plot(px, [float(r["load_s"]) for r in probe], "s--", color="tab:green", label="load + verify, s")
        ax3.axhline(2, color="tab:green", linewidth=1, linestyle=":")
        ax3.set_ylabel("seconds to load + verify")
        h1, l1 = ax2.get_legend_handles_labels()
        h2, l2 = ax3.get_legend_handles_labels()
        ax2.legend(h1 + h2, l1 + l2, loc="upper left")
        ax2.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "results" / "walls.png"
    fig.savefig(out, dpi=130)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
