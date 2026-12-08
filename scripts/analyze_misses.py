#!/usr/bin/env python3
"""Explain every top-1 miss of uasp's router: why did the expected seed not win?

    python scripts/analyze_misses.py            # writes results/misses.json and prints a summary

Categories:
  vocab-gap      the expected seed scored below uasp's min score (task words never hit its id/tags/description)
  wrong-winner   the expected seed scored, but another seed scored higher
  tie-lost       the expected seed tied the winner and lost on uasp's alphabetical tie-break
  no-result      nothing reached the min score, so no seed was returned
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import ROOT, load_and_verify, read_tasks  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402
from uasp.router import DEFAULT_MIN_SCORE, SeedRouter, query_terms  # noqa: E402


def main() -> int:
    verdicts, _ = load_and_verify()
    reg = SeedRegistry()
    for v in verdicts.values():
        reg.register(v.loaded.seed)
    router = SeedRouter(reg)
    misses, cats = [], Counter()
    tasks = read_tasks()
    for t in tasks:
        scored = router.score(t["task"])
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
            "task": t["task"], "expected": t["seed_id"], "expected_score": exp_score,
            "winner": winners[0].seed.seed_id if winners else None,
            "winner_score": winners[0].score if winners else 0,
            "winner_matched": list(winners[0].matched) if winners else [],
            "query_terms": query_terms(t["task"]), "category": cat,
        })
    out = {"tasks": len(tasks), "misses": len(misses), "categories": dict(cats), "details": misses}
    (ROOT / "results" / "misses.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"{len(misses)} top-1 misses of {len(tasks)} tasks: {dict(cats)}")
    for m in misses[:60]:
        print(f"[{m['category']}] {m['expected']} ({m['expected_score']}) vs {m['winner']} ({m['winner_score']}) :: {m['task']!r} terms={m['query_terms']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
