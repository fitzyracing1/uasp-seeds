#!/usr/bin/env python3
"""Sign the seeds of a batch with a publisher key and pin them in uasp.lock.

    python scripts/sign_and_lock.py --key /path/to/publisher.key --batch 1
    python scripts/sign_and_lock.py --key /path/to/publisher.key --all    # re-sign everything

The private key is only read, never printed or copied. Installing goes through
uasp's own SeedStore.install(): signature check, trust store, content scan, lock pin.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from common import FP_RAW, LOCK, ROOT, SEEDS_DIR, TIMINGS, TRUST, read_batches, read_json, seed_files  # noqa: E402
from uasp.loader import load_seed_file  # noqa: E402
from uasp.lockfile import load_lockfile  # noqa: E402
from uasp.secure import SecurityError, SeedStore  # noqa: E402
from uasp.signing import dump_document, load_private_key, sign_document  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--batch", type=int)
    g.add_argument("--all", action="store_true")
    args = ap.parse_args()

    key = load_private_key(args.key)
    batches = read_batches()
    wanted = None if args.all else set(batches[str(args.batch)])
    files = [f for f in seed_files() if wanted is None or load_seed_file(f).seed.seed_id in wanted]
    if not files:
        print("no seeds to sign", file=sys.stderr)
        return 1

    # Installed copies live in .uasp/ (gitignored). The lockfile is what is committed.
    os.chdir(ROOT)
    store = SeedStore(ROOT, trust_path=TRUST, include_bundled=False)
    t0 = time.perf_counter()
    repinned = 0
    blocked: dict[str, str] = {}
    for f in files:
        rel = f.relative_to(ROOT)
        doc = json.loads(f.read_text())
        signed = sign_document(doc, key, str(rel))
        f.write_text(dump_document(signed), encoding="utf-8")
        sid = signed["seed_id"]
        prior = store.project_lock.get(sid)
        loaded = load_seed_file(f)
        if prior is not None and prior.sha256 != loaded.sha256:
            store.project_lock.remove(sid)  # intended change to my own seed
            repinned += 1
        try:
            store.install(str(rel))
        except SecurityError as exc:
            blocked[sid] = str(exc).split("\n", 1)[-1].strip()
            print(f"BLOCKED {sid}: {blocked[sid]}")
    elapsed = time.perf_counter() - t0
    print(f"signed + pinned {len(files) - len(blocked)} seeds in {elapsed:.2f}s ({repinned} re-pinned after edits)")

    timings = read_json(TIMINGS, {})
    label = "all" if args.all else str(args.batch)
    timings[label] = round(elapsed, 3)
    TIMINGS.parent.mkdir(exist_ok=True)
    TIMINGS.write_text(json.dumps(timings, indent=2, sort_keys=True) + "\n")
    lock = load_lockfile(LOCK)
    print(f"uasp.lock now pins {len(lock.entries)} seeds")
    if blocked:
        # Raw scanner false positives: good seeds that uasp's scanner blocked the first time. Never removed.
        raw = read_json(FP_RAW, {})
        for sid, why in blocked.items():
            raw.setdefault(label, {}).setdefault(sid, why)
        FP_RAW.write_text(json.dumps(raw, indent=2, sort_keys=True) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
