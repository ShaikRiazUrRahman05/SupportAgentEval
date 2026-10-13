# SupportAgentEval

A support agent for @AmazonHelp, and the evidence that it can be trusted.

An AI support agent built from real customer-support threads on Twitter: it classifies each incoming message, drafts a reply grounded in how @AmazonHelp has handled similar cases, and decides whether to auto-send or escalate with a stated reason. The main deliverable is the evidence that it can be trusted: a hand-labelled golden set, baselines, a validated LLM judge, and an honest account of where the numbers mislead.

**Status:** Phase 1 (data pipeline) complete; Phase 2 (intent taxonomy v1: 15 intents + other) complete. See `projectdecision.md` for the full step-by-step history.

## Quickstart (Phase 1)

```bash
python3 -m venv .venv && source .venv/bin/activate
make setup                      # install dependencies
# put the brand extract at data/raw/twcs_AmazonHelp.csv (see "Data" below)
make data                       # ~20 s: builds cases and docs/data_report.md
make test                       # unit tests
make intents                    # Phase 2: topics + embeddings + comparison report (first run downloads MiniLM)
```

## Data

Source: [Customer Support on Twitter](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) (Thought Vector, Kaggle). Download `twcs.csv`, then cut it to one brand:

```bash
python scripts/extract_brand.py data/raw/twcs.csv --brand AmazonHelp
mv twcs_AmazonHelp.csv data/raw/
```

Neither the raw data nor processed files are committed. Check the dataset licence on Kaggle before redistributing any part of it.

## Repo layout

```
configs/default.yaml   every path, seed and threshold
src/data/              threads -> cases, cleaning, PII masking, language filter, time split
src/intents/           intent discovery: TF-IDF/NMF, MiniLM + HDBSCAN/KMeans, comparison
scripts/               extract_brand.py (one-brand cut), profile_brands.py (brand choice)
tests/                 unit tests, including cases taken from the real data
docs/                  data_report.md, intent_discovery.md (generated), labelling_guide.md, decision_log.md
projectdecision.md     chronological log of everything done in this project
```

## Credits

- Dataset: Thought Vector, *Customer Support on Twitter*, Kaggle.
- Sentence embeddings: all-MiniLM-L6-v2, Sentence-BERT (Reimers & Gurevych, 2019).
- Topic recipe (UMAP + HDBSCAN, c-TF-IDF): BERTopic (Grootendorst, 2022). UMAP (McInnes et al., 2018); HDBSCAN (Campello et al., 2013) via scikit-learn.
- Language identification: fastText lid.176 (Joulin et al., 2016) via the `fast-langdetect` package.

