# SupportAgentEval

[![tests](https://github.com/ShaikRiazUrRahman05/SupportAgentEval/actions/workflows/tests.yml/badge.svg)](https://github.com/ShaikRiazUrRahman05/SupportAgentEval/actions/workflows/tests.yml)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

An LLM support agent for @AmazonHelp, plus the evaluation setup I used to figure out how much it can actually be trusted.

**Live app: [LIVE_DEMO_URL](LIVE_DEMO_URL)**. Click "Try the demo inbox" to open a private demo account, no sign-up needed.

Given a customer tweet, the agent:
- classifies what the customer needs (15 intents + `other`),
- drafts a reply in AmazonHelp's style, using similar past cases as reference,
- decides whether to send the reply automatically or hand the case to a human, with a reason.

The agent was the smaller part of the work. Most of the effort went into measuring it properly:
- a 200-case test set I labelled by hand and kept away from development;
- baselines, paired significance tests and confidence intervals;
- a check of how consistent my own labels are;
- validating an LLM judge against my ratings (it didn't hold up).

It's built on 58,801 AmazonHelp conversations from the Kaggle [Customer Support on Twitter](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) dataset. It runs entirely on Groq's free tier, and every LLM response is cached in the repo, so all the numbers below can be regenerated without an API key.

## Results

Test set: 200 hand-labelled tweets from the last week of the data. The agent was frozen before running on it; all tuning was done on a separate 100-case dev set.

| System | Escalation recall | Escalation precision | Auto-handled | Missed critical | Intent accuracy |
|---|---|---|---|---|---|
| Agent | 89% (82–96) | 56% (47–65) | 41% | 1 | 65% |
| B2: same LLM, without retrieval or safety gates | 80% (70–88) | 56% (46–66) | 48% | 1 | 65% |
| B1: TF-IDF + logistic regression | 23% (14–33) | 49% (31–66) | 82% | 13 | 38% |
| B0: never escalate | 0% | – | 100% | 18 | 28% |
| B0-always: always escalate | 100% | 37% | 0% | 0 | 28% |

- *Escalation recall:* of the 74 tweets that needed a human, how many were sent to one.
- *Precision:* how many of the hand-offs were actually needed.
- *Missed critical:* money, legal/safety or account-security cases the system answered on its own.

Brackets are 95% bootstrap intervals. Full tables are in [docs/results_golden.md](docs/results_golden.md).

### Findings

**Routing.** The agent is safer than the plain LLM, and not by chance. On the same 200 tweets, it caught 7 escalations that B2 missed, and B2 didn't catch any that the agent missed (exact McNemar test, p = 0.016). That difference comes from a single rule added after error analysis on dev: if the model itself scores the customer as very angry (sentiment −2), escalate. The trade-off was 6 more unnecessary escalations.

**Reply quality.** Retrieval didn't make the replies better. I rated 60 drafts blind, without knowing which system wrote them:

| | Acceptable to send | Contains an unsupported claim |
|---|---|---|
| Agent | 68% | 32% |
| B2 | 80% | 15% |
| B1 | 40% | 47% |

The sample is small and the intervals overlap, so this is a direction rather than a proven difference, but dev showed the same thing. I haven't pinned down why: none of the drafts invented timeframes, so the extra claims are mostly policies or resources stated as fact.

**The LLM judge.** I set up an LLM judge (Qwen, a different model family from the agent) to grade the drafts, then checked it against my blind ratings:
- On all 60 drafts, it passed 78% where I passed 65% (Cohen's κ = 0.20).
- On the agent's and B2's drafts alone, it passed 96% where I passed 73%.
- I rewrote its prompt using 20 of my ratings and tested it on the other 40. It didn't improve (κ = 0.04).

So the quality numbers above come from my ratings, not the judge. See [docs/judge_validation.md](docs/judge_validation.md).

**My own consistency.** Five weeks after labelling, I relabelled 40 test cases without looking at my earlier answers. I agreed with myself 82% of the time on escalation and 72% on intent. Scored against my labels, no system can realistically get much above that. See [docs/self_agreement.md](docs/self_agreement.md).

### Caveats on the 89%

- Recall alone is easy: escalating everything gets 100%. The agent's precision is 56%, so about half its hand-offs weren't needed.
- The test week is Black Friday / Cyber Monday 2017, so it's heavy on complaints. On a slice reweighted to normal traffic, it's 86% recall at 47% automation.
- On dev the agent scored 94% recall and 83% precision. Precision dropped to 56% on the test set. B2, which doesn't have the anger rule, dropped to the same 56%, so the drop isn't from that rule.

Of the 52 unnecessary escalations, 18 came from the regex rules, 28 from the LLM's own policy decisions, 5 from the anger rule, and 1 from low confidence. Some of the regex rules are too broad:
- "placed over 1100 orders" counted as repeat contact;
- an expected delivery date was read as "marked delivered";
- titles in capitals counted as shouting.

More in [docs/analysis_golden.md](docs/analysis_golden.md).

## The web app

The agent is wrapped in a small support-inbox product, with a FastAPI backend, PostgreSQL, its own auth, and a React frontend.

- **Inbox.** New customer tweets are triaged by the agent as they come in. Each ticket shows which layer escalated it and why, the customer's need, confidence and sentiment, and the drafted reply.
- **Human actions.** On escalated tickets you send the draft, edit it, or mark that it didn't need a human. On auto-answered tickets you flag the ones that should have come to a person. Every action is stored.
- **Dashboard.** Volume, automation rate, escalations by reason, needs by intent, and the **human override rate**: how often a person disagreed with the agent's routing. That's the shadow-mode metric from the evaluation's next steps.
- **Evaluation page.** The results above, generated from the committed outputs.
- **Demo login.** One click creates a private, throwaway account (deleted after 24 hours) with sample tickets from the test set, already triaged. Loading the samples doesn't use any model quota.

```
React SPA (web/)  ──JSON, httpOnly JWT cookie──▶  FastAPI (server/, entry asgi.py)  ──▶  PostgreSQL (Neon)
  /  /login  /signup  /evaluation                   /api/auth      signup · login · logout · me · demo
  /app  /app/tickets/:id  /app/dashboard            /api/tickets   list · create (AI triage) · samples · actions
                                                    /api/stats     dashboard numbers
                                                    triage: src/agent/live.py → Groq
```

- **Auth.** Passwords are hashed with scrypt (standard library). Sessions are signed JWTs in an httpOnly, SameSite=Lax cookie. All writes must be JSON, which blocks cross-site form posts.
- **Ownership.** Every query is scoped to the signed-in user, so one account can never read another's tickets (there's a test for it).
- **Rate limits.** Live triage is limited per account per day, with a lower limit for demo accounts, because the model runs on a free tier. When the daily model quota runs out, the app says so, and the samples and dashboard keep working.
- **Agent differences.** The app runs the evaluated router but drafts without retrieved examples, because the evaluation showed retrieval didn't improve replies. That also keeps the 42K-case index out of the serverless bundle, so the "nothing similar in the history" gate isn't used. The evaluated agent in `src/agent/pipeline.py` is unchanged.
- **API docs.** The interactive docs are at `/api/docs` (OpenAPI).

Run it locally (SQLite, no setup needed):

```bash
make app-api                        # API on :3001, using GROQ_API_KEY from .env
make app-web                        # site on http://localhost:5173
DEMO_PROVIDER=mock make app-api     # work without a key (canned model answers)
```

### Deploying

The app deploys to Vercel as one FastAPI function that also serves the built frontend. The database is a free Neon Postgres. In the Vercel project, set three environment variables:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Neon's **pooled** connection string |
| `JWT_SECRET` | a long random string, e.g. `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GROQ_API_KEY` | your Groq key |

Tables are created on first start. Optional: `DAILY_TRIAGE_LIMIT` (default 25), `DEMO_DAILY_TRIAGE_LIMIT` (8), `DEMO_TTL_HOURS` (24).

## How it works

```mermaid
flowchart LR
    T[Tweet] --> R1[Rules]
    T --> C[LLM: intent, confidence,<br/>sentiment, policy decision]
    T --> RET[Retrieve 5 similar<br/>past cases]
    RET --> D[LLM: draft reply]
    C --> D
    D --> K[Checks: no invented amounts,<br/>timeframes, links; 1 retry]
    R1 --> ROUTE{Escalate?}
    C --> ROUTE
    K --> ROUTE
    ROUTE -->|yes| E[Holding reply now,<br/>human finishes the draft]
    ROUTE -->|no| A[Send the draft]
```

A case is escalated if any of three layers says so:
1. **Regex rules** taken from the written policy: legal threats, account takeover, "marked delivered but not received", repeat contact, and so on.
2. **The LLM's own decision**, made against the same written policy. The classify prompt is built from the policy and labelling docs, so the model and I work from the same rules.
3. **Safety gates:** very negative sentiment, low confidence, no similar past case, a draft that failed its checks, or an LLM error.

When a case is escalated, the customer gets a short holding reply right away and a person finishes the draft. Replies sent automatically are signed `^AI`, so it's clear they're automated.

Models: `openai/gpt-oss-120b` for the agent, `qwen/qwen3.8-27b` for the judge, and all-MiniLM-L6-v2 for retrieval.

## Evaluation setup

- **Time split.** Retrieval data runs up to 24 Nov 2017. The dev and test cases come only from the week after, so nothing from the same incident leaks across.
- **Test set.** 140 tweets sampled by topic, 40 enriched for risky cases (otherwise there aren't enough escalations to measure recall), and 20 short or hard ones. I labelled them without seeing the brand's real reply or which group a case came from.
- **Written rules first.** The [labelling guide](docs/labelling_guide.md) and [escalation policy](docs/escalation_policy.md) were written before any labelling.
- **A label checker.** `make check-golden` flags labels that contradict the written rules, without suggesting what the label should be. It found 31 inconsistencies in my test labels, which I fixed before running anything.
- **Tuning on dev only.** Test runs need a `--final` flag, and the agent was frozen before the first one.
- **Baselines.** B0, B0-always, B1 and B2. B2 is the same LLM with retrieval and the safety gates removed, so comparing it to the agent shows what those parts add.

The main design decisions and the reasoning behind them are in [docs/decision_log.md](docs/decision_log.md).

## Running it

Requires Python 3.11+ and `make`.

```bash
git clone https://github.com/ShaikRiazUrRahman05/SupportAgentEval.git
cd SupportAgentEval
python3 -m venv .venv && source .venv/bin/activate
make setup          # all dependencies (requirements-full.txt; requirements.txt is just the web app's runtime)
make test
```

To regenerate the results from the committed outputs (no API key needed):

```bash
make score-golden     # docs/results_golden.md
make analysis         # docs/analysis_golden.md
make agreement        # docs/judge_validation.md
make self-agreement   # docs/self_agreement.md
```

To run the whole pipeline from the raw data, download `twcs.csv` from Kaggle and put a free Groq key in `.env` (see `.env.example`):

```bash
python scripts/extract_brand.py twcs.csv --brand AmazonHelp
mv twcs_AmazonHelp.csv data/raw/
make data intents index index-tfidf
make run-dev baselines-dev score-dev
make run-golden baselines-golden judge-golden score-golden
```

Every LLM call is cached in `cache/llm/`, so re-running reuses earlier answers; add `--offline` to any run to block new calls. Groq's free tier has a daily token limit, so long runs stop when they hit it and continue from the cache the next day.

Other useful targets:
- `make label`: the labelling app;
- `make rate`: the blind rating app;
- `make check-golden`: the label checker;
- `make smoke`: a quick 5-case run.

All thresholds and model names are in [configs/default.yaml](configs/default.yaml).

## Repository layout

```
src/data/       cleaning, PII masking, building cases from threads, time split
src/intents/    intent discovery and the taxonomy
src/golden/     sampling, label storage, label checker
src/agent/      rules, retrieval, LLM steps, router
src/baselines/  B0 and B1
src/llm/        LLM client with caching and retries
src/eval/       scoring, judge, ratings, agreement, analysis
server/         the web app's API: FastAPI, SQLAlchemy models, auth, routes
web/            the web app's frontend (React + Vite + Tailwind)
asgi.py         production entry point (API + built frontend)
app/            Streamlit apps for labelling and rating
prompts/        prompts for classifying, drafting and judging
docs/           policy, labelling guide, results
data/golden/    dev and test cases, labels, relabels, ratings
data/outputs/   outputs and scores for every system
cache/llm/      cached LLM requests and responses
```

## Limitations

- All the labels and ratings are mine, so it's a single annotator.
- The samples are small: 200 test cases and 60 rated drafts. The reply-quality comparison in particular isn't significant.
- It covers one brand, one unusual week, and English only.
- First names that agents used in replies aren't masked; that would need NER.
- Some of the regex rules over-match (see above). I left them as they were, because the agent was frozen before testing.

## Future Improvements

- Keep the routing but draft without retrieved examples. Fix the over-matching rules, tune on dev, and test on a freshly labelled batch, since this test set has now been looked at.
- Bring precision up by calibrating the escalation decision against a cost: a missed escalation vs. a minute of agent time.
- Get a second person to label around 50 cases, to separate model errors from label noise.
- Put it behind an API and run it in shadow mode before letting it send anything.

## Credits

- Dataset: Thought Vector, [Customer Support on Twitter](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter), Kaggle. Raw and processed data aren't included here; the dev and test cases in `data/golden/` are short, PII-masked excerpts. Please check the dataset's licence before reusing any of it.
- Sentence embeddings: all-MiniLM-L6-v2, Sentence-BERT (Reimers & Gurevych, 2019).
- Topic modelling approach (UMAP + HDBSCAN, c-TF-IDF): BERTopic (Grootendorst, 2022); UMAP (McInnes et al., 2018); HDBSCAN (Campello et al., 2013) via scikit-learn.
- Language identification: fastText lid.176 (Joulin et al., 2016) via `fast-langdetect`.
- Models served by Groq: `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`.

## License

The code is MIT-licensed (see [LICENSE](LICENSE)). The licence doesn't cover the dataset.
