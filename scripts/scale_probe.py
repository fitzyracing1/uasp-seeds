#!/usr/bin/env python3
"""Synthetic speed probe: how do load and recommend scale past the seeds we actually wrote?

The real library stopped at the accuracy wall, so the speed walls (load > 2s, recommend > 50ms)
were never reached by real seeds. This probe clones the real seeds in memory (renamed ids, a
fresh throwaway key, nothing written to the repo) to see where speed would break. Clones are
identical in text, so this says nothing about accuracy, only about cost.

    python scripts/scale_probe.py          # writes results/scale_probe.csv
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import ROOT, load_and_verify, read_fresh_tasks, read_tasks  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from uasp.loader import LoadedSeed, parse_seed_bytes, seed_from_document  # noqa: E402
from uasp.registry import SeedRegistry  # noqa: E402
from uasp.legacy import LegacyRouter  # noqa: E402
from uasp.router import SeedRouter  # noqa: E402
from uasp.scanner import scan_document  # noqa: E402
from uasp.signing import sign_document, verify_signature  # noqa: E402

SIZES = [49, 100, 250, 500, 1000, 2000, 5000]


def main() -> int:
    verdicts, _ = load_and_verify()
    base = [dict(v.loaded.content) for v in verdicts.values()]
    tasks = [t["task"] for t in read_tasks() + read_fresh_tasks()]
    key = Ed25519PrivateKey.generate()
    rows = []
    for n in SIZES:
        blobs = []
        for i in range(n):
            doc = dict(base[i % len(base)])
            if i >= len(base):
                doc["seed_id"] = f"{doc['seed_id']}-copy{i // len(base)}"
            blobs.append(json.dumps(sign_document(doc, key)).encode())

        def load():
            reg = SeedRegistry()
            for b in blobs:
                d = parse_seed_bytes(b, "probe")
                ls = LoadedSeed(seed_from_document(d, "probe"), d, "probe")
                ok, _ = verify_signature(ls)
                assert ok
                _ = ls.sha256
                scan_document(d)
                reg.register(ls.seed)
            return reg

        best, reg = 1e9, None
        for _ in range(3):
            t0 = time.perf_counter()
            reg = load()
            best = min(best, time.perf_counter() - t0)
        row = {"seeds": n, "load_s": round(best, 3)}
        for name, make in (("legacy", LegacyRouter), ("keyword", SeedRouter)):
            router = make(reg)
            router.recommend(tasks[0], limit=3)  # build any index outside the timing
            times = []
            for t in tasks:
                t0 = time.perf_counter()
                router.recommend(t, limit=3)
                times.append((time.perf_counter() - t0) * 1000)
            row[f"{name}_ms_mean"] = round(statistics.mean(times), 2)
            row[f"{name}_ms_p95"] = round(sorted(times)[int(0.95 * (len(times) - 1))], 2)
        rows.append(row)
        print(rows[-1])
    out = ROOT / "results" / "scale_probe.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
