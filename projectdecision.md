# Project log

Everything done in this project, in order: decisions, commands, files moved, code written, problems found and fixed.
New entries go at the bottom. The short list of key decisions for the report lives in `docs/decision_log.md`.

Who: **You** = done on your Mac. **Claude** = done by Claude in its workspace.

---

## 12 Oct 2026 — Planning

### 1. Brief understood (Claude)
Goal: turn the Twitter customer-support dataset into an AI agent for one brand that (1) classifies intent, (2) drafts a grounded reply, (3) decides auto-handle vs escalate with a reason, and then **prove** it can be trusted. Deliverables: runnable repo (reproduce in under 15 minutes), 150–250 hand-labelled golden examples, evaluation harness with an LLM judge validated against a human, report of at most 6 pages, decision log.

### 2. Plan, design and architecture written (Claude)
Written in the claude.ai doc "Twitter Support Agent — Plan, Design & Architecture". Key choices:
- Effort split about 30% system, 70% data, labelling and evaluation.
- Agent = LLM classifier + retrieval of 5 similar past cases + grounded drafter + three-layer escalation router.
- Baselines: B0 trivial, B1 TF-IDF + logistic regression with nearest-neighbour reply, B2 LLM without retrieval.
- Golden set: 200 cases from the newest 20% of data, labelled blind by you.
- Five phases with gates; the golden set is frozen before any tuning.

### 3. Reference repo reviewed (Claude)
Reviewed `JyotiS34/aabir-support-agent` (commit 284a2c0), another answer to the same brief for @AmazonHelp. Verdict: don't build on it.
- Its golden set is keyword-labelled, and escalation is derived from intent.
- Its headline numbers are typed constants, and its judge κ has no human data behind it.
- Six ideas borrowed, with credit in the README.
- New guards added to our plan: independence of gold labels, generated README numbers, failures counted as missing, provider-agnostic LLM client.

### 4. Tech stack chosen (Claude)
Python only, CPU only, no database, web framework or agent library. Phase 1 needs: pandas, pyarrow, PyYAML, fast-langdetect, pytest. Later phases add sentence-transformers, umap-learn, hdbscan, scikit-learn, scipy, anthropic/openai SDKs, Streamlit, matplotlib.

### 5. Extraction script written (Claude)
`extract_brand.py`: reads the 493 MB `twcs.csv` in chunks and keeps one brand's tweets, the customer tweets that mention it, and missing thread parents. Now at `scripts/extract_brand.py`.

---

## 13 Oct 2026 — Data acquisition (You)

### 6. Dataset downloaded and folder organised
Downloaded "Customer Support on Twitter" from Kaggle and unzipped into `TwitterAgent_Project/archive/`.
```
mkdir -p data/raw
mv archive/twcs/twcs.csv data/raw/
mv archive/sample.csv data/raw/
rm -r archive
mv ~/Downloads/extract_brand.py .
```

### 7. Virtual environment created
```
python3 -m venv .venv
source .venv/bin/activate
pip install pandas          # pandas 3.0.6, numpy 2.5.4
```

### 8. Brands listed
```
python extract_brand.py data/raw/twcs.csv --list-brands
```
Top brands by number of brand tweets: AmazonHelp 169,840 · AppleSupport 106,860 · Uber_Support 56,270 · SpotifyCares 43,265 · Delta 42,253 · Tesco 38,573 …

### 9. Brand choice: AmazonHelp shortlisted
Claude suggested Uber_Support to differ from the reviewed repo; you chose to keep AmazonHelp. Agreed, since what differentiates the project is the evaluation, not the brand.

### 10. Three candidate brands extracted
```
python extract_brand.py data/raw/twcs.csv --brand AmazonHelp     # 367,721 tweets (169,870 brand, 197,851 customer), 68 MB
python extract_brand.py data/raw/twcs.csv --brand AppleSupport   # 234,703 tweets (106,931 brand, 127,772 customer), 43 MB
python extract_brand.py data/raw/twcs.csv --brand SpotifyCares   #  90,417 tweets ( 43,271 brand,  47,146 customer), 16 MB
mv twcs_*.csv data/raw/
```

