# Support agent for @AmazonHelp, with proof

An AI support agent built from real customer-support threads on Twitter: it classifies each incoming message, drafts a reply grounded in how @AmazonHelp has handled similar cases, and decides whether to auto-send or escalate with a stated reason. The main deliverable is the evidence that it can be trusted: a hand-labelled golden set, baselines, a validated LLM judge, and an honest account of where the numbers mislead.

**Status:** Phase 1 (data pipeline) complete. See `projectdecision.md` for the full step-by-step history.

## Quickstart (Phase 1)

```bash
python3 -m venv .venv && source .venv/bin/activate
make setup                      # install dependencies
# put the brand extract at data/raw/twcs_AmazonHelp.csv (see "Data" below)
make data                       # ~20 s: builds cases and docs/data_report.md
make test                       # unit tests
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
scripts/               extract_brand.py (one-brand cut), profile_brands.py (brand choice)
tests/                 unit tests, including cases taken from the real data
docs/                  data_report.md (generated), decision_log.md
projectdecision.md     chronological log of everything done in this project
```

## Credits

- Dataset: Thought Vector, *Customer Support on Twitter*, Kaggle.
- Language identification: fastText lid.176 (Joulin et al., 2016) via the `fast-langdetect` package.
- Ideas adapted (no code) from [JyotiS34/aabir-support-agent](https://github.com/JyotiS34/aabir-support-agent) at commit 284a2c0, MIT licence: listed in `docs/decision_log.md` where used.
