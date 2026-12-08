# uasp-seeds

A library of signed, ready-to-use seeds for [uasp](https://github.com/fitzyracing1/uasp), plus a benchmark that
finds where uasp's router stops being able to pick the right seed.

**Result (round 2): the accuracy wall is still at 49 seeds, but the new router moves the numbers a lot.** On 147
fresh tasks that were frozen before any tuning, uasp's old router got 31.3% top-1 and the new default router gets
50.3% (top-3: 44.9% to 66.0%); the optional embedding backend reaches 60.5% / 77.5%. All of them are under the 85% line,
so the run stops where it did in round 1. See [results/WALL.md](results/WALL.md) and the chart
[results/walls.png](results/walls.png).

![old router vs new router](results/walls.png)

## Signed with a TEST key. Re-sign with your own.

Every seed here is signed with a **throwaway CI test key** (`ed25519:a9c174d604b16fef`). It is **not** Joshua Almeida's
key, and its private half is not in this repository. Before real use:

```bash
uasp keygen --out my-publisher.key                    # private key stays on your machine, 0600
python scripts/sign_and_lock.py --key my-publisher.key --all   # re-sign every seed and re-pin uasp.lock
# then replace the entry in uasp-trust.json with your public key
```

## Install and use

```bash
pip install git+https://github.com/fitzyracing1/uasp@ae452b5   # head of uasp PR #2, see note below
git clone https://github.com/fitzyracing1/uasp-seeds && cd uasp-seeds

# install (verify signature + trusted signer + scanner, pin in uasp.lock) and use a seed
for f in seeds/*/*.seed.json; do uasp install "$f" --trust uasp-trust.json; done
uasp recommend "find me remote python jobs" --trust uasp-trust.json
uasp export-skill job-posting-finder --trust uasp-trust.json --out ./skills   # save as a Grok Bot skill
uasp export-prompt job-posting-finder --trust uasp-trust.json                 # or paste into bot instructions
```

Seeds are guidance only. They grant no permissions, and every one says never to send, post, pay, apply or delete
without the owner's OK. With uasp PR #2 `email.read` is a low-risk permission, so no seed needs a high-risk approval. (On
uasp 0.2 the three seeds that declare `email.read` need `--approve-high-risk <seed>:email.read`.)

> **Pinned to an unmerged commit.** This repo needs uasp 0.3 (the new router, `triggers` and `category`), which exists
> only in [uasp PR #2](https://github.com/fitzyracing1/uasp/pull/2), pinned here at `ae452b5` (CI and the install line above).
> **After that PR is merged, repin to the merge commit on `main`** (edit `.github/workflows/ci.yml` and this README).
> For the optional embedding router: `pip install "uasp[embed] @ git+https://github.com/fitzyracing1/uasp@ae452b5"`.

## Layout

| Path | What |
| --- | --- |
| `seeds/<domain>/*.seed.json` | 49 signed seeds across 23 domains, each with `category` and `triggers` |
| `tests/tasks.jsonl` | 3 held-out user-style tasks per seed (147), kept apart from the seeds. Used while tuning the 0.3 router |
| `tests/tasks_fresh.jsonl` | 3 more per seed (147), frozen before any tuning (hash in `results/tasks_fresh.sha256`, CI-checked) |
| `uasp.lock` | sha256, version and signer pin for every seed |
| `uasp-trust.json` | trust store holding the test key's public half |
| `scripts/benchmark.py` | verifies every seed with uasp's pipeline and measures routing (`--check` re-runs it in CI) |
| `scripts/sign_and_lock.py` | sign a batch with a key and pin it in `uasp.lock` |
| `scripts/benchmark_embed.py` | optional local measurement of the embedding router (`uasp[embed]`, not run in CI) |
| `scripts/analyze_misses.py`, `scale_probe.py`, `chart.py` | why misses happen, synthetic speed probe, the chart |
| `results/walls.csv` | one row per batch x router x task set: accuracy, confusions, scanner false positives, timings, duplicates, wall verdict |
| `results/walls_embed.csv` | the same for the embedding router (local only) |
| `results/WALL.md` | old router vs new router, what broke and why, next steps |

CI (Python 3.10 to 3.13) installs uasp at the pinned commit, verifies every seed's signature, trusted signer, lock pin
and scanner result, re-runs the benchmark and checks it reproduces `results/walls.csv`, then runs the repo tests.

## Licence

Copyright (c) 2026 Joshua Almeida. All rights reserved. Patent pending consideration. See [LICENSE](LICENSE).