### 11. Compressed and uploaded to Claude
```
cd data/raw
gzip -k twcs_AmazonHelp.csv twcs_AppleSupport.csv twcs_SpotifyCares.csv   # 24 MB, 13 MB, 4.7 MB
cd ../..
```

---

## 13 Oct 2026 — Brand profiling (Claude)

### 12. Three brands compared (`scripts/profile_brands.py`, `make profile`)

| | AmazonHelp | AppleSupport | SpotifyCares |
| --- | --- | --- | --- |
| Opening customer messages | 78,132 | 78,174 | 27,163 |
| … answered | 76,799 | 74,613 | 26,068 |
| Replies that only redirect (keyword, approx.) | 37% | 59% | 48% |
| English openings | 91.5% | 98.9% | 99.7% |
| Replies with agent initials | 92% | 0% | 0% |

**Decision: AmazonHelp confirmed.** It has the least redirect-only replies, the most history and the widest problem mix. Things to handle: about 8.5% non-English openings; redirects go to chat or phone links rather than DMs; agent sign-offs like `^SC`.

---

## 13 Oct 2026 — Phase 1: repo and data pipeline (Claude)

### 13. Repo structure created
```
configs/default.yaml        paths, seed 42, thresholds
src/data/clean.py           mentions, URLs, HTML entities, sign-offs, part markers
src/data/pii.py             typed PII masking
src/data/threads.py         load tweets, rebuild threads, build cases
src/data/build.py           pipeline entry point + generated data report
scripts/extract_brand.py    moved from repo root
scripts/profile_brands.py   brand comparison from entry 12
tests/                      unit tests
Makefile                    setup, data, test, profile, clean
requirements.txt            pinned Phase 1 dependencies
.gitignore                  data, .env, .venv never committed
docs/decision_log.md        key decisions for the report
README.md
```

### 14. Language detector chosen
`fast-langdetect` with its bundled offline "lite" fastText model (the default model needs a download). About 0.01 s per message, deterministic.

### 15. First run, then a bug: only 22,354 threads instead of ~78,000
**Cause:** the code kept only root tweets containing the text "@AmazonHelp", but the dataset anonymises many brand handles to numbers (`@115821`).
**Fix:** a root counts if it names the brand **or** the brand replied in its thread. Result: 78,128 customer-initiated threads, 77,912 answered. A test was added with an anonymised-handle example.

### 16. Bug: split brand replies never merged (0 merged)
Investigated real examples: part 2 replies to the customer's tweet, while part 1 is often threaded to a different tweet and timestamped after part 2.
**Decision:** don't merge. Flag the reply as partial (`brand_reply_is_partial`), and strip markers in both orders and styles (`(1/2)^HR`, `^OG 1/2`, `[1/2]`). 5,303 first replies are flagged.

### 17. Bug: masking labels wrong
13-digit tracking numbers were tagged `<CARD>`, and unseparated phone numbers `<PHONE>`.
**Fix:** cards must be 16 digits or four groups of four; phones need `+` or separators; other long digit runs become `<NUMBER>`. Tests use the real examples.

### 18. Bug: Japanese counted as "too short"
Japanese has no spaces, so the word counter saw one word. **Fix:** check language before length.

### 19. Language threshold tuned from samples
At score 0.5, 1,168 English openings were dropped, including real requests ("Help my … won't switch on!" at 0.39). Below 0.2 they were French or German fragments. **Set `min_score: 0.2`.** Recovered about 850 English cases.

### 20. Final Phase 1 numbers (`make data`, ~15 s)

| Stage | Count |
| --- | ---: |
| Customer-initiated threads | 78,128 |
| … answered by the brand | 77,912 |
| Dropped: not English | 18,799 (ja 6,332 · es 4,073 · fr 3,141 · de 2,303 · pt 1,445 …) |
| Dropped: under 3 words | 321 |
| Dropped: held-out duplicate of training text | 15 |
| **Usable cases** | **58,801** |
| Train (to 24 Nov 2017 18:00 UTC) | 47,052 |
| Held-out pool (24 Nov – 3 Dec 2017) | 11,749 |

