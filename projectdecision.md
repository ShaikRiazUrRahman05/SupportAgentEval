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

### 43. Reply transparency design: AI vs human is visible to the customer (You + Claude)
While labelling you asked how a customer could tell an AI reply from a human one, given that the project's core decision is AI auto-reply vs escalation to a human. **Decision, for Phase 4:**
- **Auto-handled:** the AI's reply is sent and ends with a fixed automated sign-off (e.g. `^AI`), instead of a human agent's initials. Amazon's agents sign with initials (`^SC`), so the marker fits the brand's existing convention, and the agent can never impersonate a named human.
- **Escalated:** the AI immediately posts a short, safe **holding reply** ("Sorry about this, a member of our team will look into it and get back to you shortly"), and the case goes to a human with the AI's **draft** and the escalation reason. The human edits the draft, and the final reply carries the human's initials.
- **Evaluation impact:** both drafts are still judged against the labelled `ideal_action`. The holding reply is a fixed template, checked once, not scored per case. Labelling is unchanged.
- **Why:** transparency for customers (disclosure expectations for AI that interacts with people, e.g. the EU AI Act), no silence while a human works on an escalated case, and the AI never claims account-level specifics it can't see. Goes in the report's ethics and limitations section.

---

## 13 Oct 2026 — Phase 4: agent and baselines (Claude, while you label)

### 44. Keys and providers
- Your Claude subscription doesn't include API access; the API is billed separately with prepaid Console credits ([Anthropic support](https://support.claude.com/en/articles/9876003-i-have-a-paid-claude-subscription-pro-max-team-or-enterprise-plans-why-do-i-have-to-pay-separately-to-use-the-claude-api-and-console)).
- **Decision:** keys never go in chat. They live in a local `.env` (git-ignored; template in `.env.example`).
- Claude builds and tests everything here with an **offline mock LLM**; real runs happen on your Mac.
- Claude's workspace can reach Anthropic but not Groq.

### 45. LLM client (`src/llm/client.py`)
- Providers: Groq (OpenAI-compatible), Anthropic, and `mock` (offline, tests only; its outputs are git-ignored and never reported).
- **Disk cache:** every answer is stored in `cache/llm/<provider>__<model>.jsonl`, keyed by a hash of provider, model, prompts, temperature and max tokens.
    - Re-runs are free and resumable.
    - `--offline` replays the cache and fails on a miss, so reviewers can reproduce without a key.
- Retries with backoff on rate limits, and a 2.1 s gap between live calls.
- **Failures raise `LLMError` and are recorded per case. They are never replaced by a default answer.**

### 46. Agent (`src/agent/`)
- `rules.py` (layer 1): one pattern per escalation reason, in policy order, written from `docs/escalation_policy.md` and **independent of the golden sampler's risk list**. It's tested on 14 real messages from your dev labelling, including the v1.1 "notification saying delivered… it hasn't" case, which first failed and led to a wider pattern.
- `steps.py`, classify (layer 2): one LLM call returning intent, secondary intent, unclear, confidence 1–5, sentiment, should_escalate, reason and a rationale.
    - Its prompt is built from `taxonomy.yaml` plus whole sections of your labelling guide and escalation policy, so the model applies the same rules you do.
    - Invalid answers count as errors, not guesses.
- `retrieve.py`: index over 41,970 training cases with complete replies. MiniLM by default, TF-IDF as an offline fallback.
    - Search returns 5 neighbours and skips near-identical brand replies, so one template can't fill all five slots.
    - Tested: a "says delivered but never received" query returned five different real Amazon replies.
- `steps.py`, draft: one LLM call with the 5 examples, the brand voice and hard rules (use only facts in the message or examples; write `<URL>` for links; never ask for passwords; ≤ 280 characters; no signature).
- **Deterministic post-checks:** length; raw web addresses; requests for secrets; money amounts, timeframes and phone numbers that don't appear in the message or examples. On failure, one retry with the problems as feedback.
- `pipeline.py`, router: escalate if any layer fires, and record the first.
    - Layer 1: rules → a policy reason.
    - Layer 2: the LLM's flag.
    - Layer 3: `llm_error`, `low_confidence` (≤ 2 of 5), `novel_issue` (top similarity < 0.45, to be tuned on dev), or `draft_failed_checks`.
