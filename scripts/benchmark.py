#!/usr/bin/env python3
"""Verify every seed with uasp's pipeline and measure how well uasp's router finds them.

    python scripts/benchmark.py --upto 3 --append     # measure batches 1..3, write/replace the row for batch 3
    python scripts/benchmark.py --check               # CI: verify all seeds + lock, recompute every row, compare to results/walls.csv

The router is uasp's SeedRouter, unchanged. Accuracy is measured over ALL held-out tasks
of the seeds that exist at that batch.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import CSV, FP_RAW, ROOT, TIMINGS, load_and_verify, read_batches, read_json, read_tasks, seed_files  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402
from uasp.router import SeedRouter, stem, tokenize  # noqa: E402

COLUMNS = [
    "batch", "seeds", "tasks", "top1", "top3", "no_seed_share", "confused_pairs",
    "scanner_fp_raw", "scanner_fp_high", "scanner_fp_any", "sign_install_s", "load_s", "recommend_ms_mean",
    "recommend_ms_p95", "near_dup_share_batch", "near_dup_pairs_total", "wall",
]
DETERMINISTIC = ["batch", "seeds", "tasks", "top1", "top3", "no_seed_share", "confused_pairs",
                 "scanner_fp_raw", "scanner_fp_high", "scanner_fp_any", "near_dup_share_batch", "near_dup_pairs_total"]

WALL_TOP1 = 0.85
WALL_LOAD_S = 2.0
WALL_RECOMMEND_MS = 50.0
WALL_DUP_SHARE = 0.30
JACCARD = 0.6

STOP = {"a", "an", "the", "and", "or", "of", "to", "for", "in", "on", "with", "from", "by", "that", "their", "is", "it"}


def dup_tokens(seed) -> frozenset[str]:
    text = " ".join([*seed.tags, seed.description])
    return frozenset(stem(t) for t in tokenize(text) if t not in STOP)


def jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def measure(upto: int, verdicts, batches, tasks, timings) -> dict:
    ids_upto = [sid for b in range(1, upto + 1) for sid in batches[str(b)]]
    batch_ids = batches[str(upto)]
    seeds = {sid: verdicts[sid].loaded.seed for sid in ids_upto}

    reg = SeedRegistry()
    for sid in ids_upto:
        reg.register(seeds[sid])
    router = SeedRouter(reg)
    my_tasks = [t for t in tasks if t["seed_id"] in seeds]

    hit1 = hit3 = none = 0
    confusions: Counter = Counter()
    directed: Counter = Counter()
    times = []
    for t in my_tasks:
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
    n = len(my_tasks)

    # scanner false positives: every seed here is meant to be good.
    fp_high = sum(1 for sid in ids_upto if verdicts[sid].blocked_by_scan)
    fp_any = sum(1 for sid in ids_upto if verdicts[sid].findings)

    # near duplicates (Jaccard over tags + description words)
    toks = {sid: dup_tokens(seeds[sid]) for sid in ids_upto}
    dup_pairs = [(a, b, jaccard(toks[a], toks[b])) for a, b in combinations(ids_upto, 2)]
    dup_pairs = [p for p in dup_pairs if p[2] > JACCARD]
    in_dup = {x for a, b, _ in dup_pairs for x in (a, b)}
    batch_dup = sum(1 for sid in batch_ids if sid in in_dup)

    return {
        "row": {
            "batch": upto, "seeds": len(ids_upto), "tasks": n,
            "top1": round(hit1 / n, 4), "top3": round(hit3 / n, 4),
            "no_seed_share": round(none / n, 4), "confused_pairs": len(confusions),
            "scanner_fp_raw": len(read_json(FP_RAW, {}).get(str(upto), {})),
            "scanner_fp_high": fp_high, "scanner_fp_any": fp_any,
            "sign_install_s": timings.get(str(upto), ""),
            "recommend_ms_mean": round(statistics.mean(times), 3),
            "recommend_ms_p95": round(sorted(times)[int(0.95 * (len(times) - 1))], 3),
            "near_dup_share_batch": round(batch_dup / len(batch_ids), 4),
            "near_dup_pairs_total": len(dup_pairs),
        },
        "confusions": confusions, "directed": directed, "dup_pairs": dup_pairs,
        "misses": [(t["task"], t["seed_id"]) for t in my_tasks][:0],
    }


def load_time(upto: int, batches) -> float:
    """Best of 3: parse + full uasp verdict (signature, trust, lock, scan) + registry build."""
    ids = {sid for b in range(1, upto + 1) for sid in batches[str(b)]}
    best = 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        verdicts, _ = load_and_verify([f for f in seed_files() if f.name[: -len('.seed.json')] in ids])
        reg = SeedRegistry()
        for v in verdicts.values():
            reg.register(v.loaded.seed)
        best = min(best, time.perf_counter() - t0)
    return round(best, 3)


def wall_for(row: dict, prev: dict | None) -> str:
    reasons = []
    if row["top1"] < WALL_TOP1 and prev is not None and float(prev["top1"]) < WALL_TOP1:
        reasons.append("accuracy: top-1 < 85% for 2 batches in a row")
    if float(row["load_s"] or 0) > WALL_LOAD_S:
        reasons.append("speed: load > 2s")
    if row["recommend_ms_mean"] > WALL_RECOMMEND_MS:
        reasons.append("speed: recommend > 50ms")
    if row["near_dup_share_batch"] > WALL_DUP_SHARE:
        reasons.append("duplicates: > 30% near-duplicates in batch")
    return "; ".join(reasons)


def read_csv() -> list[dict]:
    if not CSV.exists():
        return []
    return list(csv.DictReader(CSV.open()))


def write_csv(rows: list[dict]) -> None:
    CSV.parent.mkdir(exist_ok=True)
    with CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})


def print_row(row, m) -> None:
    print(f"batch {row['batch']}: {row['seeds']} seeds, {row['tasks']} tasks | top1 {row['top1']:.1%} top3 {row['top3']:.1%} "
          f"none {row['no_seed_share']:.1%} | confused pairs {row['confused_pairs']} | scanner FP raw/high/any "
          f"{row['scanner_fp_raw']}/{row['scanner_fp_high']}/{row['scanner_fp_any']} | load {row['load_s']}s recommend {row['recommend_ms_mean']}ms "
          f"| near-dup batch {row['near_dup_share_batch']:.0%} total pairs {row['near_dup_pairs_total']}")
    if row.get("wall"):
        print("  WALL:", row["wall"])
    for (pair, c) in m["confusions"].most_common(5):
        print("  confused:", " <-> ".join(sorted(pair)), c)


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
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upto", type=int)
    ap.add_argument("--append", action="store_true", help="write/replace this batch's row in results/walls.csv")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    batches = read_batches()
    tasks = read_tasks()
    timings = read_json(TIMINGS, {})
    errors = verify_all()
    if errors:
        print("VERIFICATION FAILED:")
        for e in errors:
            print("  -", e)
        return 1
    n_files = len(seed_files())
    print(f"verified {n_files} seeds: signature, trusted signer, lock pin, scanner")

    verdicts, _ = load_and_verify()
    expected_tasks = Counter(t["seed_id"] for t in tasks)
    bad = [sid for sid in verdicts if expected_tasks[sid] != 3]
    if bad:
        print("seeds without exactly 3 held-out tasks:", ", ".join(sorted(bad)[:10]))
        return 1
    if sum(len(v) for v in batches.values()) != n_files:
        print("results/batches.json does not list every seed exactly once")
        return 1

    if args.check:
        rows = read_csv()
        nb = len(batches)
        if len(rows) != nb:
            print(f"results/walls.csv has {len(rows)} rows but there are {nb} batches")
            return 1
        ok = True
        for b in range(1, nb + 1):
            m = measure(b, verdicts, batches, tasks, timings)
            logged = rows[b - 1]
            for col in DETERMINISTIC:
                if str(m["row"][col]) != str(logged[col]) and abs(float(m["row"][col]) - float(logged[col])) > 1e-9:
                    print(f"MISMATCH batch {b} {col}: recomputed {m['row'][col]} vs logged {logged[col]}")
                    ok = False
            print(f"batch {b}: top1 {m['row']['top1']:.1%} top3 {m['row']['top3']:.1%} (recomputed)")
        print("benchmark reproduces results/walls.csv" if ok else "benchmark does NOT reproduce walls.csv")
        return 0 if ok else 1

    if not args.upto:
        ap.error("--upto N or --check is required")
    m = measure(args.upto, verdicts, batches, tasks, timings)
    row = m["row"]
    row["load_s"] = load_time(args.upto, batches)
    rows = read_csv()
    prev = next((r for r in rows if int(r["batch"]) == args.upto - 1), None)
    row["wall"] = wall_for(row, prev)
    print_row(row, m)
    if args.append:
        rows = [r for r in rows if int(r["batch"]) != args.upto] + [row]
        rows.sort(key=lambda r: int(r["batch"]))
        write_csv(rows)
        detail = {
            "batch": args.upto,
            "confused_pairs": [{"pair": sorted(p), "count": c} for p, c in m["confusions"].most_common()],
            "directed": [{"expected": e, "got": g, "count": c} for (e, g), c in m["directed"].most_common()],
            "near_duplicate_pairs": [{"a": a, "b": b, "jaccard": round(j, 3)} for a, b, j in m["dup_pairs"]],
        }
        (ROOT / "results" / f"detail-batch{args.upto}.json").write_text(json.dumps(detail, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