Also measured: median opening 19 words; median brand reply delay 11.6 minutes; 17,224 threads where the customer tweeted 3+ times; 17.9% of first replies only redirect (approximate); 2,444 order ids, 851 long numbers and 52 phone numbers masked.

**Note for the report:** the held-out pool is Black Friday / Cyber Monday week, so it may differ from the training period (more delivery and promotion issues).

### 21. Tests
9 unit tests pass (`make test`): cleaning, sign-offs and part markers, PII masking including real-data examples, short numbers kept, case building, mid-thread exclusion, anonymised handles.

### 22. Phase 1 reproduced on your Mac (You)
```
mv ~/Downloads/phase1_repo.zip .
unzip -o phase1_repo.zip && rm phase1_repo.zip
rm extract_brand.py
make setup                     # installed pyarrow 26.0.0, PyYAML 6.0.3, fast-langdetect 1.0.1, pytest 9.1.1
pip install --upgrade pip      # 26.2 -> 26.2.1
make data                      # 58,801 usable / 47,052 train / 11,749 held-out: identical to entry 20
make test                      # 9 passed
```
Gotcha: pasting `make data   # ~30 s` into zsh fails with "not enough directory stack entries", because zsh doesn't treat `#` as a comment by default and reads `~30` as a directory-stack reference. Paste commands without the trailing comments.

### 23. Repo named and pushed to GitHub (You)
Name chosen: **SupportAgentEval** (private for now; make public when finished). The local folder stays `TwitterAgent_Project`.
```
git init
git add .
git commit -m "Phase 1: data pipeline for AmazonHelp cases"
git branch -M main
git remote add origin https://github.com/<username>/SupportAgentEval.git
git push -u origin main
```

---

## 13 Oct 2026 — Phase 2a: intent discovery, hybrid (Claude)

### 24. Hybrid discovery chosen (You)
Claude's workspace can't download embedding models (Hugging Face is blocked there), so it proposed word-based topics only. You chose a **hybrid**: run both word-based and embedding methods on the same cases and compare them. Benefit: an intent that both methods find is robust; one that only one method finds needs a closer look.

### 25. Shared sample
8,000 training cases drawn with seed 42, saved to `data/processed/intent_sample.parquet`. Every method reads this file, so groupings can be compared case by case. Only training cases are used, never the held-out pool.

### 26. Method 1: TF-IDF + NMF topics (`src/intents/discover_tfidf.py`, run here)
Unigrams and bigrams, English plus brand-specific stopwords ("amazon", "help", "please"…), 20 topics: deliberately more than the final 8–12, because merging is easier than splitting. Each case goes to its strongest topic. Runs in about 7 seconds.
First look: Prime membership, worst customer service, cancel order, delivered-but-not-received, delivery date missed, refund waiting, package lost, account hacked/locked, wrong item, wasteful packaging, Prime shipping fees, pay balance/cashback. One large mixed topic (T12: app, Echo, Kindle, Alexa, 13% of cases) is where embeddings should help most.

### 27. Methods 2 and 3: embeddings (`src/intents/discover_embed.py`, runs on your Mac)
`all-MiniLM-L6-v2` sentence embeddings (Reimers & Gurevych, 2019), then:
- **KMeans**, k = 20: a full partition, like-for-like with NMF.
- **UMAP (10 dims) + HDBSCAN**: the BERTopic recipe (Grootendorst, 2022), leaving outliers unassigned. Uses scikit-learn's built-in HDBSCAN, to avoid compiling the separate `hdbscan` package on a Mac.
An `--encoder lsa` option swaps in TF-IDF + SVD vectors so the code path could be tested here without the model. Those test results were deleted and are never used.

