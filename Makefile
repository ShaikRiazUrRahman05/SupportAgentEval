# Run from the repo root with the virtual environment active:  source .venv/bin/activate
PY ?= python

.PHONY: setup data test profile clean intents intents-tfidf intents-embed intents-report sample label

setup:            ## install pinned dependencies
	$(PY) -m pip install -r requirements.txt

data:             ## Phase 1: brand extract -> cleaned, masked, time-split cases + docs/data_report.md
	$(PY) -m src.data.build --config configs/default.yaml

test:             ## unit tests
	$(PY) -m pytest -q

profile:          ## re-run the brand comparison used to pick AmazonHelp
	$(PY) scripts/profile_brands.py

intents-tfidf:    ## Phase 2: word-based topics (TF-IDF + NMF), seconds
	$(PY) -m src.intents.discover_tfidf

intents-embed:    ## Phase 2: MiniLM embeddings + HDBSCAN and KMeans (downloads the model once)
	$(PY) -m src.intents.discover_embed

intents-report:   ## Phase 2: compare the methods -> docs/intent_discovery.md + docs/intent_naming_sheet.csv
	$(PY) -m src.intents.compare

intents: intents-tfidf intents-embed intents-report

sample:           ## Phase 3: draw golden (200) and dev (100) sets from the held-out pool
	$(PY) -m src.golden.sample

label:            ## Phase 3: open the labelling app in your browser
	$(PY) -m streamlit run app/label.py

clean:            ## remove generated data (raw extracts are kept)
	rm -rf data/processed/*
