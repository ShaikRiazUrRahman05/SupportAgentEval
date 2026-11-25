# Run from the repo root with the virtual environment active:  source .venv/bin/activate
PY ?= python

.PHONY: setup data test profile clean intents intents-tfidf intents-embed intents-report sample label index index-tfidf smoke run-dev baselines-dev check-golden check-dev run-golden baselines-golden score-dev score-golden judge-smoke judge-golden rating-sample rate agreement self-agreement judge-v2 analysis web-data web-samples app-api app-web app-build

setup:            ## install the full pipeline's dependencies (requirements.txt is only the live demo API's)
	$(PY) -m pip install -r requirements-full.txt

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

check-golden:     ## Phase 3: flag golden labels that break the written rules (never suggests labels)
	$(PY) -m src.golden.lint --set golden

check-dev:        ## Phase 3: same check on the dev labels
	$(PY) -m src.golden.lint --set dev

index:            ## Phase 4: retrieval index over training cases (MiniLM, ~3-5 min)
	$(PY) -m src.agent.retrieve

index-tfidf:      ## Phase 4: TF-IDF index (used by baseline B1 and the offline tests)
	$(PY) -m src.agent.retrieve --encoder tfidf

smoke:            ## Phase 4: agent on 5 dev cases with your API key, to check everything works
	$(PY) -m src.agent.run --system agent --set dev --limit 5

run-dev:          ## Phase 4: agent and LLM baseline B2 on all 100 dev cases (cached, resumable)
	$(PY) -m src.agent.run --system agent --set dev
	$(PY) -m src.agent.run --system b2 --set dev

baselines-dev:    ## Phase 4: trivial baselines on dev (B1 is trained on dev, so it only runs on golden)
	$(PY) -m src.agent.run --system b0 --set dev
	$(PY) -m src.agent.run --system b0_always --set dev

run-golden:       ## Phase 5: FINAL run of the frozen agent and B2 on the 200 golden cases (cached, resumable)
	$(PY) -m src.agent.run --system agent --set golden --final
	$(PY) -m src.agent.run --system b2 --set golden --final

baselines-golden: ## Phase 5: B0, B0-always and B1 on golden (no API)
	$(PY) -m src.agent.run --system b0 --set golden --final
	$(PY) -m src.agent.run --system b0_always --set golden --final
	$(PY) -m src.agent.run --system b1 --set golden --final

score-dev:        ## Phase 5: metrics with 95% intervals for every system on dev -> docs/results_dev.md
	$(PY) -m src.eval.score --set dev

score-golden:     ## Phase 5: the same on golden -> docs/results_golden.md
	$(PY) -m src.eval.score --set golden

judge-smoke:      ## Phase 5: judge 5 dev drafts with your key, to check the judge model works
	$(PY) -m src.eval.judge --set dev --system agent --limit 5

judge-golden:     ## Phase 5: judge every golden draft of agent, B2 and B1 (cached, resumable)
	$(PY) -m src.eval.judge --set golden

rating-sample:    ## Phase 5: draw the fixed blind sample of golden drafts for you to rate
	$(PY) -m src.eval.rating

rate:             ## Phase 5: open the blind rating app
	$(PY) -m streamlit run app/rate.py

agreement:        ## Phase 5: judge vs. your ratings -> docs/judge_validation.md
	$(PY) -m src.eval.agreement

self-agreement:   ## Phase 5: your golden labels vs. your blind relabel -> docs/self_agreement.md
	$(PY) -m src.eval.self_agreement

judge-v2:         ## Phase 5: stricter judge v2 on your rated drafts; agreement on the 40 held-out test drafts (v1 vs v2)
	$(PY) -m src.eval.judge --set golden --prompt prompts/judge_v2.md --tag v2 --only-rated
	$(PY) -m src.eval.agreement --split test
	$(PY) -m src.eval.agreement --tag v2 --split test

analysis:         ## Phase 5: paired agent-vs-B2 test, human-rated quality per system, false-escalation breakdown
	$(PY) -m src.eval.analysis

web-data:         ## Website: export the committed results to web/src/data/site.json
	$(PY) scripts/export_web_data.py

web-samples:      ## Web app: pick demo-inbox sample tickets from the golden run -> server/samples.json
	$(PY) scripts/export_samples.py

app-api:          ## Web app: API on http://localhost:3001 with auto-reload (SQLite local.db; DEMO_PROVIDER=mock for no key)
	$(PY) -m uvicorn asgi:app --reload --port 3001

app-web:          ## Web app: frontend dev server on http://localhost:5173 (run app-api in another terminal)
	cd web && npm install && npm run dev

app-build:        ## Web app: production build into web/dist (then `uvicorn asgi:app` serves API + site together)
	cd web && npm ci && npm run build

clean:            ## remove generated data (raw extracts are kept)
	rm -rf data/processed/*
