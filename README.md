# uasp-seeds

A library of signed, ready-to-use seeds for [uasp](https://github.com/fitzyracing1/uasp), plus a benchmark that
finds where uasp's router stops being able to pick the right seed.

**Result (round 3): shortlist, then an LLM picks.** With uasp's new two-stage router (an embedding shortlist of 5, then
`grok-4.20-0309-non-reasoning` chooses), top-1 on fresh tasks plus each batch's frozen tasks stays at 86% to 89% up to **124 seeds**
(89.3%, 85.7%, 86.5%, 86.5%, 86.6%), so no accuracy wall was hit and I stopped when the LLM budget ran out. The keyword router alone is
at 53.5% (old router 43.8%), and a keyword shortlist caps two-stage at about 75%. On the hard fresh set alone, two-stage falls from 89.3% to
74.2% as the library grows, so the next problem is shortlist recall. See [results/WALL.md](results/WALL.md) and the chart
[results/walls.png](results/walls.png). Round 2's write-up is in [results/WALL_round2.md](results/WALL_round2.md).

![routers compared over the batches, with the two-stage curves](results/walls.png)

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
pip install git+https://github.com/fitzyracing1/uasp@cb05c2e   # head of uasp PR #3 (unmerged), see note below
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

> **Pinned to an unmerged commit.** This repo needs uasp 0.4 (two-stage routing and `shortlist()`), which exists only in
> [uasp PR #3](https://github.com/fitzyracing1/uasp/pull/3), pinned here at `cb05c2e` (CI and the install line above).
> **After that PR is merged, repin to the merge commit on `main`** (edit `.github/workflows/ci.yml` and this README).
> For the optional embedding router: `pip install "uasp[embed] @ git+https://github.com/fitzyracing1/uasp@cb05c2e"`.

**Two-stage measurements.** `python scripts/benchmark.py --check` (what CI runs) replays the recorded LLM replies in
`results/picker_cache.jsonl` offline: no network, no API key. The embedding rows (`results/walls_embed.csv`,
`scripts/benchmark_embed.py`) need `uasp[embed]` and are **local only; CI does not require them**. New LLM calls need
`--live` and a key in `$XAI_API_KEY` (never stored in the repo).

## Layout

| Path | What |
| --- | --- |
| `seeds/<domain>/*.seed.json` | 124 signed seeds across 38 domains, each with `category` and `triggers` |
| `tests/tasks.jsonl` | 3 held-out user-style tasks per seed (147), kept apart from the seeds. Used while tuning the 0.3 router |
| `tests/tasks_batchNN.jsonl` | 3 held-out tasks per seed of batches 3 to 5 (75 each), frozen before that batch's triggers (hash in `results/tasks_batchNN.sha256`, CI-checked) |
| `tests/tasks_fresh.jsonl` | 3 more per seed (147), frozen before any tuning (hash in `results/tasks_fresh.sha256`, CI-checked) |
| `uasp.lock` | sha256, version and signer pin for every seed |
| `uasp-trust.json` | trust store holding the test key's public half |
| `scripts/benchmark.py` | verifies every seed with uasp's pipeline and measures routing (`--check` re-runs it in CI) |
| `scripts/sign_and_lock.py` | sign a batch with a key and pin it in `uasp.lock` |
| `scripts/benchmark_embed.py` | optional local measurement of the embedding router, alone and as the shortlist of two-stage (`uasp[embed]`, not run in CI) |
| `scripts/pickerlib.py`, `freeze_batch_tasks.py` | response-caching LLM picker (cache holds no key); freezes a batch's tasks with a SHA-256 |
| `results/picker_cache.jsonl` | every recorded LLM pick (task, candidate ids, reply, latency); lets CI replay two-stage offline |
| `scripts/analyze_misses.py`, `scale_probe.py`, `chart.py` | why misses happen, synthetic speed probe, the chart |
| `results/walls.csv` | one row per batch x router x task set: accuracy, confusions, scanner false positives, timings, duplicates, wall verdict |
| `results/walls_embed.csv` | the same for the embedding router (local only) |
| `results/WALL.md` | old router vs new router, what broke and why, next steps |

CI (Python 3.10 to 3.13) installs uasp at the pinned commit, verifies every seed's signature, trusted signer, lock pin
and scanner result, re-runs the benchmark and checks it reproduces `results/walls.csv`, then runs the repo tests.

## Licence

Copyright (c) 2026 Joshua Almeida. All rights reserved. Patent pending consideration. See [LICENSE](LICENSE).
