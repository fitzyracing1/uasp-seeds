#!/usr/bin/env python3
"""OPTIONAL local measurement of the embedding router, alone and as stage one of the two-stage router.

Needs `pip install 'uasp[embed]'`. CI does not run it (it would download a model). EmbeddingRouter defaults
are used unchanged. The picker replies come from results/picker_cache.jsonl (--live fills cache misses).
Writes results/walls_embed.csv (router = embed, twostage-embed).
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from benchmark import (COLUMNS, ROOT, SETS, load_and_verify, read_csv, wall_reasons, measure_router, measure_twostage, read_batches,  # noqa: E402
                       read_fresh_tasks, read_tasks, task_sets)
from pickerlib import DEFAULT_K, CachedPicker  # noqa: E402
from uasp.embed import EmbeddingRouter, SentenceTransformerEmbedder  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402

OUT_COLUMNS = COLUMNS  # batch-level columns and the wall verdict are joined in from walls.csv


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="LOCAL ONLY: call the LLM API for picker cache misses")
    ap.add_argument("--k", type=int, default=DEFAULT_K)
    ap.add_argument("--upto", type=int, help="only batches 1..N (default: all)")
    ap.add_argument("--sets", nargs="+", choices=SETS, default=SETS)
    ap.add_argument("--dry-run", action="store_true", help="measure and print, do not write the CSV")
    args = ap.parse_args()
    verdicts, _ = load_and_verify()
    batches, old, fresh = read_batches(), read_tasks(), read_fresh_tasks()
    emb = Cached(SentenceTransformerEmbedder())
    picker = CachedPicker(live=args.live)
    rows = []
    for b in range(1, (args.upto or len(batches)) + 1):
        ids = [sid for i in range(1, b + 1) for sid in batches[str(i)]]
        reg = SeedRegistry()
        for sid in ids:
            reg.register(verdicts[sid].loaded.seed)
        router = EmbeddingRouter(reg, emb)
        for setname in args.sets:
            tasks = [t for t in task_sets(old, fresh)[setname] if t["seed_id"] in ids]
            if not tasks:
                continue
            m, _, _ = measure_router("embed", reg, tasks, router=router)
            rows.append({"batch": b, "seeds": len(ids), "router": "embed", "taskset": setname, **m})
            print(f"batch {b} embed        {setname:<8} n={m['tasks']:<4} top1 {m['top1']:.1%} top3 {m['top3']:.1%} "
                  f"recall3/5/8 {m['recall3']:.1%}/{m['recall5']:.1%}/{m['recall8']:.1%}")
            m, _, _ = measure_twostage(reg, tasks, picker, k=args.k, stage_one=router)
            rows.append({"batch": b, "seeds": len(ids), "router": "twostage-embed", "taskset": setname, **m})
            print(f"batch {b} twostage-emb {setname:<8} n={m['tasks']:<4} top1 {m['top1']:.1%} top3 {m['top3']:.1%} "
                  f"picks {m['picker_calls']} fallback {m['picker_fallback_share']:.1%} latency {m['pick_latency_s_mean']:.2f}s")
    # Join batch-level measures (scanner, load, duplicates) from walls.csv and apply the wall rules to the
    # primary series: embedding-shortlist two-stage on fresh + each batch's frozen tasks.
    base = read_csv()
    for r in rows:
        ref = next((x for x in base if x["batch"] == str(r["batch"]) and x["router"] == "keyword" and x["taskset"] == "untuned"), None)
        if ref:
            for c in ("scanner_fp_raw", "scanner_fp_high", "scanner_fp_any", "sign_install_s", "load_s", "near_dup_share_batch", "near_dup_pairs_total"):
                r[c] = ref[c]
    merged = [x for x in base if x["router"] == "keyword"] + [dict(r, batch=str(r["batch"])) for r in rows]
    for r in rows:
        if r["router"] == "twostage-embed" and r["taskset"] == "untuned":
            r["wall"] = wall_reasons(merged, r["batch"], "twostage-embed")
    if not args.dry_run:
        out = ROOT / "results" / "walls_embed.csv"
        with out.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=OUT_COLUMNS)
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in OUT_COLUMNS})
    return 0


if __name__ == "__main__":
    sys.exit(main())