### 28. Comparison step (`src/intents/compare.py`)
- Agreement scores: ARI and NMI between NMF and each embedding method.
- For each word-based topic, the embedding cluster holding most of its cases. Verdict: **robust** if ≥ 50% of the topic lands in one cluster, **partial** if ≥ 30%, otherwise **method-specific**. "Inside a broader cluster" is noted when that cluster also holds other topics, which hints at a merge.
- Fix made during testing: the first version also required the topic to make up 50% of the cluster, which wrongly called topics method-specific when the embeddings simply grouped more coarsely.
- Embedding clusters that no topic matched are listed separately.
- Outputs: `docs/intent_discovery.md` (report with real examples) and `docs/intent_naming_sheet.csv` (for you to fill in).
- Topic words for every method are computed the same way: class-based TF-IDF (c-TF-IDF, from BERTopic).

### 29. Tests and tooling
3 new tests (12 total): text preparation, overlap/verdict logic, topic-word extraction. New Makefile targets: `intents-tfidf`, `intents-embed`, `intents-report`, `intents` (all three). Requirements added: scikit-learn, umap-learn, sentence-transformers 5.x (pinned below 6 to stay on a known API).

---

## 13 Oct 2026 — Phase 2b: intent taxonomy locked

### 30. Embedding discovery run on your Mac (You)
```
mv ~/Downloads/phase2a_repo.zip .
unzip -o phase2a_repo.zip
rm phase2a_repo.zip
make setup
make test
make intents
zip -r phase2_results.zip docs/intent_discovery.md docs/intent_naming_sheet.csv data/processed/intents
```
- `make setup` installed torch 2.14.1, sentence-transformers 5.7.0, transformers 5.19.0, scikit-learn 1.9.1, umap-learn 0.5.12.
- 12 tests passed. MiniLM downloaded and embedded 8,000 messages in 19 s.
- KMeans: 20 clusters. HDBSCAN: 24 clusters, with 2,223 messages (28%) unassigned.
- Agreement: ARI 0.10 / NMI 0.23 (NMF vs KMeans); ARI 0.10 / NMI 0.27 (NMF vs HDBSCAN).
- Two harmless library warnings (UMAP `n_jobs`, HDBSCAN `copy`).

### 31. Discovery results reviewed (Claude)
**Finding:** neither method finds intents directly.
- Word topics group by surface words: T9 "time", T8 "ordered", T13 "received".
- Embeddings group by product or region: Kindle, Echo/Alexa, Fire TV, Prime Video seasons, Xbox pre-orders, Indian mobile purchases, Amazon India complaints.
- The two agree on the clean topics: Prime membership, account hacked/locked, refunds, worst-service complaints, wasteful packaging, delivered-but-missing.
- That explains the low ARI. **Conclusion:** the taxonomy is a human design of customer *needs*, with cluster evidence recorded for each intent. This goes in the report.

### 32. Taxonomy size: 12 proposed, 15 chosen (You + Claude)
Claude proposed 12 intents + `other`. You asked for 15 to reduce failures. Claude noted that more intents usually means more confusion between neighbours and fewer golden cases per intent (about 13 each at 200 cases), but better coverage and routing. The three additions were accepted because each changes the reply or the escalation:
- `courier_conduct`: driver behaviour, always escalated;
- `praise_thanks`: thanks with nothing outstanding, so it isn't pushed into `other` and towards escalation;
- `promotion_offer`: cashback, contests and offers, frequent in the Black Friday held-out week.

**Locked: 15 intents + `other`, taxonomy v1.**

### 33. Taxonomy frozen and labelling guide written (Claude)
- `src/intents/taxonomy.yaml`: the 16 ids with definition, default route (a first instinct only) and cluster evidence. Header says it is frozen; changes need a version bump and a log entry.
- `docs/labelling_guide.md`: four rules (need over mood; one primary intent, others go in `secondary_intent`; unclear → `other`; sarcasm counts as what it means), a precedence table for nine common overlaps, and two real examples plus one near-miss per intent.
- Every example is a real **training** message; the held-out pool was not looked at.
- Near-misses found while searching:
    - *"Thanks Amazon Prime got charging me £7.99…"* → billing (sarcasm);
    - *"Thank you for cancelling my order… please refund"* → refund;
    - *"cancel prime at this rate"* over late deliveries → delivery.
