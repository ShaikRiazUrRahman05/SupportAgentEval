# SupportAgentEval

**An LLM customer-support agent for @AmazonHelp, and the evaluation harness that proves what it does and doesn't do well.**

The agent reads a customer tweet, decides what the customer needs (15 intents + `other`), drafts a reply grounded in similar past cases, and decides whether a human must take over, giving a reason. Everything is measured against a hand-labelled golden set the agent never saw during development.

Built on 58,801 real AmazonHelp conversations from the Kaggle *Customer Support on Twitter* dataset. Runs on free LLM tiers at **zero API cost**, and every result reproduces offline from a committed cache.

---

## Results (golden set: 200 hand-labelled cases, agent frozen before testing)

| System | Escalation recall | Escalation precision | Auto-handled | Missed critical* | Intent accuracy |
| --- | --- | --- | --- | --- | --- |
| **Agent** | **89%** (82–96) | 56% (47–65) | 41% | **1** | 65% |
| B2: same LLM, no retrieval or extra checks | 80% (70–88) | 56% (46–66) | 48% | 1 | 65% |
| B1: TF-IDF + logistic regression | 23% (14–33) | 49% (31–66) | 82% | 13 | 38% |
| B0: never escalate | 0% | — | 100% | 18 | 28% |
| B0-always: escalate everything | 100% | 37% | 0% | 0 | 28% |

95% bootstrap intervals in brackets. \*Critical = money disputes, legal/safety and account-security cases that were answered automatically. Full tables: [`docs/results_golden.md`](docs/results_golden.md).

