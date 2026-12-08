#!/usr/bin/env python3
"""Verify every seed with uasp's pipeline and measure how well uasp's routers find them.

    python scripts/benchmark.py --upto 3 --append     # measure batches 1..3, replace the rows of batch 3
    python scripts/benchmark.py --check               # CI: verify seeds + lock + frozen set, recompute every row, compare

Routers: legacy (the 0.2 router), keyword (the 0.3 default), hierarchical (0.3, category first).
Task sets, always restricted to the seeds that exist at that batch:
  old        the original 3 tasks per seed of batches 1-2 (they guided router and trigger tuning)
  fresh      147 tasks frozen BEFORE any tuning (tests/tasks_fresh.jsonl)
  new        tasks of seeds added in batches 3+, written before those seeds' triggers
  untuned    fresh + new: the numbers the wall rules are applied to
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import (CSV, FP_RAW, FRESH_SHA, ROOT, TASKS_FRESH, TIMINGS, load_and_verify, read_batches,  # noqa: E402
                    read_fresh_tasks, read_json, read_tasks, seed_files)
from uasp.legacy import LegacyRouter  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402
from uasp.router import SeedRouter  # noqa: E402

ROUTERS = ["legacy", "keyword", "hierarchical"]
MAIN_ROUTER, MAIN_SET = "keyword", "untuned"
SETS = ["old", "fresh", "new", "untuned"]
COLUMNS = [
    "batch", "seeds", "router", "taskset", "tasks", "top1", "top3", "no_seed_share", "confused_pairs",
    "recommend_ms_mean", "recommend_ms_p95",
    "scanner_fp_raw", "scanner_fp_high", "scanner_fp_any", "sign_install_s", "load_s",
    "near_dup_share_batch", "near_dup_pairs_total", "wall",
]
KEY = ["batch", "router", "taskset"]
DETERMINISTIC = ["seeds", "tasks", "top1", "top3", "no_seed_share", "confused_pairs",
                 "scanner_fp_raw", "scanner_fp_high", "scanner_fp_any", "near_dup_share_batch", "near_dup_pairs_total"]

WALL_TOP1 = 0.85
WALL_LOAD_S = 2.0
WALL_RECOMMEND_MS = 50.0
WALL_DUP_SHARE = 0.30
JACCARD = 0.6

# Duplicate detection uses the original 0.2 tokenizer so numbers stay comparable across the whole run.
_OLD_STOP = {"a", "an", "the", "and", "or", "of", "to", "for", "in", "on", "with", "from", "by", "that", "their", "is", "it"}


def _old_stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def dup_tokens(seed) -> frozenset[str]:
    text = " ".join([*seed.tags, seed.description]).lower()
    return frozenset(_old_stem(t) for t in re.findall(r"[a-z0-9]+", text) if t not in _OLD_STOP)


def jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def make_router(name: str, reg: SeedRegistry):
    if name == "legacy":
        return LegacyRouter(reg)
    return SeedRouter(reg, hierarchical=(name == "hierarchical"))


def task_sets(old, fresh):
    new = [t for t in old if t["batch"] >= 3]
    return {
        "old": [t for t in old if t["batch"] <= 2],
        "fresh": fresh,
        "new": new,
        "untuned": fresh + new,
    }


def measure_router(name, reg, tasks, router=None):
    router = router or make_router(name, reg)
    hit1 = hit3 = none = 0
    confusions: Counter = Counter()
    directed: Counter = Counter()
    times = []
    for t in tasks:
        t0 = time.perf_counter()
        rec = [s.seed_id for s in router.recommend(t["task"], limit=3)]
        times.append((time.perf_counter() - t0) * 1000)
        if not rec:
            none += 1
            continue
        hit1 += rec[0] == t["seed_id"]
        hit3 += t["seed_id"] in rec
        if rec[0] != t["seed_id"]:
            confusions[frozenset((t["seed_id"], rec[0]))] += 1
            directed[(t["seed_id"], rec[0])] += 1
    n = len(tasks)
    return {
        "tasks": n, "top1": round(hit1 / n, 4), "top3": round(hit3 / n, 4),
        "no_seed_share": round(none / n, 4), "confused_pairs": len(confusions),
        "recommend_ms_mean": round(statistics.mean(times), 3),
        "recommend_ms_p95": round(sorted(times)[int(0.95 * (len(times) - 1))], 3),
    }, confusions, directed


def measure_batch(upto, verdicts, batches, old, fresh, timings):
    ids_upto = [sid for b in range(1, upto + 1) for sid in batches[str(b)]]
    batch_ids = batches[str(upto)]
    seeds = {sid: verdicts[sid].loaded.seed for sid in ids_upto}
    reg = SeedRegistry()
    for sid in ids_upto:
        reg.register(seeds[sid])

    fp_high = sum(1 for sid in ids_upto if verdicts[sid].blocked_by_scan)
    fp_any = sum(1 for sid in ids_upto if verdicts[sid].findings)
    toks = {sid: dup_tokens(seeds[sid]) for sid in ids_upto}
    dup_pairs = [(a, b, jaccard(toks[a], toks[b])) for a, b in combinations(ids_upto, 2)]
    dup_pairs = [p for p in dup_pairs if p[2] > JACCARD]
    in_dup = {x for a, b, _ in dup_pairs for x in (a, b)}
    batch_level = {
        "seeds": len(ids_upto),
        "scanner_fp_raw": len(read_json(FP_RAW, {}).get(str(upto), {})),
        "scanner_fp_high": fp_high, "scanner_fp_any": fp_any,
        "sign_install_s": timings.get(str(upto), ""),
        "near_dup_share_batch": round(sum(1 for s in batch_ids if s in in_dup) / len(batch_ids), 4),
        "near_dup_pairs_total": len(dup_pairs),
    }
    rows, detail = [], {}
    for setname, tasks in task_sets(old, fresh).items():
        tasks = [t for t in tasks if t["seed_id"] in seeds]
        if not tasks:
            continue
        for rname in ROUTERS:
            m, conf, directed = measure_router(rname, reg, tasks)
            rows.append({"batch": upto, "router": rname, "taskset": setname, **m, **batch_level})
            detail[f"{rname}/{setname}"] = {
                "confused_pairs": [{"pair": sorted(p), "count": c} for p, c in conf.most_common()],
                "directed": [{"expected": e, "got": g, "count": c} for (e, g), c in directed.most_common()],
            }
    detail["near_duplicate_pairs"] = [{"a": a, "b": b, "jaccard": round(j, 3)} for a, b, j in dup_pairs]
    return rows, detail


def load_time(upto: int, batches) -> float:
    """Best of 3: parse + full uasp verdict (signature, trust, lock, scan) + registry build."""
    ids = {sid for b in range(1, upto + 1) for sid in batches[str(b)]}
    best = 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        verdicts, _ = load_and_verify([f for f in seed_files() if f.name[: -len(".seed.json")] in ids])
        reg = SeedRegistry()
        for v in verdicts.values():
            reg.register(v.loaded.seed)
        make_router(MAIN_ROUTER, reg).recommend("warm up the index", limit=1)
        best = min(best, time.perf_counter() - t0)
    return round(best, 3)


def read_csv() -> list[dict]:
    return list(csv.DictReader(CSV.open())) if CSV.exists() else []


def write_csv(rows: list[dict]) -> None:
    CSV.parent.mkdir(exist_ok=True)
    order = {r: i for i, r in enumerate(ROUTERS)}
    sets = {s: i for i, s in enumerate(SETS)}
    rows = sorted(rows, key=lambda r: (int(r["batch"]), sets[r["taskset"]], order[r["router"]]))
    with CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})


def wall_reasons(rows: list[dict], batch: int) -> str:
    """Wall rules for one batch, applied to the main series (new keyword router, untuned tasks)."""
    main = {int(r["batch"]): r for r in rows if r["router"] == MAIN_ROUTER and r["taskset"] == MAIN_SET}
    cur, prev = main.get(batch), main.get(batch - 1)
    if cur is None:
        return ""
    reasons = []
    if float(cur["top1"]) < WALL_TOP1 and prev is not None and float(prev["top1"]) < WALL_TOP1:
        reasons.append("accuracy: top-1 < 85% for 2 batches in a row")
    if cur.get("load_s") not in ("", None) and float(cur["load_s"]) > WALL_LOAD_S:
        reasons.append("speed: load > 2s")
    if float(cur["recommend_ms_mean"]) > WALL_RECOMMEND_MS:
        reasons.append("speed: recommend > 50ms")
    if float(cur["near_dup_share_batch"]) > WALL_DUP_SHARE:
        reasons.append("duplicates: > 30% near-duplicates in batch")
    if int(cur["scanner_fp_high"]) > 0:
        reasons.append("scanner: unresolved false positives")
    return "; ".join(reasons)


def verify_all() -> list[str]:
    errors = []
    verdicts, lock = load_and_verify()
    files = {v.seed_id for v in verdicts.values()}
    for sid, v in sorted(verdicts.items()):
        if not v.signature_ok:
            errors.append(f"{sid}: {v.signature_reason}")
        elif not v.trusted:
            errors.append(f"{sid}: signer {v.signer} not in uasp-trust.json")
        if not v.locked:
            errors.append(f"{sid}: {v.lock_reason}")
        if v.blocked_by_scan:
            errors.append(f"{sid}: scanner: " + "; ".join(str(f) for f in v.findings if f.severity == "high"))
    for sid in lock.entries:
        if sid not in files:
            errors.append(f"{sid}: pinned in uasp.lock but no seed file")
    if FRESH_SHA.exists():
        want = FRESH_SHA.read_text().split()[0]
        got = hashlib.sha256(TASKS_FRESH.read_bytes()).hexdigest()
        if want != got:
            errors.append("tests/tasks_fresh.jsonl changed after it was frozen")
    return errors


def fmt(r) -> str:
    return (f"  {r['router']:<12} {r['taskset']:<8} n={r['tasks']:<4} top1 {float(r['top1']):.1%}  top3 {float(r['top3']):.1%}  "
            f"none {float(r['no_seed_share']):.1%}  confused {r['confused_pairs']}  {float(r['recommend_ms_mean']):.2f}ms")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upto", type=int)
    ap.add_argument("--append", action="store_true", help="write/replace this batch's rows in results/walls.csv")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    batches, old, fresh = read_batches(), read_tasks(), read_fresh_tasks()
    timings = read_json(TIMINGS, {})
    errors = verify_all()
    if errors:
        print("VERIFICATION FAILED:")
        for e in errors:
            print("  -", e)
        return 1
    n_files = len(seed_files())
    print(f"verified {n_files} seeds: signature, trusted signer, lock pin, scanner; frozen task set intact")

    verdicts, _ = load_and_verify()
    counts = Counter(t["seed_id"] for t in old)
    bad = [sid for sid in verdicts if counts[sid] != 3]
    fcounts = Counter(t["seed_id"] for t in fresh)
    if bad or any(fcounts[s] != 3 for s in fcounts):
        print("seeds without exactly 3 held-out tasks:", ", ".join(sorted(bad)[:10]))
        return 1
    if sum(len(v) for v in batches.values()) != n_files:
        print("results/batches.json does not list every seed exactly once")
        return 1

    if args.check:
        logged = {(r["batch"], r["router"], r["taskset"]): r for r in read_csv()}
        ok, seen = True, set()
        for b in range(1, len(batches) + 1):
            rows, _ = measure_batch(b, verdicts, batches, old, fresh, timings)
            for r in rows:
                k = (str(r["batch"]), r["router"], r["taskset"])
                seen.add(k)
                if k not in logged:
                    print("MISSING row in walls.csv:", k)
                    ok = False
                    continue
                for col in DETERMINISTIC:
                    if abs(float(r[col]) - float(logged[k][col])) > 1e-9:
                        print(f"MISMATCH {k} {col}: recomputed {r[col]} vs logged {logged[k][col]}")
                        ok = False
            main = next(r for r in rows if r["router"] == MAIN_ROUTER and r["taskset"] == MAIN_SET)
            print(f"batch {b} ({main['seeds']} seeds): new router top1 {float(main['top1']):.1%} top3 {float(main['top3']):.1%} (untuned, recomputed)")
        extra = set(logged) - seen
        if extra:
            print("walls.csv has rows that no longer exist:", sorted(extra)[:3])
            ok = False
        print("benchmark reproduces results/walls.csv" if ok else "benchmark does NOT reproduce walls.csv")
        return 0 if ok else 1

    if not args.upto:
        ap.error("--upto N or --check is required")
    rows, detail = measure_batch(args.upto, verdicts, batches, old, fresh, timings)
    load_s = load_time(args.upto, batches)
    for r in rows:
        r["load_s"] = load_s
    existing = [r for r in read_csv() if int(r["batch"]) != args.upto]
    allrows = existing + rows
    for r in rows:
        r["wall"] = ""
    wall = wall_reasons(allrows, args.upto)
    for r in rows:
        if r["router"] == MAIN_ROUTER and r["taskset"] == MAIN_SET:
            r["wall"] = wall
    print(f"batch {args.upto}: {rows[0]['seeds']} seeds | load {load_s}s | scanner FP raw/high/any "
          f"{rows[0]['scanner_fp_raw']}/{rows[0]['scanner_fp_high']}/{rows[0]['scanner_fp_any']} | near-dup batch "
          f"{float(rows[0]['near_dup_share_batch']):.0%}")
    for r in rows:
        print(fmt(r))
    if wall:
        print("  WALL:", wall)
    if args.append:
        write_csv(allrows)
        (ROOT / "results" / f"detail-batch{args.upto}.json").write_text(json.dumps(detail, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