- `docs/intent_naming_sheet.csv`: each discovery group mapped to its intent, with notes. T9 maps to no single intent.
- `docs/intent_discovery.md`: the real MiniLM report from your Mac, now committed.
- New tests in `tests/test_taxonomy.py` (14 total): the taxonomy has 16 unique ids ending in `other`, and the guide has a section for every intent.

### 34. Coverage check, planned
`other` must stay under about 15%. This is measured when the dev set is labelled; if it's higher, the taxonomy gets one revision (v2) **before** the golden set is labelled.

### 35. Phase 2 pushed; README credits edited on GitHub (You)
You edited the README Credits section on GitHub and removed the line crediting `JyotiS34/aabir-support-agent`. The push was then rejected because GitHub had a commit your laptop didn't (`8f9fa03 Updated credits section in README.md`). Fixed with:
```
git fetch
git log --oneline main..origin/main
git pull --rebase
git push
```
Git merged both README edits without a conflict (pushed as `9acc64b`). Claude synced its copy of README to yours.
**Rule agreed:** from Phase 3 on, Claude sends only new and changed files, and names any file that would overwrite one of yours.
**Credit note:** nothing borrowed from that repo is in the code yet. If a borrowed idea is used later (rule signals passed into the escalation prompt, cost-weighted threshold picking, its failure list as hard-case seeds), the credit goes back in, because the brief requires citing borrowed ideas.

---

## 13 Oct 2026 — Phase 3a: escalation policy, golden/dev sampling, labelling app (Claude)

### 36. Escalation policy written before labelling (`docs/escalation_policy.md`)
The dataset has no escalation labels, so the written policy defines what "correct" means.
- One-line rule: escalate when an automatic public reply could cost money, safety, the account or reputation, or when the need is unclear.
- Seven reason codes, checked in order, first match wins: `legal_or_safety`, `account_security`, `money_dispute`, `conduct_complaint`, `repeat_contact`, `high_anger`, `unclear_need`; otherwise `none`.
- Boundary rules: mild frustration is not anger; asking about money is not a dispute; `praise_thanks` never escalates; when unsure, escalate and tick `unsure`.
- System-state reasons (`low_confidence`, `no_similar_case`, `draft_failed_checks`) were deliberately left out of the gold labels: they're router-only (Phase 4).
- The intent's default route is explicitly **not** the answer, which avoids the reviewed repo's mistake of deriving escalation from intent.

### 37. Golden and dev sampling (`src/golden/sample.py`, `make sample`)
- **Pool:** held-out cases only (24 Nov – 3 Dec 2017), excluding 221 cases whose brand reply is a partial "1/2" tweet → 11,528 cases.
- **Each set has three slices:**

| Set | Stratified random | Risk-enriched | Hard | Total |
| --- | ---: | ---: | ---: | ---: |
| Golden | 140 | 40 | 20 | 200 |
| Dev | 70 | 20 | 10 | 100 |

- **Stratified:** by word-topic (the same NMF model, refit and applied to the held-out pool), proportional to the pool with a floor of 3 per topic. Each case carries a weight, so results can be reweighted to natural traffic.
- **Risk:** a keyword list (hacked, fraud, sue, charged twice, worst, all-caps…). 1,212 of the pool match. This is a **sampling device only**: the agent's escalation rules must be written independently, and recall is reported separately on the stratified slice, so the enrichment can't flatter the headline.
- **Hard:** at most 6 words, mixed topics (purity < 0.35), or 4+ customer tweets in the thread. 4,344 match.
- Golden is drawn first, then dev from what's left: no overlap. Near-duplicates (TF-IDF cosine ≥ 0.85) are skipped; none were found.
- Each case gets a random display `order`, so the labeller never knows its slice.
- The script refuses to resample once a set has labels.
- Result: both sets cover all 21 topic groups (20 topics + unassigned).

