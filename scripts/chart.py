#!/usr/bin/env python3
"""Draw results/walls.png: routers compared over the batches, with the two-stage curves.

Reads results/walls.csv (CI-replayable rows) and results/walls_embed.csv (local-only embedding rows).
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
    pts = sorted((int(r["seeds"]), float(r[col]) * 100 if col != "pick_latency_s_mean" else float(r[col]))
                 for r in rows if r["router"] == router and r["taskset"] == taskset and r.get(col, "") != "")
    return [p[0] for p in pts], [p[1] for p in pts]


MAIN = [
    ("legacy", "0.2 router (legacy)", "tab:gray", "o--"),
    ("keyword", "0.3 keyword router", "tab:blue", "s-"),
    ("embed", "embeddings alone (local)", "tab:green", "^--"),
    ("twostage", "two-stage, keyword shortlist + LLM pick", "tab:orange", "D-"),
    ("twostage-embed", "two-stage, embedding shortlist + LLM pick (primary)", "tab:red", "D-"),
]


def label_last(ax, x, y, color):
    if x:
        ax.annotate(f"{y[-1]:.0f}%", (x[-1], y[-1]), textcoords="offset points", xytext=(6, -3), fontsize=8, color=color)


def main() -> int:
    rows = read(ROOT / "results" / "walls.csv") + read(ROOT / "results" / "walls_embed.csv")
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5))
    xs = sorted({int(r["seeds"]) for r in rows})

    ax = axes[0][0]
    for router, label, color, style in MAIN:
        x, y = series(rows, router, "untuned", "top1")
        if x:
            ax.plot(x, y, style, color=color, label=label, linewidth=2.2 if router == "twostage-embed" else 1.4)
            label_last(ax, x, y, color)
    ax.axhline(85, color="red", linewidth=1, linestyle="-.")
    ax.text(xs[0], 86.5, "wall: top-1 < 85% for 2 batches in a row", color="red", fontsize=8)
    ax.set_title("Top-1 on fresh + each batch's frozen tasks (the wall metric)")
    ax.legend(fontsize=7, loc="lower left")

    ax = axes[0][1]
    for ts, label, style in (("old", "old tasks (used while tuning)", "o--"), ("fresh", "fresh set (frozen before tuning)", "s-"),
                             ("new", "tasks of batches 3+ (frozen per batch)", "^-"), ("untuned", "fresh + new (wall metric)", "D-")):
        x, y = series(rows, "twostage-embed", ts, "top1")
        if x:
            ax.plot(x, y, style, label=label, linewidth=2.2 if ts == "untuned" else 1.2)
            label_last(ax, x, y, ax.lines[-1].get_color())
    ax.axhline(85, color="red", linewidth=1, linestyle="-.")
    ax.set_title("Two-stage (embedding shortlist) top-1 by task set")
    ax.legend(fontsize=7, loc="lower left")

    ax = axes[1][0]
    for k, style in (("recall3", "o--"), ("recall5", "s-"), ("recall8", "^:")):
        x, y = series(rows, "embed", "untuned", k)
        if x:
            ax.plot(x, y, style, color="tab:green", label=f"embedding shortlist {k.replace('recall', 'recall@')}")
    for k, style in (("recall5", "s-"),):
        x, y = series(rows, "keyword", "untuned", k)
        if x:
            ax.plot(x, y, style, color="tab:blue", label="keyword shortlist recall@5")
    ax.set_title("Stage-one recall: is the right seed in the shortlist? (fresh + new)")
    ax.legend(fontsize=7, loc="lower left")

    ax = axes[1][1]
    for router, label, color in (("twostage-embed", "embedding shortlist", "tab:red"), ("twostage", "keyword shortlist", "tab:orange")):
        x, y = series(rows, router, "untuned", "pick_latency_s_mean")
        if x:
            ax.plot(x, y, "D-", color=color, label=f"mean pick latency, {label} (s)")
    ax.axhline(3, color="red", linewidth=1, linestyle="-.")
    ax.text(xs[0], 3.05, "wall: ~3 s per pick", color="red", fontsize=8)
    ax.set_ylim(0, 3.5)
    ax.set_title("Picker latency per pick (seconds)")
    ax.legend(fontsize=7, loc="center right")

    for i, a in enumerate(axes.flat):
        a.set_xlabel("seeds in library (one point per batch)")
        a.set_xticks(xs)
        a.grid(alpha=0.3)
        if i < 3:
            a.set_ylabel("% of held-out tasks")
            a.set_ylim(0, 100)
        else:
            a.set_ylabel("seconds")
    fig.tight_layout()
    out = ROOT / "results" / "walls.png"
    fig.savefig(out, dpi=120)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
