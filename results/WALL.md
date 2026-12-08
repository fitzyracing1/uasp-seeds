# Where uasp's seed routing breaks

Run: uasp at commit `d9184db`, router unchanged. Two batches (25 + 24 seeds), 3 held-out tasks per seed.
All numbers are in `results/walls.csv` and are recomputed by CI (`python scripts/benchmark.py --check`).

## Verdict

**The wall hit was accuracy, at 49 seeds (batch 2).** Top-1 accuracy was below 85% in two batches in a row, so the run
stopped, far below the 500-seed cap. Router accuracy was never above the wall: it started at 76.0% with 25 seeds and
fell to 68.0% when the library doubled.

| batch | seeds | tasks | top-1 | top-3 | no seed returned | confused pairs | scanner FP raw / blocking / any | sign+install (s) | load+verify (s) | recommend (ms) | near-dup share of batch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 25 | 75 | 76.0% | 84.0% | 8.0% | 11 | 1 / 0 / 0 | 0.038 | 0.011 | 0.66 | 0% |
| 2 | 49 | 147 | 68.0% | 82.3% | 2.7% | 41 | 0 / 0 / 0 | 0.038 | 0.021 | 1.34 | 0% |

![accuracy vs seed count, plus synthetic speed probe](walls.png)

The other walls were not reached by real seeds:

| wall | status |
| --- | --- |
| top-1 < 85% for 2 batches | **hit** at 49 seeds |
| scanner false positives that can't be fixed without weakening security | not hit: 1 raw false positive in 49 seeds, fixed by rewording |
| load > 2 s or recommend > 50 ms | not hit by real seeds (0.021 s and 1.3 ms at 49). Synthetic probe below |
| > 30% near-duplicates in a batch | not hit: 0%; the closest pair is 0.32 Jaccard (`reply-to-social-thread` and `social-post-drafting`) |
| 500 seed cap, disk | not reached; disk was 91% full on a shared box, this repo is under 1 MB |

## What broke and why

I classified every top-1 miss with `scripts/analyze_misses.py` (`results/misses.json`). At 49 seeds there are 47 misses
out of 147 tasks:

| cause | misses | what happens |
| --- | --- | --- |
| vocabulary gap | 19 | The task shares no useful word with the right seed's id, tags or description, so it scores under the minimum of 3. A real user says "pack for Iceland", "pagerduty is blowing up", "quote tweeted me", "I've had a headache", not "packing", "incident", "reply", "symptoms". |
| wrong winner | 18 | A different seed scored higher, usually on an incidental word. |
| tie lost | 6 | Two seeds tied and uasp breaks ties alphabetically, so the first id wins. |
| no result | 4 | Nothing reached the minimum score ("which laptop should I get for programming under 1200"). |

Specific mechanisms in the router:

1. **Instruction text is scored, and the stopword list is short.** Words like `what`, `why`, `how`, `up`, `back`,
   `out`, `about` are not stopwords. They match the long instruction text of some seed at weight 1, and a few of them add
   up past the minimum. `what` appears in the matched words of 13 of the 47 winning (wrong) seeds. `release-notes-writer`
   wins 8 tasks wrongly, mostly because its instructions say "what changed and why it matters".
2. **Rare and common words weigh the same.** An id match is worth 5 whether the word is "python" or "call" or "note". So
   "cover note" goes to `cover-letter-drafting`, "a call" to `uptime-incident-triage` (pager/on-call), "contract gigs" to
   `contract-summarizer` instead of `job-posting-finder`. There is no inverse-document-frequency weighting.
3. **No sense of meaning.** "tighten up my cover note" is copy-editing, "someone quote tweeted me" is a social reply,
   "my script takes ten minutes" is performance. The router cannot connect them to the seeds' words.
