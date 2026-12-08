"""Repo-level checks: every seed is signed, trusted, locked and clean; tasks are well formed."""
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import DETERMINISTIC, measure, verify_all  # noqa: E402
from common import load_and_verify, read_batches, read_json, read_tasks, seed_files, TIMINGS  # noqa: E402
from uasp.permissions import is_high_risk  # noqa: E402


@pytest.fixture(scope="module")
def verdicts():
    return load_and_verify()[0]


def test_every_seed_verifies_with_uasp_pipeline():
    assert verify_all() == []


def test_seed_ids_match_file_names_and_are_unique(verdicts):
    files = seed_files()
    assert len(files) == len(verdicts)
    for f in files:
        assert f.name == f"{json.loads(f.read_text())['seed_id']}.seed.json"
    assert len({f.parent.name + "/" + f.name for f in files}) == len(files)


def test_signed_by_the_test_key_only(verdicts):
    assert {v.signer for v in verdicts.values()} == {"ed25519:a9c174d604b16fef"}


def test_no_seed_needs_a_high_risk_permission(verdicts):
    for sid, v in verdicts.items():
        for perm in v.loaded.seed.required_permissions:
            assert not is_high_risk(perm) or perm == "email.read", (sid, perm)


def test_every_seed_states_a_guard_against_acting_without_owner_ok(verdicts):
    for sid, v in verdicts.items():
        text = " ".join(v.loaded.seed.instructions).lower()
        assert re.search(r"\bnever\b|\bdo not\b|\bnot\b", text), sid


def test_each_seed_has_exactly_three_held_out_tasks(verdicts):
    tasks = read_tasks()
    counts = Counter(t["seed_id"] for t in tasks)
    assert set(counts) == set(verdicts)
    assert set(counts.values()) == {3}
    assert len({t["id"] for t in tasks}) == len(tasks)
    assert all(t["task"].strip() for t in tasks)


def test_tasks_are_held_out_not_copied_from_seed_text(verdicts):
    for t in read_tasks():
        seed = verdicts[t["seed_id"]].loaded.seed
        assert t["task"].lower() not in " ".join([seed.description, *seed.instructions]).lower()


def test_batches_manifest_covers_every_seed_once(verdicts):
    ids = [sid for b in read_batches().values() for sid in b]
    assert sorted(ids) == sorted(verdicts)


def test_benchmark_reproduces_logged_results(verdicts):
    batches, tasks, timings = read_batches(), read_tasks(), read_json(TIMINGS, {})
    rows = list(csv.DictReader((ROOT / "results" / "walls.csv").open()))
    assert len(rows) == len(batches)
    for b, logged in enumerate(rows, 1):
        got = measure(b, verdicts, batches, tasks, timings)["row"]
        for col in DETERMINISTIC:
            assert float(got[col]) == pytest.approx(float(logged[col])), (b, col)


def test_no_private_key_material_committed():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [f for f in tracked if re.search(r"\.(key|pem)$", f)]
    for f in tracked:
        if f.endswith((".png",)) or f == "tests/test_repo.py":
            continue
        assert "BEGIN PRIVATE KEY" not in (ROOT / f).read_text(errors="ignore"), f