### 38. Labelling app (`app/label.py`, `make label`)
- Streamlit, one case at a time.
- Fields follow the labelling guide: intent, secondary intent, unclear, sentiment −2…+2, should_escalate, reason, unsure, ideal action, notes.
- The brand's real reply is **hidden until you save**, so it can't anchor your label.
- Labels are appended to `data/golden/<set>_v1_labels.jsonl`; the latest save per case wins. You can stop and resume, or jump back to fix a case.
- The sidebar shows progress, the live `other` share against the 15% limit, and the escalation rate.
- Relabel mode: a fixed 40 golden cases, shown without earlier labels, saved to a separate file, for the self-agreement κ.
- Validation blocks: no intent; escalate with reason `none`; no-escalate with a reason; secondary equal to primary; empty ideal action.
- **Bug found by a simulated session:** after saving, the app jumped to the next case, so the brand reply never showed. Fixed: it stays on the saved case until **Next**.
- Label storage is in `src/golden/store.py`, separate from the UI so it can be tested.

### 39. Tests: 20 total
New: allocation (floor, total, capacity), all validation rules, append-only latest-wins storage, separate relabel file, fixed relabel sample, and the app rendering in dev and golden mode (Streamlit AppTest). `fit_nmf` was refactored out of `discover_tfidf.py` so sampling reuses the exact topic model; topic sizes are unchanged.

### 40. Sampling reproduced on your Mac; dev labelling started (You)
`make sample` printed the same summary as entry 37, and the case-ID fingerprints matched exactly (golden `3ac1848c7425`, dev `6cc961408d9b`). **The whole pipeline, from raw data to sampled cases, gives identical results on two machines.**
While labelling you noticed that openings often start mid-sentence (*"just delivered an item without any box…"*). Cleaning strips the leading @handles, which removes the sentence's subject ("@AmazonHelp just delivered…"). This is a known side-effect: read such cases as "Amazon…". Not changed, since it affects only readability.

### 41. Bug: app crashed on case #3 with an empty Notes field (Claude)
`AttributeError: 'NoneType' object has no attribute 'strip'`. This Streamlit version can return `None` instead of `""` for an untouched text box. **Fix:** treat `None` as empty for both text fields and when pre-filling a saved case. A regression check saved a case with `None` notes and reopened it without error. 20 tests pass. Labels already saved were not affected.

### 42. Escalation policy v1.1: delivered-but-not-received always escalates (You)
While labelling dev case #22 (*"notification says delivered… I've been home all day… where is it?"*) you wanted to escalate. Under v1 this matched #21, which you had labelled `no`, so a per-case "yes" would have made the two labels contradict each other. Two options were put to you:
- **A:** keep the policy;
- **B:** change it for all cases.

**You chose B.** Policy v1.1 adds to `money_dispute`: *a paid order marked delivered that the customer says they never received* always escalates, even a calm first report, because the customer has paid for goods they don't have and it may be theft or a false scan. Late-but-not-delivered orders are unchanged.
- `docs/escalation_policy.md`: updated, with a change-history table.
- `src/golden/store.py`: new labels are tagged `policy_version: "1.1"`.
- **Action:** dev case #21 relabelled to `yes` / `money_dispute` in the app.
- No golden labels exist yet, so the golden set is labelled entirely under v1.1.

**Lesson recorded:** labelling reveals policy gaps. Decide them once, write them down, and fix the earlier labels, rather than deciding per case.

---

## Next

- **You:** unzip Phase 3a, `make setup`, `make test`, `make sample` (check the summary matches entry 37), then `make label` and label the **dev** set first (100 cases).
- **Coverage gate:** if `other` > 15% on dev, taxonomy v2 before golden labelling.
- **Claude, in parallel:** Phase 4 agent code (LLM client with cache, classifier, retrieval, drafter, router) and baselines. Needs an API key (Groq free tier or Anthropic).
