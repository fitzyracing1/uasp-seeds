#!/usr/bin/env python3
"""Explain every top-1 miss of a uasp router: why did the expected seed not win?

    python scripts/analyze_misses.py [--router keyword|legacy] [--set old|fresh|untuned]

Writes results/misses_<router>_<set>.json. Categories:
  vocab-gap      the expected seed scored below the router's min score (task words never hit its text)
  wrong-winner   the expected seed scored, but another seed scored higher
  tie-lost       the expected seed tied the winner and lost the tie-break
  no-result      nothing reached the min score, so no seed was returned
This is a diagnosis tool. Do not tune the router or the triggers against the frozen fresh set with it.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from benchmark import make_router, task_sets  # noqa: E402
from common import ROOT, load_and_verify, read_fresh_tasks, read_tasks  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--router", default="keyword", choices=["keyword", "legacy"])
    ap.add_argument("--set", default="untuned", choices=["old", "fresh", "new", "untuned"])
    args = ap.parse_args()
    verdicts, _ = load_and_verify()
    reg = SeedRegistry()
    for v in verdicts.values():
        reg.register(v.loaded.seed)
    router = make_router(args.router, reg)
    tasks = task_sets(read_tasks(), read_fresh_tasks())[args.set]
    misses, cats = [], Counter()
    for t in tasks:
        scored = list(router.score(t["task"]))
        by = {s.seed.seed_id: s for s in scored}
        winners = [s for s in scored if s.score >= router.min_score]
        exp = by.get(t["seed_id"])
        exp_score = exp.score if exp else 0
        if winners and winners[0].seed.seed_id == t["seed_id"]:
            continue
        if not winners:
            cat = "no-result"
        elif exp_score < router.min_score:
            cat = "vocab-gap"
        elif exp_score == winners[0].score:
            cat = "tie-lost"
        else:
            cat = "wrong-winner"
        cats[cat] += 1
        misses.append({
            "task": t["task"], "expected": t["seed_id"], "expected_score": round(float(exp_score), 3),
            "winner": winners[0].seed.seed_id if winners else None,
            "winner_score": round(float(winners[0].score), 3) if winners else 0,
            "winner_matched": list(winners[0].matched) if winners else [], "category": cat,
        })
    out = {"router": args.router, "taskset": args.set, "tasks": len(tasks), "misses": len(misses),
           "categories": dict(cats), "details": misses}
    (ROOT / "results" / f"misses_{args.router}_{args.set}.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"{args.router}/{args.set}: {len(misses)} top-1 misses of {len(tasks)} tasks: {dict(cats)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
