#!/usr/bin/env python3
"""Write a batch's held-out tasks to tests/tasks_batchNN.jsonl and record their SHA-256.

    python scripts/freeze_batch_tasks.py 3 /path/to/tasks_source.py

Run (and commit) this BEFORE writing the batch's seeds, triggers or categories. CI fails if the file changes later.
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
n, src = int(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("tasks_src", src)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
out = ROOT / "tests" / f"tasks_batch{n:02d}.jsonl"
if out.exists():
    sys.exit(f"{out.name} already exists: frozen files are never rewritten")
rows = [{"id": f"{sid}-{i}", "seed_id": sid, "batch": n, "task": t} for sid, ts in mod.TASKS.items() for i, t in enumerate(ts, 1)]
out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
sha = hashlib.sha256(out.read_bytes()).hexdigest()
(ROOT / "results" / f"{out.stem}.sha256").write_text(f"{sha}  tests/{out.name}\n")
print(f"froze {len(rows)} tasks, sha256 {sha}")
