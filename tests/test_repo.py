"""Repo-level checks: every seed is signed, trusted, locked and clean; tasks are well formed."""
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import DETERMINISTIC, measure_batch, verify_all  # noqa: E402
from pickerlib import CachedPicker  # noqa: E402
from common import (FRESH_SHA, TASKS_FRESH, TIMINGS, load_and_verify, read_batches, read_fresh_tasks,  # noqa: E402
                    read_json, read_tasks, seed_files)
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
            assert not is_high_risk(perm), (sid, perm)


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


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def test_fresh_task_set_is_frozen_and_complete(verdicts):
    assert hashlib.sha256(TASKS_FRESH.read_bytes()).hexdigest() == FRESH_SHA.read_text().split()[0]
    counts = Counter(t["seed_id"] for t in read_fresh_tasks())
    assert set(counts) >= set(batch_ids(1, 2)) and set(counts.values()) == {3}


def batch_ids(*batches):
    m = read_batches()
    return [sid for b in batches for sid in m[str(b)]]


def test_every_seed_has_category_and_triggers(verdicts):
    for sid, v in verdicts.items():
        seed = v.loaded.seed
        assert seed.category, sid
        assert 4 <= len(seed.triggers) <= 12, sid


def test_triggers_do_not_copy_held_out_task_text(verdicts):
    """A trigger must not be a held-out task (or contain one), and must not nearly repeat one."""
    tasks = read_tasks() + read_fresh_tasks()
    for t in tasks:
        task_words = set(_norm(t["task"]).split())
        seed = verdicts[t["seed_id"]].loaded.seed
        for trig in seed.triggers:
            n_trig, n_task = _norm(trig), _norm(t["task"])
            assert n_task not in n_trig, (t["id"], trig)
            if len(n_trig.split()) >= 4:  # very short phrases like 'proofread this' are naturally contained in tasks
                assert n_trig not in n_task, (t["id"], trig)
            words = set(n_trig.split())
            assert len(words & task_words) / len(words | task_words) < 0.7, (t["id"], trig)


def test_benchmark_reproduces_logged_results(verdicts):
    batches, old, fresh, timings = read_batches(), read_tasks(), read_fresh_tasks(), read_json(TIMINGS, {})
    rows = list(csv.DictReader((ROOT / "results" / "walls.csv").open()))
    logged = {(r["batch"], r["router"], r["taskset"]): r for r in rows}
    seen = set()
    picker = CachedPicker()  # replays recorded LLM replies; no network, no key
    for b in range(1, len(batches) + 1):
        has_two = any(k[0] == str(b) and k[1] == "twostage" for k in logged)
        got_rows, _ = measure_batch(b, verdicts, batches, old, fresh, timings, picker=picker if has_two else None)
        for got in got_rows:
            k = (str(got["batch"]), got["router"], got["taskset"])
            seen.add(k)
            for col in DETERMINISTIC:
                if got.get(col, "") == "" and logged[k].get(col, "") == "":
                    continue
                assert float(got[col]) == pytest.approx(float(logged[k][col])), (k, col)
    assert seen == set(logged)


def test_no_private_key_material_committed():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [f for f in tracked if re.search(r"\.(key|pem)$", f)]
    for f in tracked:
        if f.endswith((".png",)) or f == "tests/test_repo.py":
            continue
        assert "BEGIN PRIVATE KEY" not in (ROOT / f).read_text(errors="ignore"), f
