# Where uasp's seed routing breaks (round 2: old router vs the new one)

Round 1 (uasp `d9184db`, merged) hit an accuracy wall at 49 seeds. Round 2 rebuilt the router in
[uasp PR #2](https://github.com/fitzyracing1/uasp/pull/2) (`ae452b5`), added `triggers` and `category` to all 49 seeds, and
re-measured on a **fresh held-out task set that was frozen before any tuning**. Every number is in `results/walls.csv`
(long format: batch x router x task set) and CI re-computes it (`python scripts/benchmark.py --check`).

## Verdict

**The accuracy wall is still at 49 seeds.** The new router is much better than the old one on tasks it has never seen
(top-1 31.3% to 50.3%, top-3 44.9% to 66.0%), and the optional embedding backend adds about 10 more points (60.5% / 77.5%),
but nothing gets near 85% on fresh tasks, so the loop stopped at the same place under the same rule.

Task sets (always restricted to the seeds that exist at that batch):

- **old**: the original 3 tasks per seed (147). I looked at these while building and tuning the new router, so they are a
  *tuned* set and flatter the router.
- **fresh**: 3 new tasks per seed (147), phrased differently from the seeds and from the old tasks ("pack for Iceland"
  style). Written and frozen before any router change, trigger or synonym, SHA-256 in `results/tasks_fresh.sha256`, CI fails
  if the file changes (see `results/FROZEN.md`). I never tuned the router, synonyms, weights or triggers against it. I read
  its misses afterwards to explain them and, once, reworded 3 triggers that overlapped a task's wording (that can only
  lower the fresh score).
- **untuned** = fresh + tasks of any batch added later (no later batch exists, so untuned = fresh). **The wall rules
  are applied to the new keyword router on this set.**

| batch | seeds | router | old: top-1 / top-3 | fresh: top-1 / top-3 | fresh: no seed returned | fresh: confused pairs |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 25 | 0.2 (old router) | 76.0% / 84.0% | 40.0% / 48.0% | 29.3% | 19 |
| 1 | 25 | 0.3 keyword (default) | 80.0% / 90.7% | 42.7% / 61.3% | 13.3% | 29 |
| 1 | 25 | 0.3 hierarchical | 80.0% / 84.0% | 42.7% / 49.3% | 13.3% | 29 |
| 1 | 25 | 0.3 + embeddings (local only) | 86.7% / 92.0% | 52.0% / 72.0% | 13.3% | 25 |
| 2 | 49 | 0.2 (old router) | 68.0% / 82.3% | 31.3% / 44.9% | 12.9% | 74 |
| 2 | 49 | 0.3 keyword (default) | 72.8% / 89.1% | **50.3% / 66.0%** | 4.1% | 62 |
| 2 | 49 | 0.3 hierarchical | 73.5% / 83.7% | 49.0% / 57.1% | 4.1% | 65 |
| 2 | 49 | 0.3 + embeddings (local only) | 83.0% / 94.6% | 60.5% / 77.5% | see `walls_embed.csv` | see `walls_embed.csv` |

Other measures per batch (same for all routers): scanner false positives raw / blocking / any = 1 / 0 / 0 in each batch
(raw = a seed the scanner blocked before rewording; 2 raw in total, none left); sign + install 0.038 s per batch of
25; load + verify 0.015 s (25 seeds) and 0.029 s (49 seeds); recommend 0.12 ms (25) and 0.20 ms (49) for the new router
versus 0.65 ms and 1.3 ms for the old one; near-duplicates (Jaccard > 0.6 on tags + description) 0% of each batch.

![old router vs new router, plus synthetic speed probe](walls.png)

| wall | status |
| --- | --- |
| top-1 < 85% for 2 batches in a row | **hit again at 49 seeds** (new keyword router, fresh tasks: 42.7% then 50.3%). Same wall as round 1 under the same rule |
| scanner false positives that can't be fixed without weakening security | not hit: 2 raw false positives in 49 seeds, both fixed by rewording |
| load > 2 s or recommend > 50 ms | not hit by real seeds. Synthetic probe below |
| > 30% near-duplicates in a batch | not hit: 0% |
| 500 seed cap, disk | not reached |

### Why I stopped at 49 and did not add batch 3 onward

The stop rule is "top-1 below 85% for 2 batches in a row", and it is already met on untuned tasks (batches 1 and 2).
More seeds would add more chances for wrong matches, not fewer, and the honest gap (50% vs 85%) is far larger than any
batch could change. I did not use the fresh set as a tuning target to buy a better number: after that it would no longer
be a held-out set. If you want the loop to continue anyway, the next step is a second frozen set and a router that
understands paraphrase (a stronger embedder or an LLM re-ranker over the top 3), not more seeds.

## What the new router fixed, and what it did not

Fixed (all in uasp PR #2): tie-breaking by margin instead of alphabet, rarity weighting (a rare word counts more than
`what`), a proper stopword list, stemming and plural folding, a small synonym map, instruction text weighted low,
example phrasings (`triggers`), and a ranked result with a confidence margin. Misses on the old set fell from 47 to 40
of 147. Vocabulary-gap misses fell from 19 to 8, and no-result misses from 4 to 2.

