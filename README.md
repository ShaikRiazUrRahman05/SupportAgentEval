<h1 align="center">SupportAgentEval</h1>

<p align="center">
  An LLM customer-support agent for <b>@AmazonHelp</b>, and a rigorous harness for measuring what it can and can't be trusted with.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-3776AB">
  <a href="https://github.com/ShaikRiazUrRahman05/SupportAgentEval/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/ShaikRiazUrRahman05/SupportAgentEval/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="API cost" src="https://img.shields.io/badge/API%20cost-%240-2ea44f">
  <img alt="Reproducible" src="https://img.shields.io/badge/results-reproducible%20offline-informational">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-lightgrey">
</p>

<p align="center">
  <a href="#overview">Overview</a> ·
  <a href="#results">Results</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#evaluation-methodology">Evaluation</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#project-structure">Structure</a> ·
  <a href="#limitations">Limitations</a>
</p>

---

## Overview

SupportAgentEval takes a customer tweet addressed to @AmazonHelp and:

1. **Classifies the customer's need** into one of 15 intents (plus `other`), such as late delivery, billing, or account security.
2. **Drafts a reply** in the brand's voice, grounded in how similar past cases were handled.
3. **Routes the case**: it either auto-sends the reply or escalates to a human, with an explicit reason taken from a written escalation policy.

The project's main contribution is the **evaluation**, not the agent. It covers:
- a 200-case golden set labelled by hand and never used during development;
- four baselines and an ablation;
- paired statistical tests;
- a measured human ceiling (self-agreement);
- an LLM-as-judge that was validated against blind human ratings. It **failed** that validation, so quality is reported from the human ratings instead.

| | |
| --- | --- |
| **Data** | 58,801 @AmazonHelp conversations from Kaggle's [*Customer Support on Twitter*](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) |
| **Models** | `openai/gpt-oss-120b` (agent), `qwen/qwen3.8-27b` (judge), all-MiniLM-L6-v2 (retrieval), served on Groq's free tier |
| **Cost** | $0. Every LLM response is cached and committed, so all results re-score offline without an API key |
| **Stack** | Python, pandas, scikit-learn, sentence-transformers, Streamlit, pytest, Make |

## Results

Golden set: 200 hand-labelled cases. The agent was frozen (commit `1662d0c`) before it saw them; all tuning used a separate 100-case dev set.

| System | Escalation recall | Escalation precision | Auto-handled | Missed critical¹ | Intent accuracy |
| --- | :---: | :---: | :---: | :---: | :---: |
| **Agent** | **89%** (82–96) | 56% (47–65) | 41% | **1** | 65% |
| B2: same LLM, no retrieval or safety gates | 80% (70–88) | 56% (46–66) | 48% | 1 | 65% |
| B1: TF-IDF + logistic regression | 23% (14–33) | 49% (31–66) | 82% | 13 | 38% |
| B0: never escalate | 0% | — | 100% | 18 | 28% |
| B0-always: escalate everything | 100% | 37% | 0% | 0 | 28% |

<sub>95% bootstrap confidence intervals in brackets. ¹ Money-dispute, legal/safety and account-security cases answered automatically. Full tables: <a href="docs/results_golden.md">docs/results_golden.md</a>.</sub>

**Reply quality** (60 drafts rated blind by a human; the LLM judge failed validation):

| System | Acceptable to send | Contains an unsupported claim |
| --- | :---: | :---: |
| Agent | 68% (48–83) | 32% |
| B2 | 80% (58–92) | 15% |
| B1 | 40% (20–64) | 47% |

### Key findings

