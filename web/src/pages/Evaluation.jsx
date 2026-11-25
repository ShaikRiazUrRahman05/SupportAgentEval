import { Link } from "react-router";
import { useAuth } from "../auth.jsx";
import site from "../data/site.json";
import TradeoffChart from "../components/TradeoffChart.jsx";
import Bars from "../components/Bars.jsx";
import { intentLabel, pct, reasonLabel } from "../format.js";

const REPO = "https://github.com/ShaikRiazUrRahman05/SupportAgentEval";

function Section({ id, title, children, intro }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="border-t border-line py-14 sm:py-16">
      <h2 id={`${id}-title`} className="font-cond text-3xl font-semibold leading-tight sm:text-4xl">
        {title}
      </h2>
      {intro && <p className="mt-3 max-w-[62ch] text-slate">{intro}</p>}
      <div className="mt-8">{children}</div>
    </section>
  );
}

function Example({ ex }) {
  const escalated = ex.route === "escalate";
  const agrees = ex.route === ex.human_says;
  return (
    <article className="border-l-2 border-line pl-4">
      <h3 className="font-cond text-lg font-semibold">{ex.kind}</h3>
      <p className="mt-2 text-base leading-relaxed">“{ex.text}”</p>
      <p className="mt-2 text-sm text-slate">
        Agent: <span className={escalated ? "text-human" : "text-auto"}>{escalated ? "to a human" : "sent automatically"}</span>
        {escalated && <> ({reasonLabel(ex.reason)}, layer {ex.layer})</>}, need: {intentLabel(ex.intent)}.{" "}
        My label: {ex.human_says === "escalate" ? `to a human (${reasonLabel(ex.human_reason)})` : "answer automatically"}
        {agrees ? "." : ", so this one counts against the agent."}
      </p>
      {ex.draft && <p className="mt-2 text-sm italic text-slate">Draft: {ex.draft}</p>}
    </article>
  );
}

