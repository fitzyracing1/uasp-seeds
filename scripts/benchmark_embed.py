#!/usr/bin/env python3
"""OPTIONAL local measurement of uasp's embedding router (needs `pip install 'uasp[embed]'`).

CI does not run this (it would download a model). Defaults of EmbeddingRouter are used unchanged.
Writes results/walls_embed.csv with the same columns as walls.csv (router = embed).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from benchmark import (COLUMNS, ROOT, SETS, load_and_verify, measure_router, read_batches, read_fresh_tasks,  # noqa: E402
                       read_tasks, task_sets)
from uasp.embed import EmbeddingRouter, SentenceTransformerEmbedder  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402


class Cached:
    def __init__(self, inner):
        self.inner, self.cache = inner, {}

    def embed(self, texts):
        need = [t for t in dict.fromkeys(texts) if t not in self.cache]
        if need:
            for t, v in zip(need, self.inner.embed(need)):
                self.cache[t] = v
        return [self.cache[t] for t in texts]


def main() -> int:
    verdicts, _ = load_and_verify()
    batches, old, fresh = read_batches(), read_tasks(), read_fresh_tasks()
    emb = Cached(SentenceTransformerEmbedder())
    rows = []
    for b in range(1, len(batches) + 1):
        ids = [sid for i in range(1, b + 1) for sid in batches[str(i)]]
        reg = SeedRegistry()
        for sid in ids:
            reg.register(verdicts[sid].loaded.seed)
        router = EmbeddingRouter(reg, emb)
        for setname in SETS:
            tasks = [t for t in task_sets(old, fresh)[setname] if t["seed_id"] in ids]
            if not tasks:
                continue
            m, _, _ = measure_router("embed", reg, tasks, router=router)
            rows.append({"batch": b, "seeds": len(ids), "router": "embed", "taskset": setname, **m})
            print(f"batch {b} {setname:<8} n={m['tasks']:<4} top1 {m['top1']:.1%} top3 {m['top3']:.1%} none {m['no_seed_share']:.1%}")
    out = ROOT / "results" / "walls_embed.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS[:11])
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS[:11]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