1. **The agent's safety layers measurably improve routing.** On identical cases, the agent caught 7 escalations that B2 missed and missed none that B2 caught (exact McNemar test, *p* = 0.016), at the cost of 6 additional unnecessary escalations. The gain comes from a gate found through error analysis on dev: escalate when the model itself scores the customer as very negative.
2. **Retrieval did not improve the replies.** Drafts built on retrieved past cases were rated acceptable less often (68% vs 80%) and contained more unsupported specifics (32% vs 15%). The intervals overlap, so this is a direction rather than a significant result, but dev showed the same pattern. Why is still open: the agent's drafts contain no invented timeframes (0 of 200, same as B2), so the extra claims are of other kinds, such as policies or resources described as fact. One hypothesis is that retrieved past replies nudge the model to state them.
3. **The LLM judge could not be trusted.** On all 60 rated drafts, judge v1 rated 78% acceptable vs 65% by the human (Cohen's κ = 0.20, "poor"); on the agent and B2 drafts alone, it passed 96% vs the human's 73%. A stricter v2 prompt, written on a 20-draft calibration split and tested on the 40 held-out drafts, did no better (κ = 0.04 vs 0.08 for v1 on the same drafts). Details: [docs/judge_validation.md](docs/judge_validation.md).
4. **The human ceiling is well below 100%.** On a blind relabel of 40 golden cases five weeks later, the labeller agreed with themself on escalation 82% of the time (κ 0.55) and on intent 72% (κ 0.67). Details: [docs/self_agreement.md](docs/self_agreement.md).

### What the headline number hides

- **89% recall comes at 56% precision:** about half of all hand-offs were unnecessary. Recall alone is trivial; escalating everything scores 100%.
- **The test week is Black Friday / Cyber Monday 2017**, which skews towards complaints. Reweighted to normal traffic, the agent reaches 86% recall at 47% automation.
- **Dev results were higher** (94% recall, 83% precision) because routing was tuned there. The precision drop is shared by B2, so it stems from the rules and the LLM's policy decisions, not from the dev-tuned gate. Breakdown: [docs/analysis_golden.md](docs/analysis_golden.md).

## Architecture

```mermaid
flowchart LR
    T[Customer tweet] --> R1[Layer 1<br/>Policy rules]
    T --> C[LLM classify<br/>intent · confidence ·<br/>sentiment · policy decision]
    T --> RET[Retrieve 5 similar<br/>past cases · MiniLM]
    RET --> D[LLM draft<br/>brand voice]
    C --> D
    D --> K[Post-checks<br/>amounts · timeframes ·<br/>links · secrets · 1 retry]
    R1 --> ROUTE{Router}
    C -->|Layer 2| ROUTE
    K -->|Layer 3 gates| ROUTE
    ROUTE -->|escalate + reason| E[Holding reply now;<br/>human completes draft]
    ROUTE -->|auto| A[Send draft · signed ^AI]
```

The router escalates if **any** layer fires and records the first reason:

| Layer | Source | Examples |
| --- | --- | --- |
| 1 | Deterministic rules written from the policy | Legal threats, account takeover, "marked delivered but not received", repeat contact |
| 2 | The LLM's decision against the written policy | Money disputes, courier conduct, high anger, unclear need |
| 3 | Safety gates | Very negative sentiment, low confidence, no similar past case, draft failed checks, LLM error |

Auto-sent replies carry an `^AI` sign-off instead of agent initials, so customers can tell automated replies from human ones.

### Example

> **Tweet:** "just delivered an item without any box hiding what it was... Perfect for Christmas surprises..."<br/>
> **Agent:** `packaging_or_feedback` → auto-reply: *"Sorry to hear the item arrived unboxed and spoiled the surprise. Some items ship without Amazon packaging; you can learn more here: &lt;URL&gt; ^AI"*

> **Tweet:** "now &lt;USER&gt; tells me there are no more tracking updates because the package must be lost ... but yesterday they told me it would be at my door step in a new hours... 🤔 someone lying. #worstserviceever"<br/>
> **Agent:** `delivery_late_or_missing` → **escalate** (`high_anger`); the customer receives a holding reply and a human completes the draft.

<sub>Real dev-set cases, quoted verbatim; links and handles are masked.</sub>

## Evaluation methodology

| Practice | Implementation | Purpose |
| --- | --- | --- |
| Temporal split | Retrieval/training data ≤ 24 Nov 2017; dev and golden drawn only from 24 Nov – 3 Dec | Prevents leakage from the same incidents or promotions |
| Golden set | 200 = 140 stratified + 40 risk-enriched + 20 hard cases, labelled blind | Enough escalations to measure recall; headline also reported on natural traffic |
| Rules before labels | [Labelling guide](docs/labelling_guide.md) and [escalation policy](docs/escalation_policy.md) written first; prompts are generated from the same documents | Human and model follow identical rules |
| Label linting | `make check-golden` flags labels that contradict the written rules, without suggesting labels | Fixed 31 inconsistent golden labels before testing |
| Dev / test separation | All tuning on dev; agent frozen before golden; golden runs require `--final` | Golden measures generalisation |
| Baselines and ablation | B0, B0-always, B1 (classic ML), B2 (agent minus retrieval and gates) | Attributes gains to specific components |
| Statistics | Bootstrap CIs, exact McNemar (paired), Wilson intervals, Cohen's κ | Honest uncertainty on small samples |
| Human ceiling | 40-case blind relabel after five weeks | Upper bound for any system scored against one labeller |
| Judge validation | 60 blind human ratings; judge revised on 20, tested on 40 held-out | Avoids trusting an unvalidated metric |

All design decisions and their rationale: [docs/decision_log.md](docs/decision_log.md). Full chronological engineering log: [projectdecision.md](projectdecision.md).

## Getting started

### Prerequisites
- Python 3.11 or newer (developed on 3.13)
- `make`
- For new LLM calls only: a free [Groq](https://console.groq.com) API key

### Installation

```bash
git clone https://github.com/ShaikRiazUrRahman05/SupportAgentEval.git
cd SupportAgentEval
python3 -m venv .venv && source .venv/bin/activate
make setup
make test
```

### Reproduce the results (offline, no API key)

All system outputs and every LLM response are committed, so the reported numbers can be regenerated directly:

```bash
make score-golden     # → docs/results_golden.md
make analysis         # → docs/analysis_golden.md
make agreement        # → docs/judge_validation.md
make self-agreement   # → docs/self_agreement.md
```

### Run the full pipeline

1. Download `twcs.csv` from [Kaggle](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) and extract the brand:
   ```bash
   python scripts/extract_brand.py twcs.csv --brand AmazonHelp
   mv twcs_AmazonHelp.csv data/raw/
   ```
2. Add your key: `cp .env.example .env`, then set `GROQ_API_KEY`.
3. Build and evaluate:
   ```bash
   make data intents index index-tfidf
   make run-dev baselines-dev score-dev
   make run-golden baselines-golden judge-golden score-golden
   ```

LLM calls are cached in `cache/llm/`, so repeated runs reuse answers; pass `--offline` to any runner to forbid new calls. Free-tier daily token limits apply; runs stop cleanly when a limit is reached and resume from the cache.

## Usage

| Command | Description |
| --- | --- |
| `make data` | Clean, PII-mask and time-split the brand's conversations |
| `make intents` | Intent discovery (TF-IDF + NMF, MiniLM + HDBSCAN/KMeans) and comparison report |
| `make sample` | Draw the dev (100) and golden (200) sets |
| `make label` | Streamlit labelling app |
| `make check-golden` | Lint golden labels against the written rules |
| `make index` | Build the retrieval index over training cases |
| `make smoke` | Run the agent on 5 dev cases |
| `make run-dev` / `make run-golden` | Agent and B2 on dev / golden |
| `make baselines-golden` | B0, B0-always and B1 on golden |
| `make judge-golden` | LLM judge on all golden drafts |
| `make rating-sample` / `make rate` | Draw and rate the blind human-rating sample |
| `make agreement` / `make judge-v2` | Judge vs. human agreement (v1; v1 vs v2 on held-out drafts) |
| `make self-agreement` | Golden labels vs. blind relabel |
| `make score-golden` / `make analysis` | Final metrics and analyses |
| `make test` | Unit tests |

### Configuration

All paths, seeds, models and thresholds live in [`configs/default.yaml`](configs/default.yaml). The settings that matter most:

| Key | Default | Meaning |
| --- | --- | --- |
| `llm.models.groq` | `openai/gpt-oss-120b` | Agent model |
| `judge.model` | `qwen/qwen3.8-27b` | Judge model (different family) |
| `agent.retrieval.k` | `5` | Past cases shown to the drafter |
| `agent.retrieval.min_similarity` | `0.45` | Below this, escalate as `novel_issue` |
| `agent.low_confidence_max` | `2` | Intent confidence (1–5) at or below this escalates |
| `agent.anger_sentiment_max` | `-2` | Sentiment at or below this escalates as `high_anger` |
| `agent.max_reply_chars` | `280` | Reply length limit |

## Project structure

```
SupportAgentEval/
├── app/                 Streamlit apps: labelling, blind rating
├── cache/llm/           every LLM request/response (offline reproduction)
├── configs/             default.yaml: single source of truth
├── data/
│   ├── golden/          dev + golden cases, labels, relabels, ratings
│   └── outputs/         outputs and scores for every system
├── docs/                policy, guides, results, validation, decision log
├── prompts/             classify, draft and judge prompts
├── scripts/             brand extraction and profiling
├── src/
│   ├── agent/           rules, retrieval, LLM steps, router, runner
│   ├── baselines/       B0, B1
│   ├── data/            cleaning, PII masking, case building, time split
│   ├── eval/            scoring, judge, rating, agreement, analyses
│   ├── golden/          sampling, label store, label checker
│   ├── intents/         intent discovery, taxonomy.yaml
│   └── llm/             cached multi-provider LLM client
├── tests/               63 unit and end-to-end tests
├── Makefile
└── projectdecision.md   chronological engineering log
```

## Limitations

- **Single annotator.** All labels and ratings come from one person; self-agreement on escalation is 82%.
- **Small samples.** 200 golden cases and 60 rated drafts; the reply-quality comparison is directional, not significant.
- **Narrow scope.** One brand, one atypical week (Black Friday 2017), English only.
- **Partial PII masking.** Customer first names used by human agents are not masked; that would need NER.
- **Judge reliability.** Neither judge version agreed well with human ratings (κ ≤ 0.2), so automated quality scores are not used as results.
- **Rule precision.** Some layer-1 rules over-match, for example "placed over 1100 orders" → repeat contact, an expected-delivery date read as "marked delivered", and the all-caps anger rule firing on titles like "GREASE IS THE WORD". The agent was frozen before golden, so these are recorded for v2 rather than fixed.

## Future Improvements

- [ ] **Agent v2:** keep the routing, draft without retrieved examples; tune on dev and test on a fresh labelled batch (golden v1 has been seen).
- [ ] **Reduce unnecessary escalations:** 46 of 52 come from the rules and the LLM's policy decisions; tighten the over-matching rules and calibrate both.
- [ ] **Second annotator** on 50 cases for inter-annotator agreement.
- [ ] **Serving:** an API endpoint and a shadow-mode evaluation on live traffic.

## Acknowledgements

- **Dataset:** Thought Vector, [*Customer Support on Twitter*](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter), Kaggle. Raw and processed data are not committed; the dev/golden cases in this repository are short PII-masked excerpts used for evaluation. Check the dataset licence on Kaggle before redistributing any part of it.
- **Sentence embeddings:** all-MiniLM-L6-v2, Sentence-BERT (Reimers & Gurevych, 2019).
- **Topic modelling recipe** (UMAP + HDBSCAN, c-TF-IDF): BERTopic (Grootendorst, 2022); UMAP (McInnes et al., 2018); HDBSCAN (Campello et al., 2013) via scikit-learn.
- **Language identification:** fastText lid.176 (Joulin et al., 2016) via `fast-langdetect`.
- **Models** served by Groq: `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`.
- **Statistics:** Cohen's κ (Cohen, 1960); exact McNemar test (McNemar, 1947); Wilson score interval (Wilson, 1927).

## Author

**Shaik Riaz Ur Rahman** · [GitHub](https://github.com/ShaikRiazUrRahman05)

## License

Code is released under the [MIT License](LICENSE). The dataset is not covered by this license; see the dataset's own terms on Kaggle.
