# Run from the repo root with the virtual environment active:  source .venv/bin/activate
PY ?= python

.PHONY: setup data test profile clean

setup:            ## install pinned dependencies
	$(PY) -m pip install -r requirements.txt

data:             ## Phase 1: brand extract -> cleaned, masked, time-split cases + docs/data_report.md
	$(PY) -m src.data.build --config configs/default.yaml

test:             ## unit tests
	$(PY) -m pytest -q

profile:          ## re-run the brand comparison used to pick AmazonHelp
	$(PY) scripts/profile_brands.py

clean:            ## remove generated data (raw extracts are kept)
	rm -rf data/processed/*
