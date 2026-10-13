# Decision log

The non-obvious decisions, and why. This becomes the 10–15 item deliverable; candidates are trimmed at the end.
The full chronological history (commands, files, fixes) is in `../projectdecision.md`.

## Made so far

1. **Brand = @AmazonHelp, chosen on reply content, not just volume.** Of the three brands profiled, it had the lowest share of brand replies that only redirect (37% vs 59% AppleSupport, 48% SpotifyCares, keyword measure), so there is more real resolution content to ground drafts on. Volume (78k opening messages) and problem variety were secondary reasons. `scripts/profile_brands.py`.
2. **The unit of work is a case, not a tweet.** A case is the customer's opening message (their consecutive tweets before the brand's first reply, merged) plus that first reply. Mid-thread customer tweets ("yes I did that already") are never treated as new requests.
3. **A thread counts as addressed to the brand if it names the brand or the brand replied in it.** The dataset anonymises many brand handles to numbers (`@115821`), so filtering on the literal "@AmazonHelp" kept only 22k of 78k real threads. Found by checking the count against the profile.
4. **Split brand replies ("1/2", "2/2") are flagged, not merged.** In this dataset the two parts are often threaded to different tweets with inconsistent timestamps, so pairing them is unreliable. 5,303 first replies (9%) are partial; retrieval and golden-set sampling can exclude them.
5. **Time-based split, not random.** Oldest 80% of cases (to 24 Nov 2017) form the retrieval index and training data; newest 20% (24 Nov – 3 Dec 2017) are the only pool for the golden and dev sets. This prevents leakage from the same outage or promotion week and mimics deployment. Side effect, to report: the held-out pool is Black Friday and Cyber Monday week.
6. **Language filter: English only, threshold set from samples.** fastText lite, accepting "en" at score ≥ 0.2. At 0.5, real English requests in shorthand were dropped ("Help my … won't switch on!" scored 0.39); below 0.2 the "English" detections were French or German fragments. Language is checked before length, because Japanese has no spaces and would otherwise be miscounted as "too short".
7. **PII masked with typed placeholders; short numbers kept.** Emails, order ids, cards, phones and long digit runs become `<EMAIL>`, `<ORDER_ID>` and so on; "40 seconds" or "3 days late" stay, because they carry meaning. Customer first names used by agents are **not** masked (needs NER; first names on public tweets): a known gap.
8. **Agent sign-off initials removed from reply text, kept as a flag.** 97% of replies end with initials like `^SC`. They identify individual agents and would teach the drafter to invent initials.

## Candidates from the plan and repo review (to confirm when built)

- Intents discovered by clustering then edited by hand, not taken from Banking77.
- Escalation as a written three-layer policy with reason codes; recall is the metric protected.
- Escalation labelled per case, never derived from intent (anti-pattern seen in the reviewed repo).
- README numbers generated from the results file and checked by a test.
- LLM failures counted as missing, never given default scores.
- Judge from a different model than the drafter; rubric tuned on 20 human-rated cases, reported on 40 others.
