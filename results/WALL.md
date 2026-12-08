# Where uasp's seed routing breaks (round 3: shortlist, then an LLM picks)

Round 1 (uasp `d9184db`) hit an accuracy wall at 49 seeds. Round 2 (uasp PR #2) improved the router but stayed under 85% on
fresh tasks. Round 3 adds **two-stage routing** ([uasp PR #3](https://github.com/fitzyracing1/uasp/pull/3), head `cb05c2e`):
a router shortlists K=5 seeds, then an LLM picker (here `grok-4.20-0309-non-reasoning`, temperature 0) chooses one.
The round 2 write-up is kept in `results/WALL_round2.md`. Every CI-replayable number is in `results/walls.csv` and is recomputed by
CI (`python scripts/benchmark.py --check`, offline, from recorded LLM replies in `results/picker_cache.jsonl`).

## Verdict

**With an embedding shortlist, two-stage clears the 85% line at every batch up to 124 seeds, so no accuracy wall was hit. I stopped at
124 seeds because the LLM-call budget was used up, not because a wall was hit.** Taken on the fresh set alone it is falling, though:
89.3% (25 seeds), 85.7% (49), 81.0% (74), 78.2% (99), 74.2% (124). The combined wall metric is held up by the newer batches' tasks,
which are easier (about 95% each). If the wall rule were applied to the fresh set alone it would have been hit at 99 seeds
(81.0% at 74 seeds, then 78.2%).

**With a keyword shortlist, two-stage never clears 85%** (69.3% to 75.5%): the shortlist drops the right seed for a quarter of tasks, and
the picker can't choose a seed it never sees.

Primary metric: top-1 on **fresh** (147 tasks frozen before any tuning) **plus each batch's own frozen tasks** (75 per batch, written and
hashed before that batch's triggers). Embedding rows are local only (`results/walls_embed.csv`; CI can't load the model, and CI does not
require them).

| seeds | batch | embedding two-stage, fresh + new (wall metric) | of which fresh | of which new batches | keyword two-stage, fresh + new | keyword router alone | embeddings alone | old router (0.2) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 25 | 1 | **89.3%** | 89.3% | n/a | 69.3% | 42.7% | 52.0% | 40.0% |
| 49 | 2 | **85.7%** | 85.7% | n/a | 70.8% | 50.3% | 60.5% | 31.3% |
| 74 | 3 | **86.5%** | 81.0% | 97.3% | 71.2% | 48.6% | 65.3% | 36.0% |
| 99 | 4 | **86.5%** | 78.2% | 94.7% | 71.7% | 50.8% | 67.7% | 40.7% |
| 124 | 5 | **86.6%** | 74.2% | 94.7% | 75.5% | 53.5% | 70.4% | 43.8% |

Top-3 for the embedding two-stage on the same set: 90.7%, 89.1%, 88.3%, 88.2%, 89.2%. Tuned (old) tasks, embedding two-stage top-1:
100%, 96.6%, 95.2%, 95.9%, 91.8%.

### Stage-one recall@K (fresh + new tasks; the ceiling for two-stage)

| seeds | embedding K=3 / 5 / 8 | keyword K=3 / 5 / 8 |
| --- | --- | --- |
| 25 | 82.7% / 90.7% / 93.3% | 64.0% / 72.0% / 74.7% |
| 49 | 81.6% / 89.8% / 93.9% | 67.3% / 73.5% / 78.2% |
| 74 | 83.3% / 88.7% / 92.3% | 69.8% / 73.4% / 78.8% |
| 99 | 83.8% / 88.5% / 91.9% | 71.0% / 73.1% / 78.8% |
| 124 | 85.8% / 89.5% / 92.7% | 72.6% / 77.7% / 81.7% |

A shortlist has no minimum score (a confidence threshold throws away candidates the picker could use). That one change took
embedding recall@5 on fresh from 81.6% to 89.8% at 49 seeds. I made it after seeing recall numbers on the fresh set, and it also helped on the
old set, so treat the fresh numbers as slightly less independent than before.

### Where the remaining errors are (124 seeds, embedding shortlist, 372 tasks, 50 misses)

- **39 of 50: the right seed was not in the shortlist** (recall@5 is 89.5%). The picker can't fix these. K=8 would raise recall to 92.7%
  at the cost of a longer prompt; I did not run K=8 through the LLM.
- **11 of 50: the picker chose wrongly or said NONE.** The picker's fallback rate (invalid or NONE, then the stage-one top-1) was 8.1%.
- Top confused pairs: `exam-question-generator` vs `learn-by-flashcards` (2), `git-conflict-resolver` vs `python-bug-triage` (2), then singles such as
  `blog-post-drafting` vs `social-post-drafting`.

Why fresh keeps falling while new batches stay high: the fresh tasks were written as paraphrases ("pack for Iceland" style), and every
new seed adds neighbours that crowd them out of the top 5. The new batches' tasks were frozen before their triggers but are plainly
phrased, and embeddings match them easily. I also wrote the seeds and tasks myself, so real accuracy is probably lower.

## Other walls

| wall | status |
| --- | --- |
| top-1 < 85% for 2 batches in a row (wall metric) | **not hit** for the embedding two-stage up to 124 seeds. Hit at 49 seeds for every keyword-only series |
| scanner false positives that can't be fixed | not hit: 2 raw false positives in 124 seeds (both fixed by rewording); batches 3 to 5 had none |
| picker latency over about 3 s per pick | not hit: mean 0.61 s per pick over all 2,856 recorded calls (p95 0.98 s, one 14 s outlier); per batch 0.50 to 1.10 s |
| load > 2 s or stage-one recommend > 50 ms | not hit: load 0.075 s at 124 seeds; keyword recommend 0.44 ms. Embedding recommend about 5 ms |
| > 30% near-duplicates in a batch | not hit: 0% in every batch (no pair over 0.6 Jaccard) |
| 500 seed cap | not reached (124) |
| **LLM budget (about 2,000 more calls)** | **why I stopped.** Each batch re-prompts every task whose shortlist changed (about 700 calls at 99 to 124 seeds) |
| disk | 92% on a shared box; this repo is about 2 MB |

Cost: about 2,470 characters of prompt per pick (roughly 600 tokens) at K=5. Total recorded picker calls: 2,856 (plus a handful of
untracked test calls); these are in the cache, which holds no key. Calls happen only with `--live`; CI replays the cache.

## Speed (synthetic, not real seeds; from round 2)

Stage one scales linearly: the keyword router takes about 3.5 ms per call at 1,000 seeds and about 18 ms at 5,000 (it crosses 50 ms at about 14,000);
load plus verify crosses 2 s at about 4,500 seeds. The picker adds one network round trip (about 0.5 s) regardless of library size, but its prompt grows
with K, not with the library.

## Caveats

- One author wrote the seeds, tasks and triggers. Tasks for each batch were frozen (SHA-256, CI-checked) before that batch's triggers and
  checked for overlap with them, but the same hand wrote both.
- The embedding two-stage rows cannot be replayed in CI (needs the MiniLM model). Their picker replies are in the same cache, and the keyword two-stage
  rows are replayed in CI.
- 372 untuned tasks at the end; one miss is 0.27 points. The 85.7% at 49 seeds was 126 of 147, one task above the line.
- Picker prompt and parsing were fixed after a dev run on the old tasks only (92.5% top-1 there) and never changed after the fresh run.
- The picker is the xAI API, `grok-4.20-0309-non-reasoning`. Results with another model will differ.

## Suggested next steps (not done)

1. Raise recall, the dominant error: try K=8 through the picker, a stronger embedder, or hybrid retrieval, and compare against the frozen sets.
2. Add a new frozen set of paraphrased tasks for the later batches; the fresh set is the only hard one and covers 49 of 124 seeds.
3. Use the picker's NONE answer: ask the user a clarifying question instead of falling back to the top-1.
4. Make the embedding benchmark replayable in CI (cache the shortlists) so the primary series is also checked there.