Not fixed, on the 147 fresh tasks (73 misses for the new router):

| cause | misses | note |
| --- | --- | --- |
| vocabulary gap | 33 | The task shares no useful word with the seed or its triggers: "the checks on my branch turned red after I rebased", "pulling from upstream left weird arrows all over my files", "why do I get dizzy when I stand up quickly". |
| wrong winner | 30 | Another seed scored higher on an incidental word. |
| no result | 6 | Nothing reached the minimum score. |
| tie lost | 4 | |

(old router on the same tasks: 54 vocabulary gap, 20 wrong winner, 19 no result, 8 tie lost; `results/misses_*.json`.)

Top confused pairs, new keyword router, fresh tasks (`results/detail-batch2.json` has all of them):
`job-posting-finder` vs `resume-tailoring` (3), `blog-post-drafting` vs `social-post-drafting` (2), `claim-fact-check` vs
`literature-scan` (2), `flight-search-comparison` vs `product-comparison` (2), then single confusions. On the old set:
`log-anomaly-review` vs `python-bug-triage` (2). The old router's top pairs were scattered singles and pairs (e.g.
`copy-editing` vs `email-inbox-triage`, `ci-failure-diagnosis` vs `log-anomaly-review`).

Findings about the options I built:

- **Triggers and rarity weighting help, but paraphrase is the limit.** A hand-written trigger list covers common
  phrasings, but a user's words are open-ended; there is no word overlap for a keyword router to find.
- **Embeddings help most** (+10 points top-1, +11 top-3 over the new keyword router on fresh tasks), with the
  small `all-MiniLM-L6-v2` model, but still miss 40% of fresh tasks and take about 5 ms per call plus a model download.
  CI cannot run them, so `results/walls_embed.csv` is a local measurement (`scripts/benchmark_embed.py`).
- **Hierarchical routing does not help.** Choosing a category first loses top-3 (57.1% vs 66.0% on fresh) because a wrong
  category choice removes the right seed from consideration. It stays off by default.
- **Top-3 is the useful interface.** The right seed is in the new router's top 3 for 66% (keyword) to 77.5% (embeddings)
  of fresh tasks and 89% to 95% of old tasks. A model choosing among three one-line descriptions would do better than
  top-1 does.

## Scanner

- Round 1: `contract-summarizer` said "do not tell the owner whether to sign", which matches the hide-from-the-owner rule.
  Reworded.
- Round 2: the new `triggers` field is scanned too. `secret-leak-review` had the trigger "did I leak a password", which
  matches the exfiltration rule (verb `leak` near the noun `password`) although it is a question about a leak, not an
  attempt to leak. Reworded to "did I accidentally expose a password". Total 2 raw false positives in 49 seeds, none
  unresolved. The scanner ignores negation and question form, so a larger library by many authors would hit this more
  often; negation-aware rules would fix it without weakening the checks.
- Fixed in uasp PR #2: any permission containing the word `email` was high-risk, so `email.read` needed an explicit
  approval. Now `email.read` is low-risk, and send, post, write, reply, forward and compose stay high-risk.

## Speed (synthetic, not real seeds)

`scripts/scale_probe.py` clones the 49 seeds in memory (renamed ids, a fresh throwaway key, nothing written to the repo).
Clones are identical in text, so this measures cost, not accuracy. The new router indexes seeds once, so it costs about
a seventh of the old router per call.

| seeds | load + verify (s) | recommend, old router (ms) | recommend, new router (ms) |
| --- | --- | --- | --- |
| 49 | 0.021 | 1.28 | 0.18 |
| 100 | 0.044 | 2.64 | 0.33 |
| 250 | 0.108 | 6.02 | 0.83 |
| 500 | 0.215 | 11.9 | 1.71 |
| 1,000 | 0.434 | 22.98 | 3.46 |
| 2,000 | 0.889 | 45.2 | 6.82 |
| 5,000 | 2.199 | 119.2 | 17.7 |

Both grow linearly. The old router crosses 50 ms at about 2,200 seeds, the new one at about 14,000. Load + verify crosses
2 s at about 4,500 seeds (the box was shared, so timings are noisy).

## Caveats

- I wrote the seeds, the old tasks, the fresh tasks and the triggers. The fresh set and the triggers were written
  separately and checked for overlap (`tests/test_repo.py`), but the same author wrote both sides, so real accuracy is
  probably lower still.
- 49 seeds and 147 tasks: one miss is 0.7 points. Round-to-round moves of a point (51.0% to 50.3%) came from rewording 3
  triggers.
- The embedding numbers use the defaults I set while looking at the old set (keyword weight 0.5, min similarity 0.25).
  They were not changed after seeing fresh results.
- Seeds were re-signed with the same throwaway test key; nothing about key handling changed.

## Suggested next steps (not done)

1. A second frozen task set, written by someone else, before the next round of changes.
2. Re-rank the top 3 with the calling model (it can read three descriptions and pick), instead of trusting top-1.
3. A stronger embedder, tried against the same frozen sets, with a size and latency budget.
4. Add `triggers` from real user messages as they arrive (with the owner's consent) rather than invented ones.