- **Output to the customer** (decision 18): auto → draft + ` ^AI`; escalated → the fixed holding reply now, with the draft kept for the human.

### 47. Brand voice measured, not assumed
On 41,970 complete training replies: median 101 characters, 48.7% apologise, **53.8% point to a link (<URL>)**, 34.4% ask a question, **only 0.9% say "DM"**. The plan's "DM-us problem" is, for this brand, really a **"link-to-help-page" problem**. Report note: a link reply can be correct while still not fixing anything.

### 48. Baselines (`src/baselines/simple.py`), same record shape as the agent
- **B0 trivial:** majority intent, the brand's most common reply (*"Sorry for the hassle. Please report this to our support team here: <URL> and we'll check this."*), never escalates. **B0-always:** escalates everything.
- **B1 simple:** TF-IDF + logistic regression **trained on your 100 dev labels** (no LLM labels needed, so no extra cost). The reply is the nearest training case's brand reply, and escalation uses layer-1 rules only. Because it's trained on dev, **B1 is only scored on golden.**
- **B2 LLM, no retrieval:** same classifier, draft without examples, router layers 1–2 only. It isolates the value of retrieval.
- Smoke test on golden with temporary fake labels (deleted right after): layer-1 rules alone escalate 35 of 200 golden cases.

### 49. Free-tier limits found before running
Groq free tier for `gpt-oss-120b`: 30 requests/min, 1,000/day, **8K tokens/min, 200K tokens/day** ([Groq rate limits](https://console.groq.com/docs/rate-limits)).
- The classify prompt was cut from about 4,100 to about 2,100 tokens: rule sections are extracted from the docs automatically and the worked examples dropped.
- B2 reuses the agent's cached classifications for free (same prompt, so a cache hit).
- Even so, agent + B2 on all 300 cases needs about 1.3M tokens, which is **6–7 days on the free tier**. A small paid tier is needed for the real runs.

### 50. Golden-set guard
`python -m src.agent.run --set golden` refuses to run without `--final`. Thresholds and prompts are tuned on dev only, and the golden set is run once.

**Tests: 44 passing** (rules on real messages, JSON parsing, cache hit and offline miss, draft checks, retry path, layer-1-over-layer-2, LLM failure → escalate `llm_error`, B2 without retrieval, prompt contains your rules).

### 51. Zero-cost decision: Groq free tier with prompt caching (You + Claude)
**You decided not to pay for anything.** Claude found that Groq's **cached prompt tokens don't count toward rate limits** and caching is automatic and free for `gpt-oss-120b` ([Groq prompt caching](https://console.groq.com/docs/prompt-caching)). Changes:
- **Draft prompt restructured:** the system prompt is now identical for every case (voice and rules); the retrieved examples moved to the user message. Both prompts now start with a long fixed prefix that Groq can cache.
- **Daily-limit handling:** a 429 that mentions a daily quota raises `DailyLimitReached`. The run stops cleanly after the last finished case, prints "run the same command again tomorrow", and marks the summary `complete: false`. Thanks to the disk cache, the next run continues without repeating any call.
- **Free local backup:** provider `ollama` (a model running on your Mac via Ollama, no limits, no key). Optional; it would be slower and weaker than gpt-oss-120b.
- **Expected effort:** about 300 counted tokens per classify call after caching, and about 900 per draft. Agent + B2 on all 300 cases fits in roughly **2–3 days of free quota**: one command per day, a few minutes of your time each.
- **Phase 5 judge, also free:** a Groq model from a *different* family than gpt-oss (e.g. Meta's Llama), so the judge isn't marking its own homework.

Tests: 46 passing (new: daily limit stops after one call with no retries; draft system prompt has no per-case content).

---

## 14 Oct 2026 — Dev set complete; checks before golden

### 52. Dev labels finished and checked (You + Claude)
All 100 dev cases labelled (some saved several times; the latest save counts).
- **Coverage gate passed:** `other` = 11% (limit 15%). Taxonomy v1 stays.
- Escalate share 53%: even a perfect agent could auto-handle at most about half of this Black Friday-week traffic. A report finding.
- Intent mix: delivery late or missing 25, `other` 11, service complaint 10, delivered-not-received 10, billing 8, account 6…
- A manual consistency review found ~25 labels contradicting the written rules, in four repeated patterns:
    - "late" labelled `delivered_not_received`, and marked-delivered cases not escalated (v1.1);
    - `conduct_complaint` used for delivery failures with no courier behaviour;
    - `legal_or_safety` with no legal or safety content;
    - Unclear ticked inconsistently.
- You were given the case list to fix in the app. Many ideal actions were full replies copied from Claude's examples, including details Claude invented for illustration. For golden: one-line actions only.

### 53. Git slips while committing (You)
- A line starting with `:` is a no-op in zsh, so `git add` never ran.
- A cut-off `git commit` became `t commit` ("command not found").
- Both were fixed by re-running the commands in full. Pushed as `33c4670`.

### 54. Automatic label checker + checklist (Claude)
- `src/golden/lint.py` (`make check-golden`, `make check-dev`) flags labels that **break written rules**. It never suggests a label.
- **8 error rules**, e.g.:
    - `delivered_not_received` must escalate as `money_dispute`;
    - Unclear only with `other`;
    - `other` + Unclear must escalate as `unclear_need`;
    - `praise_thanks` never escalates;
    - `courier_conduct` must use `conduct_complaint`;
    - a scam or takeover must escalate.
- **8 warning rules**, e.g. a reason chosen without matching words in the text, `delivered_not_received` without "says delivered", or an ideal action that looks like a full reply or names timeframes or menu paths.
- **Validated on your dev labels:** 20 errors and 55 warnings. It found independently almost every problem from the manual review, plus #68 (a "scam email" + "can't find my account" case not escalated).
- A false positive was fixed during testing: `<URL>` was read as a menu path.
- `docs/labelling_checklist.md`: five questions per case, the dev traps, quick escalation reminders, and the process (sittings of about 50 → `make check-golden` → fix → commit).
- Tests: 49 passing. The app test no longer depends on labelling progress: it failed once the dev set was complete, because the app then correctly shows "all labelled".

---

## 14 Oct 2026 — First agent run on dev, and the first tuning

### 55. Smoke test exposed two bugs (Claude)
- A draft whose LLM call failed was recorded as `draft_failed_checks`; now it is `llm_error`.
- gpt-oss counts its reasoning toward `max_tokens`, so 700 ran out on 2 of 5 drafts. Fixed with `max_tokens: 1500` and `reasoning_effort: low`. The rerun had 0 errors.

### 56. Agent on all 100 dev cases (You)
- `make run-dev`: 100/100 cases, 0 errors, 329 live calls in about 19 minutes.
- B2 stopped at 45/100 on Groq's **200K tokens/day** limit (the binding limit, not the 1K requests). It resumes tomorrow from the cache.
- Against your dev labels: escalation **recall 83%** (43/52), **precision 86%**, intent accuracy **79/100**, auto-handled 50%.

### 57. Miss analysis → sentiment gate (You + Claude)
- 6 of the 9 missed escalations were `high_anger`: "absolutely useless… lies", "#worstserviceever", "Pathetic service".
- In those 6, the model understood the case (confidence 4–5, similarity ≥ 0.65) and scored sentiment **−2** in 5 of them, yet didn't flag anger: it draws the line higher than the policy does. The confidence and similarity thresholds could not catch these.
- Measured on dev before adopting: escalating at sentiment −2 takes recall **83% → 94%**, precision **86% → 83%**, auto-handled **50% → 41%**.
- Adopted as a layer-3 gate (`anger_sentiment_max: -2`, agent only, not B2).
- The other 3 misses (#80 masked-link scam question, #53 courier, #87 "past one week") are left for error analysis.
- **The dev numbers are now tuned, so golden is the only honest measure.**

---

## 15 Oct 2026 — Golden set finished; agent frozen; final run started

### 58. Golden set labelled and checked (You + Claude)
- All 200 golden cases labelled in about two sittings, mostly with the app's **quick-action dropdown**: 11 generic one-line stems from the checklist, saved when the text box is empty.
- `make check-golden` found **31 errors** at the end. All were contradictions inside a label, e.g. `delivered_not_received`, `courier_conduct` or `other` + Unclear without the escalation the policy requires.
- They were fixed in three passes (31 → 8 → 3 → **0 errors**), plus a few warnings kept on purpose.
- **Checker fixes found along the way:** it didn't recognise "showing / said / supposedly delivered", "handed to resident", plural "drivers / couriers" or "delivery agent". Each fix has a test.

### 59. Ideal-action rule for auto-handled cases (Claude)
- A stem check found 31 **non-escalated** cases whose action promised "a team member will look into it". That contradicts the routing, because an automatic reply can't promise a human.
- New checker **error** for this.
- `src/golden/fix_handover.py` walks the flagged cases one keypress each: pick a stem, or escalate with a reason. You decided every case. Result: **0 errors**.
- Escalated cases may have either a hand-over action or a substantive one, because the draft goes to a human anyway.

### 60. Dev runs complete; agent frozen; golden run day 1 (You)
- B2 finished dev, with the same layer-1/2 decisions as the agent from the shared cached classifications. So **agent minus B2 = retrieval + layer-3 gates**.
- B0 and B0-always ran on dev.
- Commit `1662d0c` **freezes** the agent before golden.
- `--final` golden run: **91/200** cases, 0 errors, then Groq's 200K tokens/day limit. It resumes from the cache tomorrow (about 2 more days on the free tier). Golden results are not inspected until the run is complete.

### 61. Scoring (Claude)
- `src/eval/score.py` (`make score-dev`, `make score-golden`) computes, per system:
    - escalation recall, precision and F1;
    - auto-handled %;
    - missed critical escalations (legal, account, money);
    - reason accuracy;
    - intent accuracy and macro-F1;
    - **95% bootstrap intervals** (2,000 resamples).
- Each is reported overall and on the stratified slice reweighted to natural traffic (decision 15).
- Partial runs are flagged. Writes `docs/results_<set>.md` and `data/outputs/scores_<set>.json`.
- New Makefile targets: `run-golden`, `baselines-golden`, `score-dev`, `score-golden`. Tests: 55 passing.

### 62. Judge, blind rating app and agreement (Claude)
- **Judge:** `src/eval/judge.py` with `prompts/judge.md`, run on Groq **`qwen/qwen3.8-27b`**. That's a different model family from the agent's gpt-oss, with its own free daily quota, so judging doesn't eat the agent's.
- It answers 4 questions per draft:
    - does it do the ideal action (yes / partial / no);
    - an unsupported specific or promise (yes / no);
    - tone OK (yes / no);
    - overall, which is **computed from the three**, so the judge can't contradict itself.
- Drafts of agent, B2 and B1 are judged; B0 sends one fixed reply, so it isn't.
- **Scoring** now adds reply quality on all drafts and on the drafts that would be **sent automatically**.
- **Validation:**
    - `src/eval/rating.py` draws a fixed blind sample of **60 golden drafts** (agent 25, B2 20, B1 15), one draft per case, shuffled, with no system names.
    - The system key is kept in a separate file the app never reads.
    - The sample can't be redrawn once ratings exist.
    - `app/rate.py` asks you the same 3 questions; `src/eval/agreement.py` reports agreement, Cohen's κ per question, the confusion matrix and pass rates in `docs/judge_validation.md`.
- **Agent unaffected:** the judge's settings go through a new `extra` field that is empty for the agent, so its requests and cache keys are identical (a test checks this).
- Make targets: `judge-smoke`, `judge-golden`, `rating-sample`, `rate`, `agreement`. Tests: 59 passing.

---

## 19 Nov 2026 — Golden run complete; relabel done

### 63. Golden agent run finished (You + Claude)
- After a five-week pause, `make run-golden` resumed from the cache at case 92.
- Around case 180 a **dropped internet connection** ("Connection reset by peer") crashed the run: the client retried rate limits and server errors, but not network errors.
- Fix: network errors are now retried with back-off like any other temporary failure. This doesn't change the frozen agent's prompts, model or cache keys.
- Resumed: **200/200 golden cases, 0 errors.** Golden results stay uninspected until the blind ratings are done.

### 64. Blind relabel of 40 golden cases (You)
- About five weeks after the first golden labels, with the old labels not consulted.
- `src/eval/self_agreement.py` (`make self-agreement`) compares the two labellings, giving agreement and Cohen's κ for intent, escalate yes/no and reason, plus a list of every changed case. Output: `docs/self_agreement.md`.
- This is the ceiling for any system: no model can match a label more reliably than the labeller matches themself.

### 65. Golden results; judge v1 fails validation; judge v2 (You + Claude)
- `make score-golden` (agent final; B2 at 108/200):
    - agent escalation **recall 89%** (82–96), precision 56%, auto-handled 41%, **1 missed critical case**, intent accuracy 65%;
    - B1 (TF-IDF + LR) recall 23%, 13 missed critical; B2 partial recall 79%.
- `make agreement`, on 45 drafts both you and judge v1 graded: **κ ≈ 0** on overall. You passed 73%, the judge 96%, and it passed all 12 drafts you failed. **Judge v1 is rejected; its pass rates are not reported as quality.**
- **Fix without fitting the test:** your 60 ratings were split once, at random (seed), into **20 calibration / 40 test** (`src/eval/judge_calibration.py`, saved in `data/golden/rating_v1_split.json`).
- Only the calibration drafts were inspected (13 had v1 verdicts, 9 disagreed). The pattern: v1 missed guessed causes, specific resources described as existing, offered outcomes (refunds or replacements), statements of company intent, jokes, and drafts that misread the customer.
- `prompts/judge_v2.md` makes those explicit and tells the judge to prefer the stricter answer when unsure.
- `make judge-v2` judges only the rated drafts with v2 and reports v1 vs v2 agreement **on the 40 held-out test drafts only**.

---

## 23 Nov 2026 — Final runs, analyses, and pre-release review

### 66. All golden runs complete; final analyses (You + Claude)
- B2 finished (200/200). Judge v1 graded all 600 golden drafts; judge v2 graded the 60 rated drafts.
- **Agent vs B2 on identical cases:** the agent caught 7 needed escalations B2 missed and missed none B2 caught (exact McNemar, p = 0.016), with 6 more unneeded escalations. The gain equals the anger gate: without it, the agent's recall is 80%, the same as B2.
- **Human-rated quality:** agent 68%, B2 80%, B1 40% acceptable.
- **Judge v2 did not improve agreement** on the 40 held-out drafts (κ 0.04 vs 0.08 for v1), so iteration stopped there.

### 67. Pre-release review (Claude)
- A clean checkout installs, passes all 63 tests, and re-scores `results_golden`, `analysis_golden`, `self_agreement` and `results_dev` byte for byte.
- **`docs/judge_validation.md` was stale** (generated on 45 drafts before B1 was judged). Regenerated on all 60: judge 78% vs human 65% acceptable, κ = 0.20. The README was corrected, keeping the 45-draft agent+B2 figure (96% vs 73%) labelled as such.
- **Retrieval hypothesis checked:** no agent or B2 draft contains a timeframe absent from the tweet (0/200 each), so the README now calls the copying explanation a hypothesis.
- **Rule precision bugs found** among the layer-1 false escalations:
    - "1100 orders" → repeat contact;
    - an expected-delivery date read as "marked delivered";
    - the all-caps rule firing on titles.
    They're recorded under Limitations for v2; the frozen agent is unchanged.
- **Added:** a GitHub Actions workflow (tests + an offline reproduction check of the committed results), an MIT `LICENSE` for the code, and a License section.
- **Removed:** the stray root files `golden_check.txt` (stale checker output) and `phase2_results.zip` (contained `data/processed/` files the `.gitignore` excludes).

---

## Next

- **You:** run `make run-golden` once a day until complete; the 40-case relabel on another day; then `make baselines-golden` and `make score-golden`.
- **You:** create a free Groq key, put it in `.env`, then `make index`, `make index-tfidf`, `make smoke`, `make run-dev` (repeat daily until complete), `make baselines-dev`, and upload `data/outputs/` + `cache/llm/`.
- **Claude:** Phase 5: threshold tuning on dev, metrics, judge, rating app.
