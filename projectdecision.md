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

---

## Next

- **You:** unzip the repo into `TwitterAgent_Project`, run `make setup`, `make data`, `make test`, and check your numbers match entry 20. Then `git init` and make the first commit (see the chat for exact commands).
- **Claude:** Phase 2 starts with intent discovery (embeddings + clustering) on the training cases. You then name and merge clusters into the final 8–12 intents.
