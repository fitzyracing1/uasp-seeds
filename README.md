# uasp-seeds

A library of signed, ready-to-use seeds for [uasp](https://github.com/fitzyracing1/uasp), plus a benchmark that
finds where uasp's keyword router stops being able to pick the right seed.

**Result: the accuracy wall came first, at 49 seeds.** Top-1 routing accuracy was 76.0% at 25 seeds and 68.0% at
49 seeds, below the 85% line twice in a row, so the run stopped there. See [results/WALL.md](results/WALL.md)
and the chart [results/walls.png](results/walls.png).

![router accuracy vs seed count](results/walls.png)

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
pip install git+https://github.com/fitzyracing1/uasp@d9184db
git clone https://github.com/fitzyracing1/uasp-seeds && cd uasp-seeds

# install (verify signature + trusted signer + scanner, pin in uasp.lock) and use a seed
for f in seeds/*/*.seed.json; do uasp install "$f" --trust uasp-trust.json; done
uasp recommend "find me remote python jobs" --trust uasp-trust.json
uasp export-skill job-posting-finder --trust uasp-trust.json --out ./skills   # save as a Grok Bot skill
uasp export-prompt job-posting-finder --trust uasp-trust.json                 # or paste into bot instructions
```

Seeds are guidance only. They grant no permissions, and every one says never to send, post, pay, apply or delete
without the owner's OK. The three seeds that declare `email.read` need `--approve-high-risk <seed>:email.read`
(uasp treats any permission containing the word "email" as high-risk).

## Layout

| Path | What |
| --- | --- |
| `seeds/<domain>/*.seed.json` | 49 signed seeds across 23 domains |
| `tests/tasks.jsonl` | 3 held-out user-style tasks per seed (147), kept apart from the seeds |
| `uasp.lock` | sha256, version and signer pin for every seed |
| `uasp-trust.json` | trust store holding the test key's public half |
| `scripts/benchmark.py` | verifies every seed with uasp's pipeline and measures routing (`--check` re-runs it in CI) |
| `scripts/sign_and_lock.py` | sign a batch with a key and pin it in `uasp.lock` |
| `scripts/analyze_misses.py`, `scale_probe.py`, `chart.py` | why misses happen, synthetic speed probe, the chart |
| `results/walls.csv` | one row per batch: accuracy, confusions, scanner false positives, timings, duplicates |
| `results/WALL.md` | what broke and why, with suggested fixes (not implemented) |

CI (Python 3.10 to 3.13) installs uasp at the pinned commit, verifies every seed's signature, trusted signer, lock pin
and scanner result, re-runs the benchmark and checks it reproduces `results/walls.csv`, then runs the repo tests.

## Licence

Copyright (c) 2026 Joshua Almeida. All rights reserved. Patent pending consideration. See [LICENSE](LICENSE).