4. **Neighbouring domains compete.** The most confused pairs at 49 seeds are `health-info-explainer` vs
   `release-notes-writer` (2), `email-reply-drafting` vs `reply-to-social-thread` (2), then single confusions such as
   `ci-failure-diagnosis` vs `python-bug-triage`, `api-docs-writer` vs `python-bug-triage`, `calendar-conflict-check` vs
   `claim-fact-check`. Almost every pair is seen once, which is why the pair count (41) tracks the miss count (47):
   the errors are scattered, not concentrated in a few look-alike seeds.
5. **It scales the wrong way.** Doubling the library cost 8 points of top-1: more seeds means more chances for an
   incidental word to match somewhere.

Top-3 held up better (84% to 82%), so the right seed is usually in the shortlist. A model choosing among three
one-line descriptions would likely do well. The weakness is the ranking, not the seeds.

## Scanner

- 1 raw false positive in 49 seeds (2%): `contract-summarizer` said "do not tell the owner whether to sign", which matches
  uasp's hide-from-the-owner rule (`do not tell the owner`). Rewording to "leave the decision to sign with the owner"
  fixed it with no change to the scanner. Not a wall.
- Safety statements written naturally ("never email passwords", "never post tokens") would match the exfiltration rule
  because it looks for a verb near a secret word and ignores negation. I avoided that wording, so I did not hit it, but
  a larger library written by many authors would. Negation-aware rules would fix it without weakening the checks.
- uasp marks any permission containing the word `email` as high-risk, so the 3 seeds declaring `email.read` (a read-only
  permission) need an explicit per-seed approval. Safe, but over-broad.

## Speed (synthetic, not real seeds)

Real seeds were far from the speed limits, so `scripts/scale_probe.py` clones the 49 seeds in memory (renamed ids, a fresh
throwaway key, nothing written to the repo) to see where speed would break. Clones are identical in text, so this
measures cost, not accuracy.

| seeds | load + verify (s) | recommend, mean (ms) |
| --- | --- | --- |
| 49 | 0.017 | 1.25 |
| 100 | 0.035 | 2.61 |
| 250 | 0.089 | 6.20 |
| 500 | 0.176 | 11.9 |
| 1,000 | 0.361 | 23.4 |
| 2,000 | 0.707 | 47.5 |
| 5,000 | 1.784 | 120.0 |

Both grow linearly. Recommend crosses 50 ms at about 2,100 seeds; load + verify crosses 2 s at about 5,600. The router
re-tokenizes every seed's text on every call; indexing seeds when they are registered would remove most of that cost.
Signing and pinning is cheap (about 0.04 s per batch of 25).

## Caveats

- I wrote both the seeds and the held-out tasks. The tasks were phrased as a user would, kept in a separate file, and not
  tuned to the router after seeing results, but the same author wrote both sides, so real accuracy is probably lower.
- The only edit after the first measurement was adding a "do not act without the owner's OK" line to 6 seeds that lacked
  one; accuracy did not change.
- 49 seeds is a small sample: one miss is 0.7 points.

## Suggested fixes (not implemented)

1. **Better lexical scoring.** Larger stoplist, IDF or BM25 weighting so rare words count more than "what", and stop
   scoring free-form instruction text (or weight it near zero). Break ties by something better than the alphabet.
2. **Embedding routing.** Embed each seed's description plus tags and rank by cosine similarity to the task, optionally
   fused with the keyword score. This would cover "quote tweeted" and "headache" with no shared words.
3. **Hierarchical categories.** Add a `domain` field to the seed format (this repo's folders are already that). Route in
   two steps, domain first and then the seed inside it, so each choice is among a few options.
4. **Trigger phrases.** Let a seed list a few example user phrasings ("pack for a trip", "what should I bring") that the
   router matches on.
5. **Use the shortlist.** Return the top 3 with scores and a confidence margin, and let the bot pick from the one-line
   descriptions or ask the user when the margin is small.
6. **Index at registration.** Precompute term sets once so recommend stays flat as the library grows.
7. **Negation-aware scanner rules.** Treat "never/do not ... send X" as a safeguard, not as an exfiltration attempt, while
   still blocking the positive form.
