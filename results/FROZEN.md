# Frozen fresh held-out task set

`tests/tasks_fresh.jsonl` holds 3 NEW tasks for each of the first 49 seeds (147 tasks), written before any
trigger, category, synonym or weight was written or tuned. Its SHA-256 is in `results/tasks_fresh.sha256` and CI fails
if the file changes. Triggers are checked so they do not copy task text (`tests/test_repo.py`).

Frozen: 2026-12-07 ~9:55 PM ET, commit that adds this file.