export default function Evaluation() {
  const { user } = useAuth();
  const agent = site.systems.find((s) => s.key === "agent");
  const p = site.paired;
  const q = site.quality;
  const unneeded = site.unneeded;
  const byLayer = Object.entries(unneeded.by_cause).reduce((acc, [k, v]) => {
    const layer = k.split(":")[0];
    acc[layer] = (acc[layer] || 0) + v;
    return acc;
  }, {});
  const judge = site.judge_all;
  const sa = site.self_agreement;

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-8">
      <header className="flex items-center justify-between py-5">
        <Link to="/" className="font-cond text-lg font-semibold">SupportAgentEval</Link>
        <nav className="flex gap-5 text-base">
          <a href="#results" className="hidden hover:underline sm:inline">Results</a>
          <a href={REPO} className="hidden hover:underline sm:inline">Source code</a>
          {user ? (
            <Link to="/app" className="hover:underline">Back to the inbox</Link>
          ) : (
            <Link to="/login" className="hover:underline">Sign in</Link>
          )}
        </nav>
      </header>

      <main>
        <div className="pb-14 pt-6 lg:pt-12">
          <h1 className="max-w-[18ch] font-cond text-5xl font-semibold leading-[1.02] tracking-tight sm:text-6xl">
            How far can the agent be trusted?
          </h1>
          <p className="mt-6 max-w-[60ch] text-lg leading-relaxed">
            Before the inbox existed, the agent was frozen and tested on {site.n_cases} tweets I labelled by hand,
            against four simpler systems. It caught{" "}
            <strong className="font-semibold">{pct(agent.recall)}</strong> of the customers who needed a human and
            answered {pct(agent.auto)} of tweets on its own, with {agent.missed_critical} serious case missed.
          </p>
        </div>

        <Section
          id="results"
          title="Catching the tweets that need a person"
          intro="Every system trades automation against safety. Escalating everything catches every case and automates nothing; never escalating is the reverse. The agent sits near the top of the chart while still answering about four in ten tweets itself."
        >
          <div className="grid gap-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
            <TradeoffChart systems={site.systems} />
            <div className="space-y-5 text-base leading-relaxed">
              <p>
                Against the same LLM without the extra layers, on the same {p.n_cases} tweets, the agent caught{" "}
                <strong className="font-semibold">{p.caught_only_by_agent}</strong> escalations the plain LLM missed,
                and the plain LLM caught <strong className="font-semibold">{p.caught_only_by_b2}</strong> that the agent
                missed. An exact McNemar test puts that at p = {p.mcnemar_exact_p.toFixed(3)}.
              </p>
              <p>
                The price is caution: {pct(agent.precision)} of its hand-offs were needed, so roughly half were not.
                Of the {unneeded.n_unneeded} unnecessary ones, {byLayer["layer 1"] || 0} came from the policy rules,{" "}
                {byLayer["layer 2"] || 0} from the model's own calls and {byLayer["layer 3"] || 0} from the safety gates.
              </p>
              <p className="text-slate">
                The test week is Black Friday 2017, heavy on complaints. Reweighted to normal traffic, the agent catches{" "}
                {pct(site.natural_traffic.recall)} while answering {pct(site.natural_traffic.auto)} itself.
              </p>
            </div>
          </div>
        </Section>

        <Section
          id="quality"
          title="Are the replies good enough to send?"
          intro="I rated 60 drafts without knowing which system wrote them. The retrieved past cases the agent drafts from did not help: the plain LLM's replies were rated better, so the inbox drafts without them."
        >
          <div className="grid gap-10 lg:grid-cols-2">
            <Bars
              tone="auto"
              rows={[
                { label: "Same LLM, no retrieval", value: q.b2.pass, ci: q.b2.pass_ci, strong: true },
                { label: "Agent with retrieval", value: q.agent.pass, ci: q.agent.pass_ci },
                { label: "Classic ML", value: q.b1.pass, ci: q.b1.pass_ci },
              ]}
              caption="Share of drafts acceptable to send as written. Thin lines are 95% intervals; the samples are small, so this is a direction rather than a proven gap."
            />
            <Bars
              tone="human"
              rows={[
                { label: "Agent with retrieval", value: q.agent.unsupported_claim, strong: true },
                { label: "Same LLM, no retrieval", value: q.b2.unsupported_claim },
                { label: "Classic ML", value: q.b1.unsupported_claim },
              ]}
              caption="Share of drafts stating something the support team couldn't know, such as a policy, a timeframe or a promised refund."
            />
          </div>
        </Section>

        <Section
          id="checks"
          title="Checking the checkers"
          intro="Two numbers decide how far any score here can be trusted: whether an automated judge agrees with a person, and whether the person agrees with themself."
        >
          <div className="grid gap-12 lg:grid-cols-2">
            <div>
              <h3 className="font-cond text-xl font-semibold">The LLM judge was too generous</h3>
              <div className="mt-4">
                <Bars
                  tone="human"
                  rows={[
                    { label: "Judge said acceptable", value: judge.pass_rate.judge, strong: true },
                    { label: "I said acceptable", value: judge.pass_rate.human },
                  ]}
                />
              </div>
              <p className="mt-4 text-base leading-relaxed">
                On the same {judge.n_paired} drafts, agreement beyond chance was κ = {judge.per_question.overall.kappa.toFixed(2)}.
                A stricter prompt, tuned on 20 ratings and tested on the other 40, reached κ ={" "}
                {site.judge_v2_test.per_question.overall.kappa.toFixed(2)}. So reply quality on this page comes from my
                ratings, not the judge.
              </p>
            </div>
            <div>
              <h3 className="font-cond text-xl font-semibold">My own labels aren't perfect either</h3>
              <div className="mt-4">
                <Bars
                  rows={[
                    { label: "Same escalation call", value: sa.should_escalate.agreement, strong: true, digits: 1 },
                    { label: "Same customer need", value: sa.intent.agreement, strong: true, digits: 1 },
                  ]}
                />
              </div>
              <p className="mt-4 text-base leading-relaxed">
                Five weeks after labelling, I relabelled 40 test tweets without looking at my first answers. That's the
                realistic ceiling: the agent's {pct(agent.intent_accuracy)} on customer need is close to my own{" "}
                {pct(sa.intent.agreement, 1)}.
              </p>
            </div>
          </div>
        </Section>

        <Section
          id="examples"
          title="Four tweets from the test set"
          intro="Picked by rule, not by hand: the first test tweet that fits each situation, including one the agent got wrong."
        >
          <div className="grid gap-8 md:grid-cols-2">
            {site.examples.map((ex) => (
              <Example key={ex.kind} ex={ex} />
            ))}
          </div>
        </Section>

        <Section
          id="how"
          title="How it decides"
          intro="A tweet goes to a person if any of three layers says so; the first one to fire gives the reason. Otherwise the drafted reply is sent, signed ^AI so customers can tell it was automated."
        >
          <ol className="grid gap-8 md:grid-cols-3">
            <li>
              <p className="font-cond text-5xl font-semibold text-line">1</p>
              <h3 className="mt-1 font-cond text-xl font-semibold">Policy rules</h3>
              <p className="mt-2 text-base leading-relaxed text-slate">
                Regular expressions written from the escalation policy: legal threats, account takeovers, parcels marked
                delivered but never received, repeat contact, abuse. Fast, predictable, and occasionally too broad.
              </p>
            </li>
            <li>
              <p className="font-cond text-5xl font-semibold text-line">2</p>
              <h3 className="mt-1 font-cond text-xl font-semibold">The model's policy call</h3>
              <p className="mt-2 text-base leading-relaxed text-slate">
                gpt-oss-120b classifies the need into 15 intents and applies the same written policy I used for
                labelling, so the model and the labels follow one rulebook.
              </p>
            </li>
            <li>
              <p className="font-cond text-5xl font-semibold text-line">3</p>
              <h3 className="mt-1 font-cond text-xl font-semibold">Safety gates</h3>
              <p className="mt-2 text-base leading-relaxed text-slate">
                Escalate when the model scores the customer as very angry, isn't confident, or drafts a reply that fails
                the checks for invented amounts, timeframes and links. The anger gate alone accounts for the agent's
                lead over the plain LLM.
              </p>
            </li>
          </ol>
          <p className="mt-10 max-w-[70ch] text-sm text-slate">
            The evaluated agent also retrieved five similar past cases to draft from, and escalated when nothing similar
            existed. The inbox leaves retrieval out, because the evaluation showed it didn't improve the replies.
          </p>
        </Section>
      </main>

      <footer className="flex flex-col gap-2 border-t border-line py-8 text-sm text-slate sm:flex-row sm:justify-between">
        <span>
          By Shaik Riaz Ur Rahman. Data: Customer Support on Twitter (Kaggle), PII-masked.
        </span>
        <a href={REPO} className="text-ink hover:underline">
          Code, data pipeline and full results on GitHub
        </a>
      </footer>
    </div>
  );
}
