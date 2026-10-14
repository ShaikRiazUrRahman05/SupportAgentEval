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

9. **Hybrid intent discovery: word topics and embeddings must agree.** TF-IDF + NMF and MiniLM embeddings (KMeans, UMAP + HDBSCAN) run on the same 8,000 training cases; a candidate intent is trusted when both methods group its cases together. This guards against intents that are artefacts of one method, such as word topics splitting synonyms or embedding clusters grouping by tone instead of problem.
10. **Over-cluster, then merge by hand.** 20 groups per method for a final 8–12 intents: merging two clear groups is easy, but splitting a mixed one means starting over.
11. **The taxonomy is designed around customer needs, with cluster evidence, not read straight off a clustering.** Word topics grouped by surface words and embeddings by product or region (ARI 0.10 between them); only where they agreed were the groups intents. Each of the 16 intents in `src/intents/taxonomy.yaml` lists the clusters that support it.
12. **15 intents + `other`, not 8–12.** Three extra intents (`courier_conduct`, `praise_thanks`, `promotion_offer`) each change the reply or the routing. The cost is about 13 golden cases per intent, so per-intent scores carry wide intervals; this is stated in the report.
13. **Labelling rules written before labelling.** Need over mood; one primary intent; unclear → `other`; sarcasm counts as what it means; a precedence table for nine overlaps. Every example in the guide comes from training data only.
14. **Escalation policy written as a document before any labelling.** Seven ordered reason codes plus `none`, applied per case. The intent's default route is not the label, and system-state reasons (low confidence, no similar case) are not gold labels.
15. **Golden set = 140 stratified + 40 risk-enriched + 20 hard, from the held-out pool only.** Pure random sampling would yield too few escalations to measure recall. Enrichment uses a keyword list that is *not* the agent's rule set; headline recall is also reported on the stratified slice alone and reweighted to natural traffic.
16. **Labelling is blind.** The brand's real reply appears only after saving; the case's slice is never shown; model suggestions don't exist yet and will stay hidden. 40 golden cases are relabelled later for a self-agreement score.
17. **Policy gaps found while labelling are fixed in the policy, not case by case.** Example: "marked delivered but not received" now always escalates as `money_dispute` (v1.1), and the one earlier dev label was corrected to match. The policy carries a change history, and each label records the policy version it was made under.

## Candidates from the plan and repo review (to confirm when built)

- Escalation router as three layers (rules, LLM flag, confidence gate); recall is the metric protected.
- README numbers generated from the results file and checked by a test.
- LLM failures counted as missing, never given default scores.
- Judge from a different model than the drafter; rubric tuned on 20 human-rated cases, reported on 40 others.