### Key findings
1. **The agent's extra layers make routing significantly safer.** On the same 200 cases it caught 7 escalations the plain LLM missed and missed none that the plain LLM caught (exact McNemar test, **p = 0.016**), at the cost of 6 more unnecessary escalations. The gain comes from one rule found by error analysis on dev: escalate when the model itself scores the customer as very negative. → [`docs/analysis_golden.md`](docs/analysis_golden.md)
2. **But retrieval made the replies worse, not better.** In blind human ratings, 68% of the agent's drafts were good enough to send vs. 80% for the plain LLM, and 32% vs. 15% contained an unsupported specific (a timeframe, a policy, a promised refund). The likely cause is that retrieved past replies get copied into new ones. **The best design would keep the agent's routing and use plain drafting.**
3. **An unvalidated LLM judge would have misled us.** The judge rated 96% of drafts acceptable where the human rated 73%, with near-chance agreement (Cohen's κ ≈ 0). A stricter prompt, written on a calibration split and tested on 40 held-out ratings, didn't fix it (κ = 0.04). Reply quality is therefore reported from human ratings. → [`docs/judge_validation.md`](docs/judge_validation.md)
4. **The human ceiling is real.** Relabelling 40 golden cases blind five weeks later, the labeller agreed with themself on escalation 82% of the time (κ 0.55) and on intent 72% (κ 0.67). Metrics against a single labeller can't be read against 100%. → [`docs/self_agreement.md`](docs/self_agreement.md)

### What is misleading about the headline number
"89% escalation recall" is real, but on its own it hides three things:
- **It costs precision:** 56%, so roughly half the hand-offs to humans were unnecessary. Escalating everything trivially gets 100% recall.
- **The test week is Black Friday / Cyber Monday 2017**, which is complaint-heavy. On the stratified slice reweighted to normal traffic, recall is 86% at 47% automation.
- **Dev looked better** (94% recall, 83% precision) because the routing was tuned there. The golden number is the honest one.

---

## How it works

```mermaid
flowchart LR
    T[Customer tweet] --> R1[Layer 1: policy rules<br/>regex, written from the policy]
    T --> C[LLM classify<br/>intent, confidence, sentiment,<br/>escalation per written policy]
    T --> RET[Retrieve 5 similar past cases<br/>MiniLM, de-duplicated replies]
    RET --> D[LLM draft<br/>brand voice, grounded]
    C --> D
    D --> K[Post-checks<br/>no invented money, timeframes,<br/>links, secrets; one retry]
    R1 --> ROUTE{Router}
    C --> ROUTE
    K --> ROUTE
    ROUTE -->|any layer fires| E[Escalate + reason<br/>customer gets a holding reply;<br/>a human finishes the draft]
    ROUTE -->|none fires| A[Auto-send draft<br/>signed ^AI]
```

The router escalates if **any** layer fires, and records the first that did:
- **Layer 1:** deterministic rules (legal threats, account takeover, "marked delivered but not received", repeat contact…).
- **Layer 2:** the LLM's own policy decision.
- **Layer 3:** safety gates: very negative sentiment, low confidence, no similar past case, a draft that failed its checks, or an LLM error.

The LLM is `openai/gpt-oss-120b` on Groq's free tier. The judge is `qwen/qwen3.8-27b`, a different model family.

## How it was evaluated

| Step | What | Why |
| --- | --- | --- |
| Time split | Train ≤ 24 Nov 2017; dev and golden drawn only from 24 Nov – 3 Dec | No leakage from the same outage or promotion week |
| Golden set | 200 cases = 140 stratified + 40 risk-enriched + 20 hard, labelled blind | Enough escalations to measure recall; headline also reported on natural traffic |
| Written rules first | [`docs/labelling_guide.md`](docs/labelling_guide.md), [`docs/escalation_policy.md`](docs/escalation_policy.md) | Labels and LLM prompts come from the same documents |
| Label checker | `make check-golden` flags any label that breaks a written rule (never suggests labels) | Caught 31 inconsistent labels before testing |
| Dev / golden separation | All tuning on 100 dev cases; agent frozen (commit `1662d0c`) before golden | Golden measures generalisation, not tuning |
| Baselines and ablation | B0, B0-always, B1 (classic ML), B2 (same LLM without the agent's extras) | Shows what each layer adds |
| Statistics | Bootstrap CIs, exact McNemar (paired), Wilson intervals, Cohen's κ | Small samples need honest error bars |
| Self-agreement | 40 golden cases relabelled blind after 5 weeks | The ceiling for any system |
| Judge validation | 60 drafts rated blind; judge fixed on 20, tested on 40 | An LLM judge is a model too, and needs testing |

Every decision and its reason: [`docs/decision_log.md`](docs/decision_log.md). The full chronological log of commands, fixes and results: [`projectdecision.md`](projectdecision.md).

---

## Reproduce

Requires Python 3.11+ (developed on 3.13).

```bash
make setup          # install pinned dependencies
make test           # 63 tests, offline
```

**Re-score everything offline, no API key needed** (outputs and LLM answers are committed):
```bash
make score-golden   # -> docs/results_golden.md
make analysis       # -> docs/analysis_golden.md
make agreement      # -> docs/judge_validation.md
make self-agreement # -> docs/self_agreement.md
```

**Full pipeline from raw data** (needs the Kaggle dataset and, for new LLM calls, a free Groq key in `.env`; see `.env.example`):
```bash
python scripts/extract_brand.py twcs.csv --brand AmazonHelp   # Kaggle file -> twcs_AmazonHelp.csv
mv twcs_AmazonHelp.csv data/raw/
make data           # extract @AmazonHelp, clean, mask PII, time split
make intents        # intent discovery (TF-IDF+NMF and embeddings)
make index index-tfidf
make run-dev baselines-dev score-dev
make run-golden baselines-golden judge-golden score-golden
```
LLM calls are cached in `cache/llm/`, so re-running reuses every answer; add `--offline` to any run to forbid new calls. Free-tier daily limits apply to new calls; runs stop cleanly and resume.

## Repository layout

```
src/data/       cleaning, PII masking, thread -> case building, time split
src/intents/    intent discovery and the taxonomy (taxonomy.yaml)
src/golden/     sampling, label store, label checker
src/agent/      rules, retrieval, LLM steps, router, runner
src/baselines/  B0 and B1
src/llm/        cached LLM client (Groq / Anthropic / Ollama / offline mock)
src/eval/       scoring, judge, ratings, agreement, self-agreement, analyses
app/            Streamlit apps: labelling and blind rating
prompts/        classify, draft and judge prompts
docs/           policy, guides, results, validation, decision log
data/golden/    dev and golden cases, labels, relabels, ratings
data/outputs/   every system's outputs and scores
cache/llm/      every LLM request and response (for offline reproduction)
```

## Limitations
- **One labeller** for all ground truth; self-agreement is 82% on escalation.
- **Small samples:** 200 golden cases, 60 rated drafts. The intervals are wide and the reply-quality comparison is suggestive, not significant.
- **One brand, one week** (Black Friday 2017), and English only.
- **Customer first names used by agents are not masked** (that would need NER).
- **The LLM judge is not reliable** for this task (κ ≤ 0.1), so quality rests on human ratings.

## Next steps
1. **Agent v2:** keep the routing, draft without retrieved examples (or use them only as policy evidence). Tune on dev, test on a fresh labelled set, because golden v1 has now been seen.
2. Reduce unnecessary escalations: calibrate the rules and the LLM's policy decisions (they cause 46 of the 52).
3. A second labeller for inter-annotator agreement.
4. Serve the agent behind an API and evaluate in shadow mode on live traffic.

## Credits and data
- Data: [Customer Support on Twitter](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) (Kaggle, Thought Vector). The raw data is not included in this repository; committed cases are PII-masked excerpts used for evaluation. See the dataset page for its licence.
- Built by Shaik Riaz Ur Rahman.
