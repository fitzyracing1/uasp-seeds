"""Shared helpers for the uasp-seeds scripts. Uses uasp's own pipeline for every check."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from uasp.loader import load_seed_file
from uasp.lockfile import load_lockfile
from uasp.secure import SeedStore

ROOT = Path(__file__).resolve().parents[1]
SEEDS_DIR = ROOT / "seeds"
TASKS = ROOT / "tests" / "tasks.jsonl"
TASKS_FRESH = ROOT / "tests" / "tasks_fresh.jsonl"
FRESH_SHA = ROOT / "results" / "tasks_fresh.sha256"
BATCHES = ROOT / "results" / "batches.json"
CSV = ROOT / "results" / "walls.csv"
TIMINGS = ROOT / "results" / "timings.json"
FP_RAW = ROOT / "results" / "scanner_fp_raw.json"
TRUST = ROOT / "uasp-trust.json"
LOCK = ROOT / "uasp.lock"


def seed_files() -> list[Path]:
    return sorted(SEEDS_DIR.rglob("*.seed.json"))


def read_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def read_tasks() -> list[dict]:
    if not TASKS.exists():
        return []
    return [json.loads(line) for line in TASKS.read_text().splitlines() if line.strip()]


def read_fresh_tasks() -> list[dict]:
    if not TASKS_FRESH.exists():
        return []
    return [json.loads(line) for line in TASKS_FRESH.read_text().splitlines() if line.strip()]


def read_batches() -> dict[str, list[str]]:
    return read_json(BATCHES, {})


def clean_store() -> SeedStore:
    """A SeedStore that sees only the repo's trust file (no bundled seeds, no .uasp/ copies)."""
    return SeedStore(tempfile.mkdtemp(prefix="uasp-seeds-"), trust_path=TRUST, include_bundled=False)


def load_and_verify(files: list[Path] | None = None):
    """Load every seed and run uasp's full verdict (signature, trust, lock, scan).

    Returns (verdicts_by_id, lock). Raises on malformed files.
    """
    store = clean_store()
    lock = load_lockfile(LOCK)
    verdicts = {}
    for f in files if files is not None else seed_files():
        loaded = load_seed_file(f)
        loaded = type(loaded)(loaded.seed, loaded.document, str(f.relative_to(ROOT)))
        verdicts[loaded.seed.seed_id] = store.evaluate(loaded, lock)
    return verdicts, lock
